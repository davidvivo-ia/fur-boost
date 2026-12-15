# Final browser model: monotone in actionable levers, calibrated, exported to ONNX + counterfactual check.
import pandas as pd, numpy as np, json
from sklearn.model_selection import GroupKFold
from sklearn.metrics import roc_auc_score, brier_score_loss
import lightgbm as lgb, onnxmltools, onnxruntime as ort
from onnxmltools.convert.common.data_types import FloatTensorType
d = pd.read_csv('data/adopt_train.csv'); d['Description'] = d['Description'].fillna('')
KW = {'kw_vacc': r'vaccin|jab', 'kw_train': r'toilet|litter|potty|trained', 'kw_play': r'playful|active|cheerful',
      'kw_gentle': r'gentle|friendly|loving|manja|affection', 'kw_urgent': r'urgent|asap|pls|please', 'kw_kids': r'kid|child'}
COLS = ['Type','Age','Breed1','Breed2','Gender','Color1','Color2','Color3','MaturitySize','FurLength','Health','Quantity','Fee','State',
        'vacc_yes','deworm_yes','steril_yes','photos','videos','desc_words','has_name','pure_breed','rescuer_listings'] + list(KW)
MONO = {'vacc_yes': -1, 'deworm_yes': -1, 'steril_yes': -1, 'photos': -1, 'videos': -1, 'desc_words': -1, 'has_name': -1}
def feats(d):
    X = d[['Type','Age','Breed1','Breed2','Gender','Color1','Color2','Color3','MaturitySize','FurLength','Health','Quantity','Fee','State']].copy()
    X['vacc_yes'] = (d.Vaccinated == 1).astype(int); X['deworm_yes'] = (d.Dewormed == 1).astype(int); X['steril_yes'] = (d.Sterilized == 1).astype(int)
    X['photos'] = d.PhotoAmt; X['videos'] = d.VideoAmt
    X['desc_words'] = d.Description.str.split().str.len().fillna(0); X['has_name'] = d.Name.notna().astype(int)
    X['pure_breed'] = ((d.Breed2 == 0) & (d.Breed1 != 307)).astype(int)
    X['rescuer_listings'] = d.groupby('RescuerID').PetID.transform('count')
    low = d.Description.str.lower()
    for k, p in KW.items(): X[k] = low.str.contains(p).astype(int)
    return X[COLS].astype(np.float32)
X = feats(d); y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values
P = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7,
         monotone_constraints=[MONO.get(c, 0) for c in COLS], monotone_constraints_method='advanced', verbose=-1)
oof = np.zeros(len(d))
for tr, va in GroupKFold(5).split(X, y, g):
    oof[va] = lgb.LGBMClassifier(**P).fit(X.iloc[tr], y[tr]).predict_proba(X.iloc[va])[:, 1]
print('monotone AUC %.4f Brier %.4f' % (roc_auc_score(y, oof), brier_score_loss(y, oof)))
# calibration table (deciles)
bins = pd.qcut(oof, 10, labels=False)
cal = pd.DataFrame({'pred': oof, 'obs': y, 'b': bins}).groupby('b').mean()
print(cal.round(3).T.to_string())
m = lgb.LGBMClassifier(**P).fit(X, y)
onx = onnxmltools.convert_lightgbm(m, initial_types=[('x', FloatTensorType([None, len(COLS)]))], zipmap=False, target_opset=15)
open('app/longstay.onnx', 'wb').write(onx.SerializeToString())
s = ort.InferenceSession('app/longstay.onnx'); po = s.run(None, {'x': X.values[:500]})[1][:, 1]
print('onnx max diff', np.abs(po - m.predict_proba(X.iloc[:500])[:, 1]).max())
# counterfactual levers on the 30% riskiest (OOF) profiles
risky = oof >= np.quantile(oof, 0.7); base = m.predict_proba(X[risky])[:, 1]
levers = {'vaccinate': ('vacc_yes', 1), 'deworm': ('deworm_yes', 1), 'sterilise': ('steril_yes', 1), 'photos_to_5': ('photos', 5),
          'add_video': ('videos', 1), 'desc_80_words': ('desc_words', 80), 'give_name': ('has_name', 1)}
out = {}
for k, (c, v) in levers.items():
    Xc = X[risky].copy(); applies = Xc[c] < v; Xc.loc[applies, c] = v
    dlt = (m.predict_proba(Xc)[:, 1] - base)[applies.values]
    out[k] = dict(applies=float(applies.mean()), mean_drop_pp=float(-100 * dlt.mean()) if len(dlt) else 0)
    print(k, 'applies %.0f%%' % (100 * applies.mean()), 'mean long-stay drop %.1f pp' % out[k]['mean_drop_pp'])
json.dump(dict(cols=COLS, kw=KW, levers=out, auc=roc_auc_score(y, oof)), open('app/model_meta.json', 'w'), indent=1)
