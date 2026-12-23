"""Is it the page views or the picture? A check on what a boost can be expected to buy.

1,663 adoption covers are also in the Pawpularity data (train/photo_twins.py finds them), so for those listings we know the real
Pawpularity score, which PetFinder.my derives from page views. This script asks whether that real popularity goes with a shorter
wait once the animal (form-only risk) and the look of the photo (appeal head trained without the shared photos) are held fixed,
inside the same rescuer. A long wait can itself add page views, so a link in either direction is not proof; the numbers are
written to a small JSON file for the README.

Usage (from a folder holding data/ and the embeddings):  python train/traffic.py emb docs/model/traffic.json
"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); OUT = sys.argv[2]
exec(open(f'{HERE}/photo_twins.py').read().split("every, clean = head(")[0].replace("E, OUT = sys.argv[1], sys.argv[2]", "E = sys.argv[1]"))

# real Pawpularity of each twin cover
okidx = np.flatnonzero(ok); real = np.full(len(d), np.nan); sim = np.zeros(len(d))
for s in range(0, len(Ua), 2000):
    S = Ua[s:s+2000] @ Up.T; j = S.argmax(1); m = S.max(1) >= SAME
    real[okidx[s:s+2000][m]] = paw[j[m]]
tw = ~np.isnan(real); print('twins', tw.sum(), 'rescuers', pd.Series(g[tw]).nunique())
clean = head(~paw_twin)
df = pd.DataFrame({'r': g, 'y': y, 'base': base, 'paw': real, 'pred': clean, 'spd': d.AdoptionSpeed.values, 'age': d.Age.values})[tw]
MID = np.array([0, 4, 19, 60, 100.]); df['days'] = MID[df.spd]
print(df.paw.describe().round(1).to_dict()); print('corr real vs predicted appeal', np.corrcoef(df.paw, df.pred)[0,1].round(3))
df['q'] = pd.qcut(df.paw, 5, labels=False)
print(df.groupby('q').agg(n=('y','size'), paw=('paw','mean'), long=('y','mean'), days=('days','mean'), base=('base','mean'), age=('age','median')).round(3))
def fe(cols, ycol='y', sub=df):
    s = sub[sub.groupby('r')[ycol].transform('count') >= 2].copy()
    Xd = (s[cols] - s.groupby('r')[cols].transform('mean')).values; yd = (s[ycol] - s.groupby('r')[ycol].transform('mean')).values
    b, *_ = np.linalg.lstsq(Xd, yd, rcond=None); res = yd - Xd @ b; bread = np.linalg.inv(Xd.T @ Xd); meat = np.zeros((len(cols),)*2)
    for idx in s.groupby('r').indices.values(): u = Xd[idx].T @ res[idx]; meat += np.outer(u, u)
    se = np.sqrt(np.diag(bread @ meat @ bread)); return {c: (round(float(b[i]),4), round(float(se[i]),4)) for i, c in enumerate(cols)}, len(s), s.r.nunique()
df['p10'] = df.paw / 10; df['pred10'] = df.pred / 10; df['resid10'] = df.p10 - df.pred10
def ols(cols, ycol='y'):
    X = np.c_[np.ones(len(df)), df[cols].values]; b, *_ = np.linalg.lstsq(X, df[ycol].values, rcond=None); return dict(zip(cols, b[1:].round(4)))
print('no fixed effects, per 10 points:', ols(['p10']), ols(['p10','base']), ols(['p10','base'],'days'))
for cols in (['p10'], ['p10','base'], ['p10','base','pred10'], ['resid10','base','pred10']):
    print('within rescuer long stay', fe(cols)); print('within rescuer days     ', fe(cols,'days'))

a, n, k = fe(['p10', 'base']); b, _, _ = fe(['p10', 'base', 'pred10']); q = df.groupby('q').agg(paw=('paw', 'mean'), long=('y', 'mean'))
json.dump(dict(twins=int(tw.sum()), listings=n, rescuers=k, corr_real_predicted=float(np.corrcoef(df.paw, df.pred)[0, 1]),
               lowest_fifth=dict(pawpularity=float(q.paw.iloc[0]), long_stay=float(q.long.iloc[0])), highest_fifth=dict(pawpularity=float(q.paw.iloc[-1]), long_stay=float(q.long.iloc[-1])),
               per_10_points=dict(animal_fixed=dict(points=100 * a['p10'][0], se=100 * a['p10'][1]),
                                  animal_and_photo_fixed=dict(points=100 * b['p10'][0], se=100 * b['p10'][1]),
                                  look_of_the_photo=dict(points=100 * b['pred10'][0], se=100 * b['pred10'][1]))), open(OUT, 'w'), indent=1)
print('wrote', OUT)
