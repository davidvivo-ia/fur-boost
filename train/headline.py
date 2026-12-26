"""Evidence behind the headline number of the app model (the model the browser runs), in one file: docs/model/headline.json.

It does not change any shipped model file. It rebuilds the app model of train/app_model_v2.py in memory (same 28 form inputs:
those of train/listing.py without rescuer_listings, so nothing about who posted; same text and photo scores nested inside the
training part, same LightGBM settings and seed) and answers the questions below. Its evaluation folds are grouped by LINKED
rescuer groups (accounts linked by a copied cover photo or description, as train/audit.py), the folds train/app_model_v2.py
also uses, so cross_validated here and docs/model/model_meta.json are one set of numbers ("shipped_check" compares them).
The same model on folds grouped by RescuerID only is kept under "cv_rescuer_folds_as_first_published", and the figures of the
earlier model, which also read the rescuer's listing count, under "with_rescuer_count_not_shipped":

  locked           the app model trained on four fifths of the rescuers and scored on the locked fifth. The lock is the one
                   of train/audit.py: rescuers linked by a shared cover photo or a copied description form one group, and a group
                   is locked when sha256('furboost-holdout-1:' + id) % 5 == 0. AUC, same-shelter AUC, Brier, reach at a 20% budget,
                   each with a 95% interval from resampling whole rescuer groups 1,000 times. The fifth was set aside before the
                   final figures; the photo network had been chosen earlier using all rescuers, so this is a stricter check,
                   not a perfectly untouched one
  cross_validated  the same four figures for a 5-fold run (GroupKFold on the linked rescuer groups), with the same kind of interval;
                   reach_across_seeds repeats it for LightGBM seeds 0 to 5
  with_rescuer_count_not_shipped   the earlier app model (the same recipe plus rescuer_listings, 29 form inputs), cross-validated
                   and on the locked fifth with intervals, and the paired difference shipped minus that model: what removing
                   the input cost
  baselines        base rate, age alone, rescuer listing count alone (a reference row: the app model no longer reads it),
                   logistic regression on the form, LightGBM on the form, app model with the photo hidden, app model: all out
                   of fold on the same folds and, like the app model, WITHOUT the rescuer's listing count, each with the paired
                   rescuer-bootstrap interval of the app model minus the row
  more_download    not shipped: what two or three photo networks instead of one would buy (train/web_level1.py, web_stack.py,
                   web_report.py, computed on float embeddings), copied from WEB_RESULTS (default /tmp/webmodel/results.json)
                   or, when that file is absent, kept from the existing output file
  locked_baselines the same models trained on the rescuers outside the lock and scored on the locked fifth, with the same
                   paired intervals; app_minus_onehot_logistic repeats the gap to the one-hot logistic regression for both tests
  full_model_offline  the full offline model's AUC with its interval, cross-validated and on the locked fifth, copied from
                   docs/model/audit.json (train/audit.py computed them; this script does not rerun the full model)
  calibration      slope and intercept of a logistic recalibration and the expected calibration error (10 equal-width bins),
                   overall and per subgroup; subgroups with a slope under 0.85 or over 1.15 are flagged
  fairness         share of each subgroup's true long-stayers that a 20% budget reaches
  leakage_probe    the text score refitted with "already", "found", "thanks", "home sweet", "sweet home" also removed, and
                   the app model refitted on it: change in AUC and same-shelter AUC with its rescuer-bootstrap standard error
  target, expected_days   what AdoptionSpeed 4 means, and the error of the expected days against band midpoints capped at 100

The "keys" entry of the JSON file documents every key.

Usage (from a folder holding data/ and the embeddings; about 7 minutes on 4 cores):
  python train/headline.py emb docs/model/headline.json

LightGBM gets a fixed random_state (SEED below, 0) and two threads, as in train/app_model_v2.py. The first published run set no
seed and grouped its folds by RescuerID only; its figures are recorded under "published_check" and are not rerun.
Other switches, for a quick timing run only (write to a scratch file then): FRACTION=0.2 keeps about a fifth of the rescuers,
BOOT=100 sets the number of resamples, SEEDS=0 runs one seed. FOLD_SEEDS= skips the
other fold assignments.
"""
import hashlib, json, os, platform, sys, time, warnings
import numpy as np, pandas as pd, lightgbm as lgb, sklearn, scipy
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from scipy import sparse

warnings.filterwarnings('ignore')                  # scikit-learn's deprecation notice for C=, repeated at every fit
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from listing import FORM as FORM_OFFLINE, MONO, OUTCOME, MIN_RESCUERS, TOKEN, feats, tokens, texts, shared_terms

FORM = [c for c in FORM_OFFLINE if c != 'rescuer_listings']       # the app model reads nothing about the rescuer (train/app_model_v2.py)

E, OUT = sys.argv[1], sys.argv[2]; t0 = time.time()
SEED = 0; BOOT = int(os.environ.get('BOOT', 1000)); FRACTION = float(os.environ.get('FRACTION', 1)); BUDGET = 20
d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv')); d['Description'] = d['Description'].fillna('')
assert (pd.read_csv(f'{E}/adopt_ids.csv').PetID.values == d.PetID.values).all()
ok = np.load(f'{E}/adopt_ok.npy').astype(bool); A = np.load(f'{E}/adopt_dinos16.npy').astype(np.float32)
A_LINK = np.load(f'{E}/adopt_mobilenet_v3_small.npy').astype(np.float32)          # train/audit.py links cover photos with this network
if FRACTION < 1:                                   # timing run on a subsample of rescuers
    keep = d.RescuerID.map(lambda r: int(hashlib.sha256(('sub:' + r).encode()).hexdigest(), 16) % 1000 < 1000 * FRACTION).values
    d = d[keep].reset_index(drop=True); ok, A, A_LINK = ok[keep], A[keep], A_LINK[keep]
XR = feats(d).values; X = XR[:, [FORM_OFFLINE.index(c) for c in FORM]]; spd = d.AdoptionSpeed.values; y = (spd == 4).astype(int); g = d.RescuerID.values; n = len(y)
COLS = FORM + ['photo_score', 'text_score']; COLS_R = FORM_OFFLINE + ['photo_score', 'text_score']   # XR, COLS_R: with the rescuer's listing count (not shipped)


def log(*a): print('[%4d s]' % (time.time() - t0), *a, flush=True)


# ---------------------------------------------------------------- the lock of train/audit.py (same links, same hash)
U = A_LINK[ok] / np.linalg.norm(A_LINK[ok], axis=1, keepdims=True); at = np.flatnonzero(ok); links = []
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
grp = np.array([find(r) for r in g]); gi = pd.factorize(grp)[0]; G = gi.max() + 1
held = np.array([int(hashlib.sha256(('furboost-holdout-1:' + r).encode()).hexdigest(), 16) % 5 == 0 for r in grp])
log('%d listings, %d rescuers in %d linked groups; locked: %d listings in %d groups' % (n, len(set(g)), G, held.sum(), len(set(grp[held]))))

# ---------------------------------------------------------------- the app model, as in train/app_model_v2.py
NO_PHOTO, N_TERMS, C_PHOTO, C_TEXT = -1.0, 2000, 0.001, 0.5
MID = np.array([0, 4, 19, 60, 100.])              # middle day of each AdoptionSpeed band; band 4 is "100 days or more" and counts as 100
P_BASE = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7,
              monotone_constraints=[MONO.get(c, 0) for c in COLS], monotone_constraints_method='advanced', verbose=-1, n_jobs=2)
hide = lambda S: np.c_[np.full(len(S), NO_PHOTO), S[:, 1]]
INNER = g                                         # inner folds of the text and photo scores: RescuerID, as in train/app_model_v2.py
FOLDS = list(GroupKFold(5).split(X, y, grp))      # evaluation folds: linked rescuer groups never straddle a fold (as the lock and the bootstrap)
FOLDS_RESCUER = list(GroupKFold(5).split(X, y, g))  # the folds of the first published run and of the first version of this file: RescuerID only
_f = np.zeros(n, int)
for _k, (_, _va) in enumerate(FOLDS_RESCUER): _f[_va] = _k
STRADDLE = pd.Series(_f).groupby(grp).transform('nunique').values > 1          # listings whose linked group falls in more than one rescuer-only fold
log('%d listings sit in %d linked groups that straddle the rescuer-only folds' % (STRADDLE.sum(), len(set(grp[STRADDLE]))))


def params(seed): return dict(P_BASE) if seed is None else {**P_BASE, 'random_state': seed}


def tfidf(tokenizer):
    """Vocabulary (2,000 most common words and word pairs used by 20+ rescuers) and TF-IDF matrix: label-free, as in the app model."""
    txt = texts(d); terms, _ = shared_terms(txt, d.RescuerID, N_TERMS, tokenizer=tokenizer, token_pattern=None, ngram_range=(1, 2), min_df=5)
    vec = TfidfVectorizer(tokenizer=tokenizer, token_pattern=None, lowercase=False, ngram_range=(1, 2), sublinear_tf=True, vocabulary=terms)
    return vec.fit_transform(txt), terms


_photo = {}


def photo_scores(tr, te):
    """Out-of-sample cover photo score (does not depend on the text), cached so the leakage probe reuses it."""
    k = hashlib.md5(tr.tobytes() + te.tobytes()).hexdigest()
    if k not in _photo:
        sc = StandardScaler().fit(A[tr]); m = LogisticRegression(C=C_PHOTO, max_iter=400).fit(sc.transform(A[tr]), y[tr])
        s = m.predict_proba(sc.transform(A[te]))[:, 1]; s[~ok[te]] = NO_PHOTO; _photo[k] = s
    return _photo[k]


def level1(T, tr, te): return np.c_[photo_scores(tr, te), LogisticRegression(C=C_TEXT, max_iter=400).fit(T[tr], y[tr]).predict_proba(T[te])[:, 1]]


def oof_scores(T, idx, n_splits):
    S = np.zeros((len(idx), 2))
    for tr, va in GroupKFold(n_splits).split(idx, y[idx], INNER[idx]): S[va] = level1(T, idx[tr], idx[va])
    return S


def stack(T, splits): return [(oof_scores(T, tr, 4), level1(T, tr, va)) for tr, va in splits]       # text and photo scores, nested


def twice(Xtr, S, t): return np.r_[np.c_[Xtr, S], np.c_[Xtr, hide(S)]], np.r_[t, t]                # every row with and without its photo


def expected_days(week, month, long, first_week):
    month = np.maximum(week, month); by90 = np.maximum(month, 1 - long)
    return week * first_week + (month - week) * MID[2] + (by90 - month) * MID[3] + (1 - by90) * MID[4]


def run(splits, L1, seed, extras=False, X=X, cols=COLS):
    """Held-out scores of the app model on the given splits. extras adds: photo hidden, form only, expected days.
    X=XR, cols=COLS_R scores the earlier model that also read the rescuer's listing count."""
    P = {**params(seed), 'monotone_constraints': [MONO.get(c, 0) for c in cols]}; o = {k: np.full(n, np.nan) for k in ['app'] + (['hidden', 'form', 'days', 'days_risk'] if extras else [])}
    P_SOON = {**P, 'n_estimators': 200, 'learning_rate': 0.06, 'monotone_constraints': [-v for v in P['monotone_constraints']]}
    for (tr, va), (S_tr, S_va) in zip(splits, L1):
        m = lgb.LGBMClassifier(**P).fit(*twice(X[tr], S_tr, y[tr])); o['app'][va] = m.predict_proba(np.c_[X[va], S_va])[:, 1]
        if not extras: continue
        o['hidden'][va] = m.predict_proba(np.c_[X[va], hide(S_va)])[:, 1]
        o['form'][va] = lgb.LGBMClassifier(**{**P, 'monotone_constraints': P['monotone_constraints'][:X.shape[1]]}).fit(X[tr], y[tr]).predict_proba(X[va])[:, 1]
        wk, mo = (lgb.LGBMClassifier(**P_SOON).fit(*twice(X[tr], S_tr, (spd[tr] <= c).astype(int))).predict_proba(np.c_[X[va], S_va])[:, 1] for c in (1, 2))
        o['days'][va] = expected_days(wk, mo, o['app'][va], MID[spd[tr][spd[tr] <= 1]].mean())
        r_tr = m.predict_proba(np.c_[X[tr], S_tr])[:, 1]; q = np.quantile(r_tr, np.arange(1, 20) / 20)
        o['days_risk'][va] = pd.Series(MID[spd[tr]]).groupby(np.searchsorted(q, r_tr)).mean().reindex(np.searchsorted(q, o['app'][va])).ffill().bfill().values
    return o


# ---------------------------------------------------------------- scorecards and the rescuer bootstrap
big = pd.Series(g).map(pd.Series(g).value_counts()).values >= 10                   # shelters with 10 or more listings, as in listing.scorecard
TIE = np.random.default_rng(1).random(n) * 1e-9                                   # breaks ties of the one-input baselines inside a shelter


def shelter_parts(p, mask):
    """Per rescuer group, the sums the same-shelter figures are made of (listing.scorecard, 20% budget, at least one boost per shelter)."""
    out = np.zeros((G, 5)); m = mask & big
    for _, s in pd.DataFrame({'r': g[m], 'p': p[m], 'y': y[m], 'gi': gi[m]}).groupby('r'):
        k = max(1, int(round(BUDGET / 100 * len(s)))); n1 = s.y.sum(); n0 = len(s) - n1
        out[s.gi.iloc[0]] += [roc_auc_score(s.y, s.p) * n1 * n0 if n1 and n0 else 0, n1 * n0, s.nlargest(k, 'p').y.sum(), k * s.y.mean(), n1]
    return out


def draws(mask):
    """Row weights of BOOT resamples of whole rescuer groups (the groups present in mask), the same for every model."""
    ids = np.unique(gi[mask]); rng = np.random.default_rng(0); W = []
    for _ in range(BOOT): W.append(np.bincount(ids[rng.integers(0, len(ids), len(ids))], minlength=G))
    return W


def figures(p, mask, W, p_rank=None):
    """Point value and bootstrap samples of AUC, same-shelter AUC, Brier, reach at 20% (times random) and share of long-stayers reached."""
    parts = shelter_parts(p if p_rank is None else p_rank, mask); rows = np.flatnonzero(mask); yy, pp, gg = y[rows], p[rows], gi[rows]

    def one(c):
        w = c[gg]; t = c @ parts; k = w > 0
        return [roc_auc_score(yy[k], pp[k], sample_weight=w[k]), t[0] / t[1], (w * (pp - yy) ** 2).sum() / w.sum(), t[2] / t[3], t[2] / t[4]]
    point = one(np.ones(G)); return np.array(point), np.array([one(c) for c in W])


def shelter_detail(p, mask):
    """How the pair-weighted same-shelter AUC relates to the plain mean over shelters (those with both outcomes)."""
    m = mask & big; a, w = [], []
    for _, s in pd.DataFrame({'r': g[m], 'p': p[m], 'y': y[m]}).groupby('r'):
        n1 = s.y.sum(); n0 = len(s) - n1
        if n1 and n0: a.append(roc_auc_score(s.y, s.p)); w.append(n1 * n0)
    a, w = np.array(a), np.array(w, float)
    return dict(same_shelter_auc_unweighted_shelter_mean=float(a.mean()), shelters_with_both_outcomes=int(len(a)), pairs=int(w.sum()),
                largest_shelter_share_of_pairs=float(w.max() / w.sum()), same_shelter_auc_without_largest_shelter=float((a * w).sum() / w.sum() if len(a) < 2 else (np.delete(a, w.argmax()) * np.delete(w, w.argmax())).sum() / np.delete(w, w.argmax()).sum()))


NAMES = ['auc', 'same_shelter_auc', 'brier', 'reach20_x', 'reach20_share']
ci = lambda v: [float(np.nanquantile(v, .025)), float(np.nanquantile(v, .975))]
pack = lambda pt, bs: {k: dict(value=float(pt[i]), ci95=ci(bs[:, i])) for i, k in enumerate(NAMES)}


# ---------------------------------------------------------------- 1. cross-validated and locked
T0, terms0 = tfidf(tokens); log('text matrix', T0.shape)
L1_cv = stack(T0, FOLDS); log('level-1 scores for the 5 folds (linked rescuer groups)')
cv = run(FOLDS, L1_cv, SEED, extras=True); log('app model, 5 linked-group folds (seed %d): AUC %.4f' % (SEED, roc_auc_score(y, cv['app'])))
L1_old = stack(T0, FOLDS_RESCUER); old = run(FOLDS_RESCUER, L1_old, SEED)['app']; log('app model, 5 rescuer-only folds (seed %d): AUC %.4f' % (SEED, roc_auc_score(y, old)))
ALL = np.ones(n, bool); W_all = draws(ALL); W_held = draws(held)
cv_pt, cv_bs = figures(cv['app'], ALL, W_all)
lock_split = [(np.flatnonzero(~held), np.flatnonzero(held))]
L1_lock = stack(T0, lock_split); lock_o = run(lock_split, L1_lock, SEED, extras=True); lock = lock_o['app']; lock_pt, lock_bs = figures(lock, held, W_held)
log('locked rescuers: AUC %.4f (%.3f to %.3f)' % (lock_pt[0], *ci(lock_bs[:, 0])))
base_brier = lambda m, rate: float(((rate - y[m]) ** 2).mean())
res = {'cross_validated': dict(listings=n, rescuers=int(len(set(g))), rescuer_groups=int(G), long_stay_rate=float(y.mean()), shelters_10plus=int(pd.Series(g[big]).nunique()),
                               listings_in_shelters_10plus=int(big.sum()), brier_of_base_rate=base_brier(ALL, y.mean()), folds='GroupKFold(5) on linked rescuer groups',
                               **pack(cv_pt, cv_bs), **shelter_detail(cv['app'], ALL)),
       'locked': dict(listings=int(held.sum()), rescuer_groups=int(len(set(grp[held]))), rescuers=int(len(set(g[held]))), train_listings=int((~held).sum()),
                      long_stay_rate=float(y[held].mean()), shelters_10plus=int(pd.Series(g[held & big]).nunique()), listings_in_shelters_10plus=int((held & big).sum()),
                      brier_of_base_rate=base_brier(held, y[~held].mean()), **pack(lock_pt, lock_bs), **shelter_detail(lock, held))}
old_pt, old_bs = figures(old, ALL, W_all)
res['cv_rescuer_folds_as_first_published'] = dict(
    what='The shipped app model (no rescuer input) on 5 folds grouped by RescuerID only (seed %d), the folds of the first version of this file and of the first published run. Linked accounts can fall on both sides of a fold here, so these figures are slightly optimistic; cross_validated replaces them.' % SEED,
    folds='GroupKFold(5) on RescuerID', listings_in_linked_groups_that_straddle_folds=int(STRADDLE.sum()), linked_groups_that_straddle_folds=int(len(set(grp[STRADDLE]))),
    **pack(old_pt, old_bs), linked_minus_rescuer_only={k: float(cv_pt[i] - old_pt[i]) for i, k in enumerate(NAMES)})

# the earlier app model: the same recipe plus rescuer_listings. Not shipped; kept so that the cost of removing the input is on the page
EARLIER = {"cross_validated": {"auc": {"value": 0.7787374788163144, "ci95": [0.7618235205791328, 0.7963958289722562]}, "same_shelter_auc": {"value": 0.8215721163910404, "ci95": [0.7695458697699061, 0.843209529474287]}, "brier": {"value": 0.1612004493402589, "ci95": [0.14796936785329579, 0.1733539408111599]}, "reach20_x": {"value": 1.8803592692582773, "ci95": [1.651856772880167, 2.1293580155268694]}, "reach20_share": {"value": 0.37607655502392345, "ci95": [0.329443339675408, 0.42597652230463384]}}, "locked": {"auc": {"value": 0.7669317393023763, "ci95": [0.7372559296155932, 0.7965659332173639]}, "same_shelter_auc": {"value": 0.7250564334085778, "ci95": [0.6137027005872954, 0.8156632084806356]}, "brier": {"value": 0.1737079974764149, "ci95": [0.15835201381397648, 0.18889982223377372]}, "reach20_x": {"value": 1.553159698512903, "ci95": [1.243255647751926, 2.054404674899939]}, "reach20_share": {"value": 0.3051948051948052, "ci95": [0.24322276822276823, 0.40661543601737377]}}}   # as reported by the earlier version of this file
gap = lambda pt, d: dict(value=float(pt), ci95=ci(d), interval_includes_zero=bool(np.nanquantile(d, .025) <= 0 <= np.nanquantile(d, .975)))
wr_cv = run(FOLDS, L1_cv, SEED, X=XR, cols=COLS_R)['app']; wr_lock = run(lock_split, L1_lock, SEED, X=XR, cols=COLS_R)['app']
wr_cv_pt, wr_cv_bs = figures(wr_cv, ALL, W_all); wr_lock_pt, wr_lock_bs = figures(wr_lock, held, W_held)
res['with_rescuer_count_not_shipped'] = dict(
    what='NOT SHIPPED. The earlier app model: the same recipe with one more input, rescuer_listings (how many listings the rescuer has in the whole table, so it includes listings posted later). Same folds, same lock, same seed, same resamples. The input was removed because a new or one-time rescuer has no history, and a model that leans on who lists is less fair and less portable. shipped_minus_this is the paired difference (the same resampled rescuer groups score both models): what removing the input cost.',
    form_inputs=len(FORM_OFFLINE), **EARLIER,
    as_reported='cross_validated and locked are the figures the earlier version of this file reported for that model when it was the app model, with their intervals; they are recorded here, not rerun. That run let LightGBM use every core.',
    rerun_two_threads=dict(what='The same earlier model rerun by this script with two LightGBM threads, like the shipped model. The thread count moves a few scores slightly: the AUCs agree to three decimals, and on the locked fifth two boosted animals fewer are long-stayers. shipped_minus_this is paired against this rerun.',
                           cross_validated=pack(wr_cv_pt, wr_cv_bs), locked=pack(wr_lock_pt, wr_lock_bs)),
    shipped_minus_this=dict(cross_validated={k: gap(cv_pt[i] - wr_cv_pt[i], cv_bs[:, i] - wr_cv_bs[:, i]) for i, k in enumerate(NAMES)},
                            locked={k: gap(lock_pt[i] - wr_lock_pt[i], lock_bs[:, i] - wr_lock_bs[:, i]) for i, k in enumerate(NAMES)}))
log('with the rescuer count (not shipped): AUC %.4f cross-validated, %.4f locked; shipped minus it %+.4f and %+.4f' % (wr_cv_pt[0], wr_lock_pt[0], cv_pt[0] - wr_cv_pt[0], lock_pt[0] - wr_lock_pt[0]))

# reach across LightGBM seeds (app model only; the text and photo scores do not depend on the seed)
SEEDS = [int(s) for s in os.environ.get('SEEDS', '0,1,2,3,4,5').split(',')]
def by_seed(splits, L1, first):
    out = {}; moved = []
    for s in SEEDS:
        p = first if s == SEED else run(splits, L1, s)['app']; pt, _ = figures(p, ALL, []); out[str(s)] = {k: float(pt[i]) for i, k in enumerate(NAMES)}
        if s != SEED: moved.append(np.abs(p - first))
    rng_ = lambda k: [float(min(v[k] for v in out.values())), float(max(v[k] for v in out.values()))]
    r = dict(seeds=SEEDS, reach20_x_range=rng_('reach20_x'), auc_range=rng_('auc'), same_shelter_auc_range=rng_('same_shelter_auc'), by_seed=out)
    if moved:                                      # how far one listing's held-out score moves when only the LightGBM seed changes
        mv = np.concatenate(moved); r['score_movement_vs_seed_%d' % SEED] = dict(
            what='Absolute difference between a listing\'s held-out score with another LightGBM seed and with seed %d, over every listing and every other seed. The shipped model is one training with seed %d; this is how much a score would move with another.' % (SEED, SEED),
            median=float(np.median(mv)), percentile_95=float(np.quantile(mv, .95)), largest=float(mv.max()))
    return r
res['reach_across_seeds'] = dict(linked_group_folds=by_seed(FOLDS, L1_cv, cv['app']), rescuer_only_folds=by_seed(FOLDS_RESCUER, L1_old, old),
                                 reported_by_audit_not_rerun='1.87 to 1.92 (reach20_x; the independent audit, its own seeds and run)')
log('reach across seeds %s: linked folds %.2f to %.2f, rescuer-only folds %.2f to %.2f' % (SEEDS, *res['reach_across_seeds']['linked_group_folds']['reach20_x_range'], *res['reach_across_seeds']['rescuer_only_folds']['reach20_x_range']))

# how much the cross-validated figures move with the way the linked groups are dealt into 5 folds, and with the inner folds
def fold_check():
    global INNER
    out = dict(what='The app model (seed %d) on other 5-fold assignments of the same linked rescuer groups: GroupKFold(5, shuffle=True, random_state=s). No linked group straddles a fold in any of them. cross_validated uses the unshuffled GroupKFold.' % SEED, by_assignment={})
    for s in [int(v) for v in os.environ.get('FOLD_SEEDS', '1,2,3,4').split(',') if v]:
        sp = list(GroupKFold(5, shuffle=True, random_state=s).split(X, y, grp)); pt, _ = figures(run(sp, stack(T0, sp), SEED)['app'], ALL, [])
        out['by_assignment'][str(s)] = {k: float(pt[i]) for i, k in enumerate(NAMES)}
    allv = [dict(zip(NAMES, map(float, cv_pt)))] + list(out['by_assignment'].values())
    out['range_including_cross_validated'] = {k: [min(v[k] for v in allv), max(v[k] for v in allv)] for k in NAMES}
    INNER = grp; pt, _ = figures(run(FOLDS, stack(T0, FOLDS), SEED)['app'], ALL, []); INNER = g
    out['inner_folds_also_linked'] = dict(what='cross_validated again, with the inner folds that make the text and photo scores also grouped by linked groups (the shipped recipe groups them by RescuerID)', **{k: float(pt[i]) for i, k in enumerate(NAMES)})
    out['reported_by_audit_not_reproduced'] = dict(what='The independent audit reported these for its own rerun with folds grouped by linked rescuers. Its fold assignment is not known here and this script does not reproduce them exactly.', auc=0.776, same_shelter_auc=0.805, reach20_x=1.84)
    return out
res['fold_assignment_check'] = fold_check()
log('fold assignments: AUC %.4f to %.4f, same-shelter %.4f to %.4f, reach %.2f to %.2f' % (*res['fold_assignment_check']['range_including_cross_validated']['auc'], *res['fold_assignment_check']['range_including_cross_validated']['same_shelter_auc'], *res['fold_assignment_check']['range_including_cross_validated']['reach20_x']))

# the first published run (unseeded, RescuerID folds, with the rescuer's listing count): recorded, not rerun. The shipped files are compared with this run instead.
res['published_check'] = dict(
    what='The figures of the FIRST PUBLISHED run of the app model, recorded from the earlier version of this file and not rerun: no fixed seed, folds grouped by RescuerID only, and the rescuer listing count among the inputs. The earlier version reran it and matched docs/model/model_meta.json as it then was; between that unseeded run and the seeded one, one listing\'s score moved by largest_score_difference_seeded_vs_unseeded. No shipped file holds these figures any more.',
    folds='GroupKFold(5) on RescuerID', model_meta_json=dict(auc=0.7836535571245115, same_shelter_auc=0.8140046054008793, brier=0.15959086127369954, reach20_x=1.9234209319130466),
    largest_score_difference_seeded_vs_unseeded=0.14244737781670436)
meta_path = os.path.join(HERE, '..', 'docs', 'model', 'model_meta.json')
if os.path.exists(meta_path) and FRACTION == 1:    # the shipped files and this file must be one set of numbers
    pub = json.load(open(meta_path)); r_ = pub['results']['form + text + cover photo']; mine = dict(auc=cv_pt[0], same_shelter_auc=cv_pt[1], brier=cv_pt[2], reach20_x=cv_pt[3])
    theirs = dict(auc=r_['auc'], same_shelter_auc=r_['within_auc'], brier=r_['brier'], reach20_x=r_['reach20'])
    res['shipped_check'] = dict(what='cross_validated of this file against docs/model/model_meta.json, which train/app_model_v2.py wrote with the same folds, seed and inputs when it trained the shipped model.',
                                model_meta_json=theirs, model_meta_cols_match=bool(pub['cols'] == COLS), largest_gap_to_model_meta=float(max(abs(mine[k] - v) for k, v in theirs.items())))
    log('shipped check: largest gap to model_meta.json %.2e, same columns %s' % (res['shipped_check']['largest_gap_to_model_meta'], res['shipped_check']['model_meta_cols_match']))

# ---------------------------------------------------------------- 2. baselines on the same folds
age, cnt = np.log1p(d.Age.values.astype(float)), np.log1p(XR[:, FORM_OFFLINE.index('rescuer_listings')].astype(float))   # the count is a reference row only: no other model here reads it
CAT = ['Type', 'Breed1', 'Breed2', 'Gender', 'Color1', 'Color2', 'Color3', 'MaturitySize', 'FurLength', 'Health', 'State']
NUM = [c for c in FORM if c not in CAT]; LOGS = ['Age', 'Quantity', 'Fee', 'photos', 'videos', 'desc_words']
Xc = X[:, [FORM.index(c) for c in CAT]]; Xn = np.c_[[np.log1p(X[:, FORM.index(c)]) if c in LOGS else X[:, FORM.index(c)] for c in NUM]].T
b, bl = ({k: np.zeros(n) for k in ['base', 'age', 'count', 'lr', 'lr1h']} for _ in range(2))      # b: the 5 folds; bl: the locked fifth
for o, splits in ((b, FOLDS), (bl, lock_split)):
    for tr, va in splits:
        o['base'][va] = y[tr].mean()
        for k, v in (('age', age), ('count', cnt)): o[k][va] = LogisticRegression(C=1e6, max_iter=1000).fit(v[tr, None], y[tr]).predict_proba(v[va, None])[:, 1]
        mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9                                                # as train/baseline.py: every input as a number, standardised
        o['lr'][va] = LogisticRegression(max_iter=2000, C=1.0).fit((X[tr] - mu) / sd, y[tr]).predict_proba((X[va] - mu) / sd)[:, 1]
        oh = OneHotEncoder(min_frequency=20, handle_unknown='infrequent_if_exist').fit(Xc[tr]); sc = StandardScaler().fit(Xn[tr])
        Z = lambda i: sparse.hstack([oh.transform(Xc[i]), sc.transform(Xn[i])]).tocsr()
        o['lr1h'][va] = LogisticRegression(max_iter=3000, C=1.0).fit(Z(tr), y[tr]).predict_proba(Z(va))[:, 1]


def baseline_rows(o, m, mask, W, app_pt, app_bs, where, label):
    """One row per model; app_minus_this_*: the app model minus the row, with the interval of the paired difference (the same resampled rescuer groups for both)."""
    rows = [('Base rate only (long-stay rate of the %s)' % where, o['base'], 'constant'),
            ('Age alone (logistic on log age)', o['age'], 'ties'), ('Rescuer listing count alone (logistic on log count; an input the app model does not read)', o['count'], 'ties'),
            ('Logistic regression on the %d form inputs, codes as numbers (as train/baseline.py)' % len(FORM), o['lr'], None),
            ('Logistic regression on the %d form inputs, categories one-hot' % len(FORM), o['lr1h'], None),
            ('LightGBM on the %d form inputs (monotone)' % len(FORM), m['form'], None), ('App model, photo hidden', m['hidden'], None), ('App model: form + description score + cover photo score', m['app'], None)]
    out = []
    for name, p, kind in rows:
        pt, bs = figures(p, mask, W, p_rank=p + TIE if kind else None); r = dict(model=name, **{k: float(pt[i]) for i, k in enumerate(NAMES)})
        if kind == 'constant': r.update(auc=0.5, same_shelter_auc=0.5, reach20_x=1.0, reach20_share=None, note='a constant cannot rank: AUC 0.5 and reach 1.0 are the values of random choice by definition, not a draw')
        else:
            r['app_minus_this_auc'] = dict(value=float(app_pt[0] - pt[0]), ci95=ci(app_bs[:, 0] - bs[:, 0]))
            r['app_minus_this'] = {k: gap(app_pt[i] - pt[i], app_bs[:, i] - bs[:, i]) for i, k in enumerate(NAMES)}
        if kind == 'ties': r['note'] = 'ties inside a shelter are broken at random (fixed seed)'
        out.append(r); log('%-6s %-84s AUC %.4f  Brier %.4f  same-shelter %.4f  reach %.2fx' % (label, name[:84], r['auc'], r['brier'], r['same_shelter_auc'], r['reach20_x']))
    return out


res['baselines'] = baseline_rows(b, cv, ALL, W_all, cv_pt, cv_bs, 'training folds', '5-fold')
res['locked_baselines'] = baseline_rows(bl, lock_o, held, W_held, lock_pt, lock_bs, 'rescuers outside the lock', 'locked')
onehot = lambda rows: next(r for r in rows if 'one-hot' in r['model'])
res['app_minus_onehot_logistic'] = dict(
    what='App model minus the logistic regression on the %d form inputs with one-hot categories; neither reads the rescuer listing count, so the comparison is like for like. Paired: in every resample both models are scored on the same resampled rescuer groups, and the interval is the 2.5th to 97.5th percentile of the difference. interval_includes_zero says whether the difference is distinguishable from zero at that level.' % len(FORM),
    cross_validated=onehot(res['baselines'])['app_minus_this'], locked=onehot(res['locked_baselines'])['app_minus_this'])
for k_, v_ in (('cross-validated', res['app_minus_onehot_logistic']['cross_validated']), ('locked', res['app_minus_onehot_logistic']['locked'])):
    log('app minus one-hot logistic, %s: AUC %+.4f (%.4f to %.4f), reach %+.3fx (%.3f to %.3f)' % (k_, v_['auc']['value'], *v_['auc']['ci95'], v_['reach20_x']['value'], *v_['reach20_x']['ci95']))

# the full offline model: its AUC and interval, cross-validated and on the same locked fifth, as train/audit.py computed them (about 20 minutes; not rerun here)
audit_path = os.path.join(HERE, '..', 'docs', 'model', 'audit.json')
if os.path.exists(audit_path):
    au = json.load(open(audit_path)); FULL = 'full model: slower LightGBM + CatBoost, ranks averaged'
    side = lambda name, interval: dict(auc=dict(value=au['runs'][name]['rungs'][FULL]['auc'], ci95=interval) if interval else au['runs'][name]['rungs'][FULL]['auc'],
                                       same_shelter_auc=au['runs'][name]['rungs'][FULL]['within_auc'], reach20_x=au['runs'][name]['rungs'][FULL]['reach20'], listings=au['runs'][name]['n'])
    res['full_model_offline'] = dict(
        what='The full offline model (train/full_model.py), copied from docs/model/audit.json, which train/audit.py wrote; this script does not rerun it. Only the AUC has an interval (whole linked rescuer groups resampled 1,000 times, seed 0); the same-shelter AUC and the reach have none.',
        source='docs/model/audit.json: runs["as published"], runs["linked rescuers"], runs["locked rescuers"], interval_published, interval_locked',
        cross_validated=dict(folds='GroupKFold(5) on RescuerID (the laptop rerun of the published setting)', **side('as published', au['interval_published'])),
        cross_validated_linked_groups=dict(folds='5 folds grouped by linked rescuer groups; no interval was computed for this run', **side('linked rescuers', None)),
        locked=dict(what='trained on the rescuers outside the lock, scored on the same locked fifth as "locked" above', same_lock_as_this_file=bool(au['holdout']['listings'] == int(held.sum())), **side('locked rescuers', au['interval_locked'])))

# ---------------------------------------------------------------- 3. calibration and 4. fairness, on the held-out scores of the 5 folds
def band(v, edges, names): return np.array(names, dtype=object)[np.searchsorted(edges, v, side='right')]
top_states = d.State.value_counts().index[:5].tolist()
SUB = [('Species', 'Dogs', d.Type.values == 1), ('Species', 'Cats', d.Type.values == 2)]
ab = band(d.Age.values, [3, 12, 36], AGES := ['Under 3 months', '3 to 11 months', '1 to 2 years', '3 years or older'])     # the bands of the subgroup table
SUB += [('Age', a, ab == a) for a in AGES]
SUB += [('Fee', 'Paid', d.Fee.values > 0), ('Fee', 'Free', d.Fee.values == 0), ('Breed', 'Mixed breed (Breed1 = 307)', d.Breed1.values == 307), ('Breed', 'Not mixed', d.Breed1.values != 307),
        ('Health', 'Has a health issue (Health > 1)', d.Health.values > 1), ('Health', 'Healthy', d.Health.values == 1)]
SUB += [('State', 'State %d' % s, d.State.values == s) for s in top_states]
COLOUR = [('Colour', 'Black (Color1 = 1)', d.Color1.values == 1), ('Colour', 'Other colours', d.Color1.values != 1)]
logit = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
p_app = cv['app']; lg = logit(p_app)


def recal(x, t, w=None):
    """Logistic recalibration t ~ intercept + slope * logit(p), by Newton steps. A slope of 1 and an intercept of 0 is perfect."""
    w = np.ones(len(x)) if w is None else w; Z = np.c_[np.ones(len(x)), x]; beta = np.array([0., 1.])
    for _ in range(30):
        mu = 1 / (1 + np.exp(-Z @ beta)); H = (Z * (w * mu * (1 - mu))[:, None]).T @ Z
        try: step = np.linalg.solve(H, Z.T @ (w * (t - mu)))
        except np.linalg.LinAlgError: return np.array([np.nan, np.nan])
        beta = beta + step
        if np.abs(step).max() < 1e-8: break
    return beta


def ece(p, t):
    bn = np.minimum((p * 10).astype(int), 9); return float(sum((bn == k).mean() * abs(p[bn == k].mean() - t[bn == k].mean()) for k in np.unique(bn)))


def calib(m, p_app=p_app, lg=lg, W=W_all):
    rows = np.flatnonzero(m); be = recal(lg[rows], y[rows]); bs = np.array([recal(lg[rows][k], y[rows][k], w[k]) for c in W for w in [c[gi[rows]]] for k in [w > 0]])
    r = dict(n=int(m.sum()), long_stayers=int(y[m].sum()), observed=float(y[m].mean()), predicted=float(p_app[m].mean()), slope=float(be[1]), slope_ci95=ci(bs[:, 1]),
             intercept=float(be[0]), intercept_ci95=ci(bs[:, 0]), ece10=ece(p_app[m], y[m]), auc=float(roc_auc_score(y[m], p_app[m])))
    r['flag'] = bool(r['slope'] < 0.85 or r['slope'] > 1.15); r['slope_interval_excludes_1'] = bool(r['slope_ci95'][0] > 1 or r['slope_ci95'][1] < 1); return r


res['calibration'] = dict(overall=calib(ALL), subgroups=[dict(split=s, group=k, **calib(m)) for s, k, m in SUB + COLOUR])
res['calibration']['locked'] = calib(held, np.where(held, lock, 0.5), logit(np.where(held, lock, 0.5)), W_held)      # the locked fifth, scored by the model trained on the rest
res['calibration']['flagged'] = [f"{r['split']}: {r['group']}" for r in res['calibration']['subgroups'] if r['flag']]
log('calibration: overall slope %.3f intercept %.3f ECE %.4f; flagged %s' % (res['calibration']['overall']['slope'], res['calibration']['overall']['intercept'], res['calibration']['overall']['ece10'], res['calibration']['flagged']))

FAIR = SUB + COLOUR; M = np.array([m for _, _, m in FAIR], dtype=float); order = np.argsort(-p_app, kind='stable')
sel_in = np.zeros(n, bool)                                                       # boosted inside its own shelter: top 20%, at least one, shelters with 10+ listings
for _, s in pd.DataFrame({'r': g[big], 'p': p_app[big], 'i': np.flatnonzero(big)}).groupby('r'): sel_in[s.nlargest(max(1, int(round(BUDGET / 100 * len(s)))), 'p').i.values] = True


def fair(w):
    cw = np.cumsum(w[order]); sel = np.zeros(n); sel[order[cw <= BUDGET / 100 * cw[-1]]] = 1                         # one budget over all listings
    yw = y * w; a = np.r_[M, np.ones((1, n))]
    return np.c_[a @ (yw * sel) / (a @ yw), a @ (w * sel) / (a @ w), a @ (yw * sel_in) / (a @ (yw * big)), a @ (w * sel_in) / (a @ (w * big))]


f_pt = fair(np.ones(n)); f_bs = np.array([fair(c[gi].astype(float)) for c in W_all])
res['fairness'] = dict(budget_percent=BUDGET, overall=dict(reached_one_budget=float(f_pt[-1, 0]), reached_inside_shelter=float(f_pt[-1, 2])), subgroups=[
    dict(split=s, group=k, n=int(m.sum()), long_stayers=int(y[m].sum()), long_stayers_in_shelters_10plus=int((y[m] & big[m]).sum()),
         reached_one_budget=float(f_pt[i, 0]), reached_one_budget_ci95=ci(f_bs[:, i, 0]), boosted_one_budget=float(f_pt[i, 1]),
         reached_inside_shelter=float(f_pt[i, 2]), reached_inside_shelter_ci95=ci(f_bs[:, i, 2]), boosted_inside_shelter=float(f_pt[i, 3]))
    for i, (s, k, m) in enumerate(FAIR)])
res['fairness']['under_3_months_inside_shelter'] = next(dict(reached=r['reached_inside_shelter'], ci95=r['reached_inside_shelter_ci95'], long_stayers_in_shelters_10plus=r['long_stayers_in_shelters_10plus'],
                                                             all_listings_reached=res['fairness']['overall']['reached_inside_shelter']) for r in res['fairness']['subgroups'] if r['group'] == 'Under 3 months')
for r in res['fairness']['subgroups']: log('fairness %-8s %-32s reached %.3f (one budget)  %.3f (inside shelter)' % (r['split'], r['group'], r['reached_one_budget'], r['reached_inside_shelter']))

# ---------------------------------------------------------------- 5. text leakage probe (in memory; the shipped text model is not touched)
EXTRA_WORDS = ['already', 'found', 'thanks']; EXTRA_PAIRS = [('home', 'sweet'), ('sweet', 'home')]


def tokens_probe(s):
    """The shipped tokenizer, with the extra words dropped and both words of "home sweet" / "sweet home" dropped wherever they are adjacent."""
    t = [w for w in TOKEN.findall(s.lower()) if w not in OUTCOME]; drop = [w in EXTRA_WORDS for w in t]
    for i in range(len(t) - 1):
        if (t[i], t[i + 1]) in EXTRA_PAIRS: drop[i] = drop[i + 1] = True
    return [w for w, x in zip(t, drop) if not x]


raw = [TOKEN.findall(s.lower()) for s in texts(d)]
has = {w: np.array([w in t for t in raw]) for w in EXTRA_WORDS}
has.update({' '.join(pr): np.array([any((a, c) == pr for a, c in zip(t, t[1:])) for t in raw]) for pr in EXTRA_PAIRS})
any_ = np.any(list(has.values()), axis=0)
T1, terms1 = tfidf(tokens_probe); pr = run(FOLDS, stack(T1, FOLDS), SEED)['app']; pr_pt, pr_bs = figures(pr, ALL, W_all); dl = pr_bs - cv_bs
probe = dict(words_removed=EXTRA_WORDS + [' '.join(p) for p in EXTRA_PAIRS], listings_with_any=int(any_.sum()), share_with_any=float(any_.mean()),
             share_by_word={w: float(v.mean()) for w, v in has.items()}, long_stay_rate_with_any=float(y[any_].mean()), long_stay_rate_without=float(y[~any_].mean()),
             long_stay_rate_by_word={w: float(y[v].mean()) for w, v in has.items()},
             vocabulary_terms_replaced=int(len(set(terms0) - set(terms1))),
             as_shipped={k: float(cv_pt[i]) for i, k in enumerate(NAMES)}, words_removed_result={k: float(pr_pt[i]) for i, k in enumerate(NAMES)},
             change={k: dict(value=float(pr_pt[i] - cv_pt[i]), se=float(dl[:, i].std(ddof=1)), ci95=ci(dl[:, i])) for i, k in enumerate(NAMES)},
             on_listings_with_any=dict(auc_as_shipped=float(roc_auc_score(y[any_], cv['app'][any_])), auc_words_removed=float(roc_auc_score(y[any_], pr[any_]))))
tm = os.path.join(HERE, '..', 'docs', 'model', 'text_model.json')
if os.path.exists(tm):
    sh = json.load(open(tm)); co = dict(zip(sh['terms'], sh['coef'])); rk = pd.Series(co).abs().rank(ascending=False)
    probe['shipped_coefficients'] = {w: dict(coef=co[w], rank_by_size=int(rk[w]), of=len(co)) for w in probe['words_removed'] if w in co}
    if FRACTION == 1: probe['vocabulary_matches_shipped_text_model'] = bool(list(terms0) == sh['terms'])
res['leakage_probe'] = probe
log('leakage probe: %.1f%% of listings contain a word; AUC %+.4f (se %.4f), same-shelter AUC %+.4f (se %.4f)' % (100 * any_.mean(), probe['change']['auc']['value'], probe['change']['auc']['se'], probe['change']['same_shelter_auc']['value'], probe['change']['same_shelter_auc']['se']))

# ---------------------------------------------------------------- 6. the target and the expected days
days = MID[spd]; adopted = spd < 4; mae = lambda e, m=ALL: float(np.abs(e[m] - days[m]).mean())
res['target'] = dict(adoption_speed_counts={str(k): int(v) for k, v in pd.Series(spd).value_counts().sort_index().items()}, class_4_listings=int(y.sum()), class_4_share=float(y.mean()), listings=n)
res['expected_days'] = dict(band_midpoints=MID.tolist(), mae_vs_midpoints_capped_at_100=mae(cv['days']), mae_reading_the_risk_alone=mae(cv['days_risk']),
                            mae_one_number_for_everyone=mae(np.full(n, days.mean())), mean_midpoint_days=float(days.mean()),
                            mae_on_adopted_within_100_days=mae(cv['days'], adopted), mae_on_class_4=mae(cv['days'], ~adopted),
                            mae_one_number_on_adopted_within_100_days=mae(np.full(n, days.mean()), adopted), mae_one_number_on_class_4=mae(np.full(n, days.mean()), ~adopted))
log('expected days: MAE %.2f against band midpoints capped at 100 (%.2f with one number)' % (res['expected_days']['mae_vs_midpoints_capped_at_100'], res['expected_days']['mae_one_number_for_everyone']))

# ---------------------------------------------------------------- notes, key documentation, settings
res['notes'] = [
    'Target: long stay = AdoptionSpeed 4. In the PetFinder.my data, class 4 means "no adoption after 100 days of being listed"; it includes animals that were never adopted inside the data window, so it is "not adopted within 100 days", not "adopted after 100 days". %d of %d listings are class 4.' % (y.sum(), n),
    'Expected days: the data give a band (same day, 1-7, 8-30, 31-90 days, 100+), never the day. The error is measured against the band midpoints %s, with class 4 counted as exactly 100 days. It is an error against midpoints capped at 100, not against real waiting days; for class 4 the real wait is unknown and longer.' % MID.tolist(),
    'Every figure is out of sample: 5 folds grouped by LINKED rescuer groups (cross_validated, baselines, calibration, fairness, leakage_probe, expected_days) or the locked rescuers, scored by a model trained on the others (locked, locked_baselines). Accounts linked by a copied cover photo or a copied description (train/audit.py) are one group and never fall on both sides of a fold. Text and photo scores are refitted inside each training part; the inner folds that make them inside a training part are grouped by RescuerID as in train/app_model_v2.py (they are part of how the model is fitted, not of how it is scored).',
    'Correction: the first version of this file grouped the 5 folds by RescuerID only, so %d listings sat in %d linked groups that straddled folds. The shipped model on those folds is kept under cv_rescuer_folds_as_first_published. docs/model/model_meta.json and impact.json now use the linked-group folds and the seed of this file (shipped_check); published_check records the first published run, which no shipped file holds any more.' % (STRADDLE.sum(), len(set(grp[STRADDLE]))),
    'Intervals: whole rescuer groups (rescuers linked by a shared cover photo or copied description count as one, as in train/audit.py) are resampled with replacement %d times, seed 0; 2.5th and 97.5th percentiles. The model is not refitted in a resample.' % BOOT,
    'The locked fifth was chosen by a hash and set aside before the final figures; the photo network had been chosen earlier using all rescuers, so this is a stricter check, not a perfectly untouched one, and not a pre-registration. The locked model is trained on four fifths of the rescuers, so it is not the shipped model (trained on all).',
    'Baselines on the locked fifth (locked_baselines): every simpler model is trained on the rescuers outside the lock and scored on the locked ones, like the app model. app_minus_this is a PAIRED difference: the same resampled rescuer groups score both models. Where interval_includes_zero is true the app model is not distinguishable from that baseline on that figure.',
    'reach20_x (reach) is computed WITHIN each shelter (RescuerID) that has 10 or more listings: the shelter boosts the top 20%% of its own listings by score (rounded, at least one). Reach = long-stayers among the boosted, summed over those shelters, divided by the number a random pick of the same size inside each shelter would reach on average (boosts times the shelter\'s long-stay rate). 1.0 is random choice. reach20_share: share of those shelters\' long-stayers that are boosted. Listings of shelters with fewer than 10 listings are not in these two figures.',
    'same_shelter_auc is PAIR-WEIGHTED: it pools every pair of one long-stayer and one other animal of the same shelter (10+ listings), so each shelter counts by its number of such pairs. In the cross-validated scores the largest shelter holds %.0f%% of the pairs. The unweighted mean of the per-shelter AUCs is lower (%.3f against %.3f); without the largest shelter the pair-weighted figure is %.3f. See same_shelter_auc_unweighted_shelter_mean, largest_shelter_share_of_pairs and docs/model/within.json.' % (
        100 * res['cross_validated']['largest_shelter_share_of_pairs'], res['cross_validated']['same_shelter_auc_unweighted_shelter_mean'], cv_pt[1], res['cross_validated']['same_shelter_auc_without_largest_shelter']),
    'Fairness: reached_one_budget and boosted_one_budget use ONE GLOBAL 20%% budget (the 20%% highest scores of all listings, whatever the shelter). Only the keys named *_inside_shelter use the per-shelter rule of reach20_x. The headline reach is the per-shelter rule.',
    'Fold assignment: which linked groups share a fold moves the cross-validated figures by more than the seed does; fold_assignment_check gives the app model on four other assignments, and the figures the independent audit reported for its own (AUC 0.776, same-shelter AUC 0.805, reach 1.84), which this script does not reproduce exactly. Read cross_validated with that range and with its interval.',
    'Seeds: reach_across_seeds reruns the LightGBM part of the app model with random_state %s on both kinds of folds; the range shows how much of a change in reach is seed noise.' % SEEDS,
    'No rescuer input: the app model and every baseline except the "count alone" row read %d form inputs, without rescuer_listings (how many listings the rescuer has). That count is taken over the whole table, so it includes listings posted later; a new or one-time rescuer has none; and a model that leans on who lists is less fair and less portable. with_rescuer_count_not_shipped keeps the figures of the earlier model that read it, and the paired cost of removing it.' % len(FORM),
    'LightGBM random_state=%d and two threads, here and in train/app_model_v2.py, which trained the shipped model once with that seed. reach_across_seeds.linked_group_folds.score_movement_vs_seed_%d says how far one listing\'s held-out score moves with another seed.' % (SEED, SEED),
    'more_download is an experiment, not shipped: it was computed by the train/web_*.py scripts on float (not 8-bit) embeddings, with the same folds, lock, seed and resamples, and is copied into this file.']
# ---------------------------------------------------------------- 7. what more download would buy (not shipped; copied from the experiment)
web = os.environ.get('WEB_RESULTS', '/tmp/webmodel/results.json')
if os.path.exists(web) and FRACTION == 1:
    wr = json.load(open(web)); side_ = lambda r, k: {a: r[k][a] for a in ('auc', 'same_shelter_auc', 'brier', 'reach20_x')}
    row = lambda key, nets, mb: dict(photo_networks=nets, extra_download_mb=mb, cross_validated=side_(wr[key], 'cv'), locked=side_(wr[key], 'lock'),
                                     gain_auc_cross_validated=dict(value=wr[key]['gain_cv'], se=wr[key]['se_cv']), gain_auc_locked=dict(value=wr[key]['gain_lock'], se=wr[key]['se_lock']),
                                     gain_same_shelter_auc_cross_validated=dict(value=wr[key]['gain_same_shelter_cv'], se=wr[key]['se_same_shelter_cv']))
    res['more_download'] = dict(
        what='NOT SHIPPED. What a larger download would buy: the app model with the cover photo scored from two or three small image networks instead of one (their embeddings joined, one logistic head). Same 28 form inputs, text score, folds, lock, seed and resamples as this file. Gains are paired against the shipped recipe (gain = this minus shipped; se = standard deviation of the paired rescuer-bootstrap difference). Computed on FLOAT embeddings; the browser would run 8-bit networks, which was not measured for these.',
        source='train/web_level1.py, train/web_stack.py, train/web_report.py -> results.json (base, photo_d16_tclip, photo_d16_v2_tclip)',
        shipped_recipe_in_that_run=dict(cross_validated=side_(wr['base'], 'cv'), locked=side_(wr['base'], 'lock'),
                                        matches_this_file=bool(abs(wr['base']['cv']['auc'] - cv_pt[0]) < 1e-9 and abs(wr['base']['lock']['auc'] - lock_pt[0]) < 1e-9)),
        options=[row('photo_d16_tclip', 'DINO ViT-S/16 (shipped) + TinyCLIP ViT-39M', 44.7), row('photo_d16_v2_tclip', 'DINO ViT-S/16 (shipped) + DINOv2 ViT-S + TinyCLIP ViT-39M', 67.8)])
elif os.path.exists(OUT) and 'more_download' in (prev := json.load(open(OUT))): res['more_download'] = prev['more_download']      # the experiment's file is gone: keep what was recorded
if 'more_download' in res: log('more download (not shipped): ' + '; '.join('+%.1f MB -> AUC %.4f' % (o['extra_download_mb'], o['cross_validated']['auc']) for o in res['more_download']['options']))
res['keys'] = {
    'cross_validated': 'App model, held-out scores of 5 folds grouped by linked rescuer groups. auc, same_shelter_auc, brier, reach20_x, reach20_share: each {value, ci95}. brier_of_base_rate: Brier score of always predicting the long-stay rate. same_shelter_auc_unweighted_shelter_mean: plain mean of the per-shelter AUCs; largest_shelter_share_of_pairs; same_shelter_auc_without_largest_shelter.',
    'with_rescuer_count_not_shipped': 'NOT SHIPPED: the earlier app model, which also read the rescuer listing count. cross_validated and locked: auc, same_shelter_auc, brier, reach20_x, reach20_share, each {value, ci95}, as the earlier version of this file reported them; rerun_two_threads: the same model rerun here; shipped_minus_this (against the rerun): the paired difference for each figure, {value, ci95, interval_includes_zero}, cross_validated and locked.',
    'more_download': 'NOT SHIPPED: options[]: photo_networks, extra_download_mb, cross_validated and locked figures, gain_auc_* {value, se} against the shipped recipe; computed on float embeddings by train/web_*.py.',
    'shipped_check': 'model_meta_json: the cross-validated figures docs/model/model_meta.json holds; largest_gap_to_model_meta: largest absolute difference to cross_validated of this file; model_meta_cols_match.',
    'cv_rescuer_folds_as_first_published': 'The same four figures of the shipped model with folds grouped by RescuerID only (the folds of the first version of this file); listings_in_linked_groups_that_straddle_folds; linked_minus_rescuer_only: cross_validated minus these.',
    'fold_assignment_check': 'by_assignment: the four figures on other ways of dealing the linked groups into 5 folds; range_including_cross_validated; inner_folds_also_linked; reported_by_audit_not_reproduced: the figures the independent audit reported.',
    'reach_across_seeds': 'linked_group_folds and rescuer_only_folds: reach20_x, auc and same_shelter_auc of the app model for each LightGBM seed, and their ranges; score_movement_vs_seed_0: median, 95th percentile and largest move of one listing\'s held-out score; reported_by_audit_not_rerun: the range the independent audit reported.',
    'locked': 'App model trained on the rescuers outside the lock, scored on the locked ones (set aside before the final figures; the photo network had been chosen earlier using all rescuers). Same figures as cross_validated; brier_of_base_rate uses the training rate.',
    'published_check': 'The first published run, recorded and not rerun: model_meta_json holds its AUC, same-shelter AUC, Brier score and reach (unseeded, RescuerID folds, with the rescuer listing count); largest_score_difference_seeded_vs_unseeded.',
    'baselines': 'One row per model on the same 5 linked-group folds: auc, same_shelter_auc, brier, reach20_x, reach20_share; app_minus_this_auc {value, ci95} is the paired rescuer-bootstrap gap in AUC to the app model; app_minus_this: the same paired gap for each of the five figures, {value, ci95, interval_includes_zero}.',
    'locked_baselines': 'The same rows as baselines, each model trained on the rescuers outside the lock and scored on the locked fifth; gaps are to the locked app model, resampling the locked rescuer groups.',
    'app_minus_onehot_logistic': 'cross_validated and locked: app model minus the one-hot logistic regression, paired, for auc, same_shelter_auc, brier, reach20_x, reach20_share: {value, ci95, interval_includes_zero}.',
    'full_model_offline': 'The full offline model as docs/model/audit.json has it: cross_validated (rescuer-only folds) and locked, each auc {value, ci95}, same_shelter_auc, reach20_x (no interval); cross_validated_linked_groups has no interval.',
    'calibration': 'overall and subgroups[]: n, long_stayers, observed and predicted long-stay rate, slope and intercept of y ~ intercept + slope*logit(p) with ci95, ece10 (expected calibration error, 10 equal-width bins), auc, flag (slope < 0.85 or > 1.15), slope_interval_excludes_1. flagged: names of flagged subgroups. locked: the same for the locked fifth (model trained on the other rescuers; interval from resampling the locked groups).',
    'fairness': 'Per subgroup: reached_one_budget = share of its true long-stayers among the 20% highest scores of all listings; reached_inside_shelter = share of its long-stayers (in shelters with 10+ listings) among the 20% boosted inside their own shelter; boosted_* = share of the subgroup that is boosted; ci95 by rescuer bootstrap. overall: the same shares for all listings. under_3_months_inside_shelter: the inside-shelter share for animals under 3 months, with its interval and count.',
    'leakage_probe': 'words_removed; share_with_any / share_by_word: fraction of listings whose name or description contains them; long_stay_rate_*; as_shipped and words_removed_result: 5-fold figures of the app model with the shipped word list and with the extra words removed; change: {value, se, ci95} of the difference (removed minus shipped), paired rescuer bootstrap; shipped_coefficients: their coefficients in docs/model/text_model.json.',
    'target': 'adoption_speed_counts, class_4_listings, class_4_share.',
    'expected_days': 'mae_vs_midpoints_capped_at_100: mean absolute error of the expected days against band_midpoints (class 4 = 100); the same for the risk-only reading and for one number for everyone; split into listings adopted within 100 days and class 4.',
    'settings': 'seed, resamples, library versions, LightGBM parameters, run time.'}
res['settings'] = dict(seed=SEED, resamples=BOOT, fraction_of_rescuers=FRACTION, lightgbm_params={**params(SEED), 'monotone_constraints': 'MONO of train/listing.py'},
                       versions=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__, scipy=scipy.__version__, scikit_learn=sklearn.__version__, lightgbm=lgb.__version__),
                       seconds=round(time.time() - t0))
order_keys = ['keys', 'notes', 'settings', 'target', 'cross_validated', 'locked', 'cv_rescuer_folds_as_first_published', 'reach_across_seeds', 'fold_assignment_check', 'published_check', 'shipped_check', 'with_rescuer_count_not_shipped', 'baselines', 'locked_baselines', 'app_minus_onehot_logistic', 'full_model_offline', 'calibration', 'fairness', 'leakage_probe', 'expected_days', 'more_download']
def clean(o):                                     # a share with nothing to divide by is written as null, not NaN
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
    if isinstance(o, list): return [clean(v) for v in o]
    return None if isinstance(o, float) and not np.isfinite(o) else o


json.dump(clean({k: res[k] for k in order_keys if k in res}), open(OUT, 'w'), indent=1, allow_nan=False); log('wrote', OUT)
