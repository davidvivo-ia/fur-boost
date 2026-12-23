"""Three findings from published shelter studies, checked on the PetFinder.my listings.

Published work on other platforms reports that (1) words of restriction and risk in a profile go with a longer wait and words of
compatibility with a shorter one (Nakamura et al. 2019, 70,733 dogs on PetRescue; a 2026 ACM ACI study of 38,694 Rehome profiles),
(2) waiving the adoption fee raises adoptions without more returns (programmes summarised by Best Friends), and (3) black animals
are said to wait longer, with mixed evidence. None of that work is from Malaysia. This script repeats each comparison here.

Every estimate compares listings of the same rescuer (rescuer fixed effects, standard errors clustered by rescuer) and holds the
animal fixed with the form fields. These are associations: a rescuer who writes "no kids" may have a harder animal.

Usage (from a folder holding data/):  python train/outside.py docs/model/outside.json [oof.npy]
The optional file holds the app model's held-out scores (OOF_OUT=oof.npy python train/app_model_v2.py ...), used for the colour check.
"""
import json, sys, warnings
import numpy as np, pandas as pd

warnings.filterwarnings('ignore', 'This pattern'); OUT = sys.argv[1]; OOF = sys.argv[2] if len(sys.argv) > 2 else None
d = pd.read_csv('data/adopt_train.csv'); d['y'] = (d.AdoptionSpeed == 4).astype(float)
t = d.Description.fillna('').str.lower(); d['words'] = t.str.split().str.len()

FAMILIES = {
    'restriction': r"\b(only (dog|cat|pet)|no (other )?(cats?|dogs?|kids?|children|pets?)\b|not (suitable|good|recommended) (for|with)|without (kids|children|other)|adults? only|experienced (owner|adopter))",
    'risk': r"\b(aggressive|protective|dominant|bites?\b|biting|fierce|timid|fearful|nervous|scared|shy|sensitive|skittish)",
    'compatibility': r"\b(good|great|fine|friendly|gets? along|okay|ok) with (other )?(kids?|children|cats?|dogs?|people|humans|pets?|everyone|strangers)",
    'character': r"\b(playful|active|friendly|loving|affectionate|cuddly|obedient|gentle|calm|smart|clever|manja|loyal|cheerful)",
}
for k, rx in FAMILIES.items(): d[k] = t.str.contains(rx, regex=True).astype(float)

d['dog'] = (d.Type == 1).astype(float); d['lage'] = np.log1p(d.Age); d['lqty'] = np.log(d.Quantity); d['lphoto'] = np.log1p(d.PhotoAmt)
d['lwords'] = np.log1p(d.words); d['mixed'] = d.Breed1.isin([307, 266, 265, 264]).astype(float); d['male'] = (d.Gender == 1).astype(float)
for c in ('Vaccinated', 'Dewormed', 'Sterilized'): d[c.lower()] = (d[c] == 1).astype(float)
d['healthy'] = (d.Health == 1).astype(float); d['big'] = (d.MaturitySize >= 3).astype(float); d['longfur'] = (d.FurLength >= 2).astype(float)
d['free'] = (d.Fee == 0).astype(float); d['black'] = (d.Color1 == 1).astype(float)
ANIMAL = ['dog', 'lage', 'lqty', 'mixed', 'male', 'vaccinated', 'dewormed', 'sterilized', 'healthy', 'big', 'longfur']
LISTING = ['lphoto', 'lwords']


def fe(cols, sub):
    """Within-rescuer OLS of long stay on cols; clustered standard errors. Returns {col: (points, se)}, listings, rescuers."""
    s = sub[sub.groupby('RescuerID').y.transform('count') >= 2]
    X = (s[cols] - s.groupby('RescuerID')[cols].transform('mean')).values; yd = (s.y - s.groupby('RescuerID').y.transform('mean')).values
    b, *_ = np.linalg.lstsq(X, yd, rcond=None); res = yd - X @ b; bread = np.linalg.pinv(X.T @ X); meat = np.zeros((len(cols),) * 2)
    for idx in s.groupby('RescuerID').indices.values(): u = X[idx].T @ res[idx]; meat += np.outer(u, u)
    se = np.sqrt(np.diag(bread @ meat @ bread))
    return {c: (100 * float(b[i]), 100 * float(se[i])) for i, c in enumerate(cols)}, len(s), int(s.RescuerID.nunique())


out = {'long_stay_rate': float(d.y.mean()), 'listings': len(d)}

# 1. words: English-looking descriptions only (at least five words and one common English word)
en = d[(d.words >= 5) & t.str.contains(r"\b(the|and|is|to|for)\b", regex=True)]
b, n, k = fe(list(FAMILIES) + ANIMAL + LISTING, en)
out['words'] = {'listings': n, 'rescuers': k, 'families': {f: {'share': float(en[f].mean()), 'raw_long_stay': float(en.y[en[f] == 1].mean()),
                                                              'points': b[f][0], 'se': b[f][1]} for f in FAMILIES}}
print('WORDS', n, k); [print(f'  {f:14s} share {en[f].mean():.3f} raw long {en.y[en[f]==1].mean():.3f}  within {b[f][0]:+.2f} ({b[f][1]:.2f})') for f in FAMILIES]

# 2. fee: free against paid, same rescuer, animal fixed; and per doubling of the fee among paid listings
b, n, k = fe(['free'] + ANIMAL + LISTING, d)
paid = d[d.Fee > 0].assign(lfee=lambda x: np.log2(x.Fee)); b2, n2, k2 = fe(['lfee'] + ANIMAL + LISTING, paid)
mixed_res = d[d.groupby('RescuerID').free.transform('nunique') == 2]
out['fee'] = {'listings': n, 'rescuers': k, 'share_free': float(d.free.mean()), 'raw_long_stay': {'free': float(d.y[d.free == 1].mean()), 'paid': float(d.y[d.free == 0].mean())},
              'free_points': b['free'][0], 'free_se': b['free'][1], 'rescuers_with_both': int(mixed_res.RescuerID.nunique()), 'listings_with_both': len(mixed_res),
              'per_doubling_points': b2['lfee'][0], 'per_doubling_se': b2['lfee'][1], 'paid_listings': n2}
print('FEE', out['fee'])

# 3. colour: black against the rest, same rescuer, animal fixed; and how the app model treats black animals
b, n, k = fe(['black'] + ANIMAL + LISTING, d)
out['colour'] = {'listings': n, 'rescuers': k, 'share_black': float(d.black.mean()), 'raw_long_stay': {'black': float(d.y[d.black == 1].mean()), 'other': float(d.y[d.black == 0].mean())},
                 'black_points': b['black'][0], 'black_se': b['black'][1]}
if OOF:
    p = np.load(OOF); p = p[:, 0] if p.ndim == 2 else p; top = p >= np.quantile(p, 0.8)
    out['colour']['model'] = {g: {'predicted': float(p[m].mean()), 'observed': float(d.y[m].mean()), 'share_boosted': float(top[m].mean()),
                                  'long_stayers_reached': float(top[m & (d.y == 1)].mean())} for g, m in (('black', d.black == 1), ('other', d.black == 0))}
print('COLOUR', out['colour'])
json.dump(out, open(OUT, 'w'), indent=1); print('wrote', OUT)
