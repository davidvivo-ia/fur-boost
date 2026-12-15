import nbformat as nbf
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))
md("""
# Fur Boost: finding the pets who will wait longest, and what actually helps

This notebook is the end-to-end data science behind **[Fur Boost](https://davidvivo-ia.github.io/fur-boost/)**, a free, in-browser tool for PetFinder.my shelters, sponsors and volunteers.

**Question.** Which listings are likely to still be waiting after 100 days (`AdoptionSpeed = 4`), and which edits to a listing really help?

**What you'll find here**
1. Leakage-safe validation: folds grouped by rescuer, so no shelter is in train and test at once.
2. Adoption-speed model (QWK) and a long-stay risk model (AUC, calibration).
3. A browser-ready model: only inputs a shelter can type, monotone in the levers a shelter controls, exported to ONNX (437 KB).
4. A causal check: model "what-ifs" for photos and descriptions **shrink to almost zero when we compare pets from the same rescuer**. So the app frames tips as experiments, not promises.
5. What Pawpularity photo flags can and cannot tell us.
6. A stress test of the bot filter, and a simulation of funds raised per 1,000 users.
7. Cost of running the system.
""")
code("""
import glob, os, json, re, warnings
import numpy as np, pandas as pd, matplotlib.pyplot as plt
import lightgbm as lgb
from scipy.optimize import minimize
from sklearn.model_selection import GroupKFold, KFold
from sklearn.metrics import cohen_kappa_score, roc_auc_score, brier_score_loss, r2_score
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
warnings.filterwarnings('ignore')

def find(pattern, local):
    hits = sorted(glob.glob('/kaggle/input/**/' + pattern, recursive=True))
    return hits[0] if hits else local
ADOPT = find('petfinder-adoption-prediction/train/train.csv', 'data/adopt_train.csv')
PAW = find('petfinder-pawpularity-score/train.csv', 'data/paw_train.csv')
d = pd.read_csv(ADOPT); d['Description'] = d['Description'].fillna('')
paw = pd.read_csv(PAW)
print(ADOPT, d.shape, '|', PAW, paw.shape)
d.AdoptionSpeed.value_counts().sort_index()
""")
md("""
## 1. Why validation must be grouped by rescuer
One rescuer can post hundreds of listings. If the same rescuer appears in train and test, a model learns *who* posted rather than *what* helps, and the score looks better than it will be for a new shelter.
""")
code("""
rc = d.groupby('RescuerID').size()
print('rescuers:', len(rc), '| median listings per rescuer:', rc.median(), '| largest:', rc.max())
print('share of listings from the 10 biggest rescuers: %.1f%%' % (100 * rc.nlargest(10).sum() / len(d)))
y_speed = d.AdoptionSpeed.values
y_long = (y_speed == 4).astype(int)
groups = d.RescuerID.values
print('long-stay base rate: %.3f' % y_long.mean())
""")
md("## 2. Features\nOnly fields a shelter types into a listing form, plus simple text signals. `rescuer_listings` is the number of listings the shelter has posted, which a shelter always knows.")
code("""
KW = {'kw_vacc': r'vaccin|jab', 'kw_train': r'toilet|litter|potty|trained', 'kw_play': r'playful|active|cheerful',
      'kw_gentle': r'gentle|friendly|loving|manja|affection', 'kw_urgent': r'urgent|asap|pls|please', 'kw_kids': r'kid|child'}
COLS = ['Type','Age','Breed1','Breed2','Gender','Color1','Color2','Color3','MaturitySize','FurLength','Health','Quantity','Fee','State',
        'vacc_yes','deworm_yes','steril_yes','photos','videos','desc_words','has_name','pure_breed','rescuer_listings'] + list(KW)
def feats(d):
    X = d[COLS[:14]].copy()
    X['vacc_yes'] = (d.Vaccinated == 1).astype(int); X['deworm_yes'] = (d.Dewormed == 1).astype(int); X['steril_yes'] = (d.Sterilized == 1).astype(int)
    X['photos'] = d.PhotoAmt; X['videos'] = d.VideoAmt
    X['desc_words'] = d.Description.str.split().str.len().fillna(0); X['has_name'] = d.Name.notna().astype(int)
    X['pure_breed'] = ((d.Breed2 == 0) & (d.Breed1 != 307)).astype(int)
    X['rescuer_listings'] = d.groupby('RescuerID').PetID.transform('count')
    low = d.Description.str.lower()
    for k, p in KW.items(): X[k] = low.str.contains(p).astype(int)
    return X[COLS].astype(np.float32)
X = feats(d); X.describe().T[['mean','min','max']].head(12)
""")
md("## 3. Adoption speed (5 classes, quadratic weighted kappa)\nLightGBM regression on form fields plus TF-IDF→SVD text components fitted inside each fold, then class thresholds tuned for QWK.")
code("""
gkf = GroupKFold(n_splits=5)
oof_reg = np.zeros(len(d))
for tr, va in gkf.split(X, y_speed, groups):
    tf = TfidfVectorizer(min_df=3, max_features=20000, ngram_range=(1, 2), sublinear_tf=True)
    T = tf.fit_transform(d.Description.iloc[tr]); V = tf.transform(d.Description.iloc[va])
    svd = TruncatedSVD(32, random_state=0).fit(T)
    Xtr = np.hstack([X.iloc[tr].values, svd.transform(T)]); Xva = np.hstack([X.iloc[va].values, svd.transform(V)])
    m = lgb.LGBMRegressor(n_estimators=600, learning_rate=0.03, num_leaves=31, min_child_samples=30,
                          subsample=0.8, subsample_freq=1, colsample_bytree=0.7, verbose=-1).fit(Xtr, y_speed[tr])
    oof_reg[va] = m.predict(Xva)
neg = lambda t: -cohen_kappa_score(y_speed, np.digitize(oof_reg, np.sort(t)), weights='quadratic')
t0 = np.percentile(oof_reg, np.cumsum(np.bincount(y_speed))[:-1] / len(y_speed) * 100)
t = np.sort(minimize(neg, t0, method='Nelder-Mead').x)
print('QWK, rescuer-grouped CV: %.3f' % -neg(t))
""")
md("## 4. Long-stay risk model for the app\nMonotone constraints make sure the model never says that *adding* photos, a video, words, a name or a health treatment makes a pet wait longer. That keeps the app's advice sensible.")
code("""
MONO = {'vacc_yes': -1, 'deworm_yes': -1, 'steril_yes': -1, 'photos': -1, 'videos': -1, 'desc_words': -1, 'has_name': -1}
P = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1,
         colsample_bytree=0.7, monotone_constraints=[MONO.get(c, 0) for c in COLS], monotone_constraints_method='advanced', verbose=-1)
oof = np.zeros(len(d))
for tr, va in gkf.split(X, y_long, groups):
    oof[va] = lgb.LGBMClassifier(**P).fit(X.iloc[tr], y_long[tr]).predict_proba(X.iloc[va])[:, 1]
print('AUC %.3f | Brier %.4f (constant base rate: %.4f)' % (roc_auc_score(y_long, oof), brier_score_loss(y_long, oof),
      brier_score_loss(y_long, np.full(len(d), y_long.mean()))))
top = oof >= np.quantile(oof, 0.9)
print('Top 10%% flagged: %.0f%% really wait 100+ days (base %.0f%%)' % (100 * y_long[top].mean(), 100 * y_long.mean()))
for tp, name in [(1, 'dogs'), (2, 'cats')]:
    m_ = d.Type.values == tp; print(name, 'AUC %.3f' % roc_auc_score(y_long[m_], oof[m_]))
cal = pd.DataFrame({'pred': oof, 'obs': y_long, 'bin': pd.qcut(oof, 10, labels=False)}).groupby('bin').mean()
plt.figure(figsize=(4.5, 4.5)); plt.plot([0, .8], [0, .8], color='#bbb', lw=1)
plt.plot(cal.pred, cal.obs, 'o-', color='#e8743b'); plt.xlabel('predicted long-stay probability'); plt.ylabel('observed rate')
plt.title('Calibration by decile (out of fold)'); plt.show()
""")
md("## 5. Do the levers really work? A within-rescuer check\nThe model says more photos and longer descriptions cut the risk. But good rescuers do everything well. Comparing pets **from the same rescuer, same species and same age band** removes most of that confounding.")
code("""
m_all = lgb.LGBMClassifier(**P).fit(X, y_long)
risky = oof >= np.quantile(oof, 0.7); base = m_all.predict_proba(X[risky])[:, 1]
rows = []
d['age_band'] = pd.cut(d.Age, [-1, 3, 12, 1000]).astype(str)
d['cell'] = d.RescuerID + '_' + d.Type.astype(str) + '_' + d.age_band
d['long'] = y_long; d['words'] = X.desc_words.values
for name, col, v, treat in [('5+ photos', 'photos', 5, d.PhotoAmt >= 5), ('80+ words', 'desc_words', 80, d.words >= 80), ('a video', 'videos', 1, d.VideoAmt > 0)]:
    Xc = X[risky].copy(); Xc[col] = np.maximum(Xc[col], v)
    model_effect = 100 * (m_all.predict_proba(Xc)[:, 1] - base).mean()
    raw = 100 * (d.long[treat].mean() - d.long[~treat].mean())
    s = d.assign(t=treat.astype(int)).groupby(['cell', 't']).long.agg(['mean', 'count']).unstack().dropna()
    w = np.minimum(s[('count', 0)], s[('count', 1)])
    within = 100 * ((s[('mean', 1)] - s[('mean', 0)]) * w).sum() / w.sum()
    rows.append([name, round(model_effect, 1), round(raw, 1), round(within, 1), len(s)])
eff = pd.DataFrame(rows, columns=['edit', 'model what-if (pp)', 'raw gap (pp)', 'within same rescuer (pp)', 'matched cells'])
eff
""")
md("""
**Reading this table.** The raw gaps and the model's what-ifs are large, but inside the same rescuer they almost disappear. Photos and long descriptions are mostly a *signal of a good rescuer*, not proven causes.

**Product decision.** Fur Boost uses the model for what it is good at: **ranking** which pets need help (Sponsor a Long-Stayer). Profile Doctor shows edits as "things to try" and gives shelters a simple A/B plan (alternate listings with and without the edit) to measure the real effect on their own animals.
""")

md("""
## 6. Impact: who gets reached with a limited boost budget?
A shelter can only give extra help (a photo session, a featured slot, a vet check) to a few animals. We compare three ways of picking them, using out-of-fold predictions only.
The strictest test is **inside each shelter**: among a shelter's own animals, how many true long-stayers does a 20% budget reach?
""")
code("""
rng = np.random.default_rng(0)
policies = {'Fur Boost model': oof, 'oldest first': d.Age.values + rng.random(len(d)) * 1e-3, 'fewest photos first': -d.PhotoAmt.values + rng.random(len(d)) * 1e-3}
fr = np.arange(0, 101) / 100
plt.figure(figsize=(5.5, 4.5))
for k, s in policies.items():
    o = np.argsort(-s); c = np.concatenate([[0], np.cumsum(y_long[o])]) / y_long.sum()
    g_ = [c[int(round(f * len(d)))] for f in fr]; plt.plot(fr * 100, np.array(g_) * 100, label=k)
    print('%-20s reaches %.0f%% of long-stayers with a 20%% budget' % (k, 100 * g_[20]))
plt.plot([0, 100], [0, 100], '--', color='#999', label='random'); plt.xlabel('% of animals boosted'); plt.ylabel('% of true long-stayers reached'); plt.legend(); plt.title('Targeting gain (all listings)'); plt.show()
big = X.rescuer_listings.values >= 10
df_ = pd.DataFrame({'r': groups[big], 'p': oof[big], 'y': y_long[big]})
def hit(grp):
    k = max(1, int(round(0.2 * len(grp)))); return pd.Series({'model': grp.nlargest(k, 'p').y.sum(), 'random': k * grp.y.mean(), 'long': grp.y.sum()})
h = df_.groupby('r').apply(hit)
print('Inside the same shelter (%d shelters with 10+ listings, %d pets): model reaches %.0f long-stayers, random %.0f, of %.0f. Lift %.2fx' % (len(h), big.sum(), h.model.sum(), h['random'].sum(), h.long.sum(), h.model.sum() / h['random'].sum()))
""")
md("With the same money, ranking by the model reaches about **1.7× more long-stayers inside a shelter** (2.1× across all listings) than picking at random, and clearly more than simple rules such as oldest first. The app's Impact tab turns this measured curve into adoptions and cost under assumptions each shelter can edit.")
md("## 7. What Pawpularity photo flags tell us\nThe 12 composition flags (eyes, face, blur...) are cheap to collect. Can they predict a photo's Pawpularity?")
code("""
flags = [c for c in paw.columns if c not in ('Id', 'Pawpularity')]
oofp = np.zeros(len(paw))
for tr, va in KFold(5, shuffle=True, random_state=0).split(paw):
    oofp[va] = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=7, verbose=-1).fit(paw[flags].iloc[tr], paw.Pawpularity.iloc[tr]).predict(paw[flags].iloc[va])
print('R2 from flags alone: %.3f' % r2_score(paw.Pawpularity, oofp))
eff_flags = pd.Series({f: paw.Pawpularity[paw[f] == 1].mean() - paw.Pawpularity[paw[f] == 0].mean() for f in flags}).sort_values()
eff_flags.plot.barh(color='#e8743b', figsize=(5, 4), title='Pawpularity difference when flag is present'); plt.show()
""")
md("Flags explain almost none of the variance, so Fur Boost does **not** sell photo-checklist advice. What is in the photo needs an image model: the companion notebook, [what the cover photo tells us](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings), shows that a small vision model's appeal score for the cover photo goes with about 4 points lower long-stay risk inside the same rescuer, while photo count adds nothing. That model powers the app's cover photo picker.")
md("## 8. Export the browser model (ONNX)")
code("""
try:
    import onnxmltools, onnxruntime as ort
    from onnxmltools.convert.common.data_types import FloatTensorType
    onx = onnxmltools.convert_lightgbm(m_all, initial_types=[('x', FloatTensorType([None, len(COLS)]))], zipmap=False, target_opset=15)
    open('longstay.onnx', 'wb').write(onx.SerializeToString())
    s = ort.InferenceSession('longstay.onnx')
    diff = np.abs(s.run(None, {'x': X.values[:500]})[1][:, 1] - m_all.predict_proba(X.iloc[:500])[:, 1]).max()
    print('ONNX size %.0f KB, max difference vs LightGBM %.1e' % (os.path.getsize('longstay.onnx') / 1024, diff))
except ImportError:
    print('pip install onnxmltools onnxruntime to export the model')
json.dump(dict(cols=COLS, kw=KW, auc=float(roc_auc_score(y_long, oof))), open('model_meta.json', 'w'))
""")
def script(path, call):
    src = open('/home/claude/repo/train/' + path).read()
    return src[:src.index("if __name__ == '__main__':")].strip() + '\n\n' + call

md("""
## 9. Paw Quest bot filter: a stress test, including where it fails
Community rewards and a sponsor's matching pool attract scripts. No public click logs exist for PetFinder.my, so we do **not** claim real-world accuracy. We simulate honest and scripted sessions from stated assumptions, train a small logistic model on three bot families, and test it on two families it never saw. The same weights run in the browser.
""")
code(script('botfilter.py', "main('botfilter.json')"))
md("""
**Reading this.** The behaviour check stops cheap scripts and almost never pauses an honest user, but a careful attacker passes it. So the money is protected by design rather than by detection alone: a cap of 5 counted actions per device per day, and the matching pool pays only for **verified** actions (a friend opened the shared link, or the shelter confirmed the volunteer). In the scenario above these layers cut the share of the pool reaching bots from 84% to under 1%. Thresholds must be recalibrated on real, labelled logs before launch.
""")
md("""
## 10. Funds raised per 1,000 monthly users
Fur Boost has no users yet, so this is a simulation over stated ranges, not a measurement. Donor conversion comes from the M+R Benchmarks study (1.6% of nonprofit website visitors donate); gift sizes are the app's three buttons; the payment fee is RM 1 per FPX transfer; a sponsor's matching pool pays RM 2 per verified action, capped at RM 300.
""")
code("json.dump({'within': {'20': [h.model.sum() / h.long.sum(), h['random'].sum() / h.long.sum()]}, 'within_base_rate': h.long.sum() / big.sum()}, open('impact.json', 'w'))\n" + script('funnel.py', "main('impact.json', 'funnel.json')"))
md("""
Each list is the 5th percentile, the median and the 95th percentile. The median month sends about **RM 490 per 1,000 users** to shelters (RM 260 to RM 810), payment fees take about 5% of gifts, and the running cost is zero. Because boosts go to the animals the model ranks highest, the same money reaches about 1.7× more true long-stayers than untargeted giving.
""")
md("""
## 11. Cost
| Item | Cost |
|---|---|
| Hosting (GitHub Pages, static) | $0 |
| Inference (runs on the visitor's device, ~437 KB model + 11 MB runtime, cached) | $0 |
| Retraining (this notebook, free Kaggle CPU, 4 to 10 minutes in our runs) | $0 on Kaggle |
| Payments in the demo | simulated |

## Summary
- Long-stay risk: AUC ≈ 0.76 with rescuer-grouped CV, well calibrated, top-decile precision about 2.3× the base rate.
- Honest causal check: listing edits help far less than naive models suggest, so the product measures instead of promising.
- Targeting: with the same budget, the ranking reaches 1.7× more long-stayers inside a shelter than random choice.
- Safeguards and economics are tested, not asserted: the bot filter's failures are reported, and funds per 1,000 users come with a range.
- Everything runs in the browser at zero cost. Code: [github.com/davidvivo-ia/fur-boost](https://github.com/davidvivo-ia/fur-boost).
""")
nb = nbf.v4.new_notebook(); nb.cells = C
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
nbf.write(nb, '/home/claude/repo/notebook/fur-boost-analysis.ipynb')
