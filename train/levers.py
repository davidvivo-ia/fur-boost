"""Which changeable parts of a listing go with a shorter wait?

Run from the data folder: python train/levers.py docs/model/levers.json [oof.npy]
Inside the same rescuer and with the animal's own traits held fixed, long stay (100+ days) on the things a rescuer or a
sponsor can change: fee, vaccination, deworming, sterilisation, group listing, name, photos, video, words. Points and
rescuer-clustered standard errors. The optional file holds out-of-fold risk scores (OOF_OUT of app_model_v2.py) and adds
the fee comparison in each half of the risk.
"""
import json, sys
import numpy as np, pandas as pd
d = pd.read_csv('data/adopt_train.csv'); y = (d.AdoptionSpeed == 4).astype(float)
L = pd.DataFrame({'y': y, 'r': d.RescuerID})
# things a rescuer or a sponsor can change
L['free'] = (d.Fee == 0) * 1.0
L['vacc'] = (d.Vaccinated == 1) * 1.0; L['vacc_unsure'] = (d.Vaccinated == 3) * 1.0
L['deworm'] = (d.Dewormed == 1) * 1.0; L['deworm_unsure'] = (d.Dewormed == 3) * 1.0
L['steril'] = (d.Sterilized == 1) * 1.0; L['steril_unsure'] = (d.Sterilized == 3) * 1.0
L['group'] = (d.Quantity > 1) * 1.0
L['named'] = (~d.Name.fillna('').str.strip().str.lower().isin(['', 'no name', 'no name yet', 'unnamed', 'none'])) * 1.0
L['lphotos'] = np.log1p(d.PhotoAmt); L['video'] = (d.VideoAmt > 0) * 1.0
L['lwords'] = np.log1p(d.Description.fillna('').str.split().str.len())
LEV = ['free', 'vacc', 'vacc_unsure', 'deworm', 'deworm_unsure', 'steril', 'steril_unsure', 'group', 'named', 'lphotos', 'video', 'lwords']
# the animal itself
L['lage'] = np.log1p(d.Age); L['dog'] = (d.Type == 1) * 1.0; L['mixed'] = (d.Breed1 == 307) * 1.0; L['male'] = (d.Gender == 1) * 1.0
L['black'] = (d.Color1 == 1) * 1.0; L['healthy'] = (d.Health == 1) * 1.0
for v in (1, 2, 3): L[f'size{v}'] = (d.MaturitySize == v) * 1.0
for v in (1, 2): L[f'fur{v}'] = (d.FurLength == v) * 1.0
ANI = ['lage', 'dog', 'mixed', 'male', 'black', 'healthy', 'size1', 'size2', 'size3', 'fur1', 'fur2']
def fe(L, cols):
    s = L.dropna(subset=cols); s = s[s.groupby('r').y.transform('count') >= 2]
    X = (s[cols] - s.groupby('r')[cols].transform('mean')).values; yd = (s.y - s.groupby('r').y.transform('mean')).values
    b, *_ = np.linalg.lstsq(X, yd, rcond=None); res = yd - X @ b; br = np.linalg.pinv(X.T @ X); meat = np.zeros((len(cols),) * 2)
    for idx in s.groupby('r').indices.values(): u = X[idx].T @ res[idx]; meat += np.outer(u, u)
    se = np.sqrt(np.diag(br @ meat @ br)); return b, se, len(s), s.r.nunique()
b, se, n, nr = fe(L, LEV + ANI); print('listings', n, 'rescuers', nr)
OUT = {'listings': n, 'rescuers': nr, 'levers': {c: {'points': round(100 * bb, 2), 'se': round(100 * ss, 2)} for c, bb, ss in zip(LEV, b, se)}, 'rescuers_with_both': {}}
for c, bb, ss in zip(LEV + ANI, b, se): print(f'{c:14s} {100*bb:+6.1f} ({100*ss:.1f})  t={bb/ss:+.1f}')
# does each lever vary inside rescuers?
for c in ['free', 'vacc', 'deworm', 'steril', 'group', 'named', 'video']:
    v = L.groupby('r')[c].agg(['mean', 'count']); both = v[(v['mean'] > 0) & (v['mean'] < 1)]
    print(c, 'rescuers with both', len(both), 'listings', int(both['count'].sum()))
    OUT['rescuers_with_both'][c] = len(both)
# young animals only (vaccination and deworming are scheduled by age)
for name, m in (('under 4 months', d.Age < 4), ('4 months and over', d.Age >= 4)):
    b, se, n, nr = fe(L[m], LEV + ANI); print(name, n, ' '.join(f'{c} {100*bb:+.1f}({100*ss:.1f})' for c, bb, ss in zip(LEV, b, se) if c in ('free', 'vacc', 'deworm', 'steril', 'group', 'named')))
print('--- fee')
paid = d.Fee > 0; print('paid share', round(paid.mean(), 3), 'n', int(paid.sum()), 'fee quantiles', d.Fee[paid].quantile([.25, .5, .75, .9]).tolist(), 'long stay paid/free', round(y[paid].mean(), 3), round(y[~paid].mean(), 3))
L['fee100'] = d.Fee / 100; L['lfee'] = np.log1p(d.Fee)
for cols in (['free', 'fee100'], ['lfee']):
    b, se, n, nr = fe(L, cols + [c for c in LEV if c != 'free'] + ANI); print(cols, [f'{100*bb:+.1f}({100*ss:.1f})' for bb, ss in zip(b[:len(cols)], se[:len(cols)])])
for lo, hi in ((0, 0), (1, 50), (51, 150), (151, 5000)):
    m = (d.Fee >= lo) & (d.Fee <= hi); print('fee', lo, hi, 'n', int(m.sum()), 'long stay', round(y[m].mean(), 3))
L['b1'] = ((d.Fee > 0) & (d.Fee <= 50)) * 1.0; L['b2'] = ((d.Fee > 50) & (d.Fee <= 150)) * 1.0; L['b3'] = (d.Fee > 150) * 1.0
b, se, n, nr = fe(L, ['b1', 'b2', 'b3'] + [c for c in LEV if c != 'free'] + ANI); print('paid bands vs free', [f'{100*bb:+.1f}({100*ss:.1f})' for bb, ss in zip(b[:3], se[:3])])
OUT['fee'] = {'paid_share': round(float(paid.mean()), 4), 'paid_listings': int(paid.sum()), 'median_fee_rm': float(d.Fee[paid].median()),
              'paid_bands_vs_free': {k: {'points': round(100 * bb, 2), 'se': round(100 * ss, 2)} for k, bb, ss in zip(('up_to_50', '51_to_150', 'over_150'), b[:3], se[:3])}, 'halves': {}}
if len(sys.argv) > 2:
    oof = np.load(sys.argv[2]); p = oof[:, 1] if oof.shape[1] > 1 else oof[:, 0]   # second column: model without the rescuer count
    L['p'] = p; hi = p > np.nanmedian(p)
    for name, m in (('lower-risk half', ~hi), ('higher-risk half', hi)):
        b, se, n, nr = fe(L[m], ['free'] + [c for c in LEV if c != 'free'] + ANI); print(name, n, f'free {100*b[0]:+.1f} ({100*se[0]:.1f})', 'paid share', round(paid[m].mean(), 3)); OUT['fee']['halves'][name] = {'points': round(100 * b[0], 2), 'se': round(100 * se[0], 2), 'listings': n}
# pure breed / dogs carry most fees?
print(pd.crosstab(d.Type, paid, normalize='index').round(3).to_dict())
# placebo: does 'free' go with the animal's fixed traits inside a rescuer? (selection check)
for c in ('lage', 'mixed', 'dog'):
    s = L[L.groupby('r').y.transform('count') >= 2]; x = s.free - s.groupby('r').free.transform('mean'); z = s[c] - s.groupby('r')[c].transform('mean'); print('free vs', c, 'within-rescuer corr', round(np.corrcoef(x, z)[0, 1], 3))
json.dump(OUT, open(sys.argv[1], 'w'), indent=1); print('wrote', sys.argv[1])
