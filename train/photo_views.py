"""Which photo features predict a long stay best? Compares image backbones and ways of pooling a listing's photos.

Input: a folder with, for every backbone, <name>_cover.npy (embedding of the first photo) and <name>_mean.npy (mean embedding of
all the listing's photos), rows in the order of the adoption table. Three views are tested per backbone: cover, mean, and both.

  Stage A  the photo alone: logistic model on the standardised embedding, rescuer-grouped 5 folds, a small grid of C
  Stage B  for the best view of each backbone: the app-style stack (29 form inputs + description score + photo score),
           with both scores fitted inside each training fold (4 inner grouped folds), so nothing leaks

The view and C picked in stage A are picked on the same outer folds stage B reports on. With 12 options per backbone the
optimism is small, and train/full_model.py re-checks the winners on two other splits.

A backbone whose name ends in _nostamp is a control (features with the "words on the photo" directions removed): it is scored
like the others but never picked. If FLAGS names a .npy file with one 0/1 per listing (words detected on a photo), the stage B
scores are also counted on the listings without words only.

Usage:  python train/photo_views.py views_dir results.json     (set ADOPT_CSV to read the adoption table from another path)
"""
import glob, json, os, sys, time, warnings
import numpy as np, pandas as pd, lightgbm as lgb
from joblib import Parallel, delayed
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from listing import FORM, MONO, feats, tokens, texts, shared_terms, scorecard

warnings.filterwarnings('ignore'); os.environ.setdefault('PYTHONWARNINGS', 'ignore')
DIR, OUT = sys.argv[1], sys.argv[2]; t0 = time.time()
d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv')); d['Description'] = d['Description'].fillna('')
y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values; X = feats(d).values
within, big = scorecard(y, g); FOLDS = list(GroupKFold(5).split(X, y, g)); CS = [0.0003, 0.001, 0.003, 0.01]


def card(p):
    wa, lift, _, _ = within(p); return dict(auc=float(roc_auc_score(y, p)), within_auc=float(wa), reach20=float(lift))


def line(name, c): print('%-44s AUC %.4f | within-shelter AUC %.4f | reach with 20%% budget %.2fx  (%d s)' % (name, c['auc'], c['within_auc'], c['reach20'], time.time() - t0), flush=True)


# ---- views: cover, mean of all photos, both
names = sorted(os.path.basename(p)[:-len('_cover.npy')] for p in glob.glob(f'{DIR}/*_cover.npy'))
V = {}
for n in names:
    c = np.load(f'{DIR}/{n}_cover.npy').astype(np.float32); m = np.load(f'{DIR}/{n}_mean.npy').astype(np.float32); assert len(c) == len(m) == len(d), n
    V[n, 'cover'] = StandardScaler().fit_transform(c); V[n, 'mean'] = StandardScaler().fit_transform(m); V[n, 'both'] = np.c_[V[n, 'cover'], V[n, 'mean']]
print('backbones:', names, '| listings:', len(d), flush=True)


def fit_pred(M, C, tr, te): return LogisticRegression(C=C, max_iter=400).fit(M[tr], y[tr]).predict_proba(M[te])[:, 1]


# ---- stage A: the photo alone
jobs = [(k, C, fi) for k in V for C in CS for fi in range(len(FOLDS))]
preds = Parallel(n_jobs=4)(delayed(fit_pred)(V[k], C, *FOLDS[fi]) for k, C, fi in jobs)
A = {}
for (k, C, fi), p in zip(jobs, preds): A.setdefault((k, C), np.zeros(len(y)))[FOLDS[fi][1]] = p
res = {'alone': [], 'stack': {}}
for (k, C), p in A.items(): res['alone'].append({'backbone': k[0], 'view': k[1], 'C': C, **card(p)})
tab = pd.DataFrame(res['alone']); print('\nStage A: photo alone (within-shelter AUC, best C per view)')
print(tab.sort_values('within_auc').groupby(['backbone', 'view']).tail(1).pivot(index='backbone', columns='view', values='within_auc').round(4).to_string(), flush=True)
best = {n: tab[tab.backbone == n].sort_values('within_auc').iloc[-1] for n in names}

# ---- stage B: form + description score + photo score, both scores nested
txt = texts(d); terms, _ = shared_terms(txt, d.RescuerID, 2000, tokenizer=tokens, token_pattern=None, ngram_range=(1, 2), min_df=5)
T = TfidfVectorizer(tokenizer=tokens, token_pattern=None, lowercase=False, ngram_range=(1, 2), sublinear_tf=True, vocabulary=terms).fit_transform(txt)
P = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7, verbose=-1, n_jobs=4)
mono = [MONO.get(c, 0) for c in FORM]


def nested(M, C):
    """Per outer fold: scores for the training rows from 4 inner grouped folds, and scores for the held-out rows."""
    jobs = []
    for fi, (tr, va) in enumerate(FOLDS):
        jobs += [(fi, tr[a], tr[b], b) for a, b in GroupKFold(4).split(tr, y[tr], g[tr])] + [(fi, tr, va, None)]
    preds = Parallel(n_jobs=4)(delayed(fit_pred)(M, C, a, b) for _, a, b, _ in jobs)
    S = {fi: [np.zeros(len(tr)), None] for fi, (tr, va) in enumerate(FOLDS)}
    for (fi, _, _, pos), p in zip(jobs, preds):
        if pos is None: S[fi][1] = p
        else: S[fi][0][pos] = p
    return S


O = {}   # out-of-fold stage B scores, kept for the "no words on the photo" count


def stack(*scores):
    o = np.zeros(len(y))
    for fi, (tr, va) in enumerate(FOLDS):
        a = np.c_[(X[tr],) + tuple(s[fi][0] for s in scores)]; b = np.c_[(X[va],) + tuple(s[fi][1] for s in scores)]
        o[va] = lgb.LGBMClassifier(**P, monotone_constraints=mono + [0] * len(scores), monotone_constraints_method='advanced').fit(a, y[tr]).predict_proba(b)[:, 1]
    return o


St = nested(T, 0.5); print('\nStage B: form + description score + photo score')
O['no photo'] = stack(St); res['stack']['no photo'] = card(O['no photo']); line('form + description, no photo', res['stack']['no photo'])
for n in names:
    b = best[n]; O[n] = stack(St, nested(V[n, b['view']], float(b['C']))); c = card(O[n]); res['stack'][n] = {'view': b['view'], 'C': float(b['C']), **c}
    line(f"{n} ({b['view']}, C={b['C']})", c)

keep = ~np.load(os.environ['FLAGS']).astype(bool) if os.environ.get('FLAGS') else np.zeros(len(y), bool)
if keep.sum() >= 2000:
    w2, _ = scorecard(y[keep], g[keep]); res['no_words'] = {'listings': int(keep.sum()), 'left_out': int((~keep).sum())}
    print('\nThe same scores, counted only on the %d listings with no words detected on any photo (%d left out)' % (keep.sum(), (~keep).sum()))
    for k, p in O.items():
        wa, lift, _, _ = w2(p[keep]); res['no_words'][k] = dict(auc=float(roc_auc_score(y[keep], p[keep])), within_auc=float(wa), reach20=float(lift)); line(k, res['no_words'][k])

# The two best backbones, as files train/full_model.py can read through PHOTO_VIEWS
order = sorted((n for n in names if not n.endswith('_nostamp')), key=lambda n: -res['stack'][n]['within_auc']); res['order'] = order; paths = []
for n in order[:2]:
    v = res['stack'][n]['view']; p = f'{DIR}/{n}_{v}.npy'
    if v == 'both': p = f'{n}_both.npy'; np.save(p, np.c_[np.load(f'{DIR}/{n}_cover.npy'), np.load(f'{DIR}/{n}_mean.npy')])
    paths.append(p)
res['best_views'] = paths; json.dump(res, open(OUT, 'w'), indent=1)
open(os.path.splitext(OUT)[0] + '.txt', 'w').write(','.join(paths)); print('\nbest two:', paths, '| wrote', OUT)
