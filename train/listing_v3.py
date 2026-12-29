"""Form features for the app model v3.

Extends the v2 listing form with animal-level features that do not read who posted
the listing. All new columns are safe for monotone constraints where they represent
edits a shelter controls (care flags, photo/video counts, description length, name).

Imported by train/app_model_v3.py. The offline full model still uses train/listing.py.
"""
import re
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics import roc_auc_score

KW = {
    'kw_vacc': r'vaccin|jab',
    'kw_train': r'toilet|litter|potty|trained',
    'kw_play': r'playful|active|cheerful',
    'kw_gentle': r'gentle|friendly|loving|manja|affection',
    'kw_urgent': r'urgent|asap|pls|please',
    'kw_kids': r'kid|child',
}

FORM_BASE = [
    'Type', 'Age', 'Breed1', 'Breed2', 'Gender', 'Color1', 'Color2', 'Color3',
    'MaturitySize', 'FurLength', 'Health', 'Quantity', 'Fee', 'State',
    'vacc_yes', 'deworm_yes', 'steril_yes', 'photos', 'videos', 'desc_words',
    'has_name', 'pure_breed',
] + list(KW)

FORM_EXTRA = [
    'free',
    'health_care',
    'unsure_care',
    'photo_per',
    'log_desc_words',
    'age_months_band',
    'is_dog',
    'is_puppy_kitten',
    'is_senior',
    'n_colors',
    'mixed',
    'fee_per',
]

FORM = FORM_BASE + FORM_EXTRA

MONO = {
    'vacc_yes': -1, 'deworm_yes': -1, 'steril_yes': -1,
    'photos': -1, 'videos': -1, 'desc_words': -1, 'has_name': -1,
    'health_care': -1, 'photo_per': -1, 'log_desc_words': -1, 'free': -1,
}


def feats(d):
    """Form matrix for app model v3 (no rescuer_listings)."""
    X = d[['Type', 'Age', 'Breed1', 'Breed2', 'Gender', 'Color1', 'Color2', 'Color3',
           'MaturitySize', 'FurLength', 'Health', 'Quantity', 'Fee', 'State']].copy()
    X['vacc_yes'] = (d.Vaccinated == 1).astype(int)
    X['deworm_yes'] = (d.Dewormed == 1).astype(int)
    X['steril_yes'] = (d.Sterilized == 1).astype(int)
    X['photos'] = d.PhotoAmt
    X['videos'] = d.VideoAmt
    X['desc_words'] = d.Description.str.split().str.len().fillna(0)
    X['has_name'] = d.Name.notna().astype(int)
    X['pure_breed'] = ((d.Breed2 == 0) & (d.Breed1 != 307)).astype(int)
    low = d.Description.str.lower()
    for k, p in KW.items():
        X[k] = low.str.contains(p).astype(int)

    X['free'] = (d.Fee == 0).astype(int)
    X['health_care'] = X['vacc_yes'] + X['deworm_yes'] + X['steril_yes']
    X['unsure_care'] = (
        (d.Vaccinated == 3).astype(int)
        + (d.Dewormed == 3).astype(int)
        + (d.Sterilized == 3).astype(int)
    )
    qty = d.Quantity.replace(0, 1)
    X['photo_per'] = d.PhotoAmt / qty
    X['log_desc_words'] = np.log1p(X['desc_words'])
    age = d.Age.values
    X['age_months_band'] = np.searchsorted([3, 12, 36], age, side='right')
    X['is_dog'] = (d.Type == 1).astype(int)
    X['is_puppy_kitten'] = (d.Age < 3).astype(int)
    X['is_senior'] = (d.Age >= 36).astype(int)
    X['n_colors'] = (d[['Color1', 'Color2', 'Color3']] > 0).sum(1)
    X['mixed'] = (d.Breed2 > 0).astype(int)
    X['fee_per'] = d.Fee / qty

    return X[FORM].astype(np.float32)


TOKEN = re.compile(r'[a-z0-9]{2,}')
OUTCOME = ['adopted', 'rehomed', 'reserved', 'booked', 'sold', 'update', 'updated']
MIN_RESCUERS = 20
tokens = lambda s: [t for t in TOKEN.findall(s.lower()) if t not in OUTCOME]
text_of = lambda name, desc: (name or '') + ' . ' + (desc or '')


def texts(d):
    return [text_of(n if isinstance(n, str) else '', s) for n, s in zip(d.Name, d.Description)]


def shared_terms(docs, rescuer, n_terms=None, **count_args):
    """Terms used by at least MIN_RESCUERS different rescuers, most common first. Label-free."""
    cv = CountVectorizer(lowercase=False, binary=True, **count_args)
    B = cv.fit_transform(docs)
    gi = pd.factorize(rescuer)[0]
    by_rescuer = sparse.csr_matrix((np.ones(len(gi)), (gi, np.arange(len(gi))))) @ B
    n_resc = np.asarray((by_rescuer > 0).sum(0)).ravel()
    df = np.asarray(B.sum(0)).ravel()
    names = cv.get_feature_names_out()
    keep = [j for j in np.argsort(-df, kind='stable') if n_resc[j] >= MIN_RESCUERS][:n_terms]
    return sorted(names[keep]), len(names)


def scorecard(y, g, min_listings=10):
    """Within-shelter AUC and reach@budget for shelters with >= min_listings."""
    y = np.asarray(y)
    g = np.asarray(g)
    big = pd.Series(g).map(pd.Series(g).value_counts()).values >= min_listings

    def within(p, budget=20, at_least_one=True):
        df = pd.DataFrame({'r': g[big], 'p': np.asarray(p)[big], 'y': y[big]})
        num = den = hit = rnd = k_all = 0.0
        for _, grp in df.groupby('r'):
            k = int(round(budget / 100 * len(grp)))
            k = max(1, k) if at_least_one else k
            hit += grp.nlargest(k, 'p').y.sum() if k else 0
            rnd += k * grp.y.mean()
            k_all += k
            n1 = grp.y.sum()
            n0 = len(grp) - n1
            if n1 and n0:
                num += roc_auc_score(grp.y, grp.p) * n1 * n0
                den += n1 * n0
        return num / den, hit / rnd if rnd else 0, hit / df.y.sum(), k_all / len(df)

    return within, big
