"""Does the cover-photo finding survive once the photos shared by the two starter datasets are taken out?

The appeal head is trained on the Pawpularity photos, and some of those photos are also cover photos of adoption listings.
The head never sees an adoption outcome, but it has seen the popularity score of those very pictures. This script

  1. finds the twins: an adoption cover and a Pawpularity photo whose embeddings have a cosine similarity of 0.95 or more;
  2. retrains the appeal head without any Pawpularity photo that has a twin;
  3. repeats the within-rescuer regression (long stay on the appeal score, controlling for the form-only risk) three ways:
     as published, with the retrained head, and with the retrained head on listings that have no twin at all.

Usage (from a folder holding data/ and the embeddings):  python train/photo_twins.py emb docs/model/twins.json
"""
import json, os, sys
import numpy as np, pandas as pd, lightgbm as lgb
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from listing import FORM, MONO, feats

E, OUT = sys.argv[1], sys.argv[2]; SAME, ALPHA = 0.95, 3000
d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv')); d['Description'] = d.Description.fillna('')
paw = pd.read_csv(os.environ.get('PAW_CSV', 'data/paw_train.csv')).Pawpularity.values.astype(float)
y = (d.AdoptionSpeed.values == 4).astype(float); g = d.RescuerID.values; ok = np.load(f'{E}/adopt_ok.npy').astype(bool)
A = np.load(f'{E}/adopt_mobilenet_v3_small.npy').astype(np.float32); P = np.load(f'{E}/paw_mobilenet_v3_small.npy').astype(np.float32)

unit = lambda M: M / np.linalg.norm(M, axis=1, keepdims=True)
Ua, Up = unit(A[ok]), unit(P); best = np.zeros(len(Ua), np.float32); paw_twin = np.zeros(len(P), bool)
for s in range(0, len(Ua), 2000):
    S = Ua[s:s + 2000] @ Up.T; best[s:s + 2000] = S.max(1); paw_twin |= (S >= SAME).any(0)
cover_twin = np.zeros(len(d), bool); cover_twin[np.flatnonzero(ok)[best >= SAME]] = True

# Form-only long-stay risk, out of fold with folds grouped by rescuer: the control in the regression
X = feats(d).values; base = np.zeros(len(y))
for tr, va in GroupKFold(5).split(X, y, g):
    base[va] = lgb.LGBMClassifier(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7,
                                  monotone_constraints=[MONO.get(c, 0) for c in FORM], monotone_constraints_method='advanced', verbose=-1).fit(X[tr], y[tr]).predict_proba(X[va])[:, 1]


def head(rows):
    sc = StandardScaler().fit(P[rows]); return Ridge(alpha=ALPHA).fit(sc.transform(P[rows]), paw[rows]).predict(sc.transform(A))


def within_rescuer(appeal, rows):
    """Points of long-stay risk per standard deviation of appeal, inside the same rescuer, with standard errors clustered by rescuer."""
    df = pd.DataFrame({'r': g, 'y': y, 'base': base, 'z': appeal})[rows]; df['z'] = (df.z - df.z.mean()) / df.z.std()
    df = df[df.groupby('r').y.transform('count') >= 2]; cols = ['z', 'base']
    Xd = (df[cols] - df.groupby('r')[cols].transform('mean')).values; yd = (df.y - df.groupby('r').y.transform('mean')).values
    b, *_ = np.linalg.lstsq(Xd, yd, rcond=None); res = yd - Xd @ b; bread = np.linalg.inv(Xd.T @ Xd); meat = np.zeros((2, 2))
    for idx in df.groupby('r').indices.values(): u = Xd[idx].T @ res[idx]; meat += np.outer(u, u)
    return dict(points=float(100 * b[0]), se=float(100 * np.sqrt(np.diag(bread @ meat @ bread))[0]), listings=len(df), rescuers=int(df.r.nunique()))


every, clean = head(np.ones(len(P), bool)), head(~paw_twin)
out = dict(threshold=SAME, covers=int(ok.sum()), covers_with_twin=int(cover_twin.sum()), paw_photos=len(P), paw_photos_with_twin=int(paw_twin.sum()),
           scores_agree=float(np.corrcoef(every[ok], clean[ok])[0, 1]),
           runs={'as published: head trained on every Pawpularity photo': within_rescuer(every, ok),
                 'head retrained without the shared photos': within_rescuer(clean, ok),
                 'retrained head, only listings whose cover is not shared': within_rescuer(clean, ok & ~cover_twin)})
print('%d of %d adoption covers have a twin among the Pawpularity photos; %d of %d Pawpularity photos have a twin' % (out['covers_with_twin'], out['covers'], out['paw_photos_with_twin'], len(P)))
for k, v in out['runs'].items(): print('%-58s %+.1f points per SD (se %.1f), %d listings, %d rescuers' % (k, v['points'], v['se'], v['listings'], v['rescuers']))
json.dump(out, open(OUT, 'w'), indent=1); print('wrote', OUT)
