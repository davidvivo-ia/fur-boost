"""Browser model, version 2: 28 form inputs plus two scores the browser can compute itself.

The model reads nothing about who posted the listing. train/listing.py still defines 29 form inputs for the offline model; the
29th, rescuer_listings (how many listings the rescuer has on the site), is left out here: a new or one-time rescuer has no
history, the count was taken over the whole table (so it included later listings), and a model that leans on who lists is less
fair and less portable. train/headline.py reports what that input was worth.

  photo_score  logistic head on the DINO ViT-S/16 embedding of the cover photo (the backbone the photo picker already ships)
  text_score   logistic model on a 2,000-term TF-IDF of the pet's name and description. Two label-free filters keep it honest:
               words rescuers add once the outcome is known ("adopted", "rehomed"...) are removed, and a term must be used
               by at least 20 different rescuers, so no contact name or shelter signature gets into the vocabulary

Both scores are produced out of fold (nested inside the folds), so the reported numbers never use a score that saw the pet's
own rescuer. The five evaluation folds are grouped by LINKED rescuer groups: accounts linked by a copied cover photo or a copied
description (as train/audit.py and train/headline.py) stay in one fold. LightGBM gets a fixed random_state (SEED) and two
threads, so a rerun on the same versions writes the same files, and the figures printed here are the cross-validated figures of
train/headline.py. The photo score is hidden for a random copy of every training row, so the model
also works when a shelter has not added a photo yet.

Usage (from a folder holding data/ and the embeddings):  python train/app_model_v2.py emb docs/model tests/fixtures/text_scores.json
Set ADOPT_CSV to read the adoption table from another path. Set PHOTO_FEATURES to another .npy file (one row per listing) to score the
same model with other photo features, for example the mean over all photos or a larger network; write to a scratch folder then.
"""
import json, subprocess, sys, os
import numpy as np, pandas as pd, lightgbm as lgb
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, brier_score_loss
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from listing import KW, FORM as FORM_OFFLINE, MONO, OUTCOME, MIN_RESCUERS, feats, tokens, text_of, texts, shared_terms, scorecard

FORM = [c for c in FORM_OFFLINE if c != 'rescuer_listings']       # the app model reads nothing about the rescuer
SEED = 0                                           # LightGBM random_state of every model below

E, OUT, FIXTURE = sys.argv[1], sys.argv[2], sys.argv[3]
d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv')); d['Description'] = d['Description'].fillna('')
COLS = FORM + ['photo_score', 'text_score']
NO_PHOTO = -1.0                                   # value of photo_score when there is no usable cover photo


N_TERMS = 2000
txt = texts(d)
# Vocabulary: the 2,000 most common words and word pairs among those used by at least 20 different rescuers.
terms, n_all = shared_terms(txt, d.RescuerID, N_TERMS, tokenizer=tokens, token_pattern=None, ngram_range=(1, 2), min_df=5)
vec = TfidfVectorizer(tokenizer=tokens, token_pattern=None, lowercase=False, ngram_range=(1, 2), sublinear_tf=True, vocabulary=terms)
T = vec.fit_transform(txt)                        # vocabulary and idf are label-free, so fitting on all listings leaks nothing
print(f'text vocabulary: {len(terms)} of {n_all} words and word pairs, each used by at least {MIN_RESCUERS} different rescuers')

X = feats(d)[FORM].values; y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values
ok = np.load(f'{E}/adopt_ok.npy').astype(bool); A = np.load(os.environ.get('PHOTO_FEATURES', f'{E}/adopt_dinos16.npy')).astype(np.float32)
assert (pd.read_csv(f'{E}/adopt_ids.csv').PetID.values == d.PetID.values).all()
C_PHOTO, C_TEXT = 0.001, 0.5


def photo_fit(tr): sc = StandardScaler().fit(A[tr]); return sc, LogisticRegression(C=C_PHOTO, max_iter=400).fit(sc.transform(A[tr]), y[tr])
def photo_score(m, idx): s = m[1].predict_proba(m[0].transform(A[idx]))[:, 1]; s[~ok[idx]] = NO_PHOTO; return s
def text_fit(tr): return LogisticRegression(C=C_TEXT, max_iter=400).fit(T[tr], y[tr])
def level1(tr, te): return np.c_[photo_score(photo_fit(tr), te), text_fit(tr).predict_proba(T[te])[:, 1]]


P = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7,
         monotone_constraints=[MONO.get(c, 0) for c in COLS], monotone_constraints_method='advanced', verbose=-1, random_state=SEED, n_jobs=2)
hide = lambda S: np.c_[np.full(len(S), NO_PHOTO), S[:, 1]]


def fit_level2(Xtr, S, ytr):
    """Every row is used twice: once with its photo score and once with the photo hidden."""
    return lgb.LGBMClassifier(**P).fit(np.r_[np.c_[Xtr, S], np.c_[Xtr, hide(S)]], np.r_[ytr, ytr])


def oof_scores(idx, n_splits):
    S = np.zeros((len(idx), 2))
    for tr, va in GroupKFold(n_splits).split(idx, y[idx], g[idx]): S[va] = level1(idx[tr], idx[va])
    return S


# ---- honest evaluation: folds grouped by linked rescuer groups, level-1 scores nested inside each training part
def linked_groups():
    """Rescuers linked by a shared cover photo (cosine 0.95 or more, MobileNetV3-small) or a copied description of 10+ words are
    one group: the same links as train/audit.py and train/headline.py."""
    L = np.load(f'{E}/adopt_mobilenet_v3_small.npy').astype(np.float32); U = L[ok] / np.linalg.norm(L[ok], axis=1, keepdims=True); at = np.flatnonzero(ok); links = []
    for s in range(0, len(U), 2000):
        i, j = np.nonzero(U[s:s + 2000] @ U.T >= 0.95); links += [(a, b) for a, b in zip(at[i + s], at[j]) if a < b]
    norm = d.Description.str.lower().str.replace(r'[^a-z0-9]+', ' ', regex=True).str.strip(); long_ = norm.str.split().str.len() >= 10
    for _, idx in d[long_].groupby(norm[long_]).indices.items():
        rows = d[long_].index.values[idx]; links += [(rows[0], k) for k in rows[1:]]
    parent = {r: r for r in set(g)}

    def find(x):
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for a, b in links:
        ra, rb = find(g[a]), find(g[b])
        if ra != rb: parent[max(ra, rb)] = min(ra, rb)
    return np.array([find(r) for r in g])



# The waiting curve: two more models with the same inputs answer "home within a week?" and "home within a month?". With the long-stay
# risk they give the chance of being home by day 7, 30 and 90, and from that the expected days of waiting (counted up to day 100).
spd = d.AdoptionSpeed.values; SOON = {'week': (spd <= 1).astype(int), 'month': (spd <= 2).astype(int)}
MID = np.array([0, 4, 19, 60, 100.])              # middle day of each AdoptionSpeed band; band 4 is "100 days or more" and counts as 100
P_SOON = {**P, 'n_estimators': 200, 'learning_rate': 0.06, 'monotone_constraints': [-v for v in P['monotone_constraints']]}   # what slows a pet down cannot speed it up


def fit_soon(Xtr, S, t): return lgb.LGBMClassifier(**P_SOON).fit(np.r_[np.c_[Xtr, S], np.c_[Xtr, hide(S)]], np.r_[t, t])


def expected_days(week, month, long, first_week):
    """Days of waiting up to day 100 from the three chances; the curve is forced to rise so the bands never go negative."""
    month = np.maximum(week, month); by90 = np.maximum(month, 1 - long)
    return week * first_week + (month - week) * MID[2] + (by90 - month) * MID[3] + (1 - by90) * MID[4]


grp = linked_groups(); print('%d rescuers in %d linked groups' % (len(set(g)), len(set(grp))))
folds = list(GroupKFold(5).split(X, y, grp)); oof = np.zeros(len(y)); oof_hidden = np.zeros(len(y)); oof_form = np.zeros(len(y))
oof_soon = {k: np.zeros(len(y)) for k in SOON}; oof_days = np.zeros(len(y)); oof_days_risk = np.zeros(len(y))
for tr, va in folds:
    S_tr = oof_scores(tr, 4); m = fit_level2(X[tr], S_tr, y[tr]); Sva = level1(tr, va)
    for k, t in SOON.items(): oof_soon[k][va] = fit_soon(X[tr], S_tr, t[tr]).predict_proba(np.c_[X[va], Sva])[:, 1]
    oof[va] = m.predict_proba(np.c_[X[va], Sva])[:, 1]; oof_hidden[va] = m.predict_proba(np.c_[X[va], hide(Sva)])[:, 1]
    oof_form[va] = lgb.LGBMClassifier(**{**P, 'monotone_constraints': P['monotone_constraints'][:len(FORM)]}).fit(X[tr], y[tr]).predict_proba(X[va])[:, 1]
    oof_days[va] = expected_days(oof_soon['week'][va], oof_soon['month'][va], oof[va], MID[spd[tr][spd[tr] <= 1]].mean())
    # the yardstick: the same days read off the 100-day risk alone (mean days of each twentieth of the risk, learned on the training part)
    r_tr = m.predict_proba(np.c_[X[tr], S_tr])[:, 1]; q = np.quantile(r_tr, np.arange(1, 20) / 20)
    oof_days_risk[va] = pd.Series(MID[spd[tr]]).groupby(np.searchsorted(q, r_tr)).mean().reindex(np.searchsorted(q, oof[va])).ffill().bfill().values

within, big = scorecard(y, g)

res = {}
for name, p in [('form only (version 1)', oof_form), ('form + text, photo hidden', oof_hidden), ('form + text + cover photo', oof)]:
    wa, lift, _, _ = within(p); res[name] = dict(auc=float(roc_auc_score(y, p)), brier=float(brier_score_loss(y, p)), within_auc=float(wa), reach20=float(lift))
    print('%-28s AUC %.4f  Brier %.4f  within-shelter AUC %.4f  reach with 20%% budget %.2fx' % (name, res[name]['auc'], res[name]['brier'], wa, lift))
if os.environ.get('OOF_OUT'):   # only the held-out scores, to compare two photo networks listing by listing
    np.save(os.environ['OOF_OUT'], np.c_[oof, oof]); sys.exit()   # two equal columns: train/levers.py reads the second, the others the first

# ---- where RM 1,000 of boosts lands: inside every shelter with 10+ listings, one animal in five gets a boost, picked by five rules
def landed(score):
    df = pd.DataFrame({'r': g[big], 's': np.asarray(score)[big], 'y': y[big]}); hit = n = 0
    for _, grp in df.groupby('r'): k = max(1, int(round(.2 * len(grp)))); hit += grp.nlargest(k, 's').y.sum(); n += k
    return float(hit / n)
rng_a = np.random.default_rng(1); tie = rng_a.random(len(y)) * 1e-3
allocation = {'Fur Boost ranking': landed(oof), 'Oldest animals first': landed(d.Age.values + tie), 'Fewest photos first': landed(-d.PhotoAmt.values + tie),
              'Most photos first': landed(d.PhotoAmt.values + tie), 'Random choice': float(y[big].mean())}
for k, v in allocation.items(): print('of RM 1,000 in boosts, RM %4.0f reach a pet that really waited 100+ days: %s' % (1000 * v, k))

days = MID[spd]; cal_d = pd.DataFrame({'pred': oof_days, 'obs': days, 'b': pd.qcut(oof_days, 10, labels=False)}).groupby('b').mean()
rho = lambda e: float(pd.Series(e).corr(pd.Series(days), method='spearman'))
curve = {'auc_week': float(roc_auc_score(SOON['week'], oof_soon['week'])), 'auc_month': float(roc_auc_score(SOON['month'], oof_soon['month'])),
         'mean_days': float(days.mean()), 'mae': float(np.abs(oof_days - days).mean()), 'mae_risk_only': float(np.abs(oof_days_risk - days).mean()),
         'mae_constant': float(np.abs(days.mean() - days).mean()), 'spearman': rho(oof_days), 'spearman_risk_only': rho(oof_days_risk),
         'worst_decile_gap_days': float((cal_d.pred - cal_d.obs).abs().max()), 'calibration': {k: [round(float(v), 1) for v in cal_d[k]] for k in ('pred', 'obs')},
         'order_fixed': float(((oof_soon['month'] < oof_soon['week']) | (1 - oof < oof_soon['month'])).mean()), 'mid': MID.tolist()}
print('waiting curve: home within a week AUC %.4f, within a month AUC %.4f' % (curve['auc_week'], curve['auc_month']))
print('expected days up to day 100: off by %.1f days on average (%.1f reading the risk alone, %.1f with one number for everyone); rank agreement %.3f (%.3f risk alone); worst tenth off by %.1f days'
      % (curve['mae'], curve['mae_risk_only'], curve['mae_constant'], curve['spearman'], curve['spearman_risk_only'], curve['worst_decile_gap_days']))

cal = pd.DataFrame({'pred': oof, 'obs': y, 'b': pd.qcut(oof, 10, labels=False)}).groupby('b').mean()
print('calibration by decile (with photo):'); print(cal.round(3).T.to_string())

# ---- where it is weaker: the same out-of-fold predictions, split by the groups a shelter would ask about
def band(v, edges, names): return np.array(names, dtype=object)[np.searchsorted(edges, v, side='right')]
SPLITS = {
    'Species': (np.where(d.Type.values == 1, 'Dogs', 'Cats'), ['Dogs', 'Cats']),
    'Age': (band(d.Age.values, [3, 12, 36], AGES := ['Under 3 months', '3 to 11 months', '1 to 2 years', '3 years or older']), AGES),
    'Listings by the same rescuer': (band(d.groupby('RescuerID').PetID.transform('count').values, [4, 21], SIZES := ['1 to 3', '4 to 20', '21 or more']), SIZES),
    'Cover photo': (np.where(ok, 'Has one', 'None'), ['Has one', 'None']),
}
subgroups = [dict(split=k, group=n, n=int(m.sum()), observed=float(y[m].mean()), predicted=float(oof[m].mean()), auc=float(roc_auc_score(y[m], oof[m])))
             for k, (lab, names) in SPLITS.items() for n in names for m in [lab == n]]
print('where it is weaker (out of fold, with photo):')
for r in subgroups: print('  %-30s %-18s n %5d  waited 100+ days %4.1f%%  predicted %4.1f%%  AUC %.3f' % (r['split'], r['group'], r['n'], 100 * r['observed'], 100 * r['predicted'], r['auc']))
third = pd.qcut(oof, 3, labels=False); thirds = [float(y[third == i].mean()) for i in range(3)]      # how often each third of the ranking really waited
print('long-stay rate by third of predicted risk (low, middle, high):', [round(v, 3) for v in thirds])

# ---- the same cover photo on two listings, found with the embedding the app already computes for every photo
SAME = 0.95                                       # cosine similarity from which two photos count as the same picture
U = A[ok] / np.linalg.norm(A[ok], axis=1, keepdims=True); at = np.flatnonzero(ok); pairs = []; nearest = np.zeros(len(U), np.float32)
for s in range(0, len(U), 2000):
    S = U[s:s + 2000] @ U.T; S[np.arange(len(S)), np.arange(s, s + len(S))] = -1; nearest[s:s + len(S)] = S.max(1)
    i, j = np.nonzero(S >= SAME); pairs += [(a, b) for a, b in zip(at[i + s], at[j]) if a < b]
pairs = np.array(pairs); two = g[pairs[:, 0]] != g[pairs[:, 1]]; crossing = np.unique(pairs[two]); kept = ~np.isin(np.arange(len(y)), crossing)
duplicates = dict(threshold=SAME, nearest_95=float(np.quantile(nearest, 0.95)), covers=int(ok.sum()), pairs=len(pairs), listings=len(np.unique(pairs)),
                  pairs_two_rescuers=int(two.sum()), listings_two_rescuers=len(crossing), same_outcome=float((y[pairs[:, 0]] == y[pairs[:, 1]]).mean()),
                  same_outcome_by_chance=float(y.mean() ** 2 + (1 - y.mean()) ** 2), auc=float(roc_auc_score(y, oof)), auc_without=float(roc_auc_score(y[kept], oof[kept])))
print('same cover photo on two listings (similarity %.2f or more; 95%% of covers have no other cover above %.2f): %d pairs, %d listings' % (SAME, duplicates['nearest_95'], len(pairs), duplicates['listings']))
print('  %d pairs are posted by two different rescuers (%d listings), so they can sit on both sides of a grouped split' % (two.sum(), len(crossing)))
print('  both listings of a pair end the same way in %.0f%% of pairs (%.0f%% expected by chance)' % (100 * duplicates['same_outcome'], 100 * duplicates['same_outcome_by_chance']))
print('  AUC %.4f with every listing, %.4f without those %d listings' % (duplicates['auc'], duplicates['auc_without'], len(crossing)))

# ---- impact file for the app (same layout as before): gain curves and the within-shelter curve
rng = np.random.default_rng(0); fr = np.arange(0, 101) / 100; gain = {}
for k, s in {'model': oof, 'oldest first': d.Age.values + rng.random(len(d)) * 1e-3, 'fewest photos first': -d.PhotoAmt.values + rng.random(len(d)) * 1e-3}.items():
    o = np.argsort(-s); c = np.concatenate([[0], np.cumsum(y[o])]) / y.sum(); gain[k] = [round(float(c[int(round(f * len(y)))]), 4) for f in fr]
gain['random'] = [float(f) for f in fr]
age_rank = d.Age.values + rng.random(len(d)) * 1e-3                       # the rule of thumb a shelter could use without a model
ws, ws_old = ({b: [float(v) for v in within(s, b, False)[2:]] for b in range(0, 55, 5)} for s in (oof, age_rank))
impact = {'gain': gain, 'base_rate': float(y.mean()), 'within_shelter_lift_20': res['form + text + cover photo']['reach20'], 'within': ws, 'within_oldest_first': ws_old,
          'within_base_rate': float(y[big].mean()), 'within_shelter_lift_20_no_photo': res['form + text, photo hidden']['reach20'],
          'within_shelter_lift_20_form_only': res['form only (version 1)']['reach20'], 'allocation': allocation, 'shelters': int(pd.Series(g[big]).nunique()), 'pets': int(big.sum())}

# ---- final models on all listings
S_all = oof_scores(np.arange(len(y)), 5); final = fit_level2(X, S_all, y); soon = {k: fit_soon(X, S_all, t) for k, t in SOON.items()}
curve['first_week_days'] = float(MID[spd[spd <= 1]].mean())
sc, ph = photo_fit(np.arange(len(y))); tx = text_fit(np.arange(len(y)))
os.makedirs(OUT, exist_ok=True)
try:                                               # the app scores these trees in plain JavaScript; the export needs onnxmltools and onnxruntime
    import onnxmltools
    from onnxmltools.convert.common.data_types import FloatTensorType
    for name, mdl in [('longstay', final), ('home_week', soon['week']), ('home_month', soon['month'])]:
        onx = onnxmltools.convert_lightgbm(mdl, initial_types=[('x', FloatTensorType([None, len(COLS)]))], zipmap=False, target_opset=15)
        tmp = f'{OUT}/{name}.onnx'; open(tmp, 'wb').write(onx.SerializeToString())
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'onnx_to_trees.py'), tmp, f'{OUT}/{name}_trees.json'], check=True)
        if name != 'longstay': os.remove(tmp)
except ImportError:
    print('onnxmltools is not installed: the numbers above are complete, but longstay.onnx and longstay_trees.json were not written')
w = ph.coef_[0] / sc.scale_
json.dump({'w': [round(float(v), 6) for v in w], 'b': round(float(ph.intercept_[0] - (w * sc.mean_).sum()), 6), 'none': NO_PHOTO, 'same': SAME}, open(f'{OUT}/photo_risk.json', 'w'))
terms = vec.get_feature_names_out()
json.dump({'terms': list(terms), 'idf': [round(float(v), 5) for v in vec.idf_], 'coef': [round(float(v), 5) for v in tx.coef_[0]], 'b': round(float(tx.intercept_[0]), 5), 'drop': OUTCOME},
          open(f'{OUT}/text_model.json', 'w'), separators=(',', ':'))

# What each lever does on the 30% riskiest profiles (out of fold), with the scores held fixed
risky = oof >= np.quantile(oof, 0.7); Xr = np.c_[X, S_all][risky]; base = final.predict_proba(Xr)[:, 1]; levers = {}
for k, (c, v) in {'vaccinate': ('vacc_yes', 1), 'deworm': ('deworm_yes', 1), 'sterilise': ('steril_yes', 1), 'photos_to_5': ('photos', 5),
                  'add_video': ('videos', 1), 'desc_80_words': ('desc_words', 80), 'give_name': ('has_name', 1)}.items():
    j = COLS.index(c); Xc = Xr.copy(); ap = Xc[:, j] < v; Xc[ap, j] = v; dl = (final.predict_proba(Xc)[:, 1] - base)[ap]
    levers[k] = dict(applies=float(ap.mean()), mean_drop_pp=float(-100 * dl.mean()) if len(dl) else 0.0)

# The typical listing of each species (median of counts, most common value of codes). The app compares a listing with it
# to show which parts of the listing move the estimate.
COUNTS = ['Age', 'Quantity', 'Fee', 'photos', 'videos', 'desc_words']
F = pd.DataFrame(np.c_[X, S_all], columns=COLS); typical = {}
for sp in (1, 2):
    Fs = F[F.Type == sp]; t = {c: float(Fs[c].median() if c in COUNTS else Fs[c].mode().iloc[0]) for c in FORM}
    t['photo_score'] = round(float(Fs.photo_score[Fs.photo_score != NO_PHOTO].median()), 4); t['text_score'] = round(float(Fs.text_score.median()), 4)
    typical[str(sp)] = t
json.dump({'cols': COLS, 'kw': KW, 'levers': levers, 'typical': typical, 'auc': res['form + text + cover photo']['auc'], 'auc_no_photo': res['form + text, photo hidden']['auc'],
           'auc_form_only': res['form only (version 1)']['auc'], 'within_auc': res['form + text + cover photo']['within_auc'],
           'text_score_mean': float(S_all[:, 1].mean()),
           # photo score of the best tenth of real covers, out of fold: what "a better cover" means on a sponsor card
           'photo_good': float(np.quantile(S_all[ok, 0], 0.1)),
           'calibration': {k: [round(float(v), 3) for v in cal[k]] for k in ('pred', 'obs')}, 'results': res,
           'subgroups': subgroups, 'thirds': thirds, 'duplicates': duplicates, 'curve': curve,
           'evaluation': {'folds': 'GroupKFold(5) on linked rescuer groups', 'seed': SEED, 'rescuer_inputs': 'none', 'form_inputs': len(FORM)}}, open(f'{OUT}/model_meta.json', 'w'), indent=1)
json.dump(impact, open(f'{OUT}/impact.json', 'w'))

# Fixture for the browser test: made-up texts (no competition data) with the score the Python model gives them
samples = [('Coco', 'Gentle, playful boy. Toilet trained, great with kids.'), ('', ''), ('No Name', 'urgent pls adopt asap, owner moving'),
           ('Mimi & Momo', 'Two kittens found near the market. Vaccinated and dewormed, very manja. Call 012-3456789!'),
           ('Rex', 'Sihat dan aktif. Sangat comel, sudah divaksin. Sila hubungi saya untuk adopt.'), ('Bella 2', 'ADOPT ME ' * 30), ('Lucky (ADOPTED)', 'Update: Lucky has been adopted by a lovely family. Thank you!')]
fx = [{'name': n, 'desc': s, 'score': float(tx.predict_proba(vec.transform([text_of(n, s)]))[0, 1])} for n, s in samples]
os.makedirs(os.path.dirname(FIXTURE), exist_ok=True); json.dump(fx, open(FIXTURE, 'w'), indent=1)
# Fixture for the JavaScript scorer: made-up feature rows (the typical listings and variations of them) with the model's answer
rows = []
for sp in ('1', '2'):
    t = [typical[sp][c] for c in COLS]
    for edit in ({}, {'Age': 96, 'photos': 0, 'photo_score': NO_PHOTO}, {'Age': 2, 'photos': 6, 'vacc_yes': 1, 'text_score': 0.15}, {'Quantity': 4, 'Fee': 150, 'photo_score': 0.2}):
        r = list(t)
        for c, v in edit.items(): r[COLS.index(c)] = v
        rows.append(r)
R = np.array(rows, dtype=np.float32); wk, mo, lg = soon['week'].predict_proba(R)[:, 1], soon['month'].predict_proba(R)[:, 1], final.predict_proba(R)[:, 1]
json.dump({'cols': COLS, 'rows': rows, 'risk': [round(float(v), 6) for v in lg], 'week': [round(float(v), 6) for v in wk], 'month': [round(float(v), 6) for v in mo],
           'days': [round(float(v), 4) for v in expected_days(wk, mo, lg, curve['first_week_days'])]},
          open(os.path.join(os.path.dirname(FIXTURE), 'risk_scores.json'), 'w'))
print('wrote models to', OUT)
