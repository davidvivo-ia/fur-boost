"""Full long-stay model: how well can the ranking get when the model does not have to fit in a browser?

It answers three questions and writes the answers to one JSON file:
  1. ladder   what each source of information adds, one step at a time, on the same rescuer-grouped folds
  2. splits   whether the gain holds when the rescuers are split into folds in three different ways
  3. history  how much further the ranking goes if the platform also knows how a rescuer's other listings ended

Honesty rules, the same as for the app model:
  - every number is out of fold with folds grouped by RescuerID, so no rescuer is in both train and test;
  - text and photo scores (level 1) are fitted inside each training part with a second, inner grouped split;
  - words that give away the outcome ("adopted", "rehomed"...) are removed from every text feature;
  - a text term must be used by at least 20 different rescuers.

Usage (from a folder holding data/ and the embeddings; about 4 minutes on 4 cores):
  python train/full_model.py emb docs/model/ladder.json
Set ADOPT_CSV and PAW_CSV to read the two tables from other paths, and PHOTO_VIEWS to try other photo features.
"""
import json, os, sys, time, warnings
import numpy as np, pandas as pd, lightgbm as lgb
from catboost import CatBoostClassifier
from joblib import Parallel, delayed
from scipy.sparse import hstack
from scipy.stats import rankdata
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from listing import FORM, MONO, feats, tokens, texts, shared_terms, scorecard

warnings.filterwarnings('ignore'); os.environ.setdefault('PYTHONWARNINGS', 'ignore')
E, OUT = sys.argv[1], sys.argv[2]; t0 = time.time()
d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv')); d['Description'] = d['Description'].fillna('')
assert (pd.read_csv(f'{E}/adopt_ids.csv').PetID.values == d.PetID.values).all()
y = (d.AdoptionSpeed.values == 4).astype(int); spd = d.AdoptionSpeed.values; g = d.RescuerID.values
within, big = scorecard(y, g)
SPLITS = {'GroupKFold': list(GroupKFold(5).split(d, y, g)),
          'shuffled 1': list(StratifiedGroupKFold(5, shuffle=True, random_state=1).split(d, y, g)),
          'shuffled 2': list(StratifiedGroupKFold(5, shuffle=True, random_state=2).split(d, y, g))}
FOLDS = SPLITS['GroupKFold']                       # the folds behind every number published so far
# Switches used by train/audit.py to attack the numbers above (none is set in a normal run):
#   SPLIT_GROUPS   .npy with one group id per listing: rescuers linked by a shared cover photo or a copied description are one group
#   HOLDOUT        .npy with a boolean per listing: train on the rest, score these listings once
#   NO_RESCUER     leave out everything the model knows about the rescuer (listing count and shelter profile)
#   SHUFFLE_PHOTOS give every listing the photos of another, random listing (the photo gain must disappear)
#   TRIED          log of ideas that were tried and rejected: write each one's gain and its standard error and stop
#   AUDIT          write the three main rungs for this setting to the output file and stop
split_g = np.load(os.environ['SPLIT_GROUPS']) if os.environ.get('SPLIT_GROUPS') else g
if os.environ.get('SPLIT_GROUPS'): FOLDS = list(GroupKFold(5).split(d, y, split_g))
if os.environ.get('HOLDOUT'): held = np.load(os.environ['HOLDOUT']).astype(bool); FOLDS = [(np.flatnonzero(~held), np.flatnonzero(held))]


def card(p):
    wa, lift, _, _ = within(p); return dict(auc=float(roc_auc_score(y, p)), within_auc=float(wa), reach20=float(lift))


def show(name, p):
    c = card(p); print('%-58s AUC %.4f | within-shelter AUC %.4f | reach with 20%% budget %.2fx  (%d s)' % (name, c['auc'], c['within_auc'], c['reach20'], time.time() - t0), flush=True)
    return c


# ---------------------------------------------------------------- features
low = pd.Series([' '.join(tokens(s)) for s in d.Description])      # description without outcome words, for keyword counts


def more(d):
    """35 more things that can be read off the listing itself."""
    Z = feats(d).copy(); D = d.Description; nm = d.Name.fillna('')
    Z['desc_chars'] = D.str.len(); Z['desc_sent'] = D.str.count(r'[.!?]'); Z['desc_caps'] = D.str.count(r'[A-Z]') / (D.str.len() + 1)
    Z['desc_digits'] = D.str.count(r'\d'); Z['desc_excl'] = D.str.count('!'); Z['desc_uniq'] = low.apply(lambda s: len(set(s.split())))
    Z['desc_avgw'] = Z.desc_chars / (Z.desc_words + 1); Z['desc_phone'] = D.str.contains(r'\d{7,}|\d{3}[- ]\d{6,}').astype(int)
    Z['desc_nonascii'] = D.apply(lambda s: sum(ord(c) > 127 for c in s)) / (D.str.len() + 1)
    Z['desc_malay'] = low.str.count(r'\b(?:yang|dan|untuk|saya|kucing|anjing|sangat|boleh|tidak|sila|hubungi|comel|jantan|betina)\b')
    Z['name_len'] = nm.str.len(); Z['name_words'] = nm.str.split().str.len()
    Z['name_generic'] = nm.str.lower().str.contains(r'no name|unnamed|kitten|puppy|puppies|kittens|cat|dog|^\s*$').astype(int); Z['name_digit'] = nm.str.contains(r'\d').astype(int)
    Z['n_colors'] = (d[['Color1', 'Color2', 'Color3']] > 0).sum(1); Z['mixed'] = (d.Breed2 > 0).astype(int)
    Z['breed_freq'] = d.Breed1.map(d.Breed1.value_counts()); Z['state_freq'] = d.State.map(d.State.value_counts())
    Z['fee_per'] = d.Fee / d.Quantity; Z['free'] = (d.Fee == 0).astype(int); Z['age_y'] = d.Age // 12; Z['age_round'] = (d.Age % 12 == 0).astype(int)
    Z['photo_per'] = d.PhotoAmt / d.Quantity; Z['health_care'] = Z.vacc_yes + Z.deworm_yes + Z.steril_yes
    Z['unsure'] = (d.Vaccinated == 3).astype(int) + (d.Dewormed == 3).astype(int) + (d.Sterilized == 3).astype(int)
    for k, p in {'kw_adopt': r'adopt', 'kw_home': r'home|family', 'kw_rescue': r'rescue|stray|found|abandon', 'kw_sick': r'sick|injur|blind|skin|mange|accident',
                 'kw_spay': r'spay|neuter|steril', 'kw_contact': r'call|whatsapp|sms|contact|email', 'kw_cute': r'cute|adorable|beautiful|handsome|sweet',
                 'kw_breed': r'breed|pedigree|poodle|persian|husky|retriever|shih', 'kw_fee': r'fee|rm\s?\d', 'kw_indoor': r'indoor|cage|condo|apartment',
                 'kw_serious': r'serious|genuine|commit'}.items():
        Z[k] = low.str.contains(p).astype(int)
    return Z.astype(np.float32)


def shelter(d, Z):
    """What kind of rescuer this is and how this pet compares with the rescuer's other listings. Uses no outcomes."""
    R = pd.DataFrame(index=d.index); G = d.groupby('RescuerID'); n = G.PetID.transform('count')
    for c in ['Age', 'PhotoAmt', 'Fee', 'Quantity', 'VideoAmt']: R['r_mean_' + c] = G[c].transform('mean'); R['r_std_' + c] = G[c].transform('std').fillna(0)
    R['r_dog'] = G.Type.transform(lambda s: (s == 1).mean()); R['r_states'] = G.State.transform('nunique'); R['r_breeds'] = G.Breed1.transform('nunique')
    for c in ['desc_words', 'vacc_yes', 'steril_yes', 'has_name', 'pure_breed', 'desc_malay', 'free']: R['r_mean_' + c] = Z[c].groupby(d.RescuerID).transform('mean')
    R['r_dup_desc'] = d.groupby(['RescuerID', 'Description']).PetID.transform('count') / n
    for c in ['Age', 'PhotoAmt', 'Fee']: R['rel_' + c] = d[c] - R['r_mean_' + c]
    R['rel_desc'] = Z.desc_words - R.r_mean_desc_words; R['rank_age'] = G.Age.rank(pct=True); R['rank_photo'] = G.PhotoAmt.rank(pct=True)
    return R.astype(np.float32)


X = feats(d).values; Zf = more(d); Rf = shelter(d, Zf); Z = Zf.values; ZR = np.c_[Z, Rf.values]
if os.environ.get('NO_RESCUER'):
    keep = [c != 'rescuer_listings' for c in FORM]; X = X[:, keep]; Z = Zf.drop(columns='rescuer_listings').values; ZR = Z
    FORM = [c for c in FORM if c != 'rescuer_listings']

# Text: words and word pairs, plus character pieces (they catch misspellings and Malay), all on the cleaned text.
txt = texts(d); clean = [' '.join(tokens(s)) for s in txt]
words, n_w = shared_terms(txt, g, tokenizer=tokens, token_pattern=None, ngram_range=(1, 2), min_df=3)
chars, n_c = shared_terms(clean, g, analyzer='char_wb', ngram_range=(2, 5), min_df=5)
T = hstack([TfidfVectorizer(tokenizer=tokens, token_pattern=None, lowercase=False, ngram_range=(1, 2), sublinear_tf=True, vocabulary=words).fit_transform(txt),
            TfidfVectorizer(analyzer='char_wb', lowercase=False, ngram_range=(2, 5), sublinear_tf=True, vocabulary=chars).fit_transform(clean)]).tocsr()
print(f'text: {len(words)} of {n_w} word terms and {len(chars)} of {n_c} character terms are used by 20 or more rescuers', flush=True)

# Photos: embeddings of each cover photo from two ImageNet backbones (computed in the photo notebook), standardised.
# PHOTO_VIEWS (optional) swaps in other photo features: comma-separated .npy files with one row per listing, best first.
views = os.environ['PHOTO_VIEWS'].split(',') if os.environ.get('PHOTO_VIEWS') else [f'{E}/adopt_convnext_tiny.npy', f'{E}/adopt_mobilenet_v3_large.npy']
emb = [StandardScaler().fit_transform(np.load(p).astype(np.float32)) for p in views]; C_PHOTO = float(os.environ.get('PHOTO_C', 0.003))
PHOTO = 'photos (cover and all photos)' if os.environ.get('PHOTO_VIEWS') else 'cover photo'
# Pawpularity appeal of the cover photo: a ridge head trained on the separate Pawpularity photos, so it has seen no adoption outcome.
paw = pd.read_csv(os.environ.get('PAW_CSV', 'data/paw_train.csv')); assert (pd.read_csv(f'{E}/paw_ids.csv').Id.values == paw.Id.values).all(); Pw = np.load(f'{E}/paw_convnext_tiny.npy').astype(np.float32); sc = StandardScaler().fit(Pw)
appeal = Ridge(alpha=3000).fit(sc.transform(Pw), paw.Pawpularity.values).predict(sc.transform(np.load(f'{E}/adopt_convnext_tiny.npy').astype(np.float32)))

if os.environ.get('SHUFFLE_PHOTOS'):
    perm = np.random.default_rng(int(os.environ['SHUFFLE_PHOTOS'])).permutation(len(y)); emb = [e[perm] for e in emb]; appeal = appeal[perm]

# ---------------------------------------------------------------- level 1: one linear model per view and per question
TARGETS = {'long': y, 'fast': (spd <= 1).astype(int), 'slow': (spd >= 3).astype(int)}     # 100+ days, within a week, more than a month
L1 = {f'text_{k}': (T, 0.5, t) for k, t in TARGETS.items()} | {f'photo_{k}': (emb[0], C_PHOTO, t) for k, t in TARGETS.items()}
for i, e in enumerate(emb[1:], 2): L1[f'photo{i}_long'] = (e, C_PHOTO, y)
if os.environ.get('TRIED'):                                  # extra level-1 scores, only for the log of rejected ideas
    MORE = {'day': (spd == 0).astype(int), 'month': (spd <= 2).astype(int)}; PUBLISHED = list(L1)
    L1 |= {f'text_{k}': (T, 0.5, t) for k, t in MORE.items()} | {f'photo_{k}': (emb[0], C_PHOTO, t) for k, t in MORE.items()}
    for i, e in enumerate(emb[1:], 2): L1 |= {f'photo{i}_{k}': (e, C_PHOTO, t) for k, t in (TARGETS | MORE).items() if k != 'long'}
    QUESTIONS = list(L1); L1 |= {'photo_mlp': (emb[0], None, y), 'photo_knn': (emb[0], None, y)}
NAMES = list(L1); TEXT = [i for i, n in enumerate(NAMES) if n.startswith('text')]


def fit_pred(name, tr, te):
    M, C, t = L1[name]
    if C is not None: return LogisticRegression(C=C, max_iter=400).fit(M[tr], t[tr]).predict_proba(M[te])[:, 1]
    # the two non-linear photo heads tried by TRIED: 64 principal components, then a small neural net or the 50 nearest photos
    from sklearn.decomposition import PCA
    from sklearn.neural_network import MLPClassifier
    pc = PCA(64, random_state=0).fit(M[tr]); a, b = pc.transform(M[tr]), pc.transform(M[te])
    if name.endswith('_mlp'): return MLPClassifier((64,), alpha=1.0, max_iter=60, random_state=0).fit(a, t[tr]).predict_proba(b)[:, 1]
    a /= np.linalg.norm(a, axis=1, keepdims=True); b /= np.linalg.norm(b, axis=1, keepdims=True)
    return t[tr][np.argpartition(-(b @ a.T), 50, axis=1)[:, :50]].mean(1)


def level1(folds):
    """For each outer fold: scores for its training rows (made by 4 inner grouped folds) and for its held-out rows."""
    jobs = []
    for fi, (tr, va) in enumerate(folds):
        for name in NAMES:
            jobs += [(fi, name, 'in', tr[a], tr[b], b) for a, b in GroupKFold(4).split(tr, y[tr], split_g[tr])] + [(fi, name, 'out', tr, va, None)]
    preds = Parallel(n_jobs=4)(delayed(fit_pred)(name, a, b) for _, name, _, a, b, _ in jobs)
    S = {fi: (np.zeros((len(tr), len(NAMES))), np.zeros((len(va), len(NAMES)))) for fi, (tr, va) in enumerate(folds)}
    for (fi, name, kind, _, _, pos), p in zip(jobs, preds):
        if kind == 'in': S[fi][0][pos, NAMES.index(name)] = p
        else: S[fi][1][:, NAMES.index(name)] = p
    return S


# ---------------------------------------------------------------- level 2: gradient boosting on features + level-1 scores
P0 = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7, verbose=-1, n_jobs=4)
SLOW = {**P0, 'n_estimators': 900, 'learning_rate': 0.015, 'min_child_samples': 60, 'colsample_bytree': 0.5, 'reg_lambda': 5}
gbm = lambda **k: lgb.LGBMClassifier(**{**P0, **k})
cat = lambda: CatBoostClassifier(iterations=900, learning_rate=0.03, depth=6, l2_leaf_reg=5, rsm=0.5, verbose=0, thread_count=4, random_seed=0)
rank = lambda p: rankdata(p) / len(p)


def oof(make, folds, Xm, S=None, cols=None, extra=None):
    o = np.zeros(len(y))
    for fi, (tr, va) in enumerate(folds):
        a, b = Xm[tr], Xm[va]
        if S is not None: a, b = np.c_[a, S[fi][0][:, cols]], np.c_[b, S[fi][1][:, cols]]
        if extra is not None: a, b = np.c_[a, extra[tr]], np.c_[b, extra[va]]
        o[va] = make().fit(a, y[tr]).predict_proba(b)[:, 1]
    return o


def models(folds, S, steps=False):
    """Form-only model, the model without photos and the full model on one split; with steps=True also the steps in between."""
    out = {}; mono = [MONO.get(c, 0) for c in FORM]; every = list(range(len(NAMES)))
    out['form only: 29 inputs, monotone (the first app model)'] = oof(lambda: gbm(monotone_constraints=mono, monotone_constraints_method='advanced'), folds, X)
    if steps:
        out['+ 35 more listing features'] = oof(gbm, folds, Z)
        out['+ shelter profile (no outcomes)'] = oof(gbm, folds, ZR)
    out['+ description text'] = oof(gbm, folds, ZR, S, TEXT)
    if steps: out['+ ' + PHOTO] = oof(gbm, folds, ZR, S, every, appeal)
    a = oof(lambda: lgb.LGBMClassifier(**SLOW), folds, ZR, S, every, appeal); b = oof(cat, folds, ZR, S, every, appeal)
    out['full model: slower LightGBM + CatBoost, ranks averaged'] = (rank(a) + rank(b)) / 2
    return out, a


if os.environ.get('AUDIT'):
    out, _ = models(FOLDS, level1(FOLDS)); te = np.concatenate([va for _, va in FOLDS]); w_te, _ = scorecard(y[te], g[te])
    rungs = {k: dict(auc=float(roc_auc_score(y[te], p[te])), within_auc=float(w_te(p[te])[0]), reach20=float(w_te(p[te])[1])) for k, p in out.items()}
    for k, v in rungs.items(): print('%-58s AUC %.4f | within-shelter AUC %.4f | reach %.2fx' % (k, v['auc'], v['within_auc'], v['reach20']), flush=True)
    full = out['full model: slower LightGBM + CatBoost, ranks averaged']
    json.dump({'rungs': rungs, 'n': int(len(te)), 'rescuers': int(pd.Series(g[te]).nunique()), 'groups': int(pd.Series(split_g).nunique())}, open(OUT, 'w'), indent=1)
    np.save(OUT.replace('.json', '_oof.npy'), np.where(np.isin(np.arange(len(y)), te), full, np.nan)); print('wrote', OUT, '(%d s)' % (time.time() - t0)); sys.exit()

if os.environ.get('TRIED'):
    # Ideas that were tried on the published folds and NOT adopted. Each is compared with the published level 2 (one slow LightGBM)
    # on the same listings; the standard error comes from resampling whole rescuers 300 times. Rule: adopt only above two standard errors.
    S = level1(FOLDS); col = lambda names: [NAMES.index(n) for n in names]; slow = lambda **k: lgb.LGBMClassifier(**{**SLOW, **k})
    base = oof(slow, FOLDS, ZR, S, col(PUBLISHED), appeal); reg = np.zeros(len(y))
    for fi, (tr, va) in enumerate(FOLDS):
        A, B = S[fi][0][:, col(PUBLISHED)], S[fi][1][:, col(PUBLISHED)]
        reg[va] = lgb.LGBMRegressor(**SLOW).fit(np.c_[ZR[tr], A, appeal[tr]], spd[tr]).predict(np.c_[ZR[va], B, appeal[va]])
    runs = {'five questions per view instead of three': oof(slow, FOLDS, ZR, S, col(QUESTIONS), appeal),
            'plus a small neural net and nearest neighbours on the photos': oof(slow, FOLDS, ZR, S, list(range(len(NAMES))), appeal),
            'three seeds averaged': np.mean([rank(oof(lambda s=s: slow(random_state=s), FOLDS, ZR, S, col(PUBLISHED), appeal)) for s in (1, 2, 3)], 0),
            'extra-random trees, more of them': oof(lambda: slow(extra_trees=True, n_estimators=1400), FOLDS, ZR, S, col(PUBLISHED), appeal),
            'blend with a model of the full 0 to 4 speed scale': (rank(base) + rank(reg)) / 2}
    rng = np.random.default_rng(0); codes = pd.factorize(g)[0]; rows = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]
    draws = [np.concatenate([rows[k] for k in rng.integers(0, len(rows), len(rows))]) for _ in range(300)]
    b0 = np.array([roc_auc_score(y[i], base[i]) for i in draws]); out = {'base_auc': float(roc_auc_score(y, base)), 'tried': []}
    for name, p in runs.items():
        se = float((np.array([roc_auc_score(y[i], p[i]) for i in draws]) - b0).std()); gain = float(roc_auc_score(y, p) - out['base_auc'])
        out['tried'].append(dict(change=name, auc=float(roc_auc_score(y, p)), gain=gain, se=se, adopted=bool(gain > 2 * se)))
        print('%-62s AUC %.4f  gain %+.4f  se %.4f' % (name, out['tried'][-1]['auc'], gain, se), flush=True)
    json.dump(out, open(OUT, 'w'), indent=1); print('wrote', OUT, '(%d s)' % (time.time() - t0)); sys.exit()

res = {'ladder': [], 'splits': {}, 'alone': {}, 'history': {}}
S0 = level1(FOLDS); print('level-1 scores ready (%d s)' % (time.time() - t0), flush=True)
for name, j in [('description text alone', NAMES.index('text_long')), (PHOTO + ' alone', NAMES.index('photo_long'))]:
    p = np.zeros(len(y))
    for fi, (tr, va) in enumerate(FOLDS): p[va] = S0[fi][1][:, j]
    res['alone'][name] = show(name, p)
ladder, full_lgb = models(FOLDS, S0, steps=True)
for name, p in ladder.items(): res['ladder'].append({'step': name, **show(name, p)})
keys = [k for k in ladder if k.startswith(('form only', '+ description', 'full model'))]
res['splits']['GroupKFold'] = {k: card(ladder[k]) for k in keys}
for tag in ['shuffled 1', 'shuffled 2']:
    out, _ = models(SPLITS[tag], level1(SPLITS[tag])); res['splits'][tag] = {k: show(f'{tag}: {k}', p) for k, p in out.items()}
res['summary'] = {k: {m: {f: float(fn([res['splits'][s][k][m] for s in res['splits']])) for f, fn in [('mean', np.mean), ('min', min), ('max', max)]}
                      for m in ['auc', 'within_auc', 'reach20']} for k in keys}
for k, v in res['summary'].items(): print('3 splits  %-58s AUC %.4f (%.4f to %.4f) | within %.4f | reach %.2fx' % (k, v['auc']['mean'], v['auc']['min'], v['auc']['max'], v['within_auc']['mean'], v['reach20']['mean']))

# ---------------------------------------------------------------- what the platform's own history would add
# The data has no dates, so "the past" cannot be rebuilt. Instead each rescuer's listings are split at random in two halves and a pet
# only sees how the OTHER half ended (never its own outcome). Two versions bracket the truth:
#   all      every listing of the other half counts
#   careful  likely litter-mates and batch posts (same species, breed and age, or the same description) are left out,
#            because they were probably listed, and adopted, together with the pet being scored
key = (d.Type.astype(str) + '_' + d.Breed1.astype(str) + '_' + d.Age.astype(str)).values; desc = d.Description.values; typ = d.Type.values


def history(seed, careful):
    rng = np.random.default_rng(seed); H = np.zeros((len(d), 5))
    for _, idx in d.groupby('RescuerID').indices.items():
        half = np.zeros(len(idx), int); half[rng.permutation(len(idx))[: len(idx) // 2]] = 1
        for a, i in enumerate(idx):
            m = half != half[a]
            if careful: m = m & (key[idx] != key[i]) & (desc[idx] != desc[i])
            j = idx[m]; same = j[typ[j] == typ[i]]; H[i] = [len(j), y[j].sum(), spd[j].sum(), len(same), y[same].sum()]
    return H


for tag, careful in [('all other listings', False), ('without likely litter-mates', True)]:
    runs = []; every = list(range(len(NAMES)))
    for seed in range(2):
        H = history(seed, careful); o = np.zeros(len(y)); m = 5.0          # m: shrink short histories towards the average
        for fi, (tr, va) in enumerate(FOLDS):
            pr, ps = y[tr].mean(), spd[tr].mean()
            Hf = np.c_[H[:, 0], (H[:, 1] + m * pr) / (H[:, 0] + m), (H[:, 2] + m * ps) / (H[:, 0] + m), H[:, 3], (H[:, 4] + m * pr) / (H[:, 3] + m)]
            A, B = S0[fi]; o[va] = gbm().fit(np.c_[ZR[tr], A, appeal[tr], Hf[tr]], y[tr]).predict_proba(np.c_[ZR[va], B, appeal[va], Hf[va]])[:, 1]
        c = show(f'history, {tag}, random halves {seed}', o); n = H[:, 0]
        c['by_known_outcomes'] = {lab: dict(n=int(mk.sum()), auc=float(roc_auc_score(y[mk], o[mk])), auc_full_model=float(roc_auc_score(y[mk], full_lgb[mk])))
                                  for lab, mk in [('none', n == 0), ('1 to 4', (n >= 1) & (n <= 4)), ('5 or more', n >= 5)]}
        runs.append(c)
    res['history'][tag] = {'auc': float(np.mean([r['auc'] for r in runs])), 'within_auc': float(np.mean([r['within_auc'] for r in runs])), 'runs': runs}

res['note'] = 'Rescuer-grouped 5-fold cross-validation; long stay = AdoptionSpeed 4; within-shelter numbers use shelters with 10 or more listings.'
json.dump(res, open(OUT, 'w'), indent=1); print('wrote', OUT, '(%d s)' % (time.time() - t0))
