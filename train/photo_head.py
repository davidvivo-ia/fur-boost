"""Browser photo head: ridge regression from DINO ViT-S/16 embeddings to Pawpularity.

Reads the embeddings produced by notebook/fur-boost-small-photo-networks.ipynb and writes
docs/model/photo_head.json: one weight per embedding dimension, an intercept, and the
1st-99th percentiles of the score over adoption-listing cover photos (for "higher than X%").
"""
import json, os, sys
import numpy as np, pandas as pd
from sklearn.linear_model import Ridge
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import r2_score

E, paw_csv, out = sys.argv[1:4]
name = 'dinos16'
old = json.load(open(out)) if os.path.exists(out) else {}   # the out-of-range limits are pixel statistics of the listing photos: kept
P = np.load(f'{E}/paw_{name}.npy').astype(np.float32); A = np.load(f'{E}/adopt_{name}.npy').astype(np.float32)
ok = np.load(f'{E}/adopt_ok.npy').astype(bool); y = pd.read_csv(paw_csv).Pawpularity.values.astype(float)
best = None
for alpha in [300, 1000, 3000, 10000]:
    oof = np.zeros(len(y))
    for tr, va in KFold(5, shuffle=True, random_state=0).split(P):
        sc = StandardScaler().fit(P[tr]); oof[va] = Ridge(alpha=alpha).fit(sc.transform(P[tr]), y[tr]).predict(sc.transform(P[va]))
    r2, rmse = r2_score(y, oof), float(np.sqrt(np.mean((y - oof) ** 2)))
    print(f'alpha {alpha:6d}  R2 {r2:.3f}  RMSE {rmse:.2f}  (predict-the-mean RMSE {y.std():.2f})')
    if best is None or r2 > best[1]: best = (alpha, r2, rmse, oof)
alpha, r2, rmse, oof = best
# How often does the head order two random photos the same way as their real scores?
rng = np.random.default_rng(0); i, j = rng.integers(0, len(y), (2, 200000)); m = np.abs(y[i] - y[j]) >= 20
pair = float(np.mean((oof[i] > oof[j])[m] == (y[i] > y[j])[m]))
print(f'chosen alpha {alpha}; pairs at least 20 points apart ordered correctly: {100 * pair:.1f}%')
sc = StandardScaler().fit(P); r = Ridge(alpha=alpha).fit(sc.transform(P), y)
w = r.coef_ / sc.scale_; b = float(r.intercept_ - (w * sc.mean_).sum())
ref = A[ok] @ w + b
json.dump({'w': [round(float(v), 5) for v in w], 'b': round(b, 4), 'pct': [round(float(v), 2) for v in np.percentile(ref, range(1, 100))],
           'r2': round(r2, 3), 'rmse': round(rmse, 2), 'pair_acc': round(pair, 3),
           'note': f'The appeal score comes from a small vision model trained on 9,912 PetFinder.my photos with Pawpularity scores. Out of sample it explains {100 * r2:.0f}% of the variance and orders two clearly different photos correctly {100 * pair:.0f}% of the time. Use it as a second opinion for choosing between photos of the same pet, not as a verdict on the animal. Photos darker, softer or smaller than 99% of real listing photos are outside what the model knows, so they are ranked last.',
           **({'thr': old['thr']} if 'thr' in old else {})}, open(out, 'w'))
print('wrote', out)
