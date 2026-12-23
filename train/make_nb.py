"""Builds notebook/fur-boost-analysis.ipynb, the main public Kaggle notebook.

Usage:  python train/make_nb.py

The notebook embeds the repository's training scripts as cells (source() writes a script to a file with %%writefile, script()
pastes a script without its __main__ block) and tells the story in the README's order: who will wait, what is worth paying for,
attacks on our own number, where RM 1,000 lands, cost per 1,000 users.

Three kinds of numbers, kept apart:
  - computed by the notebook: printed by its cells, and the sentences that read them are built by the cells from what they printed;
  - computed elsewhere (the cover swap needs a GPU, the audit 20 minutes and the photo views): stored() pastes the JSON file of
    docs/model/ into a cell that says where the numbers come from and how to reproduce them;
  - quoted in fixed markdown: taken below from the JSON files of docs/model/ when the notebook is generated, never typed by hand.
"""
import json, math, os, pprint
import nbformat as nbf

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))
J = lambda name: json.load(open(f'{REPO}/docs/model/{name}.json'))


def source(path): return '%%writefile ' + path + '\n' + open(f'{REPO}/train/{path}').read().rstrip()


def script(path, call):
    src = open(f'{REPO}/train/{path}').read()
    return src[:src.index("if __name__ == '__main__':")].strip() + '\n\n' + call


def stored(var, name, why, how):
    """A cell that holds docs/model/<name>.json as a Python literal, labelled as not computed in the notebook."""
    return (f"# NOT COMPUTED IN THIS NOTEBOOK. {why}\n# The numbers below are copied from docs/model/{name}.json of the repository, as it was when this notebook was generated.\n"
            f"# To reproduce them: {how}\n{var} = " + pprint.pformat(J(name), width=150, sort_dicts=False, compact=True))


# ---- figures quoted in fixed markdown, read from the files the repository's scripts wrote
META, LAD, AUD, CS, TW, BOT = J('model_meta'), J('ladder'), J('audit'), J('cover_swap'), J('twins'), J('botfilter')
R_FORM, R_HID, R_APP = (META['results'][k] for k in ('form only (version 1)', 'form + text, photo hidden', 'form + text + cover photo'))
FULL = LAD['ladder'][-1]; HIST = sorted(v['auc'] for v in LAD['history'].values())
pval = lambda v: math.erfc(abs(v['points'] / v['se']) / math.sqrt(2))           # two-sided, normal approximation
CMS = CS['long_stay_score']['three_plus']['cover_minus_second']
BACKBONE_MB = os.path.getsize(f'{REPO}/docs/model/photo_backbone.onnx') / 1e6
LEAK = list(BOT['pool_leak'].values())
FULL_KEY = 'full model: slower LightGBM + CatBoost, ranks averaged'
TW_PUB = list(TW['runs'].values())[0]
AUD_AUC = {k: r['rungs'][FULL_KEY]['auc'] for k, r in AUD['runs'].items()}

md(f"""
# Fur Boost: who will wait longest, and what is worth paying for

This notebook is the data work behind **[Fur Boost](https://davidvivo-ia.github.io/fur-boost/)**, a free, in-browser tool for PetFinder.my shelters, sponsors and volunteers. Code: [github.com/davidvivo-ia/fur-boost](https://github.com/davidvivo-ia/fur-boost).

**The questions, in order**

| Part | Question | Sections |
|---|---|---|
| 1 | Who will wait? Which listings are likely to still be waiting after 100 days (`AdoptionSpeed = 4`) | 1 to 6 |
| 2 | What is worth paying for? Page views or the picture, which photo leads, nine things a rescuer can change, a free adoption | 7 to 13 |
| 3 | Attacks on our own number | 14 |
| 4 | Where RM 1,000 of boosts lands | 15 |
| 5 | Cost per 1,000 users | 16 to 18 |

**What is computed here and what is not**

| Sections | Needs | If it is missing |
|---|---|---|
| 1 to 4, 7, 8, 11 to 13, 16 to 18 | the two competition tables | always run |
| 5, 6, 9, 14 (shared photos), 15 (replay) | the output of [what the cover photo tells us](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings), added as an input | the cell prints a note and the rest still runs |
| 5 with the app's current photo network | `adopt_dinos16.npy`, written by `notebook/fur-boost-small-photo-networks.ipynb` of the repository | section 5 falls back to the earlier network (MobileNetV3-small) and says so |
| 6 with the published photo features | the output of [every photo, six image networks](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks) | section 6 falls back to cover-photo features |
| 10 (cover swap) and 14 (audit table) | a GPU, or 20 minutes and the photo features of every photo | **not computed here**: the cell holds the numbers copied from a file of the repository and says how to reproduce them |

Sentences that read a result are written by the cell that computed it. The app ships the model trained with the repository's library versions (AUC {R_APP['auc']:.3f}, same-shelter AUC {R_APP['within_auc']:.3f}, {R_APP['reach20']:.2f}× reach with a 20% budget); another version of LightGBM or scikit-learn can move a figure in the third decimal.

Everything in parts 2 and 3 compares listings that already exist. These are comparisons, not experiments: nothing was assigned at random.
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
# Part 1. Who will wait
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
md("## 4. Long-stay risk model from the listing form\nThis is the first model the app shipped, and the base of the one it runs now (section 5). Monotone constraints make sure the model never says that *adding* photos, a video, words, a name or a health treatment makes a pet wait longer. That keeps the app's advice sensible.")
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
md("### Export the form-only model (ONNX)\nKept as the baseline. The model the app runs today is trained and exported in section 5.")
code("""
m_all = lgb.LGBMClassifier(**P).fit(X, y_long)                # the form-only model fitted on every listing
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
md("""
## 5. The app model: the estimate also reads the description and the cover photo
The form-only model knows how long a description is, not what it says, and how many photos there are, not what they show. The app model adds two scores a browser can compute by itself:

- **Description score**: a logistic model on 2,000 words and word pairs of the pet's name and description.
- **Cover photo score**: a logistic model on the DINO ViT-S/16 embedding of the cover photo, the network the photo picker ships ({MB} MB with 8-bit weights). Until 23 December 2026 the app used MobileNetV3-small (3.7 MB); `notebook/fur-boost-small-photo-networks.ipynb` compares eight small networks and is where the new one was chosen.

Both are *stacked* out of fold. Inside each of the 5 rescuer-grouped folds, the scores for the training rows come from a second, inner grouped split, so the gradient boosting model on top never sees a score that knew the pet's own answer. Every training row is used twice, once with its photo score and once with the photo hidden, so the same model works before a shelter has added a photo.

### Two leaks in the text, and how we close them
""".replace('{MB}', '%.0f' % BACKBONE_MB))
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
import sys, subprocess, tempfile
EMB = os.path.dirname(os.path.abspath(find('adopt_mobilenet_v3_small.npy', 'emb/adopt_mobilenet_v3_small.npy')))
HAVE_EMB = os.path.exists(os.path.join(EMB, 'adopt_mobilenet_v3_small.npy'))
# The app's photo network, DINO ViT-S/16: one row per listing, written by the small-photo-networks notebook.
DINO = os.path.abspath(find('adopt_dinos16.npy', 'emb/adopt_dinos16.npy'))
HAVE_DINO = HAVE_EMB and os.path.exists(DINO) and len(np.load(DINO, mmap_mode='r')) == len(d)
os.environ.update(ADOPT_CSV=os.path.abspath(ADOPT), PAW_CSV=os.path.abspath(PAW), PYTHONWARNINGS='ignore',
                  PHOTO_FEATURES=DINO if HAVE_DINO else os.path.join(EMB, 'adopt_mobilenet_v3_small.npy'))

# Some of the repository's scripts read data/adopt_train.csv from the folder they are run in. They run in a scratch folder
# that only links to the competition tables, so no competition file lands in this notebook's output.
RUN = tempfile.mkdtemp(); os.makedirs(RUN + '/data')
for src, name in ((ADOPT, 'adopt_train.csv'), (PAW, 'paw_train.csv')): os.symlink(os.path.abspath(src), RUN + '/data/' + name)
def run(script, *args, tail=None, **env):
    '''Runs one of the repository's scripts as it is, prints what it prints (only the last lines if tail is set), says if it failed.'''
    r = subprocess.run([sys.executable, os.path.abspath(script), *map(str, args)], cwd=RUN, env={**os.environ, **env}, capture_output=True, text=True)
    out = r.stdout.splitlines(); print('\\n'.join(out[-tail:] if tail else out))
    if r.returncode: print('FAILED:', script, '\\n', r.stderr[-3000:])
    return r.returncode == 0

if HAVE_EMB:
    print('Cover photo features:', 'DINO ViT-S/16 (the app now)' if HAVE_DINO else 'MobileNetV3-small (the app until 23 December 2026): adopt_dinos16.npy is not attached, '
          'so the figures below are those of the earlier network, lower than the published ones.')
    !{sys.executable} app_model_v2.py {EMB} app_model app_model/text_scores.json
else:
    print('Photo embeddings not found. Add the output of the photo notebook as an input to run sections 5, 6, 9 and parts of 14 and 15.')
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
The same script once more, stopped after the held-out scores (`OOF_OUT`), which it saves for sections 12 and 13. Each listing's score comes from a model that never saw its rescuer. The second column is the model without the rescuer's listing count.
""")
code("""
OOF = os.path.abspath('oof_app.npy'); HAVE_OOF = False
if HAVE_EMB:
    HAVE_OOF = run('app_model_v2.py', EMB, RUN + '/unused', RUN + '/unused/text_scores.json', tail=4, OOF_OUT=OOF) and os.path.exists(OOF)
    if HAVE_OOF: print('held-out scores saved:', np.load(OOF).shape)
""")
md("""
## 6. How far can the ranking go? The full model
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
md("""
# Part 2. What is worth paying for
""")
md("## 7. What the model says an edit is worth, and what the same rescuer shows\nThe form-only model of section 4 says more photos and longer descriptions cut the risk. But good rescuers do everything well. Comparing pets **from the same rescuer, same species and same age band** removes most of that.")
code("""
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
**Reading this table.** The raw gaps and the model's what-ifs are large, but inside the same rescuer they almost disappear. Photos and long descriptions are mostly a *sign of a good rescuer*. A model's what-if is not evidence that an edit helps.

**What follows from it.** The model is used for what it is good at: **ranking** which pets need help. Profile Doctor shows edits as "things to try". The rest of this part asks, with the same within-rescuer comparison, what does go with a shorter wait.
""")
md("## 8. What Pawpularity photo flags tell us\nThe 12 composition flags (eyes, face, blur...) are cheap to collect. Can they predict a photo's Pawpularity?")
code("""
flags = [c for c in paw.columns if c not in ('Id', 'Pawpularity')]
oofp = np.zeros(len(paw))
for tr, va in KFold(5, shuffle=True, random_state=0).split(paw):
    oofp[va] = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=7, verbose=-1).fit(paw[flags].iloc[tr], paw.Pawpularity.iloc[tr]).predict(paw[flags].iloc[va])
print('R2 from flags alone: %.3f' % r2_score(paw.Pawpularity, oofp))
eff_flags = pd.Series({f: paw.Pawpularity[paw[f] == 1].mean() - paw.Pawpularity[paw[f] == 0].mean() for f in flags}).sort_values()
eff_flags.plot.barh(color='#e8743b', figsize=(5, 4), title='Pawpularity difference when flag is present'); plt.show()
""")
md(f"Flags explain almost none of the variance, so Fur Boost does **not** sell photo-checklist advice. What is in the photo needs an image model. The companion notebook, [what the cover photo tells us](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings), fits an appeal score on the Pawpularity photos; one standard deviation more appeal on the cover goes with {TW_PUB['points']:+.1f} points of long-stay risk inside the same rescuer (standard error {TW_PUB['se']:.1f}; section 14 reruns this figure). That score powers the app's cover photo picker. The next three sections ask what it is about the photo.")
md("""
## 9. Is it the page views or the picture?
A boost can buy two things: more people seeing a listing, or a better listing. The data can tell them apart in one place. Some adoption covers are also in the Pawpularity data, so for those listings we know the real Pawpularity score, which PetFinder.my derives from page views.

`train/traffic.py` finds those shared covers (it reuses the first half of `train/photo_twins.py`), then compares listings of the same rescuer with the animal held fixed by the form-only risk. The look of the photo is scored by an appeal head trained without the shared pictures. Both scripts are written to files and run as they are.
""")
code(source('photo_twins.py'))
code(source('traffic.py'))
code("""
if HAVE_EMB and run('traffic.py', EMB, os.path.abspath('traffic.json')):
    TR = json.load(open('traffic.json')); lo5, hi5, p10 = TR['lowest_fifth'], TR['highest_fifth'], TR['per_10_points']
    show = lambda v: '%+.1f (±%.1f)' % (v['points'], v['se'])
    display(pd.DataFrame([('Real popularity, animal held fixed', show(p10['animal_fixed'])),
                          ('Real popularity, animal and look of the photo held fixed', show(p10['animal_and_photo_fixed'])),
                          ('Look of the photo (predicted appeal), same comparison', show(p10['look_of_the_photo']))],
                         columns=['Ten more points of', 'Chance of waiting 100+ days, points (± one standard error)']))
    b = p10['animal_and_photo_fixed']
    display(Markdown(f'''**Reading this.**
- Raw, popularity and waiting go together: {100 * lo5['long_stay']:.0f}% of the least popular fifth (Pawpularity {lo5['pawpularity']:.0f}) waited 100+ days, against {100 * hi5['long_stay']:.0f}% of the most popular fifth (Pawpularity {hi5['pawpularity']:.0f}).
- Inside the same rescuer and with the animal held fixed ({TR['listings']:,} of the {TR['twins']:,} listings with a shared cover, {TR['rescuers']} rescuers), ten more points of real popularity go with {p10['animal_fixed']['points']:+.1f} points of long-stay risk (standard error {p10['animal_fixed']['se']:.1f}).
- With the look of the photo added, real popularity is worth {b['points']:+.1f} points ({b['se']:.1f}) and ten points of predicted appeal go with {p10['look_of_the_photo']['points']:+.1f} points ({p10['look_of_the_photo']['se']:.1f}).
- These data cannot separate the views from the picture: the real score is noisy, its listings are not a typical sample, and the look-of-the-photo score is trained on it. What they support is narrower: the look of the photo predicts the wait, and the noisy real score adds nothing beyond it. The 95% interval for popularity runs from {b['points'] - 1.96 * b['se']:+.1f} to {b['points'] + 1.96 * b['se']:+.1f} points per ten points of Pawpularity.'''))
else:
    print('This section needs the photo embeddings (see the table at the top).')
""")
md("""
**Limits.** This is a comparison, not an experiment, on the small set of listings whose cover is in both tables. A long wait can itself add page views, which would hide a real effect of visibility. It is still the reason a boost in the app starts with the cover photo and not with promotion.
""")
md("""
## 10. The same animal, a different cover
"A better picture goes with a shorter wait" can mean two things: adopters like the animal, or the picture is a good one. Only the second can be changed. To separate them, every photo of every listing was scored and each animal's cover was compared with its own other photos, inside the same rescuer and with the animal's fields held fixed.

The test was written down before the run. If only the animal mattered, the cover, the second and the third photo would count the same. If photos simply mattered less the further down they sit, the second would count more than the third.

**This comparison is not computed in this notebook.** It scores every photo with a GPU. The next cell holds the stored figures and builds the table from them.
""")
code(stored('COVER_SWAP', 'cover_swap', 'Scoring every photo of every listing needs a GPU (about 50 minutes).',
            'run notebook/fur-boost-cover-swap.ipynb of the repository (built by `python train/make_nb_cover.py`) on Kaggle with a GPU.') + """

from scipy.stats import norm
p_of = lambda v: 2 * norm.sf(abs(v['points'] / v['se']))          # two-sided, normal approximation
show = lambda v: '%+.2f (±%.2f)' % (v['points'], v['se'])
ls, ap = COVER_SWAP['long_stay_score'], COVER_SWAP['appeal_score']; l3, a3 = ls['three_plus'], ap['three_plus']
ROWS = [('the cover photo', 'cover'), ('the second photo', 'second'), ('the third photo', 'third'), ('cover minus second', 'cover_minus_second'), ('second minus third', 'second_minus_third')]
display(pd.DataFrame([(name, show(l3[k]), show(a3[k])) for name, k in ROWS],
                     columns=['One standard deviation worse on', 'Long-stay photo score: points of waiting 100+ days', 'Appeal score (higher is better)']))
cms = l3['cover_minus_second']; base_rate = y_long.mean()
gain_median, gain_mean = cms['points'] * ls['short_quantiles_sd']['50'], cms['points'] * ls['short_mean_sd']
p1, p2 = base_rate, base_rate - gain_mean / 100
per_half = (norm.ppf(0.975) + norm.ppf(0.8)) ** 2 * (p1 * (1 - p1) + p2 * (1 - p2)) / (p1 - p2) ** 2
display(Markdown(f'''**Reading these stored figures** ({l3['listings']:,} listings with three or more photos, {l3['rescuers']:,} rescuers, {COVER_SWAP['photos']:,} photos scored; ± is one standard error).
- The cover's score is the stronger predictor, and the second counts like the third. This cannot tell a special first slot from a cleaner measurement of the animal; only a random-half test on the platform can. Cover minus second: {show(cms)}, p = {p_of(cms):.3f}. Second minus third: {show(l3['second_minus_third'])}, p = {p_of(l3['second_minus_third']):.2f}.
- The appeal score, fitted on the Pawpularity photos without the {COVER_SWAP['pawpularity_photos_shared_and_left_out']:,} that are also adoption photos, gives the same pattern, weaker (cover minus second {show(a3['cover_minus_second'])}, p = {p_of(a3['cover_minus_second']):.2f}).
- Only {100 * ls['cover_is_own_best_share']:.0f}% of listings lead with their best-scoring photo.
- What a swap is worth: the cover-minus-second figure times the gap between the two photos, about {gain_median:.1f} points for the median listing and {gain_mean:.1f} on average, on a base of {100 * base_rate:.0f}%. That is an upper estimate, because the best of several noisy scores always looks further ahead than it is.
- It is a comparison, not an experiment. A rescuer who picks covers well may do other things well for that animal. PetFinder.my could test it directly: put the best-scoring photo first on a random half of the listings where it is not already first. Seeing a gain of {gain_mean:.1f} points four times out of five needs about {round(per_half, -3):,.0f} listings in each half.'''))
""")
md("""
## 11. Nine things a rescuer or a sponsor can change
A boost should pay for something that gets the animal home sooner. `train/levers.py` compares listings of the same rescuer, with the animal's age, species, breed, sex, colour, size, coat and health held fixed, on nine things that can be changed: the fee, three kinds of vet care, listing as a group, a name, photos, a video and the length of the description.

The script is written to a file and run as it is. Its printout also has the animal's own traits, the same comparison for young and older animals, and a check of whether free listings differ in the animal's fixed traits.
""")
code(source('levers.py'))
code("""
from scipy.stats import norm
run('levers.py', os.path.abspath('levers.json'), *([OOF] if HAVE_OOF else []))
LV = json.load(open('levers.json'))
NINE = {'free': 'No adoption fee, against a fee', 'vacc': 'Vaccinated', 'deworm': 'Dewormed', 'steril': 'Sterilised', 'group': 'Listed as a group', 'named': 'Has a name',
        'lphotos': 'More photos (per 2.7 times as many)', 'video': 'Has a video', 'lwords': 'Longer description (per 2.7 times as many words)'}
lev = pd.DataFrame([(NINE[k], LV['levers'][k]['points'], LV['levers'][k]['se']) for k in NINE], columns=['What can be changed', 'Chance of waiting 100+ days (points)', 'Standard error'])
lev['p, this test alone'] = 2 * norm.sf(abs(lev.iloc[:, 1] / lev.iloc[:, 2]))            # two-sided, normal approximation
lev['p, corrected for nine tests'] = 1 - (1 - lev['p, this test alone']) ** len(NINE)    # Sidak: the chance that the smallest of nine p-values is this small
lev['Reading, this test alone'] = np.where(lev['p, this test alone'] >= 0.05, 'No difference seen', np.where(lev.iloc[:, 1] < 0, 'Shorter wait', 'Longer wait'))
display(lev.round({lev.columns[1]: 1, lev.columns[2]: 1, lev.columns[3]: 3, lev.columns[4]: 3}).set_index('What can be changed'))
free, ster = lev.iloc[0], lev.iloc[3]
display(Markdown(f'''**Reading this** ({LV['listings']:,} listings of {LV['rescuers']:,} rescuers with two or more listings).
- **No adoption fee** goes with {free.iloc[1]:+.1f} points (standard error {free.iloc[2]:.1f}). Alone, p = {free.iloc[3]:.3f}. Nine things were tested, and corrected for that p is about {free.iloc[4]:.2f}: suggestive, not established.
- **Sterilised** animals wait longer ({ster.iloc[1]:+.1f} points, corrected p = {ster.iloc[4]:.3f}). That is more likely about which animals a rescuer sterilises than about the operation.
- Vaccination, deworming, a name, a group listing, more photos, a video and a longer description show no difference inside the same rescuer. Vet care is still worth funding for the animal; it is not what these listings show getting it home sooner.
- The tenth thing that can be changed is which photo leads (section 10): {CMS} points per standard deviation, from a separate run, so it is not in this table or in the correction.'''))
""".replace('{CMS}', "{-COVER_SWAP['long_stay_score']['three_plus']['cover_minus_second']['points']:+.1f}"))
md("""
## 12. A free adoption, and its limits
Section 11 is why a sponsor in the app can cover the adoption fee of a paid listing, as a pledge charged only on the day the animal is adopted. The same run says how far that goes.
""")
code("""
fee = LV['fee']; band = fee['paid_bands_vs_free']; show = lambda v: '%+.1f (±%.1f)' % (v['points'], v['se'])
halves = list(fee['halves'].values()); clear_halves = sum(abs(v['points'] / v['se']) > 1.96 for v in halves); same_sign = len({v['points'] < 0 for v in halves}) <= 1
display(pd.DataFrame([('Fee up to RM 50, against free', show(band['up_to_50'])), ('Fee of RM 51 to 150, against free', show(band['51_to_150'])), ('Fee over RM 150, against free', show(band['over_150']))]
                     + [('No fee against a fee, ' + k, show(v)) for k, v in fee['halves'].items()],
                     columns=['Comparison inside the same rescuer', 'Chance of waiting 100+ days, points (± one standard error)']))
display(Markdown(f'''**The limits, stated plainly.**
- {100 * fee['paid_share']:.0f}% of listings ask a fee (median RM {fee['median_fee_rm']:.0f}), so this lever exists for about one animal in {1 / fee['paid_share']:.0f}. {LV['rescuers_with_both']['free']} rescuers list both free and paid animals, and the comparison rests on them.
- Small fees make no clear difference ({show(band['up_to_50'])} points for fees up to RM 50 against free); larger ones do ({show(band['51_to_150'])} for RM 51 to 150).
''' + (f"- Split into the lower and the higher half of predicted risk (held-out scores of section 5), free against paid is {show(fee['halves']['lower-risk half'])} and {show(fee['halves']['higher-risk half'])}: "
        + ('the sign is the same in both and neither half is clear by itself' if clear_halves == 0 and same_sign else 'the two halves do not tell the same story' if not same_sign else 'at least one half is clear by itself') + ".\\n" if fee['halves'] else
       "- The split by predicted risk needs the held-out scores of section 5, which were not available in this run.\\n") +
'''- One test of nine: p = %.3f alone, about %.2f corrected (section 11).
- It is a comparison, not an experiment: a rescuer may waive the fee for animals that would have gone quickly anyway. Sponsored and waived fees are common in shelters elsewhere; what is added here is who gets it (the animals the model ranks as likely to wait) and when the money moves (only on adoption).''' % (free.iloc[3], free.iloc[4])))
""")
md("""
## 13. What other studies found, checked here
Published work on shelter listings comes from Australia and the United States. Before borrowing any of it, `train/outside.py` repeats each claim on the PetFinder.my listings, comparing animals of the same rescuer with the animal held fixed. The word rows use listings with an English description.

- Words of restriction ("no kids", "only pet") go with a longer wait: [Nakamura et al. 2019](https://pmc.ncbi.nlm.nih.gov/articles/PMC6680599), 70,733 dogs.
- Words of risk ("protective", "shy") go with a longer wait, and saying who the animal gets along with goes with a shorter one: [ACM ACI, 38,694 profiles](https://dl.acm.org/doi/full/10.1145/3859975.3859976).
- A listing with no adoption fee waits less: [programmes summarised by Best Friends](https://bestfriends.org/network/resources-tools/reduced-fee-adoptions-why-they-work).
- Black animals wait longer: mixed evidence.
""")
code(source('outside.py'))
code("""
run('outside.py', os.path.abspath('outside.json'), *([OOF] if HAVE_OOF else []), tail=1)
OS = json.load(open('outside.json')); fam, col = OS['words']['families'], OS['colour']
# (claim, reported direction: +1 longer wait, -1 shorter wait, points, standard error)
claims = [('Words of restriction go with a longer wait', 1, fam['restriction']['points'], fam['restriction']['se']),
          ('Words of risk go with a longer wait', 1, fam['risk']['points'], fam['risk']['se']),
          ('Saying who the animal gets along with goes with a shorter wait', -1, fam['compatibility']['points'], fam['compatibility']['se']),
          ('A listing with no adoption fee waits less', -1, OS['fee']['free_points'], OS['fee']['free_se']),
          ('Black animals wait longer', 1, col['black_points'], col['black_se'])]
verdict = lambda sign, b, se: 'Holds here' if sign * b / se > 1.96 else 'Not seen here'   # same direction as reported, and clear of zero
display(pd.DataFrame([(c, '%+.1f (±%.1f)' % (b, se), verdict(s, b, se)) for c, s, b, se in claims],
                     columns=['Reported elsewhere', 'Chance of waiting 100+ days here, points (± one standard error)', 'Verdict']).set_index('Reported elsewhere'))
text = (f"**Reading this** ({OS['fee']['listings']:,} listings of {OS['fee']['rescuers']:,} rescuers; the word rows use the {OS['words']['listings']:,} with an English description). "
        "The wording results do not carry over, so the Profile Doctor does not police those words. "
        f"The fee result does ({OS['fee']['rescuers_with_both']} rescuers list both free and paid animals); it is the same comparison as in section 11 with slightly different controls. "
        f"Black animals wait a little longer ({col['black_points']:+.1f} points).")
if 'model' in col:
    mb, mo = col['model']['black'], col['model']['other']
    text += (f" The app model already sees it: it predicts {100 * mb['predicted']:.1f}% for them against {100 * mb['observed']:.1f}% observed, "
             f"and a one-in-five budget reaches {100 * mb['long_stayers_reached']:.0f}% of their long-stayers against {100 * mo['long_stayers_reached']:.0f}% for the rest.")
display(Markdown(text + " These are comparisons, not experiments."))
""")
md(f"""
# Part 3. Attacks on our own number

## 14. Five reruns of the full model, and the photos two tables share
A score above 0.80 on rescuers the model has never seen deserves suspicion. Two checks were already made above: random folds against grouped folds (section 4) and the same cover on two listings (section 5). `train/audit.py` goes further and reruns the full model of section 6 from scratch five ways.

**The audit is not computed in this notebook.** It takes about 20 minutes and needs the photo features of every photo. The next cell holds the stored figures and builds the table from them. Its first row is a rerun on a laptop, which is why it reads {AUD['runs']['as published']['rungs'][FULL_KEY]['auc']:.3f} / {AUD['runs']['as published']['rungs'][FULL_KEY]['within_auc']:.3f} where the Kaggle run of section 6 gives {FULL['auc']:.3f} / {FULL['within_auc']:.3f}.
""")
code(stored('AUDIT', 'audit', 'Five reruns of the full model take about 20 minutes and need the photo features of every photo.',
            'python train/audit.py emb views/clipl_both.npy,views/swinl_both.npy docs/model/audit.json  (emb/ is the output of the photo-embeddings notebook, views/ the output of the every-photo notebook).') + """

full = lambda name: list(AUDIT['runs'][name]['rungs'].values())[-1]          # the last step of each rerun is the full model
lk, ho = AUDIT['links'], AUDIT['holdout']
WHAT = {'as published': 'As published: 5 folds grouped by rescuer',
        'linked rescuers': f"Rescuers who share a cover photo or a copied description are kept together ({lk['rescuers_linked']} rescuers, {lk['listings_linked']:,} listings)",
        'nothing on rescuer': 'The model is told nothing about the rescuer: no listing count, no shelter profile',
        'photos shuffled': 'Control: every listing gets the photos of another, random listing',
        'locked rescuers': f"One rescuer in five, picked by a hash of its id and set aside ({ho['listings']:,} listings), scored once"}
display(pd.DataFrame([(WHAT[k], round(full(k)['auc'], 3), round(full(k)['within_auc'], 3)) for k in WHAT], columns=['What was changed', 'AUC', 'Same-shelter AUC']).set_index('What was changed'))
pub, (a0, a1), (b0, b1) = full('as published'), AUDIT['interval_published'], AUDIT['interval_locked']
no_photo = AUDIT['runs']['as published']['rungs']['+ description text']['auc']
display(Markdown(f'''**Reading these stored figures.**
- **Margin of error.** Resampling whole rescuers 1,000 times puts the published AUC between {a0:.3f} and {a1:.3f}. On the locked rescuers it is between {b0:.3f} and {b1:.3f}. The locked fifth was chosen by a hash, not by us, but it was set aside after the model had been designed, so it is a check and not a pre-registration.
- **Linked rescuers.** Keeping them on the same side of every split costs {pub['auc'] - full('linked rescuers')['auc']:.3f}.
- **The photo gain is real.** With shuffled photos the score falls back to {full('photos shuffled')['auc']:.3f}, the level of the model with no photos at all ({no_photo:.3f}).
- **What the rescuer is worth.** Knowing nothing about the rescuer costs {pub['auc'] - full('nothing on rescuer')['auc']:.3f}. The listing count is taken over the whole table, so for an early listing it includes animals posted later; a live platform would only know the count up to today.'''))
""")
md("""
### Two parts of the audit that do run here
The app model without the rescuer's listing count was fitted in section 5. And `train/photo_twins.py`, written to a file in section 9, rechecks the cover-photo finding: some cover photos are also among the Pawpularity photos that train the appeal score, so the appeal head is retrained without them.
""")
code("""
if HAVE_EMB:
    M = json.load(open('app_model/model_meta.json')); nr, full_app = M['no_rescuer'], M['results']['form + text + cover photo']
    display(Markdown(f"**The app model without the rescuer's listing count:** AUC {nr['auc']:.3f} against {full_app['auc']:.3f}, so the input is worth {full_app['auc'] - nr['auc']:.3f}. "
                     f"Inside a shelter every animal has the same count, and the reach with a 20% budget is {nr['reach20']:.2f}× without it against {full_app['reach20']:.2f}× with it."))
if HAVE_EMB and run('photo_twins.py', EMB, os.path.abspath('twins.json'), tail=4):
    TWn = json.load(open('twins.json')); t_all, t_clean, t_none = TWn['runs'].values()
    display(Markdown(f"**Shared photos.** {TWn['covers_with_twin']:,} cover photos also appear among the {TWn['paw_photos']:,} Pawpularity photos that train the appeal score. "
                     f"Retrained without them, one standard deviation of appeal still goes with {t_clean['points']:+.1f} points of long-stay risk inside the same rescuer "
                     f"(standard error {t_clean['se']:.1f}; {t_all['points']:+.1f} before), and {t_none['points']:+.1f} when those listings are left out as well. The app's risk model does not use Pawpularity."))
elif not HAVE_EMB:
    print('This check needs the photo embeddings (see the table at the top).')
""")
md("""
# Part 4. Where RM 1,000 of boosts lands
""")
md("""
## 15. Who gets reached with a limited boost budget?
A shelter can only give extra help to a few animals. This section compares ways of picking them, using held-out predictions only: first the form-only model of section 4, which always runs, then the app model of section 5.
The strictest test is **inside each shelter**: among a shelter's own animals, how many true long-stayers does a 20% budget reach?
""")
code("""
rng = np.random.default_rng(0)
policies = {'Fur Boost model': oof, 'oldest first': d.Age.values + rng.random(len(d)) * 1e-3, 'fewest photos first': -d.PhotoAmt.values + rng.random(len(d)) * 1e-3}
fr = np.arange(0, 101) / 100; reach = {}
plt.figure(figsize=(5.5, 4.5))
for k, s in policies.items():
    o = np.argsort(-s); c = np.concatenate([[0], np.cumsum(y_long[o])]) / y_long.sum()
    g_ = [c[int(round(f * len(d)))] for f in fr]; plt.plot(fr * 100, np.array(g_) * 100, label=k)
    reach[k] = g_[20]; print('%-20s reaches %.0f%% of long-stayers with a 20%% budget' % (k, 100 * g_[20]))
plt.plot([0, 100], [0, 100], '--', color='#999', label='random'); plt.xlabel('% of animals boosted'); plt.ylabel('% of true long-stayers reached'); plt.legend(); plt.title('Targeting gain (all listings)'); plt.show()
big = X.rescuer_listings.values >= 10
df_ = pd.DataFrame({'r': groups[big], 'p': oof[big], 'y': y_long[big]})
def hit(grp):
    k = max(1, int(round(0.2 * len(grp)))); return pd.Series({'model': grp.nlargest(k, 'p').y.sum(), 'random': k * grp.y.mean(), 'long': grp.y.sum()})
h = df_.groupby('r').apply(hit)
print('Inside the same shelter (%d shelters with 10+ listings, %d pets): model reaches %.0f long-stayers, random %.0f, of %.0f. Lift %.2fx' % (len(h), big.sum(), h.model.sum(), h['random'].sum(), h.long.sum(), h.model.sum() / h['random'].sum()))
display(Markdown(f"With the same budget, ranking by the form-only model reaches **{h.model.sum() / h['random'].sum():.2f}× more long-stayers inside a shelter** than picking at random "
                 f"({reach['Fur Boost model'] / 0.2:.1f}× across all listings, against {reach['oldest first'] / 0.2:.1f}× for oldest first). The app's Impact tab turns the measured curve into adoptions and cost under assumptions each shelter can edit."))
""")
md("""
### The replay with the app model
The app model of section 5 repeats the replay inside every shelter with 10 or more listings: each shelter boosts one animal in five, chosen by five rules. The table is written by `train/app_model_v2.py` into `app_model/impact.json`, the file the app's Impact tab reads.
""")
code("""
if HAVE_EMB:
    IM = json.load(open('app_model/impact.json')); al = IM['allocation']; rm = lambda v: 'RM %.0f' % (1000 * v)
    display(pd.DataFrame([(k, rm(v)) for k, v in al.items()], columns=['Who gets the boosts', 'Of RM 1,000, reaches a pet that really waited 100+ days']).set_index('Who gets the boosts'))
    display(Markdown(f"Replayed on {IM['pets']:,} held-out listings in {IM['shelters']} shelters. Of every RM 1,000, {rm(al['Fur Boost ranking'])} reach an animal that really waited more than 100 days "
                     f"when the ranking chooses, against {rm(al['Random choice'])} at random and {rm(al['Oldest animals first'])} when the oldest go first. That is {IM['within_shelter_lift_20']:.2f}× random choice "
                     f"({IM['within_shelter_lift_20_no_photo']:.2f}× with no photos, {IM['within_shelter_lift_20_form_only']:.2f}× from the form alone). "
                     "The rest is not lost: it helps an animal that would have found a home anyway."))
else:
    print('The replay with the app model needs the photo embeddings (see the table at the top).')
""")
md("""
# Part 5. Cost per 1,000 users
""")
md("""
## 16. Paw Quest bot filter: a stress test, including where it fails
Community rewards and a sponsor's matching pool attract scripts. No public click logs exist for PetFinder.my, so we do **not** claim real-world accuracy. We simulate honest and scripted sessions from stated assumptions, train a small logistic model on three bot families, and test it on two families it never saw. The same weights run in the browser.
""")
code(script('botfilter.py', "main('botfilter.json')"))
md("""
**Reading this.** The behaviour check stops cheap scripts and almost never pauses an honest user, but a careful attacker passes it. So the money is protected by design rather than by detection alone: a cap of 5 counted actions per device per day, and the matching pool pays only for **verified** actions (a friend opened the shared link, or the shelter confirmed the volunteer). In the scenario above these layers cut the share of the pool reaching bots from {A}% to {B}. Thresholds must be recalibrated on real, labelled logs before launch.
""".replace('{A}', '%.0f' % (100 * LEAK[0])).replace('{B}', 'under 1%' if LEAK[-1] < 0.01 else '%.0f%%' % (100 * LEAK[-1])))
md("""
## 17. Funds raised per 1,000 monthly users
Fur Boost has no users yet, so this is a simulation over stated ranges, not a measurement. Donor conversion comes from the M+R Benchmarks study (1.6% of nonprofit website visitors donate); gift sizes are the app's three buttons; the payment fee is RM 1 per FPX transfer; a sponsor's matching pool pays RM 2 per verified action, capped at RM 300. The targeting gain is the one measured in section 15: the app model's if section 5 ran, the form-only model's otherwise.
""")
code("json.dump({'within': {'20': [h.model.sum() / h.long.sum(), h['random'].sum() / h.long.sum()]}, 'within_base_rate': h.long.sum() / big.sum()}, open('impact.json', 'w'))   # form-only model, section 15\n"
     "IMPACT = 'app_model/impact.json' if HAVE_EMB and os.path.exists('app_model/impact.json') else 'impact.json'\n" + script('funnel.py', "main(IMPACT, 'funnel.json')"))
code("""
FU = json.load(open('funnel.json')); three = lambda v, f='%.0f': ', '.join(f % x for x in v)
RAILS = {'fpx': 'FPX, RM 1 per gift', 'qr': 'QR payment, 0.5% of the gift', 'covered': 'A partner brand pays the fees'}
display(pd.DataFrame([(RAILS[k], '%.1f%%' % v['fee_share_pct'][1], 'RM ' + three(v['net_to_shelters_rm'])) for k, v in FU['rails'].items()],
                     columns=['Payment fee', 'Lost from gifts (median month)', 'Reaches shelters per 1,000 users (5th, median, 95th percentile)']).set_index('Payment fee'))
net, cover = FU['net_to_shelters_rm'], FU['partner_cost_to_cover_fees_rm']
display(Markdown(f'''**Reading this.** Each list above is the 5th percentile, the median and the 95th percentile of 20,000 simulated months.
- By FPX, the dearest rail, the median month sends about **RM {net[1]:.0f} per 1,000 users** to shelters (RM {net[0]:.0f} to RM {net[2]:.0f}). Payment fees take about {FU['fee_share_pct'][1]:.0f}% of gifts and the running cost is RM {FU['running_cost_rm']}.
- Covering every fee would cost a partner about RM {cover['fpx'][1]:.0f} a month per 1,000 users by FPX and RM {cover['qr'][1]:.1f} by QR.
- Because boosts go to the animals the model ranks highest, the same money reaches {FU['lift_vs_random_at_20pct']:.2f}× more true long-stayers than untargeted giving ({'app model' if IMPACT.startswith('app_model') else 'form-only model'}): {three(FU['long_stayers_reached']['fur_boost'], '%.1f')} a month against {three(FU['long_stayers_reached']['random'], '%.1f')}.'''))
""")
md(f"""
## 18. Cost
| Item | Cost |
|---|---|
| Hosting (GitHub Pages, static) | $0 |
| Inference (runs on the visitor's device: the risk and description models in plain JavaScript; the photo network, {BACKBONE_MB:.0f} MB, and its runtime load only when someone uses the photo picker and are kept by the browser) | $0 |
| Retraining (this notebook on a free Kaggle CPU, plus the photo notebooks on a free Kaggle GPU) | $0 on Kaggle |
| Payments in the demo | simulated |

## Summary
The figures in this summary are those of the repository's own run (`docs/model/*.json`); the cells above print this run's.

- **Who will wait.** Long-stay risk with folds grouped by rescuer: AUC {R_FORM['auc']:.2f} from the form alone, {R_APP['auc']:.2f} for the app model that also reads the description and the cover photo, {FULL['auc']:.2f} for the full offline model that reads every photo. Inside one shelter, which is the ranking a shelter uses: {R_FORM['within_auc']:.2f}, {R_APP['within_auc']:.2f} and {FULL['within_auc']:.2f}.
- **What is worth paying for.** The look of the photo predicts the wait, and the noisy real page-view score adds nothing beyond it; the two cannot be separated here. The cover's score predicts better than the second photo's (cover minus second p = {pval(CMS):.3f}), which may be the slot or a cleaner measurement. Of nine other things that can be changed, only a free adoption goes with a shorter wait; it rests on few rescuers and after correcting for the tests made it is a lead, not an established effect. Vet care shows no difference in the wait.
- **Attacks on our own number.** Rerun with linked rescuers kept together, with nothing about the rescuer, and on a locked fifth of rescuers, the full model's AUC is {AUD_AUC['linked rescuers']:.3f}, {AUD_AUC['nothing on rescuer']:.3f} and {AUD_AUC['locked rescuers']:.3f}, against {AUD_AUC['as published']:.3f} as published. With every listing given another listing's photos, a control, it falls to {AUD_AUC['photos shuffled']:.3f}. Resampling rescuers puts the published figure between {AUD['interval_published'][0]:.3f} and {AUD['interval_published'][1]:.3f}. These figures are stored, not recomputed here. Two text leaks were closed and reading words on photos was ruled out.
- **Where the money lands.** With a 20% budget inside a shelter, the app model reaches {R_APP['reach20']:.2f}× more long-stayers than random choice ({R_FORM['reach20']:.2f}× from the form alone) and the full model {FULL['reach20']:.2f}×.
- **Cost.** Everything runs in the browser at zero running cost. The bot filter's failures are reported, and funds per 1,000 users come with a range.
- All of parts 2 and 3 are comparisons on existing listings, not experiments. The one PetFinder.my can run is in section 10: put the best-scoring photo first on a random half.
""")
nb = nbf.v4.new_notebook(); nb.cells = C
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
OUT = f'{REPO}/notebook/fur-boost-analysis.ipynb'
nbf.validate(nb); nbf.write(nb, OUT); print('wrote', OUT, len(C), 'cells')
