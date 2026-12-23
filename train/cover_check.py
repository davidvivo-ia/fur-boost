"""Is the first photo slot special, or is the cover just a cleaner measurement of the animal? A check with local features.

The cover-swap notebook (notebook/fur-boost-cover-swap.ipynb) finds that the cover's score predicts the wait more strongly than the
second photo's. Two readings fit that: adopters weigh the first slot more, or the cover is simply the photo that shows the animal
best, so its score measures the animal with less noise. The per-photo embeddings stay on Kaggle, but the every-photo notebook
leaves, for each listing, the embedding of the cover and the mean embedding of all its photos, which gives the mean of the OTHER
photos: (mean x n - cover) / (n - 1), with n the listing's photo count (approximate for the few listings with an unreadable photo).

For each network the long-stay photo score is fitted twice, out of fold by rescuer: once on covers (as the app does) and once on
the other photos. Each head then scores both the cover and the others, and long stay is regressed on the two scores inside the
same rescuer with the animal's fields held fixed (standard errors clustered by rescuer). If the slot were special, the cover
would win whichever photos trained the score.

Usage (from a folder holding data/, emb/ and views/):
  python train/cover_check.py docs/model/cover_check.json "MobileNetV3-small=emb/adopt_mobilenet_v3_small.npy,views/mnv3s_mean.npy" "CLIP ViT-L=views/clipl_cover.npy,views/clipl_mean.npy"
"""
import json, sys, warnings
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings('ignore'); OUT = sys.argv[1]
d = pd.read_csv('data/adopt_train.csv'); y = (d.AdoptionSpeed.values == 4).astype(float); g = d.RescuerID.values; n = d.PhotoAmt.values.astype(int)
CTL = pd.DataFrame({'lage': np.log1p(d.Age), 'dog': (d.Type == 1) * 1.0, 'lqty': np.log(d.Quantity), 'ln': np.log(np.maximum(n, 1)), 'V': (d.Vaccinated == 1) * 1.0,
                    'D': (d.Dewormed == 1) * 1.0, 'S': (d.Sterilized == 1) * 1.0, 'free': (d.Fee == 0) * 1.0, 'healthy': (d.Health == 1) * 1.0})


def fe(L):
    """Long stay on the cover score and the others' score inside the same rescuer: both coefficients, their difference, clustered SEs."""
    cols = ['cover', 'others'] + list(CTL.columns); s = L[L.groupby('r').y.transform('count') >= 2]
    X = (s[cols] - s.groupby('r')[cols].transform('mean')).values; yd = (s.y - s.groupby('r').y.transform('mean')).values
    b, *_ = np.linalg.lstsq(X, yd, rcond=None); res = yd - X @ b; br = np.linalg.pinv(X.T @ X); meat = np.zeros((len(cols),) * 2)
    for idx in s.groupby('r').indices.values(): u = X[idx].T @ res[idx]; meat += np.outer(u, u)
    V = br @ meat @ br; e = lambda v, var: dict(points=round(100 * float(v), 2), se=round(100 * float(np.sqrt(var)), 2))
    return dict(cover=e(b[0], V[0, 0]), others=e(b[1], V[1, 1]), cover_minus_others=e(b[0] - b[1], V[0, 0] + V[1, 1] - 2 * V[0, 1]), listings=len(s), rescuers=int(s.r.nunique()))


out = dict(unit='points of chance of waiting 100+ days per standard deviation of the cover score, inside the same rescuer, animal fields held fixed; standard errors clustered by rescuer', networks={})
for spec in sys.argv[2:]:
    name, files = spec.split('='); C, M = (np.load(f).astype(np.float32) for f in files.split(','))
    ok = np.abs(C).sum(1) > 0; two = ok & (n >= 2); O = np.zeros_like(C); O[two] = (M[two] * n[two, None] - C[two]) / (n[two, None] - 1)
    net = {}
    for head, F, rows in (('score fitted on covers', C, ok), ('score fitted on the other photos', O, two)):
        sC = np.full(len(y), np.nan); sO = np.full(len(y), np.nan)
        for tr, te in GroupKFold(5).split(d, y, g):
            trm = tr[rows[tr]]; sc = StandardScaler().fit(F[trm]); m = LogisticRegression(C=0.001, max_iter=300).fit(sc.transform(F[trm]), y[trm])
            a = te[ok[te]]; sC[a] = m.decision_function(sc.transform(C[a])); b = te[two[te]]; sO[b] = m.decision_function(sc.transform(O[b]))
        sd = np.nanstd(sC[two]); L = CTL.assign(cover=sC / sd, others=sO / sd, y=y, r=g)
        net[head] = {'two or more photos: cover against the mean of the others': fe(L[two]), 'exactly two photos: cover against the second': fe(L[ok & (n == 2)])}
        for k, v in net[head].items(): print('%-20s %-34s %-58s cover %+.2f (%.2f)  others %+.2f (%.2f)  cover minus others %+.2f (%.2f)  n %d' % (
            name, head, k, v['cover']['points'], v['cover']['se'], v['others']['points'], v['others']['se'], v['cover_minus_others']['points'], v['cover_minus_others']['se'], v['listings']))
    out['networks'][name] = net
json.dump(out, open(OUT, 'w'), indent=1); print('wrote', OUT)
