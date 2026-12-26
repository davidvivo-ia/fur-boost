"""Builds notebook/fur-boost-analysis.ipynb, the main public Kaggle notebook.

Usage:  python train/make_nb.py

The notebook embeds the repository's training scripts as cells (source() writes a script to a file with %%writefile, script()
pastes a script without its __main__ block) and tells the story in this order: the answer, who will wait, attacks on our own number,
what is worth paying for, where RM 1,000 lands, cost per 1,000 users, limitations, summary, appendix.

Every code cell starts with a comment that says LIVE (computed in the run) or STORED (copied from docs/model/ at generation).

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
J = lambda name: json.load(open(f'{REPO}/docs/model/{name}.json'))


def code(s, hide=False):
    """A code cell. hide=True sets Kaggle's flag that folds the cell's input; its output stays visible."""
    cell = nbf.v4.new_code_cell(s.strip())
    if hide: cell.metadata['_kg_hide-input'] = True
    C.append(cell)


def hidden(what): md(f'*The input of the next cell is folded (open it with "Show hidden code").* {what}')


def source(path, what):
    """A %%writefile cell holding a repository script. The magic has to be the cell's first line, so the LIVE label is the second
    line and becomes a first comment line of the written file; everything after it is the script as it is in train/."""
    return f'%%writefile {path}\n# LIVE: {what}\n' + open(f'{REPO}/train/{path}').read().rstrip()


def script(path, call, what):
    src = open(f'{REPO}/train/{path}').read()
    return f'# LIVE: {what}\n' + src[:src.index("if __name__ == '__main__':")].strip() + '\n\n' + call


def stored(var, name, what, why, how, pick=None, width=150):
    """A cell that holds docs/model/<name>.json (or the part of it that pick returns) as a Python literal, labelled STORED."""
    obj = J(name); part = ''
    if pick: obj, part = pick(obj), ' (only the part used here)'
    return (f"# STORED: {what} Not computed in this notebook: {why}\n# The numbers below are copied from docs/model/{name}.json of the repository{part}, as it was when this notebook was generated.\n"
            f"# To reproduce them: {how}\n{var} = " + pprint.pformat(obj, width=width, sort_dicts=False, compact=True))
# ---- figures quoted in fixed markdown, read from the files the repository's scripts wrote
META, LAD, AUD, CS, TW, BOT = J('model_meta'), J('ladder'), J('audit'), J('cover_swap'), J('twins'), J('botfilter')
R_FORM, R_HID, R_APP = (META['results'][k] for k in ('form only (version 1)', 'form + text, photo hidden', 'form + text + cover photo'))
FULL = LAD['ladder'][-1]; HIST = sorted(v['auc'] for v in LAD['history'].values())
pval = lambda v: math.erfc(abs(v['points'] / v['se']) / math.sqrt(2))           # two-sided, normal approximation
CMS = CS['long_stay_score']['three_plus']['cover_minus_second']
BACKBONE_MB = os.path.getsize(f'{REPO}/docs/model/photo_backbone.onnx') / 1e6
LEAK = list(BOT['pool_leak'].values())
# Rules only (no behaviour model): the arithmetic of train/botfilter.py without the model's pass rates. Not stored in botfilter.json.
BOTS, PER_BOT, BOT_CAP, HONEST_ACTIONS = 50, 200, 5, 950 * 2
assert abs(BOTS * PER_BOT / (BOTS * PER_BOT + HONEST_ACTIONS * (1 - BOT['human_false_pause_rate'])) - LEAK[0]) < 1e-9   # the stored 'no control' row is this scenario
RULES_CAP = BOTS * BOT_CAP / (BOTS * BOT_CAP + HONEST_ACTIONS)
RULES_VERIFIED = BOTS * BOT_CAP * 0.1 / (BOTS * BOT_CAP * 0.1 + HONEST_ACTIONS)
FULL_KEY = 'full model: slower LightGBM + CatBoost, ranks averaged'
TW_PUB = list(TW['runs'].values())[0]
AUD_AUC = {k: r['rungs'][FULL_KEY]['auc'] for k, r in AUD['runs'].items()}
H, WI, CSL, LVJ = J('headline'), J('within'), J('cover_slot'), J('levers')
HCV, HLK, TGT, HV = H['cross_validated'], H['locked'], H['target'], H['settings']['versions']
iv = lambda v, f='%.3f': f"{f % v['ci95'][0]} to {f % v['ci95'][1]}"
HEADLINE_WHY = 'it refits the app model, which needs the photo embeddings, and resamples rescuers 1,000 times (about 6 minutes).'
HEADLINE_HOW = 'python train/headline.py emb docs/model/headline.json  (from a folder holding data/ and emb/, the output of the photo-embeddings notebook).'
UNDER = [s['group'] for s in H['fairness']['subgroups'] if s['reached_inside_shelter_ci95'][1] < H['fairness']['overall']['reached_inside_shelter'] and s['reached_one_budget_ci95'][1] < H['fairness']['overall']['reached_one_budget']]
assert UNDER == ['Cats', 'Under 3 months', 'Not mixed'], UNDER     # the summary and section 4 name these three groups in words
KAGGLE_COVER = 'https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings'
KAGGLE_VIEWS = 'https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks'

md(f"""
# Fur Boost: who will wait longest, and what is worth paying for

**The question.** A shelter, a sponsor or a volunteer can give extra help to only a few animals. Which PetFinder.my listings are likely to go 100 days without an adoption, and what is worth paying for to get them home sooner?

**The answer, in three lines.**
1. **Who will wait.** A model small enough to run in a browser reads the listing form, the description and the cover photo and ranks listings by that risk. Every score is for a rescuer the model did not train on. It is weaker on a fifth of the rescuers that was locked away than in cross-validation.
2. **Where a small budget lands.** A shelter that boosts one animal in five by this ranking reaches about {HCV['reach20_x']['value']:.1f} times as many of its long-stayers as it would by picking at random.
3. **What is worth paying for.** Nothing in this data proves a cause. Two leads deserve an experiment: which photo leads the listing, and waiving the adoption fee. Vaccination, deworming, a name, more photos, a video and a longer description show no difference inside the same rescuer.

| Figure, for the app model | Value | 95% interval |
|---|---|---|
| AUC in cross-validation: 5 folds grouped by rescuer, linked accounts kept in one fold, {HCV['listings']:,} listings | {HCV['auc']['value']:.3f} | {iv(HCV['auc'])} |
| AUC on locked rescuers: one rescuer in five set aside before the final figures, {HLK['listings']:,} listings | {HLK['auc']['value']:.3f} | {iv(HLK['auc'])} |
| Long-stayers reached inside a shelter with a 20% budget, as a multiple of random choice ({HCV['shelters_10plus']} shelters with 10 or more listings) | {HCV['reach20_x']['value']:.2f}× | {iv(HCV['reach20_x'], '%.2f')} |

These three figures are stored ones, from `train/headline.py` (`docs/model/headline.json`). That script refits the app model with a fixed seed and keeps rescuer accounts that share a cover photo or a copied description in the same fold; its intervals resample whole rescuers {H['settings']['resamples']:,} times. The model the app ships was trained with no seed set, on folds grouped by rescuer only, and reads AUC {R_APP['auc']:.3f} and {R_APP['reach20']:.2f}× ({WI['interval_95']['reach20'][0]:.2f} to {WI['interval_95']['reach20'][1]:.2f} when whole shelters are resampled, `docs/model/within.json`). On the locked rescuers the reach is {HLK['reach20_x']['value']:.2f}× ({iv(HLK['reach20_x'], '%.2f')}).

**Run time and inputs.** About 25 minutes on a Kaggle CPU. Inputs: the competition data (the PetFinder.my adoption table and the Pawpularity table) and two embedding outputs, from the notebooks [what the cover photo tells us]({KAGGLE_COVER}) and [every photo, six image networks]({KAGGLE_VIEWS}). Without the embeddings the notebook still runs and each cell says what it skipped.

This is the data work behind **[Fur Boost](https://davidvivo-ia.github.io/fur-boost/)**, a free, in-browser tool for PetFinder.my shelters, sponsors and volunteers. Code: [github.com/davidvivo-ia/fur-boost](https://github.com/davidvivo-ia/fur-boost).
""")
code("""
# LIVE: imports, the warning filters, and the two competition tables
import glob, os, json, re, sys, warnings
import numpy as np, pandas as pd, matplotlib, matplotlib.pyplot as plt
import lightgbm as lgb, scipy, sklearn
from IPython.display import Markdown, display
from scipy.optimize import minimize
from sklearn.model_selection import GroupKFold, KFold
from sklearn.metrics import cohen_kappa_score, roc_auc_score, brier_score_loss, r2_score
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
# Only these warnings are silenced. None of them changes a number; any other warning is shown.
warnings.filterwarnings('ignore', category=FutureWarning)                             # notices from pandas and scikit-learn about future versions
warnings.filterwarnings('ignore', category=DeprecationWarning)
warnings.filterwarnings('ignore', message='X does not have valid feature names')      # a model fitted on a DataFrame and scored on an array
warnings.filterwarnings('ignore', message='.*categorical_feature.*')                  # LightGBM, when a categorical column is named at fit time

def find(pattern, local):
    hits = sorted(glob.glob('/kaggle/input/**/' + pattern, recursive=True))
    return hits[0] if hits else local
ADOPT = find('petfinder-adoption-prediction/train/train.csv', 'data/adopt_train.csv')
PAW = find('petfinder-pawpularity-score/train.csv', 'data/paw_train.csv')
d = pd.read_csv(ADOPT); d['Description'] = d['Description'].fillna('')
paw = pd.read_csv(PAW)
print(ADOPT, d.shape, '|', PAW, paw.shape)
""")
md(f"""
## How to read and rerun this notebook

**Every code cell says where its numbers come from.** Its first line is a comment that starts with `LIVE:` (computed in this run, from the inputs) or `STORED:` (copied from a file of `docs/model/` in the repository when the notebook was generated, with the script that wrote the file and the command to rerun it). Cells that write one of the repository's scripts to a file must start with `%%writefile`, so their label is on the second line; their input is folded and a line above each says what the script does. Sentences that read a result are written by the cell that holds it.

**Versions.** The next cell prints the library versions of this run. The stored figures of `docs/model/headline.json` were made with Python {HV['python']}, numpy {HV['numpy']}, pandas {HV['pandas']}, scikit-learn {HV['scikit_learn']}, LightGBM {HV['lightgbm']} and scipy {HV['scipy']}. Another version of LightGBM or scikit-learn can move a figure in the third decimal.

**What is seeded.**
- *Splits.* The five folds grouped by rescuer (`GroupKFold`) involve no random draw. The random folds of the careless test in section 3 and the Pawpularity folds of section 8 use seed 0; the two extra splits of the full model use seeds 1 and 2.
- *Models.* The LightGBM models written in this notebook's own cells set no `random_state`. LightGBM then uses its built-in default seeds, so a rerun on the same version repeats the figures. The app model (`train/app_model_v2.py`, section 4) and `train/headline.py` set `random_state` {H['settings']['seed']}; the figures the two store for the app model differ by at most {H['shipped_check']['largest_gap_to_model_meta']:.0e}. CatBoost in the full model uses seed 0, the text components (SVD) seed 0.
- *Stored intervals.* `train/headline.py` resamples rescuers with seed {H['settings']['seed']}. Its folds keep rescuer accounts that share a cover photo or a copied description together, as the shipped model's do: AUC {HCV['auc']['value']:.4f}, the figure of the shipped model's own file ({R_APP['auc']:.4f}). On folds grouped by rescuer only the same model reads {H['cv_rescuer_folds_as_first_published']['auc']['value']:.4f}. The first published run (no fixed seed, rescuer-only folds, with the rescuer's listing count among the inputs) gave {H['published_check']['model_meta_json']['auc']:.4f}; it is recorded, not rerun.
- *Other random draws.* Tie-breaks in the budget replays (seeds 0 and 1), the permutation test of section 11 (seed 0, {LVJ['fee']['robustness']['permutations']:,} shuffles), the bot simulation (seed 7) and the month-to-month spread of the cost model (seed 11).
- *Not controlled.* The number of CPU threads and the library versions of the Kaggle image.
""")
code("""
# LIVE: prints the library versions of this run
import platform
print('python', platform.python_version(), '| numpy', np.__version__, '| pandas', pd.__version__, '| lightgbm', lgb.__version__,
      '| scikit-learn', sklearn.__version__, '| scipy', scipy.__version__, '| matplotlib', matplotlib.__version__)
""")
md(f"""
**The parts, in order**

| Part | Question | Sections |
|---|---|---|
| 1 | Who will wait? Which listings are likely to still be waiting after 100 days (`AdoptionSpeed = 4`), against simple baselines, on locked rescuers and by subgroup | 1 to 5 |
| 2 | Attacks on our own number, and the ideas that failed | 6 |
| 3 | What is worth paying for? Page views or the picture, which photo leads, nine things a rescuer can change, a free adoption | 7 to 13 |
| 4 | Where RM 1,000 of boosts lands | 14 |
| 5 | Cost per 1,000 users | 15 to 17 |
| | Limitations, summary, and an appendix (the five-class score and the ONNX export) | end |

**What is computed here and what is not**

| Sections | Needs | If it is missing |
|---|---|---|
| 1 to 3, 7, 8, 11 to 13, 15 to 17 | the two competition tables | always run |
| 4, 5, 6 (shared photos), 9, 14 (replay) | the output of [what the cover photo tells us]({KAGGLE_COVER}), added as an input | the cell prints a note and the rest still runs |
| 4 with the app's current photo network | `adopt_dinos16.npy`, written by `notebook/fur-boost-small-photo-networks.ipynb` of the repository | section 4 falls back to the earlier network (MobileNetV3-small) and says so |
| 5 with the published photo features | the output of [every photo, six image networks]({KAGGLE_VIEWS}) | section 5 falls back to cover-photo features |
| 3 (baselines), 4 (locked rescuers, subgroups), 6 (audit table and chart, failed ideas), 10 (cover swap), 14 (chart) | a GPU, or minutes of reruns that need every photo's features | **not computed here**: a `STORED` cell holds the numbers copied from a file of the repository and says how to reproduce them |

The app ships the model trained with the repository's library versions (AUC {R_APP['auc']:.3f}, same-shelter AUC {R_APP['within_auc']:.3f}, {R_APP['reach20']:.2f}× reach with a 20% budget).

Everything in parts 2 and 3 compares listings that already exist. These are comparisons, not experiments: nothing was assigned at random.
""")
md("""
# Part 1. Who will wait
""")
md("""
## 1. Why validation must be grouped by rescuer
One rescuer can post hundreds of listings. If the same rescuer appears in train and test, a model learns *who* posted rather than *what* helps, and the score looks better than it will be for a new shelter.
""")
md(f"""
### The target
`AdoptionSpeed` has five classes. This notebook predicts the last one.

| Class | Meaning in the competition data | Listings |
|---|---|---|
| 0 | adopted on the day it was listed | {TGT['adoption_speed_counts']['0']:,} |
| 1 | adopted in 1 to 7 days | {TGT['adoption_speed_counts']['1']:,} |
| 2 | adopted in 8 to 30 days | {TGT['adoption_speed_counts']['2']:,} |
| 3 | adopted in 31 to 90 days | {TGT['adoption_speed_counts']['3']:,} |
| 4 | no adoption after 100 days of being listed | {TGT['adoption_speed_counts']['4']:,} |

**Long stay = class 4 = not adopted within 100 days.** It includes animals that were never adopted inside the data window, so it does not mean "adopted after 100 days". {TGT['class_4_listings']:,} of {TGT['listings']:,} listings are in it ({100 * TGT['class_4_share']:.1f}%). The counts in this table are stored (`docs/model/headline.json`, written by `train/headline.py`); the next cell prints the same counts from the data.
""")
code("""
# LIVE: counts the rescuers, prints the class counts and defines the long-stay target (AdoptionSpeed 4)
rc = d.groupby('RescuerID').size()
print('rescuers:', len(rc), '| median listings per rescuer:', rc.median(), '| largest:', rc.max())
print('share of listings from the 10 biggest rescuers: %.1f%%' % (100 * rc.nlargest(10).sum() / len(d)))
print('AdoptionSpeed class counts:', d.AdoptionSpeed.value_counts().sort_index().to_dict())
y_speed = d.AdoptionSpeed.values
y_long = (y_speed == 4).astype(int)
groups = d.RescuerID.values
print('long-stay base rate: %.3f' % y_long.mean())
""")
md("## 2. Features\nOnly fields a shelter types into a listing form, plus simple text signals. `rescuer_listings` is the number of listings the rescuer has in the whole table. The first form model (section 3) and the full offline model read it; the app model no longer does (section 4), because a new or one-time rescuer has no history and the count includes listings posted later. Here it also finds the shelters with 10 or more listings (section 14).")
code("""
# LIVE: builds the 29 form inputs of the first form model from the competition table (the app model reads 28 of them: all but rescuer_listings)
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
md("## 3. Long-stay risk model from the listing form\nThis is the first model the app shipped, with the rescuer's listing count among its inputs, and the base of the one it runs now (section 4), which leaves that count out. Monotone constraints make sure the model never says that *adding* photos, a video, words, a name or a health treatment makes a pet wait longer. That keeps the app's advice sensible.")
code("""
# LIVE: form-only long-stay model (LightGBM, monotone), 5 folds grouped by rescuer: AUC, Brier score and calibration by decile
MONO = {'vacc_yes': -1, 'deworm_yes': -1, 'steril_yes': -1, 'photos': -1, 'videos': -1, 'desc_words': -1, 'has_name': -1}
P = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1,
         colsample_bytree=0.7, monotone_constraints=[MONO.get(c, 0) for c in COLS], monotone_constraints_method='advanced', verbose=-1)
gkf = GroupKFold(n_splits=5)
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
### Baselines: how much of this does a simple model get?
A score means little without the simplest things it could be compared with. The table is stored: `train/headline.py` scored each baseline out of fold on the same five folds, grouped by rescuer with accounts that share a cover photo or a copied description kept together. That is stricter than the folds of the live cells, so the form-only LightGBM row reads a little lower here than in the cell above. The last two rows are the app model of section 4.
""")
code(stored('BASELINES', 'headline', 'baseline table for the long-stay target, every model out of fold on the same 5 folds, grouped by rescuer with linked accounts kept together (script: train/headline.py).',
            HEADLINE_WHY, HEADLINE_HOW, pick=lambda h: h['baselines']) + """

bl_gap = lambda b: '%.3f (%.3f to %.3f)' % (b['app_minus_this_auc']['value'], *b['app_minus_this_auc']['ci95']) if b.get('app_minus_this_auc', {}).get('value') else ''
display(pd.DataFrame([(b['model'], round(b['auc'], 3), round(b['same_shelter_auc'], 3), round(b['brier'], 4), round(b['reach20_x'], 2), bl_gap(b)) for b in BASELINES],
                     columns=['Model (stored; out of fold, same folds)', 'AUC', 'Same-shelter AUC', 'Brier score', 'Reach with a 20% budget (× random)', 'App model minus this model, AUC (95% interval)']).set_index('Model (stored; out of fold, same folds)'))
bl = lambda words: next(b for b in BASELINES if words in b['model'])
bl_hot, bl_num, bl_gbm, bl_app, bl_age, bl_cnt = bl('one-hot'), bl('codes as numbers'), bl('LightGBM on the'), bl('App model: form'), bl('Age alone'), bl('listing count alone')
display(Markdown(f'''**Reading these stored figures.** No row but the last reads the rescuer's listing count. A logistic regression on the {bl_hot['model'].split(' form inputs')[0].split()[-1]} form inputs, with the categories one-hot encoded, reaches AUC {bl_hot['auc']:.3f}. That is only about {bl_hot['app_minus_this_auc']['value']:.2f} behind the app model ({bl_app['auc']:.3f}; 95% interval of the gap {bl_hot['app_minus_this_auc']['ci95'][0]:.3f} to {bl_hot['app_minus_this_auc']['ci95'][1]:.3f}). With the category codes fed in as numbers the same regression stops at {bl_num['auc']:.3f}, so the encoding matters more than the kind of model, and LightGBM on the form ({bl_gbm['auc']:.3f}) is no better than the one-hot regression overall. What the description and the cover photo add shows inside a shelter, where the app model has a same-shelter AUC of {bl_app['same_shelter_auc']:.3f} against {bl_hot['same_shelter_auc']:.3f} for the one-hot regression, and reaches {bl_app['reach20_x']:.2f}× against {bl_hot['reach20_x']:.2f}× with a 20% budget. Age alone gives AUC {bl_age['auc']:.3f}. The rescuer's listing count alone tells shelters apart (AUC {bl_cnt['auc']:.3f}) but cannot rank the animals of one shelter (same-shelter AUC {bl_cnt['same_shelter_auc']:.3f}), because they all share the count.'''))
""")
md("""
### The same model, tested carelessly
Section 1 said the folds must be grouped by rescuer. This is how much a random split would flatter the very same model.
""")
code("""
# LIVE: the same form-only model scored with random folds, with and without the rescuer identity, against the grouped folds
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
md("""
## 4. The app model: the estimate also reads the description and the cover photo
The form-only model knows how long a description is, not what it says, and how many photos there are, not what they show. The app model adds two scores a browser can compute by itself:

- **Description score**: a logistic model on 2,000 words and word pairs of the pet's name and description.
- **Cover photo score**: a logistic model on the DINO ViT-S/16 embedding of the cover photo, the network the photo picker ships ({MB} MB with 8-bit weights). Until 23 December 2026 the app used MobileNetV3-small (3.7 MB); `notebook/fur-boost-small-photo-networks.ipynb` compares eight small networks and is where the new one was chosen.

Both are *stacked* out of fold. Inside each of the 5 rescuer-grouped folds, the scores for the training rows come from a second, inner grouped split, so the gradient boosting model on top never sees a score that knew the pet's own answer. Every training row is used twice, once with its photo score and once with the photo hidden, so the same model works before a shelter has added a photo.

### Two leaks in the text, and how we close them
""".replace('{MB}', '%.0f' % BACKBONE_MB))
code("""
# LIVE: counts listings whose text tells the ending, and the share of long-stayers among them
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

The next cells are the training code of the repository, written to files and run as they are (each file gets one added first line, the comment that labels the cell).
""")
hidden('`train/listing.py`: what every long-stay model here shares, the 29 form inputs, the cleaning of the text (the two leaks above) and the scorecard (AUC, same-shelter AUC, reach).')
code(source('listing.py', 'writes train/listing.py of the repository to a file; app_model_v2.py and full_model.py import it'), hide=True)
hidden('`train/onnx_to_trees.py`: turns the exported tree model into the compact JSON that the web app scores in plain JavaScript.')
code(source('onnx_to_trees.py', 'writes train/onnx_to_trees.py of the repository to a file; app_model_v2.py calls it when it exports the model'), hide=True)
hidden('`train/app_model_v2.py`: trains the app model (form, description score, cover photo score, stacked out of fold), prints its scores and writes the files the app loads.')
code(source('app_model_v2.py', 'writes train/app_model_v2.py of the repository to a file; the next cell runs it'), hide=True)
code("""
# LIVE: finds the photo embeddings, defines run() for the repository scripts, then trains and exports the app model with app_model_v2.py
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
    print('Photo embeddings not found. Add the output of the photo notebook as an input to run sections 4, 5, 9 and parts of 6 and 14.')
""")
code("""
# LIVE: reads the scores app_model_v2.py just wrote (app_model/model_meta.json): the model's steps, its subgroups and the duplicate-cover check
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
The same script once more, stopped after the held-out scores (`OOF_OUT`), which it saves for sections 12 and 13. Each listing's score comes from a model that never saw its rescuer. The file has two equal columns: the second used to be the model without the rescuer's listing count, which is now the only model.
""")
code("""
# LIVE: reruns app_model_v2.py up to the held-out scores and saves them (oof_app.npy) for sections 12 and 13
OOF = os.path.abspath('oof_app.npy'); HAVE_OOF = False
if HAVE_EMB:
    HAVE_OOF = run('app_model_v2.py', EMB, RUN + '/unused', RUN + '/unused/text_scores.json', tail=4, OOF_OUT=OOF) and os.path.exists(OOF)
    if HAVE_OOF: print('held-out scores saved:', np.load(OOF).shape)
""")
md("""
### The same model on locked rescuers
Cross-validation was looked at many times while the model was designed. So one rescuer in five, picked by a hash of its id, was set aside; the app model was trained on the other four fifths and scored on the locked ones, which were set aside before the final figures. The figures are stored (`train/headline.py`), with 95% intervals from resampling whole rescuers.
""")
code(stored('LOCKED', 'headline', 'the app model in cross-validation and on the locked rescuers, with 95% intervals (script: train/headline.py).',
            HEADLINE_WHY, HEADLINE_HOW, pick=lambda h: {k: h[k] for k in ('cross_validated', 'locked')}) + """

cvr, lkr = LOCKED['cross_validated'], LOCKED['locked']
lk_fmt = lambda v, f: (f + ' (' + f + ' to ' + f + ')') % (v['value'], *v['ci95'])
LK_ROWS = [('AUC', 'auc', '%.3f'), ('Same-shelter AUC', 'same_shelter_auc', '%.3f'), ('Brier score', 'brier', '%.4f'),
           ('Reach with a 20% budget (× random)', 'reach20_x', '%.2f'), ('Share of long-stayers reached with a 20% budget', 'reach20_share', '%.3f')]
display(pd.DataFrame([(n, lk_fmt(cvr[k], f), lk_fmt(lkr[k], f)) for n, k, f in LK_ROWS]
                     + [('Brier score of always predicting the base rate', '%.4f' % cvr['brier_of_base_rate'], '%.4f' % lkr['brier_of_base_rate']),
                        ('Listings scored', '%d' % cvr['listings'], '%d' % lkr['listings']), ('Rescuers', '%d' % cvr['rescuers'], '%d' % lkr['rescuers']),
                        ('Shelters with 10 or more listings', '%d' % cvr['shelters_10plus'], '%d' % lkr['shelters_10plus']),
                        ('Share that waited 100+ days', '%.1f%%' % (100 * cvr['long_stay_rate']), '%.1f%%' % (100 * lkr['long_stay_rate']))],
                     columns=['Stored figure (95% interval)', 'Cross-validation, 5 folds grouped by rescuer (linked accounts together)', 'Locked rescuers, set aside before the final figures']).set_index('Stored figure (95% interval)'))
display(Markdown(f'''**Reading these stored figures.**
- **The model is weaker on the locked rescuers.** AUC {lkr['auc']['value']:.3f} against {cvr['auc']['value']:.3f} in cross-validation, and the reach with a 20% budget is {lkr['reach20_x']['value']:.2f}× against {cvr['reach20_x']['value']:.2f}×. The intervals overlap, so the size of the drop is not settled, but every locked figure is the lower one.
- **The same-shelter figure is uncertain.** It is {lkr['same_shelter_auc']['value']:.3f} with an interval from {lkr['same_shelter_auc']['ci95'][0]:.3f} to {lkr['same_shelter_auc']['ci95'][1]:.3f}: only {lkr['shelters_10plus']} locked shelters have 10 or more listings ({lkr['listings_in_shelters_10plus']:,} listings), against {cvr['shelters_10plus']} in cross-validation.
- **What the comparison is.** Both columns score rescuers the model did not train on. The locked model saw four fifths of the rescuers, and the locked rescuers have more long-stayers ({100 * lkr['long_stay_rate']:.1f}% against {100 * cvr['long_stay_rate']:.1f}%). The lock was chosen by a hash, not by us, but it was set aside after the model had been designed: it is a check, not a pre-registration. A shelter new to the tool should expect the locked column, not the cross-validated one.'''))
""")
md("""
### Who the ranking reaches, and how well the estimate is calibrated
A ranking that is good on average can still pass over a kind of animal. The stored table below (`train/headline.py`, same held-out scores) gives, for each subgroup, the share of its true long-stayers that a 20% budget reaches, in two ways: inside each shelter with 10 or more listings (one animal in five boosted per shelter), and with one budget over all listings. The calibration slope is 1 when the estimate is neither too bold nor too timid; the script flags a subgroup when its slope is under 0.85 or over 1.15.
""")
code(stored('FAIR', 'headline', 'long-stayers reached per subgroup with a 20% budget, and the calibration slope, overall and per subgroup (script: train/headline.py).',
            HEADLINE_WHY, HEADLINE_HOW, width=260,
            pick=lambda h: {'fairness': {'budget_percent': h['fairness']['budget_percent'], 'overall': h['fairness']['overall'],
                                         'subgroups': [{k: s[k] for k in ('split', 'group', 'n', 'long_stayers', 'long_stayers_in_shelters_10plus', 'reached_inside_shelter', 'reached_inside_shelter_ci95',
                                                                           'reached_one_budget', 'reached_one_budget_ci95')} for s in h['fairness']['subgroups']]},
                            'calibration': {'overall': {k: h['calibration']['overall'][k] for k in ('observed', 'predicted', 'slope', 'slope_ci95', 'ece10')},
                                            'subgroups': [{k: s[k] for k in ('split', 'group', 'observed', 'predicted', 'slope', 'slope_ci95', 'flag')} for s in h['calibration']['subgroups']],
                                            'flagged': h['calibration']['flagged']}}) + """

fo, co = FAIR['fairness']['overall'], FAIR['calibration']['overall']
cal_of = {(s['split'], s['group']): s for s in FAIR['calibration']['subgroups']}
pct3 = lambda v, ci: '%.0f%% (%.0f to %.0f)' % (100 * v, 100 * ci[0], 100 * ci[1])
slope3 = lambda c: '%.2f (%.2f to %.2f)' % (c['slope'], *c['slope_ci95'])
fair_rows = [('All listings', '', '', '%.1f%%' % (100 * co['observed']), '%.0f%%' % (100 * fo['reached_inside_shelter']), '%.0f%%' % (100 * fo['reached_one_budget']), slope3(co), '')]; under = []; inside_only = []
for s in FAIR['fairness']['subgroups']:
    c = cal_of[(s['split'], s['group'])]
    low = s['reached_inside_shelter_ci95'][1] < fo['reached_inside_shelter'] and s['reached_one_budget_ci95'][1] < fo['reached_one_budget']   # interval wholly below the overall figure, both ways
    if low: under.append((s, c))
    elif s['reached_inside_shelter_ci95'][1] < fo['reached_inside_shelter']: inside_only.append(s)
    fair_rows.append((s['split'], s['group'], '%d' % s['n'], '%.1f%%' % (100 * c['observed']), pct3(s['reached_inside_shelter'], s['reached_inside_shelter_ci95']),
                      pct3(s['reached_one_budget'], s['reached_one_budget_ci95']), slope3(c), ' and '.join(t for t, on in (('under-reached', low), ('slope flagged', c['flag'])) if on)))
display(pd.DataFrame(fair_rows, columns=['Split', 'Group', 'Listings', 'Waited 100+ days', 'Long-stayers reached inside their shelter (95% interval)',
                                         'Long-stayers reached, one budget over all listings (95% interval)', 'Calibration slope (95% interval)', 'Note']).set_index(['Split', 'Group']))
flagged = [c for c in FAIR['calibration']['subgroups'] if c['flag']]
display(Markdown(f'''**Reading these stored figures** (budget: {FAIR['fairness']['budget_percent']}% of the animals).
- **Under-reached groups.** A group is marked when its interval lies wholly below the figure for all listings on both measures. They are: '''
    + '; '.join(f"{s['split'].lower()}: {s['group'].lower()} ({100 * s['reached_inside_shelter']:.0f}% of their long-stayers reached inside their shelter, against {100 * fo['reached_inside_shelter']:.0f}% overall)" for s, c in under)
    + f'''. Long-stayers that are very young, cats or not of mixed breed are the ones this ranking passes over.
- **Why.** These are the groups where a long stay is rarest (''' + ', '.join(f"{100 * c['observed']:.0f}% for {s['group'].lower()}" for s, c in under) + f''', against {100 * co['observed']:.0f}% overall). The model scores them low, which is right on average, so their few long-stayers seldom make the top fifth. It is not a calibration fault: their slopes are ''' + ', '.join('%.2f' % c['slope'] for s, c in under) + f'''.
- **Inside a shelter only.** ''' + ('; '.join(f"{s['split'].lower()}: {s['group'].lower()} ({100 * s['reached_inside_shelter']:.0f}%, on {s['long_stayers_in_shelters_10plus']} long-stayers in shelters with 10 or more listings)" for s in inside_only) or 'No group') + f''' fall below the overall figure inside their shelter but not with one budget. They rest on few animals.
- **Calibration.** Overall slope {slope3(co)}, expected calibration error {100 * co['ece10']:.1f} points. Flagged by the script: ''' + ('; '.join(f"{c['split'].lower()}: {c['group'].lower()}, slope {slope3(c)}" for c in flagged) if flagged else 'no subgroup') + '''. The estimates there are a little too bold.
- **What follows.** A shelter or sponsor that wants the youngest animals, the cats or the animals listed with a named breed covered has to say so, for example by keeping part of the budget for them. The ranking alone will not do it. Small groups have wide intervals: read their rows with the interval, not the point.'''))
""")
md("""
## 5. How far can the ranking go? The full model
The app model has to fit in a browser. This section drops that limit to measure what each source of information adds, on the same folds:

1. the 29 form inputs;
2. 35 more things read off the listing (name and description style, fee per animal, health summary...);
3. a **shelter profile** built without outcomes: what this rescuer usually posts, and how this pet compares with the rescuer's other listings;
4. **text** scores from words, word pairs and character pieces, for three questions (100+ days, within a week, more than a month);
5. **photo** scores for the same three questions from CLIP ViT-L features of the cover photo and of all the listing's photos, a second network (Swin-L), and the Pawpularity appeal of the cover. These features come from the companion notebook [every photo, six image networks](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks). CLIP can read, so that notebook also tests that it is not reading words such as "ADOPTED" written on the photos;
6. two boosted models (LightGBM and CatBoost) with their ranks averaged.

It then repeats the first and last step on two more ways of splitting the rescuers, and ends with a scenario: what if the platform also knew how each rescuer's *other* listings ended?
""")
hidden('`train/full_model.py`: the full offline model. It adds listing features, a shelter profile, text scores and photo scores step by step, fits LightGBM and CatBoost, repeats the result on two more splits and runs the history scenario.')
code(source('full_model.py', 'writes train/full_model.py of the repository to a file; the cell after next runs it'), hide=True)
code("""
# LIVE: runs full_model.py on the photo features that are attached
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
# LIVE: reads the ladder.json full_model.py just wrote: chart of what each source of information adds, the three splits and the history scenario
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
# LIVE: writes the reading of the full model from the same ladder.json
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
md(f"""
# Part 2. Attacks on our own number

## 6. Five reruns of the full model, and the photos two tables share
A score above 0.80 on rescuers the model has never seen deserves suspicion. Two checks were already made above: random folds against grouped folds (section 3) and the same cover on two listings (section 4). `train/audit.py` goes further and reruns the full model of section 5 from scratch five ways.

**The audit is not computed in this notebook.** It takes about 20 minutes and needs the photo features of every photo. The next two cells hold the stored figures and build the table and the chart from them. The table's first row is a rerun on a laptop, which is why it reads {AUD['runs']['as published']['rungs'][FULL_KEY]['auc']:.3f} / {AUD['runs']['as published']['rungs'][FULL_KEY]['within_auc']:.3f} where the Kaggle run of section 5 gives {FULL['auc']:.3f} / {FULL['within_auc']:.3f}.
""")
code(stored('AUDIT', 'audit', 'five reruns of the full model, each from scratch (script: train/audit.py).', 'Five reruns of the full model take about 20 minutes and need the photo features of every photo.',
            'python train/audit.py emb views/clipl_both.npy,views/swinl_both.npy docs/model/audit.json  (emb/ is the output of the photo-embeddings notebook, views/ the output of the every-photo notebook).') + """

full = lambda name: list(AUDIT['runs'][name]['rungs'].values())[-1]          # the last step of each rerun is the full model
lk, ho = AUDIT['links'], AUDIT['holdout']
WHAT = {'as published': 'As published: 5 folds grouped by rescuer',
        'linked rescuers': f"Rescuers who share a cover photo or a copied description are kept together ({lk['rescuers_linked']} rescuers, {lk['listings_linked']:,} listings)",
        'nothing on rescuer': 'The model is told nothing about the rescuer: no listing count, no shelter profile',
        'photos shuffled': 'Control: every listing gets the photos of another, random listing',
        'locked rescuers': f"One rescuer in five, picked by a hash of its id and set aside before the final figures ({ho['listings']:,} listings)"}
display(pd.DataFrame([(WHAT[k], round(full(k)['auc'], 3), round(full(k)['within_auc'], 3)) for k in WHAT], columns=['What was changed', 'AUC', 'Same-shelter AUC']).set_index('What was changed'))
pub, (a0, a1), (b0, b1) = full('as published'), AUDIT['interval_published'], AUDIT['interval_locked']
no_photo = AUDIT['runs']['as published']['rungs']['+ description text']['auc']
display(Markdown(f'''**Reading these stored figures.**
- **Margin of error.** Resampling whole rescuers 1,000 times puts the published AUC between {a0:.3f} and {a1:.3f}. On the locked rescuers it is between {b0:.3f} and {b1:.3f}. The locked fifth was chosen by a hash, not by us, but it was set aside after the model had been designed, so it is a check and not a pre-registration.
- **Linked rescuers.** Keeping them on the same side of every split costs {pub['auc'] - full('linked rescuers')['auc']:.3f}.
- **The gain comes from the photos.** With shuffled photos the score falls back to {full('photos shuffled')['auc']:.3f}, the level of the model with no photos at all ({no_photo:.3f}).
- **What the rescuer is worth.** Knowing nothing about the rescuer costs {pub['auc'] - full('nothing on rescuer')['auc']:.3f}. The listing count is taken over the whole table, so for an early listing it includes animals posted later; a live platform would only know the count up to today.'''))
""")
code("""
# STORED: chart of the AUDIT figures held in the cell above (script: train/audit.py), the full model's AUC in each of the five reruns
AUD_NAMES = {'as published': 'As published', 'linked rescuers': 'Linked rescuers kept together', 'nothing on rescuer': 'Nothing known about the rescuer',
             'locked rescuers': 'Locked rescuers, set aside before the final figures', 'photos shuffled': 'Control: photos shuffled'}
AUD_IV = {'as published': AUDIT['interval_published'], 'locked rescuers': AUDIT['interval_locked']}
fig, ax = plt.subplots(figsize=(7.5, 3.4))
for i, k in enumerate(AUD_NAMES):
    yv = len(AUD_NAMES) - 1 - i; a = full(k)['auc']; c = '#8a8a8a' if k == 'photos shuffled' else '#257de0'
    if k in AUD_IV: ax.plot(AUD_IV[k], [yv, yv], color=c, lw=2, solid_capstyle='round')
    ax.plot(a, yv, 'o', color=c, ms=8, zorder=3)
    ax.annotate('%.3f' % a, (a, yv), textcoords='offset points', xytext=(9, 0) if k == 'photos shuffled' else (0, 8), ha='left' if k == 'photos shuffled' else 'center',
                va='center' if k == 'photos shuffled' else 'baseline', fontsize=9, color='#191919')
ax.axvline(no_photo, color='#666666', lw=1, ls='--', zorder=1)
ax.annotate('same model with no photos: %.3f' % no_photo, (no_photo, len(AUD_NAMES) - 0.42), textcoords='offset points', xytext=(-5, 0), ha='right', va='center', fontsize=9, color='#666666')
ax.set_yticks(range(len(AUD_NAMES))); ax.set_yticklabels(list(AUD_NAMES.values())[::-1]); ax.set_ylim(-0.6, len(AUD_NAMES) - 0.1); ax.set_xlim(0.735, 0.85)
ax.set_xlabel('AUC of the full model (bar: 95% interval, stored for two reruns only)')
ax.grid(axis='x', color='#e5e5e5'); ax.set_axisbelow(True); [ax.spines[s].set_visible(False) for s in ('top', 'right', 'left')]; ax.tick_params(left=False)
fig.suptitle('Four reruns stay above the no-photo level; shuffling the photos falls back to it', x=0.01, ha='left', fontsize=11); fig.tight_layout(); plt.show()
print('Stored figures. The dashed line is the published run with no photos; the locked rerun has its own no-photo level, %.3f.' % AUDIT['runs']['locked rescuers']['rungs']['+ description text']['auc'])
""")
EARLIER, COST_OF_COUNT = H['with_rescuer_count_not_shipped'], H['with_rescuer_count_not_shipped']['shipped_minus_this']
md(f"""
### What the rescuer's listing count was worth, and one part of the audit that runs here
The app model reads nothing about the rescuer. An earlier version also read the rescuer's listing count and is **not shipped**. Stored figures (`docs/model/headline.json`, `with_rescuer_count_not_shipped`): with the count, AUC {EARLIER['cross_validated']['auc']['value']:.3f} cross-validated and {EARLIER['locked']['auc']['value']:.3f} on the rescuers set aside; without it, {HCV['auc']['value']:.3f} and {HLK['auc']['value']:.3f}. Removing the input cost {abs(COST_OF_COUNT['cross_validated']['auc']['value']):.3f} of AUC cross-validated (paired 95% interval {COST_OF_COUNT['cross_validated']['auc']['ci95'][0]:+.3f} to {COST_OF_COUNT['cross_validated']['auc']['ci95'][1]:+.3f}) and {abs(COST_OF_COUNT['locked']['auc']['value']):.3f} on the rescuers set aside ({COST_OF_COUNT['locked']['auc']['ci95'][0]:+.3f} to {COST_OF_COUNT['locked']['auc']['ci95'][1]:+.3f}). Inside a shelter every animal has the same count, so the reach with a 20% budget did not change: {HCV['reach20_x']['value']:.2f}× and {HLK['reach20_x']['value']:.2f}×.

`train/photo_twins.py` checks a figure that section 8 uses: some adoption cover photos are also among the Pawpularity photos that train the appeal score, so the appeal head is retrained without them. Section 9 reuses the first half of the same script.
""")
hidden('`train/photo_twins.py`: finds the cover photos that also appear among the Pawpularity photos and refits the appeal score without them.')
code(source('photo_twins.py', 'writes train/photo_twins.py of the repository to a file; the next cell runs it and traffic.py (section 9) reuses its first half'), hide=True)
code("""
# LIVE: runs photo_twins.py and reads its twins.json
if HAVE_EMB and run('photo_twins.py', EMB, os.path.abspath('twins.json'), tail=4):
    TWn = json.load(open('twins.json')); t_all, t_clean, t_none = TWn['runs'].values()
    display(Markdown(f"**Shared photos.** {TWn['covers_with_twin']:,} cover photos also appear among the {TWn['paw_photos']:,} Pawpularity photos that train the appeal score. "
                     f"Retrained without them, one standard deviation of appeal still goes with {t_clean['points']:+.1f} points of long-stay risk inside the same rescuer "
                     f"(standard error {t_clean['se']:.1f}; {t_all['points']:+.1f} before), and {t_none['points']:+.1f} when those listings are left out as well. The app's risk model does not use Pawpularity."))
elif not HAVE_EMB:
    print('This check needs the photo embeddings (see the inputs table near the top).')
""")
md("""
### What we tried and did not keep
A model that is tuned until the score stops rising reports its luck as skill. Each idea below was run once on the published folds and compared with the same model without it, and it was to be kept only if the gain was more than twice its noise (one standard error, from resampling whole rescuers 300 times). The log is stored.
""")
code(stored('TRIED', 'tried', 'log of the ideas that were tried on the full model and not kept (script: train/full_model.py with TRIED=1).',
            'It refits the full model once per idea (about 6 minutes) and needs the photo features of every photo.',
            'TRIED=1 python train/full_model.py emb docs/model/tried.json') + """

display(pd.DataFrame([('Baseline: one slow LightGBM on the published inputs', '%.4f' % TRIED['base_auc'], '', '', '')]
                     + [(t['change'], '%.4f' % t['auc'], '%+.4f' % t['gain'], '%.4f' % t['se'], 'yes' if t['adopted'] else 'no') for t in TRIED['tried']],
                     columns=['Idea (stored)', 'AUC', 'Gain', 'Noise (one standard error)', 'Kept']).set_index('Idea (stored)'))
best = max(TRIED['tried'], key=lambda t: t['gain']); kept = [t for t in TRIED['tried'] if t['adopted']]
display(Markdown(f"**Reading these stored figures.** {len(kept)} of the {len(TRIED['tried'])} ideas cleared the rule. The largest gain, {best['gain']:+.4f} for \\"{best['change']}\\", is about as large as its own noise ({best['se']:.4f}). "
                 "More model on the same inputs does not move the score; the steps that did move it were new information (the description, then every photo)."))
""")
md("""
# Part 3. What is worth paying for
""")
md("## 7. What the model says an edit is worth, and what the same rescuer shows\nThe form-only model of section 3 says more photos and longer descriptions cut the risk. But good rescuers do everything well. Comparing pets **from the same rescuer, same species and same age band** removes most of that.")
code("""
# LIVE: fits the form-only model on every listing (m_all), then compares its what-ifs with the raw gap and the gap inside the same rescuer
m_all = lgb.LGBMClassifier(**P).fit(X, y_long)                # the form-only model fitted on every listing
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
# LIVE: how much of the Pawpularity score the 12 photo flags predict (5 random folds, seed 0)
flags = [c for c in paw.columns if c not in ('Id', 'Pawpularity')]
oofp = np.zeros(len(paw))
for tr, va in KFold(5, shuffle=True, random_state=0).split(paw):
    oofp[va] = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=7, verbose=-1).fit(paw[flags].iloc[tr], paw.Pawpularity.iloc[tr]).predict(paw[flags].iloc[va])
print('R2 from flags alone: %.3f' % r2_score(paw.Pawpularity, oofp))
""")
md(f"Flags explain almost none of the variance, so Fur Boost does **not** sell photo-checklist advice. What is in the photo needs an image model. The companion notebook, [what the cover photo tells us](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings), fits an appeal score on the Pawpularity photos; one standard deviation more appeal on the cover goes with {TW_PUB['points']:+.1f} points of long-stay risk inside the same rescuer (standard error {TW_PUB['se']:.1f}; section 6 reran this figure). That score powers the app's cover photo picker. The next three sections ask what it is about the photo.")
md("""
## 9. Page views or the picture? These data cannot separate them
A boost can buy two things: more people seeing a listing, or a better listing. The data cannot separate the two, and this section shows how close it gets. Some adoption covers are also in the Pawpularity data, so for those listings we know the real Pawpularity score, which PetFinder.my derives from page views.

`train/traffic.py` finds those shared covers (it reuses the first half of `train/photo_twins.py`, written to a file in section 6), then compares listings of the same rescuer with the animal held fixed by the form-only risk. The look of the photo is scored by an appeal head trained without the shared pictures.
""")
hidden('`train/traffic.py`: compares the real Pawpularity score and the predicted look of the photo as predictors of a long stay, inside the same rescuer.')
code(source('traffic.py', 'writes train/traffic.py of the repository to a file; the next cell runs it'), hide=True)
code("""
# LIVE: runs traffic.py and reads the traffic.json it writes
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
    print('This section needs the photo embeddings (see the inputs table near the top).')
""")
md("""
**Limits.** This is a comparison, not an experiment, on the small set of listings whose cover is in both tables. A long wait can itself add page views, which would hide a real effect of visibility. It is still the reason a boost in the app starts with the cover photo and not with promotion.
""")
md(f"""
## 10. The same animal, a different cover
"A better picture goes with a shorter wait" can mean two things: adopters like the animal, or the picture is a good one. Only the second can be changed. To separate them, every photo of every listing was scored and each animal's cover was compared with its own other photos, inside the same rescuer and with the animal's fields held fixed.

**The test that was written down before the run.** If only the animal mattered and every photo showed it equally well, the cover, the second and the third photo would count the same. If photos simply mattered less the further down they sit, the second would count more than the third. The result is neither: the cover counts more, and the second counts like the third.

**Two checks added after that run**, so they are not part of the test written down beforehand. The first result left an objection open: the cover might just be a cleaner measurement of the animal, because the score was fitted on covers or because rescuers lead with the clearest picture. So the score was refitted on second photos and on third photos, and each slot was checked for how well it measures the animal. The gap between cover and second photo is {CSL['heads']['covers']['cover_minus_second']['points']:.2f}, {CSL['heads']['second photos']['cover_minus_second']['points']:.2f} and {CSL['heads']['third photos']['cover_minus_second']['points']:.2f} points with the score fitted on covers, second photos and third photos, and the three slots measure the animal equally well ({CSL['reliability']['slots']['cover']['r']:.2f}, {CSL['reliability']['slots']['second']['r']:.2f}, {CSL['reliability']['slots']['third']['r']:.2f}). The gap is not an artefact of where the score was fitted or of a cleaner measurement. It is still a comparison, not an experiment.

**None of this is computed in this notebook.** It scores every photo with a GPU. The next two cells hold the stored figures and build the tables from them.
""")
code(stored('COVER_SWAP', 'cover_swap', 'the cover against the second and third photo of the same animal (script: train/make_nb_cover.py, which builds the GPU notebook). Uses the long-stay rate of this run for the last two bullets.', 'Scoring every photo of every listing needs a GPU (about 50 minutes).',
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
- The cover's score is the stronger predictor, and the second counts like the third. The next cell checks whether that is the slot or only a cleaner measurement of the animal. Cover minus second: {show(cms)}, p = {p_of(cms):.3f}. Second minus third: {show(l3['second_minus_third'])}, p = {p_of(l3['second_minus_third']):.2f}.
- The appeal score, fitted on the Pawpularity photos without the {COVER_SWAP['pawpularity_photos_shared_and_left_out']:,} that are also adoption photos, gives the same pattern, weaker (cover minus second {show(a3['cover_minus_second'])}, p = {p_of(a3['cover_minus_second']):.2f}).
- Only {100 * ls['cover_is_own_best_share']:.0f}% of listings lead with their best-scoring photo.
- What a swap is worth: the cover-minus-second figure times the gap between the two photos, about {gain_median:.1f} points for the median listing and {gain_mean:.1f} on average, on a base of {100 * base_rate:.0f}%. That is an upper estimate, because the best of several noisy scores always looks further ahead than it is.
- It is a comparison, not an experiment. A rescuer who picks covers well may do other things well for that animal. PetFinder.my could test it directly: put the best-scoring photo first on a random half of the listings where it is not already first. Seeing a gain of {gain_mean:.1f} points four times out of five needs about {round(per_half, -3):,.0f} listings in each half.'''))
""")
code(stored('COVER_SLOT', 'cover_slot', 'the cover-minus-second gap with the photo score fitted on covers, on second photos and on third photos, and how well each slot measures the animal (script: train/make_nb_cover.py, section 3 of the notebook it builds).',
            'It scores every photo of every listing with a GPU (the stored run took 8,709 seconds).',
            'run notebook/fur-boost-cover-swap.ipynb of the repository (built by `python train/make_nb_cover.py`) on Kaggle with a GPU; its section 3 prints these figures.') + """

hd, rel = COVER_SLOT['heads'], COVER_SLOT['reliability']; show2 = lambda v: '%+.2f (±%.2f)' % (v['points'], v['se'])
display(pd.DataFrame([(k, show2(v['cover']), show2(v['second']), show2(v['third']), show2(v['cover_minus_second']), '%.3f' % p_of(v['cover_minus_second']), show2(v['second_minus_third'])) for k, v in hd.items()],
                     columns=['Long-stay photo score fitted on', 'The cover photo', 'The second photo', 'The third photo', 'Cover minus second', 'p, cover minus second', 'Second minus third']).set_index('Long-stay photo score fitted on'))
display(pd.DataFrame([(k, '%.2f (%.2f to %.2f)' % (v['r'], v['low'], v['high'])) for k, v in rel['slots'].items()],
                     columns=['Photo', 'Correlation of its score with ' + rel['against'] + ' (95% interval)']).set_index('Photo'))
g1, g2, g3 = (hd[k]['cover_minus_second'] for k in ('covers', 'second photos', 'third photos')); rs = rel['slots']
display(Markdown(f'''**Reading these stored figures** ({COVER_SLOT['listings']:,} listings with three or more photos; points of waiting 100+ days per standard deviation of a photo's score, ± one standard error).
- **Not an artefact of where the score was fitted.** Cover minus second is {show2(g1)} with the score fitted on covers, {show2(g2)} fitted on second photos and {show2(g3)} fitted on third photos (p = {p_of(g1):.3f}, {p_of(g2):.3f}, {p_of(g3):.3f}).
- **Where it is fitted does matter a little for that slot.** Fitted on third photos, the third photo counts {hd['third photos']['third']['points']:.2f} against {hd['covers']['third']['points']:.2f} when fitted on covers. The cover still leads in every row.
- **Not a cleaner measurement.** On {rel['listings']:,} listings with five or more photos, the score of the cover, the second and the third photo follow {rel['against']} equally closely: {rs['cover']['r']:.2f}, {rs['second']['r']:.2f} and {rs['third']['r']:.2f}.
- **Still observational.** These checks remove two explanations, not all of them. A rescuer who picks covers well may do other things well for that animal, and adopters may simply see the cover first. Only the random-half test described above settles it.'''))
""")
md("""
## 11. Nine things a rescuer or a sponsor can change
A boost should pay for something that gets the animal home sooner. `train/levers.py` compares listings of the same rescuer on nine things that can be changed: the fee, three kinds of vet care, listing as a group, a name, photos, a video and the length of the description. It tests 12 terms, because each kind of vet care also has the answer "not sure".

What is held fixed about the animal is exactly this: its age (log), species, sex, size, coat length, whether it is healthy, a yes or no for mixed breed (breed code 307) and a yes or no for black as the main colour. It is not the full breed or colour. The script reruns the fee comparison with a yes or no for every primary breed, and that figure is quoted below.

The script is written to a file and run as it is. Its printout also has the animal's own traits, the same comparison for young and older animals, and a check of whether free listings differ in the animal's fixed traits.
""")
hidden('`train/levers.py`: the within-rescuer comparison of the 12 terms, and the stress tests of the fee result (leave-one-rescuer-out, permutation inside rescuers, Holm correction, more controls).')
code(source('levers.py', 'writes train/levers.py of the repository to a file; the next cell runs it'), hide=True)
code("""
# LIVE: runs levers.py, reads the levers.json it writes, and builds the table with the script's own figures (Holm correction over all terms, permutation p)
from scipy.stats import norm
run('levers.py', os.path.abspath('levers.json'), *([OOF] if HAVE_OOF else []))
LV = json.load(open('levers.json')); RB = LV['fee']['robustness']
TERMS = {'free': 'No adoption fee, against a fee', 'vacc': 'Vaccinated, against not vaccinated', 'vacc_unsure': 'Vaccination "not sure", against not vaccinated',
         'deworm': 'Dewormed, against not dewormed', 'deworm_unsure': 'Deworming "not sure", against not dewormed', 'steril': 'Sterilised, against not sterilised',
         'steril_unsure': 'Sterilisation "not sure", against not sterilised', 'group': 'Listed as a group', 'named': 'Has a name',
         'lphotos': 'More photos (per 2.7 times as many)', 'video': 'Has a video', 'lwords': 'Longer description (per 2.7 times as many words)'}
lev = pd.DataFrame([(TERMS.get(k, k), v['points'], v['se']) for k, v in LV['levers'].items()], index=list(LV['levers']),
                   columns=['What can be changed', 'Chance of waiting 100+ days (points)', 'Standard error'])
lev['p, this test alone'] = 2 * norm.sf(abs(lev.iloc[:, 1] / lev.iloc[:, 2]))            # two-sided, normal approximation: the script's own p before correction
lev['p, Holm over all %d terms' % RB['levers_tested']] = [RB['holm'][k] for k in lev.index]   # written by levers.py
lev['Reading, after correction'] = np.where(lev.iloc[:, 4] >= 0.05, 'No difference established', np.where(lev.iloc[:, 1] < 0, 'Goes with a shorter wait', 'Goes with a longer wait'))
display(lev.round({lev.columns[1]: 1, lev.columns[2]: 1, lev.columns[3]: 3, lev.columns[4]: 3}).set_index('What can be changed'))
free, ster = lev.loc['free'], lev.loc['steril']; top10 = RB['without_most_informative_rescuers']['10']; mc = list(RB['more_controls'].values())[0]
display(Markdown(f'''**Reading this** ({LV['listings']:,} listings of {LV['rescuers']:,} rescuers with two or more listings; {RB['levers_tested']} terms tested).
- **No adoption fee** goes with {free.iloc[1]:+.2f} points (standard error {free.iloc[2]:.2f}). Alone, p = {RB['p_unadjusted']:.3f}; shuffling the fee among the listings of each rescuer {RB['permutations']:,} times gives p = {RB['permutation_p']:.3f}. After Holm's correction for the {RB['levers_tested']} terms, p = {RB['p_holm']:.2f}: suggestive, not established.
- **It rests on few rescuers.** {RB['rescuers_with_both']} rescuers list both free and paid animals. Without the 10 that carry most of the comparison the figure is {top10['points']:+.2f} ({top10['se']:.2f}). With a yes or no for every primary breed added to the controls it is {mc['points']:+.2f} ({mc['se']:.2f}).
- **Sterilised** animals wait longer ({ster.iloc[1]:+.1f} points, Holm p = {ster.iloc[4]:.3f}). That is more likely about which animals a rescuer sterilises than about the operation.
- Vaccination, deworming, a name, a group listing, more photos, a video and a longer description show no difference inside the same rescuer. Vet care is still worth funding for the animal; it is not what these listings show getting it home sooner.
- The tenth thing that can be changed is which photo leads (section 10): {CMS} points per standard deviation, from a separate run, so it is not in this table or in the correction.'''))
""".replace('{CMS}', "{-COVER_SWAP['long_stay_score']['three_plus']['cover_minus_second']['points']:+.1f}"))
code("""
# LIVE: forest plot of the table above (this run's levers.json, written by levers.py): points with 95% intervals, sorted
SHORT = {'free': 'No adoption fee', 'vacc': 'Vaccinated', 'vacc_unsure': 'Vaccination "not sure"', 'deworm': 'Dewormed', 'deworm_unsure': 'Deworming "not sure"', 'steril': 'Sterilised',
         'steril_unsure': 'Sterilisation "not sure"', 'group': 'Listed as a group', 'named': 'Has a name', 'lphotos': 'More photos (2.7 times as many)', 'video': 'Has a video', 'lwords': 'Longer description (2.7 times the words)'}
fp = lev.sort_values(lev.columns[1], ascending=False); pts, half = fp.iloc[:, 1].values, 1.96 * fp.iloc[:, 2].values; yy = np.arange(len(fp))
cols = ['#257de0' if k == 'free' else '#8a8a8a' for k in fp.index]
fig, ax = plt.subplots(figsize=(7.5, 4.8))
ax.axvline(0, color='#191919', lw=1, zorder=1)
ax.hlines(yy, pts - half, pts + half, colors=cols, lw=2, zorder=2); ax.scatter(pts, yy, c=cols, s=48, zorder=3)
for x, h_, y_, k in zip(pts, half, yy, fp.index):
    ax.annotate('%+.1f' % x + (' (Holm p = %.2f)' % RB['p_holm'] if k == 'free' else ''), (1.0, y_), xycoords=ax.get_yaxis_transform(), ha='right', va='center', fontsize=9, color='#191919')
ax.set_yticks(yy); ax.set_yticklabels([SHORT.get(k, k) for k in fp.index]); ax.set_ylim(-0.7, len(fp) - 0.3)
lo_x, hi_x = (pts - half).min(), (pts + half).max(); ax.set_xlim(lo_x - 1, hi_x + (hi_x - lo_x) * 0.45)
fig.supxlabel('Change in the chance of waiting 100+ days, percentage points (bar: 95% interval)\\nleft of zero: shorter wait        right of zero: longer wait', fontsize=10)
ax.grid(axis='x', color='#e5e5e5'); ax.set_axisbelow(True); [ax.spines[s].set_visible(False) for s in ('top', 'right', 'left')]; ax.tick_params(left=False)
fig.suptitle('Inside the same rescuer, only a waived fee has its whole interval on the shorter-wait side', x=0.01, ha='left', fontsize=11); fig.tight_layout(); plt.show()
""")
md("""
## 12. A free adoption, and its limits
Section 11 is why a sponsor in the app can cover the adoption fee of a paid listing, as a pledge charged only once the adoption has held for 14 days. The same run says how far that goes.
""")
code("""
# LIVE: the fee comparison by size of fee and by half of predicted risk, from the levers.json of section 11
fee = LV['fee']; band = fee['paid_bands_vs_free']; show = lambda v: '%+.1f (±%.1f)' % (v['points'], v['se'])
halves = list(fee['halves'].values()); clear_halves = sum(abs(v['points'] / v['se']) > 1.96 for v in halves); same_sign = len({v['points'] < 0 for v in halves}) <= 1
display(pd.DataFrame([('Fee up to RM 50, against free', show(band['up_to_50'])), ('Fee of RM 51 to 150, against free', show(band['51_to_150'])), ('Fee over RM 150, against free', show(band['over_150']))]
                     + [('No fee against a fee, ' + k, show(v)) for k, v in fee['halves'].items()],
                     columns=['Comparison inside the same rescuer', 'Chance of waiting 100+ days, points (± one standard error)']))
display(Markdown(f'''**The limits, stated plainly.**
- {100 * fee['paid_share']:.0f}% of listings ask a fee (median RM {fee['median_fee_rm']:.0f}), so this lever exists for about one animal in {1 / fee['paid_share']:.0f}. {LV['rescuers_with_both']['free']} rescuers list both free and paid animals, and the comparison rests on them.
- Small fees make no clear difference ({show(band['up_to_50'])} points for fees up to RM 50 against free); larger ones do ({show(band['51_to_150'])} for RM 51 to 150).
''' + (f"- Split into the lower and the higher half of predicted risk (held-out scores of section 4), free against paid is {show(fee['halves']['lower-risk half'])} and {show(fee['halves']['higher-risk half'])}: "
        + ('the sign is the same in both and neither half is clear by itself' if clear_halves == 0 and same_sign else 'the two halves do not tell the same story' if not same_sign else 'at least one half is clear by itself') + ".\\n" if fee['halves'] else
       "- The split by predicted risk needs the held-out scores of section 4, which were not available in this run.\\n") +
'''- One of %d terms tested: p = %.3f alone, %.3f by permutation, %.2f after Holm's correction (section 11).
- It is a comparison, not an experiment: a rescuer may waive the fee for animals that would have gone quickly anyway. Sponsored and waived fees are common in shelters elsewhere; what is added here is who gets it (the animals the model ranks as likely to wait) and when the money moves (only on adoption).''' % (RB['levers_tested'], RB['p_unadjusted'], RB['permutation_p'], RB['p_holm'])))
""")
md("""
## 13. What other studies found, checked here
Published work on shelter listings comes from Australia and the United States. Before borrowing any of it, `train/outside.py` repeats each claim on the PetFinder.my listings, comparing animals of the same rescuer with the animal held fixed. The word rows use listings with an English description.

- Words of restriction ("no kids", "only pet") go with a longer wait: [Nakamura et al. 2019](https://pmc.ncbi.nlm.nih.gov/articles/PMC6680599), 70,733 dogs.
- Words of risk ("protective", "shy") go with a longer wait, and saying who the animal gets along with goes with a shorter one: [ACM ACI, 38,694 profiles](https://dl.acm.org/doi/full/10.1145/3859975.3859976).
- A listing with no adoption fee waits less: [programmes summarised by Best Friends](https://bestfriends.org/network/resources-tools/reduced-fee-adoptions-why-they-work).
- Black animals wait longer: mixed evidence.
""")
hidden('`train/outside.py`: repeats four claims from published shelter studies on these listings, inside the same rescuer.')
code(source('outside.py', 'writes train/outside.py of the repository to a file; the next cell runs it'), hide=True)
code("""
# LIVE: runs outside.py and reads the outside.json it writes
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
md("""
# Part 4. Where RM 1,000 of boosts lands
""")
md("""
## 14. Who gets reached with a limited boost budget?
A shelter can only give extra help to a few animals. This section compares ways of picking them, using held-out predictions only: first the form-only model of section 3, which always runs, then the app model of section 4.
The strictest test is **inside each shelter**: among a shelter's own animals, how many true long-stayers does a 20% budget reach?
""")
code("""
# LIVE: budget replay with the form-only model: reach across all listings (curve) and inside each shelter with 10 or more listings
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
The app model of section 4 repeats the replay inside every shelter with 10 or more listings: each shelter boosts one animal in five, chosen by five rules. The table is written by `train/app_model_v2.py` into `app_model/impact.json`, the file the app's Impact tab reads.
""")
code("""
# LIVE: reads app_model/impact.json, written by app_model_v2.py in section 4: where RM 1,000 lands under five rules
if HAVE_EMB:
    IM = json.load(open('app_model/impact.json')); al = IM['allocation']; rm = lambda v: 'RM %.0f' % (1000 * v)
    display(pd.DataFrame([(k, rm(v)) for k, v in al.items()], columns=['Who gets the boosts', 'Of RM 1,000, reaches a pet that really waited 100+ days']).set_index('Who gets the boosts'))
    display(Markdown(f"Replayed on {IM['pets']:,} held-out listings in {IM['shelters']} shelters. Of every RM 1,000, {rm(al['Fur Boost ranking'])} reach an animal that really waited more than 100 days "
                     f"when the ranking chooses, against {rm(al['Random choice'])} at random and {rm(al['Oldest animals first'])} when the oldest go first. That is {IM['within_shelter_lift_20']:.2f}× random choice "
                     f"({IM['within_shelter_lift_20_no_photo']:.2f}× with no photos, {IM['within_shelter_lift_20_form_only']:.2f}× from the form alone). "
                     "The rest is not lost: it helps an animal that would have found a home anyway."))
else:
    print('The replay with the app model needs the photo embeddings (see the inputs table near the top).')
""")
code(stored('RM1000', 'impact', 'chart of where RM 1,000 of boosts lands under each rule, for the app model (script: train/app_model_v2.py, which writes impact.json).',
            'the replay with the app model needs the photo embeddings, and this chart has to render without them.',
            'python train/app_model_v2.py emb docs/model tests/fixtures/text_scores.json  (writes docs/model/impact.json).',
            pick=lambda j: {k: j[k] for k in ('allocation', 'shelters', 'pets')}) + '\n'
     + stored('RM1000_IV', 'within', '95% intervals for the same replay, from resampling whole shelters (script: train/within.py).',
              'it needs the held-out scores of the app model.',
              'OOF_OUT=oof.npy python train/app_model_v2.py emb out out/text_scores.json; python train/within.py oof.npy docs/model/within.json',
              pick=lambda j: {'interval_95': {k: j['interval_95'][k] for k in ('ranking', 'oldest_first', 'ranking_minus_oldest')}, 'point': {'ranking_minus_oldest': j['point']['ranking_minus_oldest']}, 'resamples': j['resamples']}) + """

alloc = RM1000['allocation']; ref = 1000 * alloc['Random choice']; IVK = {'Fur Boost ranking': 'ranking', 'Oldest animals first': 'oldest_first'}
bars = sorted(((k, 1000 * v) for k, v in alloc.items() if k != 'Random choice'), key=lambda kv: kv[1])
fig, ax = plt.subplots(figsize=(7.5, 3.2))
for i, (k, v) in enumerate(bars):
    ax.barh(i, v, height=0.6, color='#257de0' if k == 'Fur Boost ranking' else '#9c9c9c'); end = v
    if k in IVK:
        lo, hi = (1000 * x for x in RM1000_IV['interval_95'][IVK[k]]); ax.plot([lo, hi], [i, i], color='#191919', lw=1.5); end = hi
    ax.annotate('RM %.0f' % v, (end if end > 1.15 * ref else max(end, ref), i), textcoords='offset points', xytext=(6, 0), va='center', fontsize=10, color='#191919')
ax.axvline(ref, color='#191919', lw=1, ls='--')
ax.annotate('random choice: RM %.0f' % ref, (ref, len(bars) - 0.42), textcoords='offset points', xytext=(5, 0), va='center', fontsize=9, color='#191919')
ax.set_yticks(range(len(bars))); ax.set_yticklabels([k for k, v in bars]); ax.set_ylim(-0.6, len(bars) - 0.1); ax.set_xlim(0, 1000 * max(max(alloc.values()), RM1000_IV['interval_95']['ranking'][1]) * 1.18)
ax.set_xlabel('RM of every RM 1,000 of boosts that reach an animal that really waited 100+ days\\n(black bar: 95% interval from resampling shelters, stored for two rules only)')
[ax.spines[s].set_visible(False) for s in ('top', 'right', 'left')]; ax.tick_params(left=False)
fig.suptitle('The ranking puts about twice as much of the money on long-stayers as random choice', x=0.01, ha='left', fontsize=11); fig.tight_layout(); plt.show()
rmo, (rlo, rhi) = RM1000_IV['point']['ranking_minus_oldest'], RM1000_IV['interval_95']['ranking_minus_oldest']
display(Markdown(f"**Reading this stored chart** ({RM1000['pets']:,} held-out listings in {RM1000['shelters']} shelters with 10 or more listings; each shelter boosts one animal in five). The ranking sends RM {1000 * alloc['Fur Boost ranking']:.0f} of every RM 1,000 to an animal that really waited 100+ days, "
                 f"{alloc['Fur Boost ranking'] / alloc['Random choice']:.2f} times random choice (RM {ref:.0f}). Against the best simple rule, oldest first, it is RM {1000 * rmo:.0f} more (95% interval RM {1000 * rlo:.0f} to RM {1000 * rhi:.0f}, resampling whole shelters {RM1000_IV['resamples']:,} times). "
                 "Choosing by the number of photos is no better than random. If the embeddings are attached, the table above shows this run's figures for the same replay."))
""")
md("""
# Part 5. Cost per 1,000 users
""")
md("""
## 15. Paw Quest: a stress test of the behaviour model the app no longer uses, and what the rules alone do
Community rewards and a sponsor's matching pool attract scripts. No public click logs exist for PetFinder.my, so we do **not** claim real-world accuracy. We simulate honest and scripted sessions from stated assumptions, train a small logistic model on three bot families, and test it on two families it never saw. The app shipped this model once and has since removed it; the reading below says why.
""")
hidden('`train/botfilter.py`: simulates honest and scripted sessions, trains the small behaviour model (since removed from the app) on three bot families, tests it on two it never saw, and prints where it fails.')
code(script('botfilter.py', "main('botfilter.json')", 'runs the bot-filter simulation of train/botfilter.py (seed 7) and prints its results; a simulation, not a measurement'), hide=True)
md("""
**Reading this.** The behaviour model was removed from the app. It missed careful scripts: it caught almost none of the two families it had not seen. It could also pause an honest user whose taps land in the centre of a button; this simulation does not measure that (its honest sessions are paused {P}% of the time), so it is a reason of design, not a figure. The app now protects the money with rules only: a timing check on presses, a cap of 5 counted actions per device per day, and a matching pool that pays only for actions the shelter has confirmed.

What the rules alone do, in the scenario of the script: the stored file gives {A}% of the pool reaching bots with no control, and its other rows all include the removed model (down to {F}). The rules-only figures below are not in `docs/model/botfilter.json`; they are the same arithmetic as `train/botfilter.py` with the model's pass rates taken out, worked out when this notebook was generated: 50 bots and 950 honest users doing 2 actions a day (1,900 honest actions). With the cap, 50 × 5 = 250 bot actions, so 250 / (250 + 1,900) = {C}% of the pool. With the cap and confirmation, where the script assumes 90% of fake actions fail, 25 / (25 + 1,900) = {V}%. The timing check is left out of this arithmetic, so it rests on the cap and the confirmation alone. A simulation from stated assumptions, not a measurement.
""".replace('{P}', '%.2f' % (100 * BOT['human_false_pause_rate'])).replace('{A}', '%.0f' % (100 * LEAK[0])).replace('{F}', '%.1f%%' % (100 * LEAK[-1])).replace('{C}', '%.1f' % (100 * RULES_CAP)).replace('{V}', '%.1f' % (100 * RULES_VERIFIED)))
md("""
## 16. Funds raised per 1,000 monthly users
Fur Boost has no users yet, so nothing here is measured: it is arithmetic on stated cases, from gifts only. The share who give is 1.3% in the expected case (M+R Benchmarks 2026, animal welfare), 1.6% in the high case (the same study across all sectors) and 0.3% in the low case (our assumption); gift sizes are the app's three buttons; the payment fee is RM 1 per FPX transfer. A sponsor's matching pool (RM 2 per verified action, capped at RM 300 a month for the whole site) is hypothetical and is not in the figures. The targeting gain is the one measured in section 14: the app model's if section 4 ran, the form-only model's otherwise.
""")
hidden('`train/funnel.py`: works out what reaches shelters per 1,000 users in the low, expected and high case, on each payment rail, and writes `funnel.json`, which the cell after it reads.')
code("# LIVE: saves the form-only targeting gain of section 14, then runs the cost model of train/funnel.py (seed 11) on the app model's gain if section 4 ran\n"
     "json.dump({'within': {'20': [h.model.sum() / h.long.sum(), h['random'].sum() / h.long.sum()]}, 'within_base_rate': h.long.sum() / big.sum()}, open('impact.json', 'w'))   # form-only model, section 14\n"
     "IMPACT = 'app_model/impact.json' if HAVE_EMB and os.path.exists('app_model/impact.json') else 'impact.json'\n" + script('funnel.py', "main(IMPACT, 'funnel.json')", 'the script of train/funnel.py follows, as it is').replace('# LIVE: ', '# ', 1), hide=True)
code("""
# LIVE: reads the funnel.json written by the cell above: what reaches shelters per 1,000 users on each payment rail
FU = json.load(open('funnel.json')); three = lambda v, f='%.0f': ', '.join(f % x for x in v)
give = FU['conversion_pct']
display(pd.DataFrame([(v['label'], '%.1f%%' % v['fee_share_pct'][1], 'RM ' + three(v['net_to_shelters_rm'])) for v in FU['rails'].values()],
                     columns=['Payment fee', 'Lost from gifts (expected case)', f'Reaches shelters per 1,000 users (low, expected, high case: {give[0]}%, {give[1]}%, {give[2]}% give)']).set_index('Payment fee'))
net, cover = FU['net_to_shelters_rm'], FU['partner_cost_to_cover_fees_rm']
display(Markdown(f'''**Reading this.** Each list above is the low, expected and high case ({give[0]}%, {give[1]}%, {give[2]}% give). Gifts only: the hypothetical matching pool is not in any figure.
- By FPX, the expected case sends about **RM {net[1]:.0f} per 1,000 users** to shelters (RM {net[0]:.0f} to RM {net[2]:.0f}). Payment fees take about {FU['fee_share_pct'][1]:.0f}% of gifts. Hosting and inference cost RM {FU['running_cost_rm']} up to about {FU['hosting']['ceiling_users_rounded']:,} monthly users.
- Covering every fee would cost a partner about RM {cover['fpx'][1]:.0f} a month per 1,000 users by FPX and RM {cover['qr'][1]:.1f} by QR.
- Because boosts go to the animals the model ranks highest, the same money reaches {FU['lift_vs_random_at_20pct']:.2f}× more true long-stayers than untargeted giving ({'app model' if IMPACT.startswith('app_model') else 'form-only model'}): {three(FU['long_stayers_reached']['fur_boost'], '%.1f')} a month against {three(FU['long_stayers_reached']['random'], '%.1f')}.'''))
""")
md(f"""
## 17. Cost
| Item | Cost |
|---|---|
| Hosting (GitHub Pages, static) | RM 0 up to about {J('funnel')['hosting']['ceiling_users_rounded']:,} monthly users (its soft limit of 100 GB a month, if one user in ten uses photos); a real gift is paid at a payment provider, not on this page |
| Inference (runs on the visitor's device: the risk and description models in plain JavaScript; the photo network, {BACKBONE_MB:.0f} MB, and its runtime load only when someone uses the photo picker and are kept by the browser) | RM 0 |
| Retraining (this notebook on a free Kaggle CPU, plus the photo notebooks on a free Kaggle GPU) | $0 on Kaggle |
| Payments in the demo | simulated |
""")
md(f"""
## Limitations
- **There are no dates in the data.** No listing date and no adoption date. The folds cannot follow time, so nothing here shows that the model holds as the platform changes, and a rescuer's past cannot be rebuilt (section 5 reports it as a scenario, not a result).
- **The target includes animals that were never adopted.** Class 4 is "not adopted within 100 days" ({TGT['class_4_listings']:,} of {TGT['listings']:,} listings). The data do not say which of them found a home later.
- **The rescuer's listing count uses the whole file.** For an early listing it counts animals the rescuer posted later, which a live platform would not know yet. Told nothing about the rescuer, the full model's AUC is {AUD_AUC['nothing on rescuer']:.3f} against {AUD_AUC['as published']:.3f} (stored audit, section 6).
- **The audit figures are stored, not rerun here.** The same holds for every cell that starts with `STORED:`: the baselines and the locked rescuers (sections 3 and 4), the subgroup table (section 4), the audit and the failed ideas (section 6), the cover swap and its two checks (section 10) and the chart of section 14. A reader can check them only by running the script each cell names.
- **Nothing here is an experiment.** Every "goes with" compares listings that already exist. The fee result rests on {LVJ['fee']['robustness']['rescuers_with_both']} rescuers and falls to {LVJ['fee']['robustness']['without_most_informative_rescuers']['10']['points']:+.1f} points without the 10 that carry most of it; the cover result is a comparison too.
- **Some figures rest on few shelters.** The locked same-shelter figure comes from {HLK['shelters_10plus']} shelters. In cross-validation the five largest shelters supply {100 * WI['pairs']['largest_five_share']:.0f}% of the pairs behind the same-shelter AUC (`docs/model/within.json`).
- **The lock is a check, not a pre-registration.** It was set aside after the model had been designed.
- **Sections 15 and 16 are simulations** from stated assumptions, not measurements: there are no click logs and no users yet.
""")
md(f"""
## Summary
The figures in this summary are those of the repository's own run (`docs/model/*.json`); the cells above print this run's.

- **Who will wait.** The app model, cross-validated with linked rescuers kept in one fold: AUC {HCV['auc']['value']:.3f} ({iv(HCV['auc'])}); inside one shelter, which is the ranking a shelter uses, {HCV['same_shelter_auc']['value']:.2f} (on rescuers set aside {HLK['same_shelter_auc']['value']:.2f}). In the first published run, with folds grouped by rescuer account only and no fixed seed: AUC {R_FORM['auc']:.2f} from the form alone, {R_APP['auc']:.2f} for the app model that also reads the description and the cover photo, {FULL['auc']:.2f} for the full offline model that reads every photo; inside one shelter {R_FORM['within_auc']:.2f}, {R_APP['within_auc']:.2f} and {FULL['within_auc']:.2f}. A one-hot logistic regression on the form is about {next(b for b in H['baselines'] if 'one-hot' in b['model'])['app_minus_this_auc']['value']:.2f} AUC behind the app model. On locked rescuers the app model's AUC is {HLK['auc']['value']:.3f} ({iv(HLK['auc'])}), against {HCV['auc']['value']:.3f} ({iv(HCV['auc'])}) in cross-validation. Long-stayers that are under 3 months old, cats or not of mixed breed are under-reached.
- **Attacks on our own number.** Rerun with linked rescuers kept together, with nothing about the rescuer, and on a locked fifth of rescuers, the full model's AUC is {AUD_AUC['linked rescuers']:.3f}, {AUD_AUC['nothing on rescuer']:.3f} and {AUD_AUC['locked rescuers']:.3f}, against {AUD_AUC['as published']:.3f} as published. With every listing given another listing's photos, a control, it falls to {AUD_AUC['photos shuffled']:.3f}. Resampling rescuers puts the published figure between {AUD['interval_published'][0]:.3f} and {AUD['interval_published'][1]:.3f}. These figures are stored, not recomputed here. Two text leaks were closed. Whether the photo network reads words written on the photos is tested in the companion notebook [every photo, six image networks]({KAGGLE_VIEWS}), not here.
- **What is worth paying for.** The look of the photo predicts the wait, and the noisy real page-view score adds nothing beyond it; the two cannot be separated here. The cover's score predicts better than the second photo's (cover minus second p = {pval(CMS):.3f}); the gap stays when the score is fitted on second or third photos and the three slots measure the animal equally well, so it is not a measurement artefact, but it is still a comparison. Of nine other things that can be changed, only a free adoption goes with a shorter wait; it rests on few rescuers, and after Holm's correction for the {LVJ['fee']['robustness']['levers_tested']} terms tested its p is {LVJ['fee']['robustness']['p_holm']:.2f}: a lead, not an established effect. Vaccination and deworming show no difference in the wait.
- **Where the money lands.** With a 20% budget inside a shelter, the app model reaches {HCV['reach20_x']['value']:.2f}× as many long-stayers as random choice in cross-validation ({iv(HCV['reach20_x'], '%.2f')}) and {HLK['reach20_x']['value']:.2f}× on rescuers set aside ({iv(HLK['reach20_x'], '%.2f')}). In the first published run it was {R_APP['reach20']:.2f}× ({R_FORM['reach20']:.2f}× from the form alone) and the full model {FULL['reach20']:.2f}×.
- **Cost.** Everything runs in the browser at zero running cost. The removed behaviour model's failures are reported, the rules-only figures are worked out in section 15, and funds per 1,000 users come with a range.
- All of parts 2 and 3 are comparisons on existing listings, not experiments. The one PetFinder.my can run is in section 10: put the best-scoring photo first on a random half.
""")
md("""
# Appendix
Two things that are not part of the argument: the competition's own five-class score, and the export of the first, form-only model.
""")
md("## A. Adoption speed (5 classes, quadratic weighted kappa)\nThe original competition scored all five classes. LightGBM regression on form fields plus TF-IDF→SVD text components fitted inside each fold, then class thresholds tuned for QWK. The thresholds are tuned on the same held-out predictions they are scored on, so this figure is a little optimistic. Nothing else in the notebook uses it.")
code("""
# LIVE: five-class adoption speed, LightGBM regression with thresholds tuned for quadratic weighted kappa, 5 folds grouped by rescuer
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
md("## B. Export of the form-only model (ONNX)\nKept as the baseline. The model the app runs today is trained and exported in section 4. `m_all` is the form-only model fitted on every listing in section 7.")
code("""
# LIVE: exports the form-only model m_all (fitted in section 7) to ONNX and checks the exported scores against LightGBM
try:
    warnings.filterwarnings('ignore', message='Since version 1.10, it is not needed to import enable_iterative_imputer')   # scikit-learn 1.10 notice, raised by the converter's import
    import onnxmltools, onnxruntime as ort
    from onnxmltools.convert.common.data_types import FloatTensorType
    onx = onnxmltools.convert_lightgbm(m_all, initial_types=[('x', FloatTensorType([None, len(COLS)]))], zipmap=False, target_opset=15)
    open('longstay.onnx', 'wb').write(onx.SerializeToString())
    quiet = ort.SessionOptions(); quiet.log_severity_level = 3    # errors only: the converter declares the label output with length 1, and ONNX Runtime notes that a batch of 500 is longer
    s = ort.InferenceSession('longstay.onnx', quiet)
    diff = np.abs(s.run(None, {'x': X.values[:500]})[1][:, 1] - m_all.predict_proba(X.iloc[:500])[:, 1]).max()
    print('ONNX size %.0f KB, max difference vs LightGBM %.1e' % (os.path.getsize('longstay.onnx') / 1024, diff))
except ImportError:
    print('pip install onnxmltools onnxruntime to export the model')
json.dump(dict(cols=COLS, kw=KW, auc=float(roc_auc_score(y_long, oof))), open('model_meta.json', 'w'))
""")
nb = nbf.v4.new_notebook(); nb.cells = C
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
for i, c in enumerate(C):          # every code cell says LIVE or STORED on its first line (second line under a %%writefile magic)
    if c.cell_type == 'code':
        lines = c.source.split('\n'); first = lines[1] if lines[0].startswith('%%writefile') else lines[0]
        assert first.startswith(('# LIVE: ', '# STORED: ')), (i, first)
OUT = f'{REPO}/notebook/fur-boost-analysis.ipynb'
nbf.validate(nb); nbf.write(nb, OUT); print('wrote', OUT, len(C), 'cells')
