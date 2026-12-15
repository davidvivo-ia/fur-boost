import pandas as pd, numpy as np, re
from sklearn.model_selection import GroupKFold
from sklearn.metrics import cohen_kappa_score, roc_auc_score, brier_score_loss
from sklearn.linear_model import LogisticRegression
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
import lightgbm as lgb

d = pd.read_csv('data/adopt_train.csv')
d['Description'] = d['Description'].fillna('')
def feats(d):
    X = pd.DataFrame(index=d.index)
    for c in ['Type','Age','Breed1','Breed2','Gender','Color1','Color2','Color3','MaturitySize','FurLength',
              'Vaccinated','Dewormed','Sterilized','Health','Quantity','Fee','State','VideoAmt','PhotoAmt']:
        X[c] = d[c]
    X['pure_breed'] = ((d.Breed2 == 0) & (d.Breed1 != 307)).astype(int)
    X['mixed'] = (d.Breed1 == 307).astype(int)
    X['desc_len'] = d.Description.str.len()
    X['desc_words'] = d.Description.str.split().str.len().fillna(0)
    X['has_name'] = d.Name.notna().astype(int)
    X['free'] = (d.Fee == 0).astype(int)
    X['age_years'] = d.Age / 12
    X['photo0'] = (d.PhotoAmt == 0).astype(int)
    return X
X = feats(d)
y = d.AdoptionSpeed.values
ylong = (y == 4).astype(int)
groups = d.RescuerID.values
gkf = GroupKFold(n_splits=5)

oof_reg = np.zeros(len(d)); oof_long = np.zeros(len(d)); oof_lr = np.zeros(len(d))
tf = TfidfVectorizer(min_df=3, max_features=20000, ngram_range=(1,2), sublinear_tf=True)
for tr, va in gkf.split(X, y, groups):
    T = tf.fit_transform(d.Description.iloc[tr]); V = tf.transform(d.Description.iloc[va])
    svd = TruncatedSVD(32, random_state=0).fit(T)
    Xtr = np.hstack([X.iloc[tr].values, svd.transform(T)]); Xva = np.hstack([X.iloc[va].values, svd.transform(V)])
    m = lgb.LGBMRegressor(n_estimators=600, learning_rate=0.03, num_leaves=31, min_child_samples=30, subsample=0.8, subsample_freq=1, colsample_bytree=0.7, verbose=-1)
    m.fit(Xtr, y[tr]); oof_reg[va] = m.predict(Xva)
    c = lgb.LGBMClassifier(n_estimators=500, learning_rate=0.03, num_leaves=31, min_child_samples=30, subsample=0.8, subsample_freq=1, colsample_bytree=0.7, verbose=-1)
    c.fit(Xtr, ylong[tr]); oof_long[va] = c.predict_proba(Xva)[:,1]
    lr = LogisticRegression(max_iter=2000, C=1.0).fit((Xtr - Xtr.mean(0))/ (Xtr.std(0)+1e-9), ylong[tr])
    oof_lr[va] = lr.predict_proba((Xva - Xtr.mean(0))/(Xtr.std(0)+1e-9))[:,1]

# optimize thresholds for QWK
def to_cls(p, t): return np.digitize(p, t)
from scipy.optimize import minimize
def neg(t): return -cohen_kappa_score(y, to_cls(oof_reg, np.sort(t)), weights='quadratic')
t0 = np.percentile(oof_reg, np.cumsum(np.bincount(y))[:-1]/len(y)*100)
t = np.sort(minimize(neg, t0, method='Nelder-Mead').x)
print('QWK majority', cohen_kappa_score(y, np.full_like(y, 4), weights='quadratic'))
print('QWK lgb (rescuer-grouped CV)', -neg(t), 'thresholds', t)
print('Long-stay AUC lgb', roc_auc_score(ylong, oof_long), 'logreg', roc_auc_score(ylong, oof_lr))
print('Brier lgb', brier_score_loss(ylong, oof_long), 'base', brier_score_loss(ylong, np.full(len(y), ylong.mean())))
# by species
for tp in (1,2):
    m_ = d.Type.values == tp
    print('type', tp, 'AUC', roc_auc_score(ylong[m_], oof_long[m_]), 'n', m_.sum(), 'long rate', ylong[m_].mean())
# top decile precision
q = oof_long >= np.quantile(oof_long, 0.9)
print('precision top10%', ylong[q].mean(), 'base rate', ylong.mean())
