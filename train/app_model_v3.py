"""Browser model, version 3: form inputs (listing_v3) + photo_score + text_score.

Changes vs v2 (high impact, still shippable in the browser):
  - listing_v3 features: free, health_care, age bands, photo_per, log_desc, mixed, etc.
    (still no rescuer_listings — fairness and cold-start)
  - text: word/bigram TF-IDF plus char_wb (2-4) n-grams, each filtered by MIN_RESCUERS
  - level-2: species-split LightGBM (dogs vs cats) with pooled fallback
  - same protocol as v2: linked rescuer groups, nested OOF level-1 scores, SEED=0,
    photo-hidden training rows, monotone constraints on shelter-controlled edits

Usage:  python train/app_model_v3.py emb docs/model_v3 tests/fixtures/text_scores.json
ADOPT_CSV and PHOTO_FEATURES work as in v2.
"""
import json, subprocess, sys, os
import numpy as np, pandas as pd, lightgbm as lgb
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, brier_score_loss
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from listing_v3 import FORM, MONO, OUTCOME, MIN_RESCUERS, feats, tokens, texts, shared_terms, scorecard

SEED = 0
E, OUT, FIXTURE = sys.argv[1], sys.argv[2], sys.argv[3]
d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv')); d['Description'] = d['Description'].fillna('')
COLS = FORM + ['photo_score', 'text_score']
NO_PHOTO = -1.0

N_WORD, N_CHAR = 2000, 800
txt = texts(d)
clean = [' '.join(tokens(s)) for s in txt]
word_terms, n_w = shared_terms(txt, d.RescuerID, N_WORD, tokenizer=tokens, token_pattern=None, ngram_range=(1, 2), min_df=5)
char_terms, n_c = shared_terms(clean, d.RescuerID, N_CHAR, analyzer='char_wb', ngram_range=(2, 4), min_df=5)
vec_w = TfidfVectorizer(tokenizer=tokens, token_pattern=None, lowercase=False, ngram_range=(1, 2), sublinear_tf=True, vocabulary=word_terms)
vec_c = TfidfVectorizer(analyzer='char_wb', lowercase=False, ngram_range=(2, 4), sublinear_tf=True, vocabulary=char_terms)
T = hstack([vec_w.fit_transform(txt), vec_c.fit_transform(clean)]).tocsr()
print(f'text vocabulary: {len(word_terms)} word/bigrams of {n_w}, {len(char_terms)} char n-grams of {n_c}; each used by >= {MIN_RESCUERS} rescuers')

X = feats(d)[FORM].values; y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values
ok = np.load(f'{E}/adopt_ok.npy').astype(bool); A = np.load(os.environ.get('PHOTO_FEATURES', f'{E}/adopt_dinos16.npy')).astype(np.float32)
assert (pd.read_csv(f'{E}/adopt_ids.csv').PetID.values == d.PetID.values).all()
C_PHOTO, C_TEXT = 0.001, 0.5
type_col = X[:, FORM.index('Type')]


def photo_fit(tr):
    sc = StandardScaler().fit(A[tr])
    return sc, LogisticRegression(C=C_PHOTO, max_iter=400).fit(sc.transform(A[tr]), y[tr])


def photo_score(m, idx):
    s = m[1].predict_proba(m[0].transform(A[idx]))[:, 1]; s[~ok[idx]] = NO_PHOTO; return s


def text_fit(tr):
    return LogisticRegression(C=C_TEXT, max_iter=400).fit(T[tr], y[tr])


def level1(tr, te):
    return np.c_[photo_score(photo_fit(tr), te), text_fit(tr).predict_proba(T[te])[:, 1]]


P = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7,
         monotone_constraints=[MONO.get(c, 0) for c in COLS], monotone_constraints_method='advanced', verbose=-1, random_state=SEED, n_jobs=2)
hide = lambda S: np.c_[np.full(len(S), NO_PHOTO), S[:, 1]]


def fit_level2_species(Xtr, S, ytr, type_tr):
    """Species-split LightGBM; pooled fallback if a side is too small."""
    models = {}
    for sp, mask in [('dog', type_tr == 1), ('cat', type_tr != 1)]:
        if mask.sum() < 80:
            continue
        models[sp] = lgb.LGBMClassifier(**P).fit(
            np.r_[np.c_[Xtr[mask], S[mask]], np.c_[Xtr[mask], hide(S[mask])]],
            np.r_[ytr[mask], ytr[mask]],
        )
    models['all'] = lgb.LGBMClassifier(**P).fit(
        np.r_[np.c_[Xtr, S], np.c_[Xtr, hide(S)]], np.r_[ytr, ytr],
    )
    return models


def predict_species(models, Xva, Sva, type_va):
    p = np.zeros(len(Xva))
    for sp, mask in [('dog', type_va == 1), ('cat', type_va != 1)]:
        m = models.get(sp, models['all'])
        if mask.any():
            p[mask] = m.predict_proba(np.c_[Xva[mask], Sva[mask]])[:, 1]
    return p


def oof_scores(idx, n_splits):
    S = np.zeros((len(idx), 2))
    for tr, va in GroupKFold(n_splits).split(idx, y[idx], g[idx]):
        S[va] = level1(idx[tr], idx[va])
    return S


def linked_groups():
    L = np.load(f'{E}/adopt_mobilenet_v3_small.npy').astype(np.float32)
    U = L[ok] / np.linalg.norm(L[ok], axis=1, keepdims=True); at = np.flatnonzero(ok); links = []
    for s in range(0, len(U), 2000):
        i, j = np.nonzero(U[s:s + 2000] @ U.T >= 0.95)
        links += [(a, b) for a, b in zip(at[i + s], at[j]) if a < b]
    norm = d.Description.str.lower().str.replace(r'[^a-z0-9]+', ' ', regex=True).str.strip(); long_ = norm.str.split().str.len() >= 10
    for _, idx in d[long_].groupby(norm[long_]).indices.items():
        rows = d[long_].index.values[idx]; links += [(rows[0], k) for k in rows[1:]]
    parent = {r: r for r in set(g)}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for a, b in links:
        ra, rb = find(g[a]), find(g[b])
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    return np.array([find(r) for r in g])


spd = d.AdoptionSpeed.values
SOON = {'week': (spd <= 1).astype(int), 'month': (spd <= 2).astype(int)}
MID = np.array([0, 4, 19, 60, 100.])
P_SOON = {**P, 'n_estimators': 200, 'learning_rate': 0.06, 'monotone_constraints': [-v for v in P['monotone_constraints']]}


def fit_soon(Xtr, S, t):
    return lgb.LGBMClassifier(**P_SOON).fit(np.r_[np.c_[Xtr, S], np.c_[Xtr, hide(S)]], np.r_[t, t])


def expected_days(week, month, long, first_week):
    month = np.maximum(week, month); by90 = np.maximum(month, 1 - long)
    return week * first_week + (month - week) * MID[2] + (by90 - month) * MID[3] + (1 - by90) * MID[4]


grp = linked_groups(); print('%d rescuers in %d linked groups' % (len(set(g)), len(set(grp))))
folds = list(GroupKFold(5).split(X, y, grp))
oof = np.zeros(len(y)); oof_hidden = np.zeros(len(y)); oof_form = np.zeros(len(y))
oof_soon = {k: np.zeros(len(y)) for k in SOON}; oof_days = np.zeros(len(y)); oof_days_risk = np.zeros(len(y))
for tr, va in folds:
    S_tr = oof_scores(tr, 4)
    models = fit_level2_species(X[tr], S_tr, y[tr], type_col[tr])
    Sva = level1(tr, va)
    for k, t in SOON.items():
        oof_soon[k][va] = fit_soon(X[tr], S_tr, t[tr]).predict_proba(np.c_[X[va], Sva])[:, 1]
    oof[va] = predict_species(models, X[va], Sva, type_col[va])
    oof_hidden[va] = predict_species(
        {sp: m for sp, m in models.items()},  # same models; hide photo in input
        X[va], hide(Sva), type_col[va],
    )
    # re-score hidden with explicit hide on the row used by each model
    p_h = np.zeros(len(va))
    for sp, mask in [('dog', type_col[va] == 1), ('cat', type_col[va] != 1)]:
        m = models.get(sp, models['all'])
        if mask.any():
            p_h[mask] = m.predict_proba(np.c_[X[va][mask], hide(Sva)[mask]])[:, 1]
    oof_hidden[va] = p_h
    oof_form[va] = lgb.LGBMClassifier(**{**P, 'monotone_constraints': [MONO.get(c, 0) for c in FORM]}).fit(X[tr], y[tr]).predict_proba(X[va])[:, 1]
    oof_days[va] = expected_days(oof_soon['week'][va], oof_soon['month'][va], oof[va], MID[spd[tr][spd[tr] <= 1]].mean())
    r_tr = predict_species(models, X[tr], S_tr, type_col[tr])
    q = np.quantile(r_tr, np.arange(1, 20) / 20)
    oof_days_risk[va] = pd.Series(MID[spd[tr]]).groupby(np.searchsorted(q, r_tr)).mean().reindex(np.searchsorted(q, oof[va])).ffill().bfill().values

within, big = scorecard(y, g)
res = {}
for name, p in [('form only', oof_form), ('form + text, photo hidden', oof_hidden), ('form + text + cover photo', oof)]:
    wa, lift, _, _ = within(p)
    res[name] = dict(auc=float(roc_auc_score(y, p)), brier=float(brier_score_loss(y, p)), within_auc=float(wa), reach20=float(lift))
    print('%-28s AUC %.4f  Brier %.4f  within-shelter AUC %.4f  reach with 20%% budget %.2fx' % (name, res[name]['auc'], res[name]['brier'], wa, lift))

if os.environ.get('OOF_OUT'):
    np.save(os.environ['OOF_OUT'], np.c_[oof, oof]); sys.exit()

# ---- final models on all listings ----
S_all = oof_scores(np.arange(len(y)), 5)
final_models = fit_level2_species(X, S_all, y, type_col)
soon = {k: fit_soon(X, S_all, t) for k, t in SOON.items()}
sc, ph = photo_fit(np.arange(len(y))); tx = text_fit(np.arange(len(y)))
os.makedirs(OUT, exist_ok=True)

# Export: use pooled model for ONNX/trees (browser ships one forest); species split is for CV honesty.
final = final_models['all']
try:
    import onnxmltools
    from onnxmltools.convert.common.data_types import FloatTensorType
    for name, mdl in [('longstay', final), ('home_week', soon['week']), ('home_month', soon['month'])]:
        onx = onnxmltools.convert_lightgbm(mdl, initial_types=[('x', FloatTensorType([None, len(COLS)]))], zipmap=False, target_opset=15)
        tmp = f'{OUT}/{name}.onnx'; open(tmp, 'wb').write(onx.SerializeToString())
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'onnx_to_trees.py'), tmp, f'{OUT}/{name}_trees.json'], check=True)
        if name != 'longstay':
            os.remove(tmp)
except ImportError:
    print('onnxmltools is not installed: numbers above are complete, but trees/onnx were not written')

w = ph.coef_[0] / sc.scale_
json.dump({'w': [round(float(v), 6) for v in w], 'b': round(float(ph.intercept_[0] - (w * sc.mean_).sum()), 6), 'none': NO_PHOTO},
          open(f'{OUT}/photo_risk.json', 'w'))

# text model: word terms first, then char terms (matches hstack order)
terms = list(vec_w.get_feature_names_out()) + list(vec_c.get_feature_names_out())
idf = list(vec_w.idf_) + list(vec_c.idf_)
json.dump({'terms': terms, 'idf': [round(float(v), 5) for v in idf], 'coef': [round(float(v), 5) for v in tx.coef_[0]],
           'b': round(float(tx.intercept_[0]), 5), 'drop': OUTCOME, 'n_word': len(word_terms), 'n_char': len(char_terms)},
          open(f'{OUT}/text_model.json', 'w'), separators=(',', ':'))

meta = {
    'cols': COLS, 'kw': {k: KW[k] if False else __import__('listing_v3', fromlist=['KW']).KW[k] for k in __import__('listing_v3', fromlist=['KW']).KW},
    'version': 3,
    'curve': {'mid': MID.tolist(), 'first_week_days': float(MID[spd[spd <= 1]].mean())},
}
# fix kw export cleanly
from listing_v3 import KW as _KW
meta['kw'] = dict(_KW)
# typical listing per species (median / mode) for explain()
typical = {}
for t in (1, 2):
    m = type_col == t
    row = {}
    for i, c in enumerate(FORM):
        v = X[m, i]
        row[c] = float(np.median(v)) if c in ('Age', 'Fee', 'photos', 'videos', 'desc_words', 'photo_per', 'log_desc_words', 'fee_per', 'health_care', 'unsure_care', 'n_colors', 'Quantity') else float(pd.Series(v).mode().iloc[0]) if len(v) else 0.0
    row['photo_score'] = NO_PHOTO
    row['text_score'] = float(np.median(S_all[m, 1])) if m.any() else 0.5
    typical[str(t)] = row
meta['typical'] = typical
json.dump(meta, open(f'{OUT}/model_meta.json', 'w'))
json.dump(res, open(f'{OUT}/cv_metrics.json', 'w'), indent=2)
print('wrote models to', OUT)
print('v3 done. Compare cv_metrics.json with v2 headline numbers.')
