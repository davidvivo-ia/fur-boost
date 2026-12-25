"""Stage A: nested level-1 scores (photo networks, text models, target statistics) for the 5 linked-group folds and the set-aside fifth.
For each split: out-of-fold on the training part (4 inner folds grouped by RescuerID, as the app recipe) and fitted on all of it for the scored part.
Writes /tmp/webmodel/l1_<group>.pkl: {name: [(S_tr, S_va) per split]}.   Usage: python web_level1.py photo|text|te
"""
from web_common import *
from sklearn.decomposition import PCA
from sklearn.feature_extraction.text import TfidfVectorizer
which = sys.argv[1]
EMB = {k: np.load('small/adopt_%s.npy' % k).astype(np.float32) for k in ['dinos16', 'dinov2s', 'mci1', 'tclip39']} if which.startswith('photo') else {}


def nest(fn):
    """fn(tr, te) -> array (len(te), k). Returns the nested pair for every split."""
    out = []
    for tr, va in SPLITS:
        S = None
        for a, b in GroupKFold(4).split(tr, y[tr], INNER[tr]):
            s = fn(tr[a], tr[b]); S = np.zeros((len(tr), s.shape[1])) if S is None else S; S[b] = s
        out.append((S, fn(tr, va)))
    return out


def photo(A_, C=C_PHOTO, pca=None, targets=(None,)):
    def fn(tr, te):
        sc = StandardScaler().fit(A_[tr]); Ztr, Zte = sc.transform(A_[tr]), sc.transform(A_[te])
        if pca: pc = PCA(pca, random_state=0).fit(Ztr); Ztr, Zte = pc.transform(Ztr), pc.transform(Zte); s2 = StandardScaler().fit(Ztr); Ztr, Zte = s2.transform(Ztr), s2.transform(Zte)
        cols = []
        for c in targets:
            t = y[tr] if c is None else (spd[tr] <= c).astype(int)
            s = LogisticRegression(C=C, max_iter=400).fit(Ztr, t).predict_proba(Zte)[:, 1]; s[~ok[te]] = NO_PHOTO; cols.append(s)
        return np.c_[tuple(cols)]
    return fn


def text(T, C=C_TEXT, targets=(None,)):
    def fn(tr, te):
        return np.c_[tuple(LogisticRegression(C=C, max_iter=600).fit(T[tr], y[tr] if c is None else (spd[tr] <= c).astype(int)).predict_proba(T[te])[:, 1] for c in targets)]
    return fn


def te_fn(keys, m=20):
    def fn(tr, te):
        cols = []
        for k in keys:
            prior = y[tr].mean(); s = pd.DataFrame({'k': k[tr], 'y': y[tr]}).groupby('k').y.agg(['sum', 'count'])
            enc = (s['sum'] + m * prior) / (s['count'] + m); cols.append(pd.Series(k[te]).map(enc).fillna(prior).values)
        return np.c_[tuple(cols)]
    return fn


R = {}
if which == 'photo':
    for k, A_ in EMB.items(): R['p_' + k] = nest(photo(A_)); log('photo', k)
    R['p_dinos16_ord'] = nest(photo(EMB['dinos16'], targets=(0, 1, 2))); log('photo ordinal')
    CAT4 = np.c_[tuple(EMB.values())]
    R['p_cat4'] = nest(photo(CAT4, C=0.0003)); log('cat4')
    R['p_cat4_pca64'] = nest(photo(CAT4, C=0.01, pca=64)); log('cat4 pca64')
    R['p_cat4_pca32'] = nest(photo(CAT4, C=0.01, pca=32)); log('cat4 pca32')
    R['p_cat2'] = nest(photo(np.c_[EMB['dinos16'], EMB['dinov2s']], C=0.0005)); log('cat2')
if which == 'photo2':                              # cheaper subsets of the four networks
    cat = lambda *ks: np.c_[tuple(EMB[k] for k in ks)]
    R['p_d16_tclip'] = nest(photo(cat('dinos16', 'tclip39'), C=0.0005)); log('d16+tclip')
    R['p_d16_mci'] = nest(photo(cat('dinos16', 'mci1'), C=0.0005)); log('d16+mci')
    R['p_d16_v2_tclip'] = nest(photo(cat('dinos16', 'dinov2s', 'tclip39'), C=0.0004)); log('d16+v2+tclip')
if which == 'text':
    T0, _ = tfidf(tokens); R['t_word'] = nest(text(T0)); log('word')
    R['t_word_ord'] = nest(text(T0, targets=(0, 1, 2))); log('word ordinal')
    txt = [' '.join(tokens(s)) for s in texts(d)]                      # outcome words removed, as the app tokenizer
    Tc = TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 5), min_df=20, max_features=30000, sublinear_tf=True).fit_transform(txt); log('char matrix', Tc.shape)
    R['t_char'] = nest(text(Tc, C=0.3)); log('char')
    terms5, _ = shared_terms(texts(d), d.RescuerID, 8000, tokenizer=tokens, token_pattern=None, ngram_range=(1, 3), min_df=5)
    T5 = TfidfVectorizer(tokenizer=tokens, token_pattern=None, lowercase=False, ngram_range=(1, 3), sublinear_tf=True, vocabulary=terms5).fit_transform(texts(d)); log('word 1-3 matrix', T5.shape)
    R['t_word8k'] = nest(text(T5, C=0.3)); log('word8k')
if which == 'te':
    col = lambda c: d[c].astype(str).values; ageb = np.searchsorted([3, 6, 12, 36, 72], d.Age.values, side='right').astype(str)
    KEYS = {'te_breed1': col('Breed1'), 'te_state': col('State'), 'te_breed12': col('Breed1') + '_' + col('Breed2'), 'te_breed_size': col('Breed1') + '_' + col('MaturitySize'),
            'te_breed_fur': col('Breed1') + '_' + col('FurLength'), 'te_colors': col('Color1') + '_' + col('Color2') + '_' + col('Color3'), 'te_breed_color1': col('Breed1') + '_' + col('Color1'),
            'te_state_type': col('State') + '_' + col('Type'), 'te_breed_age': col('Breed1') + '_' + ageb, 'te_type_gender_size': col('Type') + '_' + col('Gender') + '_' + col('MaturitySize'),
            'te_breed_state': col('Breed1') + '_' + col('State'), 'te_type_age_gender': col('Type') + '_' + ageb + '_' + col('Gender')}
    R['te'] = nest(te_fn(list(KEYS.values()))); R['te_names'] = list(KEYS)
pickle.dump(R, open('%s/l1_%s.pkl' % (OUTDIR, which), 'wb')); log('saved', which)
for k, v in R.items():
    if k == 'te_names': continue
    o = np.zeros((n, v[0][1].shape[1]))
    for (tr, va), (_, s) in zip(FOLDS, v[:5]): o[va] = s
    print(k, 'CV auc of each column alone', [round(float(roc_auc_score(y, o[:, j])), 4) for j in range(o.shape[1])], flush=True)
