# Targeting efficiency: with a limited boost budget, how many true long-stayers does each policy reach? (out-of-fold, rescuer-grouped)
import pandas as pd, numpy as np, json, re, sys
from sklearn.model_selection import GroupKFold
import lightgbm as lgb
src = open('src/export_app.py').read().split("X = feats(d); y =")[0]
exec(src)
X = feats(d); y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values
P = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7,
         monotone_constraints=[MONO.get(c, 0) for c in COLS], monotone_constraints_method='advanced', verbose=-1)
oof = np.zeros(len(d))
for tr, va in GroupKFold(5).split(X, y, g):
    oof[va] = lgb.LGBMClassifier(**P).fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[va])[:, 1]
rng = np.random.default_rng(0)
pol = {'model': oof, 'oldest first': d.Age.values + rng.random(len(d)) * 1e-3, 'fewest photos first': -d.PhotoAmt.values + rng.random(len(d)) * 1e-3}
fr = np.arange(0, 101) / 100
gain = {}
for k, s in pol.items():
    o = np.argsort(-s); c = np.concatenate([[0], np.cumsum(y[o])]) / y.sum()
    gain[k] = [float(c[int(round(f * len(y)))]) for f in fr]
gain['random'] = [float(f) for f in fr]
for b in (10, 20, 30):
    print('budget %d%%:' % b, {k: round(v[b], 3) for k, v in gain.items()})
# per-shelter view: within each rescuer with >=10 listings, boost top 20% by model vs random
big = d.groupby('RescuerID').PetID.transform('count').values >= 10
df = pd.DataFrame({'r': g[big], 'p': oof[big], 'y': y[big]})
def hit(grp):
    k = max(1, int(round(0.2 * len(grp)))); return pd.Series({'model': grp.nlargest(k, 'p').y.sum(), 'random': 0.2 * grp.y.sum() if False else k * grp.y.mean(), 'k': k, 'long': grp.y.sum()})
h = df.groupby('r').apply(hit)
print('within-shelter (>=10 listings, %d shelters, %d pets): long-stayers reached with 20%% budget: model %.0f vs random %.0f of %.0f (%.2fx)' % (len(h), big.sum(), h.model.sum(), h['random'].sum(), h.long.sum(), h.model.sum() / h['random'].sum()))
json.dump({'gain': {k: [round(x, 4) for x in v] for k, v in gain.items()}, 'base_rate': float(y.mean()),
           'within_shelter_lift_20': float(h.model.sum() / h['random'].sum())}, open('app/impact.json', 'w'))
# within-shelter gain curve (conservative: what a single shelter choosing among its own animals gets)
ws = {}
for b in range(0, 55, 5):
    def hitb(grp, b=b):
        k = int(round(b / 100 * len(grp))); return pd.Series({'m': grp.nlargest(k, 'p').y.sum() if k else 0, 'k': k})
    hb = df.groupby('r').apply(hitb)
    ws[b] = [float(hb.m.sum() / h.long.sum()), float(hb.k.sum() / big.sum())]
print({b: [round(v[0], 3), round(v[1], 3)] for b, v in ws.items()})
J = json.load(open('app/impact.json')); J['within'] = ws; J['within_base_rate'] = float(df.y.mean()); json.dump(J, open('app/impact.json', 'w'))
