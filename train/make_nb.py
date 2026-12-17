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
2. Adoption-speed model (QWK) and a long-stay risk model from the listing form alone (AUC 0.76, calibration).
3. A causal check: model "what-ifs" for photos and descriptions **shrink to almost zero when we compare pets from the same rescuer**. So the app frames tips as experiments, not promises.
4. What Pawpularity photo flags can and cannot tell us.
5. **The app model**: the form plus a description score and a cover photo score, all computed in the browser (AUC 0.78, same-shelter AUC 0.80), with two text leaks closed.
6. **The full model**: what each source of information adds, step by step, up to AUC 0.82 once a large image network reads every photo, and what the platform's own outcome history would add.
7. A stress test of the bot filter, and a simulation of funds raised per 1,000 users.
8. Cost of running the system.

Sections 9 and 10 need the photo embeddings written by the companion notebook, [what the cover photo tells us](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings). Add its output as an input of this notebook. Without it those two sections print a note and the rest still runs. Section 10 also reads the stronger photo features of a second companion notebook, [every photo, six image networks](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks); without them it falls back to the cover-photo features.

Numbers quoted in the text are printed by the cells themselves. The web app ships the model trained with the repository's library versions (AUC 0.777, same-shelter AUC 0.802, 1.86× reach); another version of LightGBM or scikit-learn can move a figure in the third decimal.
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
md("## 4. Long-stay risk model from the listing form\nThis is the first model the app shipped, and the base of the one it runs now (section 9). Monotone constraints make sure the model never says that *adding* photos, a video, words, a name or a health treatment makes a pet wait longer. That keeps the app's advice sensible.")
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
md("""
### The same model, tested carelessly
Section 1 said the folds must be grouped by rescuer. This is how much a random split would flatter the very same model.
""")
code("""
from IPython.display import Markdown
from sklearn.model_selection import StratifiedKFold
random_folds = list(StratifiedKFold(5, shuffle=True, random_state=0).split(X, y_long))
def auc_of(Z, folds, **fit_args):
    p = np.zeros(len(d)); mono = P['monotone_constraints'] + [0] * (Z.shape[1] - len(COLS))
    for tr, va in folds: p[va] = lgb.LGBMClassifier(**{**P, 'monotone_constraints': mono}).fit(Z[tr], y_long[tr], **fit_args).predict_proba(Z[va])[:, 1]
    return roc_auc_score(y_long, p)
who = pd.factorize(groups)[0].astype(np.float32)[:, None]      # the rescuer's identity, as a category
seen = np.mean([np.isin(groups[va], groups[tr]).mean() for tr, va in random_folds])
tests = pd.DataFrame([('Random folds, rescuer identity as an input', auc_of(np.c_[X.values, who], random_folds, categorical_feature=[len(COLS)])),
                      ('Random folds, form inputs only', auc_of(X.values, random_folds)),
                      ('Folds grouped by rescuer, form inputs only', roc_auc_score(y_long, oof))], columns=['How the model is tested', 'AUC'])
display(tests.round(3))
display(Markdown(f"With random folds, {100 * seen:.0f}% of the test listings come from a rescuer that is also in the training part, so the model can learn who posted. "
    f"The same model then looks {tests.AUC[1] - tests.AUC[2]:.2f} better than it will be for a shelter it has never seen, and {tests.AUC[0] - tests.AUC[2]:.2f} better if it is handed the rescuer's identity. "
    "Every other number in this notebook comes from the grouped folds of the last row."))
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
md("## 8. Export the form-only model (ONNX)\nKept as the baseline. The model the app runs today is trained and exported in the next section.")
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
def source(path): return '%%writefile ' + path + '\n' + open('/home/claude/repo/train/' + path).read().rstrip()

md("""
## 9. The app model: the estimate also reads the description and the cover photo
The form-only model knows how long a description is, not what it says, and how many photos there are, not what they show. The app model adds two scores a browser can compute by itself:

- **Description score**: a logistic model on 2,000 words and word pairs of the pet's name and description.
- **Cover photo score**: a logistic model on the MobileNetV3-small embedding of the cover photo, the same 3.7 MB network the photo picker already ships.

Both are *stacked* honestly. Inside each of the 5 rescuer-grouped folds, the scores for the training rows come from a second, inner grouped split, so the gradient boosting model on top never sees a score that knew the pet's own answer. Every training row is used twice, once with its photo score and once with the photo hidden, so the same model works before a shelter has added a photo.

### Two leaks in the text, and how we close them
""")
code("""
low = (d.Name.fillna('') + ' . ' + d.Description).str.lower()
rows = []
for phrase in ['been adopted', 'adopted by', 'rehomed', 'reserved', 'booked']:
    m_ = low.str.contains(r'\\b' + phrase + r'\\b').values
    rows.append((phrase, m_.sum(), d.RescuerID[m_].nunique(), '%.0f%%' % (100 * y_long[m_].mean())))
print('Share of long-stayers overall: %.0f%%' % (100 * y_long.mean()))
pd.DataFrame(rows, columns=['phrase in the listing', 'listings', 'rescuers', 'long-stayers'])
""")
md("""
**Leak 1: the description sometimes tells the ending.** Some rescuers edited the listing after the pet left ("Adopted!", "already rehomed"). Those listings are rarely long-stayers, so a text model learns to read the answer. A shelter writing a new listing can never use that, so these outcome words are removed from every text feature, here and in the browser.

**Leak 2: words only one rescuer uses.** A contact name or a shelter's signature line identifies the rescuer. Grouped folds already stop that from inflating the score, but the final model would still carry those names. A term must be used by at least 20 different rescuers to enter the vocabulary.

The next cells are the training code of the repository, written to files and run as they are.
""")
code(source('listing.py'))
code(source('onnx_to_trees.py'))
code(source('app_model_v2.py'))
code("""
import sys
EMB = os.path.dirname(find('adopt_mobilenet_v3_small.npy', 'emb/adopt_mobilenet_v3_small.npy'))
HAVE_EMB = os.path.exists(os.path.join(EMB, 'adopt_mobilenet_v3_small.npy'))
os.environ.update(ADOPT_CSV=ADOPT, PAW_CSV=PAW, PYTHONWARNINGS='ignore')
if HAVE_EMB:
    !{sys.executable} app_model_v2.py {EMB} app_model app_model/text_scores.json
else:
    print('Photo embeddings not found. Add the output of the photo notebook as an input to run sections 9 and 10.')
""")
code("""
from IPython.display import Markdown
if HAVE_EMB:
    r = json.load(open('app_model/model_meta.json'))['results']; a, b, c = r['form only (version 1)'], r['form + text, photo hidden'], r['form + text + cover photo']
    display(Markdown(f"**Reading this.** The overall AUC moves from {a['auc']:.3f} to {c['auc']:.3f}. The larger gain is inside a shelter, which is the ranking a shelter and its sponsors actually use: "
        f"same-shelter AUC goes from {a['within_auc']:.3f} to {c['within_auc']:.3f}, and with a 20% budget the ranking reaches {c['reach20']:.2f}× more long-stayers than random choice, against {a['reach20']:.2f}× from the form alone. "
        f"With the photo hidden the model still improves on the form (same-shelter AUC {b['within_auc']:.3f}), so a listing without photos is not penalised by a missing input. The model stays calibrated."))
    M = json.load(open('app_model/model_meta.json')); sg = pd.DataFrame(M['subgroups']); weak = sg.sort_values('auc').iloc[0]; gap = (sg.predicted - sg.observed).abs()
    display(sg.assign(observed=(100 * sg.observed).round(1), predicted=(100 * sg.predicted).round(1), auc=sg.auc.round(3)).rename(
        columns={'split': 'Split', 'group': 'Group', 'n': 'Listings', 'observed': 'Waited 100+ days (%)', 'predicted': 'Predicted (%)', 'auc': 'AUC'}).set_index(['Split', 'Group']))
    PHRASE = {'Species': lambda v: v.lower(), 'Age': lambda v: 'pets aged ' + v.lower(), 'Listings by the same rescuer': lambda v: 'rescuers with ' + v.lower() + ' listings',
              'Cover photo': lambda v: 'listings with no cover photo' if v == 'None' else 'listings with a cover photo'}
    called = lambda row: PHRASE[row['split']](row['group'])
    display(Markdown(f"**Where it is weaker.** The same held-out predictions, split by species, age, number of listings of the rescuer and cover photo. The estimate stays close to reality in every group "
        f"(widest gap {100 * gap.max():.1f} points, for {called(sg.loc[gap.idxmax()])}). The ordering is weakest for {called(weak)} (AUC {weak['auc']:.3f}). "
        f"It is a ranking, not a verdict: of the listings placed in the lowest third, {100 * M['thirds'][0]:.0f}% still waited 100+ days, against {100 * M['thirds'][2]:.0f}% in the highest third."))
    D = M['duplicates']
    display(Markdown(f"**The same cover photo on two listings.** Grouped folds keep a rescuer on one side of the split, but the same animal can be posted from two accounts. The embedding the app already computes finds them: "
        f"two covers with a similarity of {D['threshold']:.2f} or more are the same picture (95% of covers have no other cover above {D['nearest_95']:.2f}). {D['listings']} of {D['covers']:,} listings share a cover, "
        f"in {D['pairs']} pairs, and both listings of a pair end the same way in {100 * D['same_outcome']:.0f}% of pairs ({100 * D['same_outcome_by_chance']:.0f}% expected by chance), so these are mostly the same animals or litters. "
        f"{D['listings_two_rescuers']} of those listings were posted by two different rescuers and can sit on both sides of a split. Without them the AUC is {D['auc_without']:.3f}, against {D['auc']:.3f} with every listing: "
        "the published score does not lean on them. In the app the same check points out near-identical shots in the photo picker."))
""")
md("""
The files written to `app_model/` are the ones the web app loads: the trees it scores in plain JavaScript, the description model (53 KB) and the photo head. A browser test in the repository checks that the JavaScript scores match Python.
""")
md("""
## 10. How far can the ranking go? The full model
The app model has to fit in a browser. This section drops that limit to measure what each source of information adds, on the same folds:

1. the 29 form inputs;
2. 35 more things read off the listing (name and description style, fee per animal, health summary...);
3. a **shelter profile** built without outcomes: what this rescuer usually posts, and how this pet compares with the rescuer's other listings;
4. **text** scores from words, word pairs and character pieces, for three questions (100+ days, within a week, more than a month);
5. **photo** scores for the same three questions from CLIP ViT-L features of the cover photo and of all the listing's photos, a second network (Swin-L), and the Pawpularity appeal of the cover. These features come from the companion notebook [every photo, six image networks](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks). CLIP can read, so that notebook also tests that it is not reading words such as "ADOPTED" written on the photos;
6. two boosted models (LightGBM and CatBoost) with their ranks averaged.

It then repeats the first and last step on two more ways of splitting the rescuers, and ends with a scenario: what if the platform also knew how each rescuer's *other* listings ended?
""")
code(source('full_model.py'))
code("""
# Photo features for the full model: the two best views of the companion notebook (cover + mean of all photos), if its output is attached.
VIEWS = [find(v, '') for v in ('clipl_both.npy', 'swinl_both.npy')]; RV = find('results_views.json', '')
if HAVE_EMB:
    if all(VIEWS):
        os.environ.update(PHOTO_VIEWS=','.join(VIEWS), PHOTO_C=str(json.load(open(RV))['stack']['clipl']['C']) if RV else '0.0003')
        print('Photo features: CLIP ViT-L and Swin-L, cover photo and mean of all photos.')
    else:
        print('Output of the "every photo" notebook not attached: using the ConvNeXt-tiny cover features. The full model then reaches AUC 0.800, not 0.819.')
    !{sys.executable} full_model.py {EMB} ladder.json
""")
code("""
if HAVE_EMB:
    L = json.load(open('ladder.json')); lad = pd.DataFrame(L['ladder'])
    fig, ax = plt.subplots(figsize=(7.5, 3.6)); yy = np.arange(len(lad))[::-1]
    for col, name, c in [('auc', 'AUC, all listings', '#257de0'), ('within_auc', 'AUC inside the same shelter', '#f47230')]:
        ax.plot(lad[col], yy, 'o-', color=c, lw=2, ms=7, label=name)
        ax.annotate('%.3f' % lad[col][0], (lad[col][0], yy[0]), textcoords='offset points', xytext=(0, 9), ha='center', fontsize=9, color='#191919')
        ax.annotate('%.3f' % lad[col].iloc[-1], (lad[col].iloc[-1], yy[-1]), textcoords='offset points', xytext=(-9, -4), ha='right', fontsize=9, color='#191919')
    ax.set_yticks(yy); ax.set_yticklabels([s.split(':')[0] for s in lad.step]); ax.set_xlabel('rescuer-grouped cross-validation'); ax.set_ylim(-0.6, len(lad) - 0.3)
    ax.grid(axis='x', color='#e5e5e5'); ax.set_axisbelow(True); [ax.spines[k].set_visible(False) for k in ('top', 'right', 'left')]; ax.tick_params(left=False)
    ax.legend(frameon=False, loc='lower left', bbox_to_anchor=(-0.01, 1.0), ncol=2); ax.set_title('What each source of information adds', loc='left', pad=30); plt.show()
    summ = pd.DataFrame({k: {m: '%.3f (%.3f to %.3f)' % (v[m]['mean'], v[m]['min'], v[m]['max']) for m in v} for k, v in L['summary'].items()}).T
    display(summ.rename(columns={'auc': 'AUC', 'within_auc': 'same-shelter AUC', 'reach20': 'reach with 20% budget'}))
    display(pd.DataFrame({k: {'AUC': round(v['auc'], 3), 'same-shelter AUC': round(v['within_auc'], 3), **{'AUC with ' + a + ' known outcomes': round(np.mean([r['by_known_outcomes'][a]['auc'] for r in v['runs']]), 3) for a in ['none', '1 to 4', '5 or more']}}
                          for k, v in L['history'].items()}).T)
""")
code("""
if HAVE_EMB:
    al = L['alone']; ph = [k for k in al if 'photo' in k][0]; form = L['ladder'][0]; s3 = list(L['summary'].values()); hist = sorted(v['auc'] for v in L['history'].values())
    display(Markdown(f'''**Reading this.**
- **Photos are the largest single step.** Alone, with no form data at all, they rank the animals of a shelter better than the whole form does (same-shelter AUC {al[ph]['within_auc']:.3f} against {form['within_auc']:.3f}).
- **Text** barely moves the overall AUC but clearly improves the ranking inside a shelter. More hand-made listing features add almost nothing.
- **The gain is stable.** Split three different ways, the full model averages AUC {s3[-1]['auc']['mean']:.3f} ({s3[-1]['auc']['min']:.3f} to {s3[-1]['auc']['max']:.3f}) against {s3[0]['auc']['mean']:.3f} for the form-only model, and reaches {s3[-1]['reach20']['mean']:.2f}× more long-stayers than random choice with a 20% budget.
- **History is the next step for the overall ranking, and only the platform has it.** The data has no dates, so the past cannot be rebuilt. Instead each rescuer's listings are split at random in two halves and a pet sees only how the *other* half ended. That gives AUC {hist[1]:.2f} using every listing of the other half and {hist[0]:.2f} leaving out likely litter-mates and batch posts, which were probably listed and adopted together. The truth for a real, dated history lies somewhere in that range, so we report it as a scenario and not as a result. It does not help to rank animals *inside* one shelter, because they all share the same history.'''))
""")
md("""
With the ConvNeXt-tiny cover photo alone, an earlier version of this notebook reached AUC 0.800 and same-shelter AUC 0.827 for the full model. Reading every photo with a network trained on far more images is what moves it further.

The public demo runs the app model. PetFinder.my could run the full model, with history, on its own servers and feed the same ranking to the same screens.
""")
def script(path, call):
    src = open('/home/claude/repo/train/' + path).read()
    return src[:src.index("if __name__ == '__main__':")].strip() + '\n\n' + call

md("""
## 11. Paw Quest bot filter: a stress test, including where it fails
Community rewards and a sponsor's matching pool attract scripts. No public click logs exist for PetFinder.my, so we do **not** claim real-world accuracy. We simulate honest and scripted sessions from stated assumptions, train a small logistic model on three bot families, and test it on two families it never saw. The same weights run in the browser.
""")
code(script('botfilter.py', "main('botfilter.json')"))
md("""
**Reading this.** The behaviour check stops cheap scripts and almost never pauses an honest user, but a careful attacker passes it. So the money is protected by design rather than by detection alone: a cap of 5 counted actions per device per day, and the matching pool pays only for **verified** actions (a friend opened the shared link, or the shelter confirmed the volunteer). In the scenario above these layers cut the share of the pool reaching bots from 84% to under 1%. Thresholds must be recalibrated on real, labelled logs before launch.
""")
md("""
## 12. Funds raised per 1,000 monthly users
Fur Boost has no users yet, so this is a simulation over stated ranges, not a measurement. Donor conversion comes from the M+R Benchmarks study (1.6% of nonprofit website visitors donate); gift sizes are the app's three buttons; the payment fee is RM 1 per FPX transfer; a sponsor's matching pool pays RM 2 per verified action, capped at RM 300.
""")
code("json.dump({'within': {'20': [h.model.sum() / h.long.sum(), h['random'].sum() / h.long.sum()]}, 'within_base_rate': h.long.sum() / big.sum()}, open('impact.json', 'w'))\n" + script('funnel.py', "main('impact.json', 'funnel.json')"))
md("""
Each list is the 5th percentile, the median and the 95th percentile. The median month sends about **RM 490 per 1,000 users** to shelters (RM 260 to RM 810), payment fees take about 5% of gifts, and the running cost is zero. Because boosts go to the animals the model ranks highest, the same money reaches about 1.7× more true long-stayers than untargeted giving with the form-only model, and close to 1.9× with the app model of section 9.
""")
md("""
## 13. Cost
| Item | Cost |
|---|---|
| Hosting (GitHub Pages, static) | $0 |
| Inference (runs on the visitor's device: risk and description models in plain JavaScript, 0.4 MB first visit; the photo model and its runtime, 15 MB, load on first use and are cached) | $0 |
| Retraining (this notebook on a free Kaggle CPU, plus the two photo notebooks on a free Kaggle GPU) | $0 on Kaggle |
| Payments in the demo | simulated |

## Summary
- Long-stay risk with rescuer-grouped CV: AUC 0.76 from the form alone, 0.78 for the app model that also reads the description and the cover photo, 0.82 for the full offline model that reads every photo. Calibrated, and the gain is larger where it matters: ranking animals inside one shelter (0.74, 0.80 and 0.86).
- Two text leaks closed (words that give away the outcome, and terms only a few rescuers use) and one photo leak ruled out: the image network is not reading words written on the photos.
- Honest causal check: listing edits help far less than naive models suggest, so the product measures instead of promising.
- Targeting: with the same budget, the app model reaches close to 1.9× more long-stayers inside a shelter than random choice (about 1.7× from the form alone), and the full model about 2×.
- Safeguards and economics are tested, not asserted: the bot filter's failures are reported, and funds per 1,000 users come with a range.
- Everything runs in the browser at zero cost. Code: [github.com/davidvivo-ia/fur-boost](https://github.com/davidvivo-ia/fur-boost).
""")
nb = nbf.v4.new_notebook(); nb.cells = C
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
nbf.write(nb, '/home/claude/repo/notebook/fur-boost-analysis.ipynb')
