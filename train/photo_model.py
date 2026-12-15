# Photo analysis: do image embeddings add signal? Does "photo appeal" matter inside the same rescuer? Browser photo head.
import pandas as pd, numpy as np, json, sys, os
from sklearn.model_selection import GroupKFold, KFold
from sklearn.metrics import roc_auc_score, r2_score, mean_squared_error
from sklearn.decomposition import PCA
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.preprocessing import StandardScaler
import lightgbm as lgb
E = sys.argv[1] if len(sys.argv) > 1 else 'emb'
exec(open('src/export_app.py').read().split("X = feats(d); y =")[0])
paw = pd.read_csv('data/paw_train.csv')
assert (pd.read_csv(f'{E}/adopt_ids.csv').PetID.values == d.PetID.values).all() and (pd.read_csv(f'{E}/paw_ids.csv').Id.values == paw.Id.values).all()
X = feats(d); y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values; ok = np.load(f'{E}/adopt_ok.npy').astype(bool)
print('listings with a readable first photo: %.3f' % ok.mean())
P = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7, verbose=-1)
gkf = GroupKFold(5); folds = list(gkf.split(X, y, g))
def cv_lgb(Xm):
    o = np.zeros(len(y))
    for tr, va in folds: o[va] = lgb.LGBMClassifier(**P).fit(Xm[tr], y[tr]).predict_proba(Xm[va])[:, 1]
    return o
base = cv_lgb(X.values); print('tabular only            AUC %.4f' % roc_auc_score(y, base))
res = {}
for name in ['mobilenet_v3_small', 'mobilenet_v3_large', 'convnext_tiny']:
    A = np.load(f'{E}/adopt_{name}.npy').astype(np.float32); Pw = np.load(f'{E}/paw_{name}.npy').astype(np.float32)
    # image-only long-stay score (logistic on standardized embedding), out of fold by rescuer
    img = np.zeros(len(y))
    for tr, va in folds:
        sc = StandardScaler().fit(A[tr]); m = LogisticRegression(C=0.01, max_iter=300).fit(sc.transform(A[tr]), y[tr]); img[va] = m.predict_proba(sc.transform(A[va]))[:, 1]
    # stacked: tabular + OOF image score (nested: image score computed inside training folds only)
    st = np.zeros(len(y))
    for tr, va in folds:
        inner = np.zeros(len(tr))
        for itr, iva in GroupKFold(4).split(tr, y[tr], g[tr]):
            sc = StandardScaler().fit(A[tr][itr]); m = LogisticRegression(C=0.01, max_iter=300).fit(sc.transform(A[tr][itr]), y[tr][itr]); inner[iva] = m.predict_proba(sc.transform(A[tr][iva]))[:, 1]
        sc = StandardScaler().fit(A[tr]); m = LogisticRegression(C=0.01, max_iter=300).fit(sc.transform(A[tr]), y[tr]); outer = m.predict_proba(sc.transform(A[va]))[:, 1]
        st[va] = lgb.LGBMClassifier(**P).fit(np.c_[X.values[tr], inner], y[tr]).predict_proba(np.c_[X.values[va], outer])[:, 1]
    # Pawpularity head
    pp = np.zeros(len(paw))
    for tr, va in KFold(5, shuffle=True, random_state=0).split(Pw):
        sc = StandardScaler().fit(Pw[tr]); pp[va] = Ridge(alpha=3000).fit(sc.transform(Pw[tr]), paw.Pawpularity.values[tr]).predict(sc.transform(Pw[va]))
    scp = StandardScaler().fit(Pw); rp = Ridge(alpha=3000).fit(scp.transform(Pw), paw.Pawpularity.values); pawpred = rp.predict(scp.transform(A))
    res[name] = dict(img=img, st=st, pawpred=pawpred)
    print('%-20s image-only AUC %.4f | tabular+image AUC %.4f | Pawpularity R2 %.3f RMSE %.2f | AUC of predicted Pawpularity for long-stay %.4f'
          % (name, roc_auc_score(y[ok], img[ok]), roc_auc_score(y, st), r2_score(paw.Pawpularity, pp), mean_squared_error(paw.Pawpularity, pp) ** 0.5, roc_auc_score(y[ok], -pawpred[ok])))
# within-rescuer check of the photo score (best backbone)
best = max(res, key=lambda k: roc_auc_score(y, res[k]['st'])); print('best:', best)
dd = pd.DataFrame({'r': g, 'y': y, 'img': res[best]['img'], 'paw': res[best]['pawpred'], 'type': d.Type.values, 'age': pd.cut(d.Age, [-1, 3, 12, 1000]).astype(str), 'ok': ok})
dd = dd[dd.ok]; dd['cell'] = dd.r + '_' + dd.type.astype(str) + '_' + dd.age
for col, sign in [('img', 1), ('paw', -1)]:
    hi = dd[col] > dd[col].median() if sign == -1 else dd[col] < dd[col].median()   # "better photo"
    raw = dd.y[hi].mean() - dd.y[~hi].mean()
    dd['t'] = hi.astype(int); s = dd.groupby(['cell', 't']).y.agg(['mean', 'count']).unstack().dropna(); w = np.minimum(s[('count', 0)], s[('count', 1)])
    within = ((s[('mean', 1)] - s[('mean', 0)]) * w).sum() / w.sum()
    # within-cell centred score AUC
    c = dd.groupby('cell')[col].transform('mean'); n = dd.groupby('cell')[col].transform('count'); m_ = n >= 5
    print('better-photo half by %-4s raw gap %.1f pp | within same rescuer %.1f pp (%d cells)' % (col, 100 * raw, 100 * within, len(s)))
np.save('oof_photo.npy', np.c_[base, res[best]['st'], res[best]['img'], res[best]['pawpred']])
json.dump({k: dict(img_auc=float(roc_auc_score(y[ok], v['img'][ok])), stack_auc=float(roc_auc_score(y, v['st']))) for k, v in res.items()}, open('photo_results.json', 'w'))
