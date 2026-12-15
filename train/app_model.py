# Browser-ready long-stay model: only inputs a shelter can type in a form. Rescuer-grouped CV.
import pandas as pd, numpy as np, json, sys
from sklearn.model_selection import GroupKFold
from sklearn.metrics import roc_auc_score, brier_score_loss
from sklearn.isotonic import IsotonicRegression
import lightgbm as lgb
sys.path.insert(0, 'src')
d = pd.read_csv('data/adopt_train.csv'); d['Description'] = d['Description'].fillna('')
KW = {'kw_vacc': r'vaccin|jab', 'kw_train': r'toilet|litter|potty|trained', 'kw_play': r'playful|active|cheerful',
      'kw_gentle': r'gentle|friendly|loving|manja|affection', 'kw_urgent': r'urgent|asap|pls|please', 'kw_kids': r'kid|child'}
def feats(d, rescuer_count):
    X = pd.DataFrame(index=d.index)
    for c in ['Type','Age','Breed1','Breed2','Gender','Color1','Color2','Color3','MaturitySize','FurLength',
              'Vaccinated','Dewormed','Sterilized','Health','Quantity','Fee','State','VideoAmt','PhotoAmt']:
        X[c] = d[c]
    X['pure_breed'] = ((d.Breed2 == 0) & (d.Breed1 != 307)).astype(int)
    X['desc_words'] = d.Description.str.split().str.len().fillna(0)
    X['has_name'] = d.Name.notna().astype(int)
    low = d.Description.str.lower()
    for k, p in KW.items(): X[k] = low.str.contains(p).astype(int)
    if rescuer_count: X['rescuer_listings'] = d.groupby('RescuerID').PetID.transform('count')
    return X
y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values
P = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7, verbose=-1)
res = {}
for rc in (False, True):
    X = feats(d, rc); oof = np.zeros(len(d))
    for tr, va in GroupKFold(5).split(X, y, g):
        m = lgb.LGBMClassifier(**P).fit(X.iloc[tr], y[tr]); oof[va] = m.predict_proba(X.iloc[va])[:, 1]
    res[rc] = oof
    print('rescuer_count', rc, 'AUC %.4f' % roc_auc_score(y, oof), 'Brier %.4f' % brier_score_loss(y, oof))
np.save('oof_app.npy', res[True])
