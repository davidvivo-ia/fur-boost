"""Stage B: level-2 variants of the no-rescuer browser model on the headline.py protocol. Predictions are cached in /tmp/webmodel/pred_<name>.npy
(column 0: 5-fold held-out, column 1: set-aside fifth, NaN elsewhere).   Usage: python web_stack.py name [name ...]   then   python web_report.py
"""
from web_common import *
L1 = {}
for w in ['photo', 'photo2', 'text', 'te']: L1.update(pickle.load(open('%s/l1_%s.pkl' % (OUTDIR, w), 'rb')))
TE_NAMES = L1.pop('te_names')
for j, k in enumerate(TE_NAMES): L1[k] = [(a[:, [j]], b[:, [j]]) for a, b in L1['te']]
logit = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
PH4 = ['p_dinos16', 'p_dinov2s', 'p_mci1', 'p_tclip39']
L1['p_avg4'] = [tuple(np.where(a[s][:, [0]] < 0, NO_PHOTO, 1 / (1 + np.exp(-np.mean([logit(np.clip(L1[k][i][s], 1e-6, 1)) for k in PH4], 0)))) for s in (0, 1)) for i, a in enumerate(L1['p_dinos16'])]

# description facts: label-free, a few lines of JavaScript each
D = d.Description; low = D.str.lower(); W = low.str.findall(r'[a-z]+')
MALAY = set('yang dan untuk saya dia ini itu ada tidak di ke dengan sangat boleh kucing anjing nak sudah sila hubungi kepada mereka atau jika akan comel manja ekor'.split())
DF = pd.DataFrame({
    'd_chars': D.str.len(), 'd_sent': D.str.count(r'[.!?]+'), 'd_excl': D.str.count('!'), 'd_digits': D.str.count(r'\d'), 'd_upper': D.str.count(r'[A-Z]') / (D.str.len() + 1),
    'd_malay': W.map(lambda w: sum(t in MALAY for t in w) / (len(w) + 1)), 'd_cjk': D.str.count(r'[\u4e00-\u9fff]') / (D.str.len() + 1), 'd_uniq': W.map(lambda w: len(set(w)) / (len(w) + 1)),
    'd_wlen': W.map(lambda w: np.mean([len(t) for t in w]) if w else 0), 'd_phone': low.str.contains(r'\d{3}[- ]?\d{6,8}|\d{2,3}[- ]\d{3,4}[- ]?\d{4}').astype(int),
    'd_contact': low.str.contains(r'whatsapp|call|sms|contact|email|@|hubungi').astype(int), 'd_agefact': low.str.count(r'\d+\s*(?:month|week|year|yr|mth|bulan|tahun|minggu)'),
    'd_weight': low.str.contains(r'\d\s*kg').astype(int), 'd_money': low.str.contains(r'rm\s*\d|fee|deposit').astype(int), 'd_health': low.str.count(r'vaccin|deworm|spay|neuter|steril|vet\b|healthy|fiv|parvo'),
    'd_story': low.str.count(r'found|rescue|stray|abandon|dump|street|longkang|drain'), 'd_cond': low.str.count(r'must|only|serious|condition|commit|responsib|indoor|no cage|cage'),
    'd_lines': D.str.count('\n'), 'n_len': d.Name.fillna('').str.len(), 'n_words': d.Name.fillna('').str.split().str.len(), 'n_digit': d.Name.fillna('').str.contains(r'\d').astype(int),
    'n_generic': d.Name.fillna('').str.lower().str.contains(r'no name|unnamed|kitten|puppy|puppies|kittens|cat\b|dog\b|not named|none').astype(int)}).values.astype(np.float32)
TES = ['te_breed1', 'te_state']; TEX = [k for k in TE_NAMES if k not in TES]
V = {  # name: dict(l1=[...], desc=bool, mono=bool, obj='binary'|'multiclass', seeds=[...], logistic=bool)
    'base':            dict(l1=['p_dinos16', 't_word']),
    'photo_dinov2s':   dict(l1=['p_dinov2s', 't_word']), 'photo_mci1': dict(l1=['p_mci1', 't_word']), 'photo_tclip39': dict(l1=['p_tclip39', 't_word']),
    'photo_cat4':      dict(l1=['p_cat4', 't_word']), 'photo_cat4_pca64': dict(l1=['p_cat4_pca64', 't_word']), 'photo_cat4_pca32': dict(l1=['p_cat4_pca32', 't_word']),
    'photo_cat2':      dict(l1=['p_cat2', 't_word']), 'photo_avg4': dict(l1=['p_avg4', 't_word']), 'photo_4cols': dict(l1=PH4 + ['t_word']),
    'text_char':       dict(l1=['p_dinos16', 't_char']), 'text_word+char': dict(l1=['p_dinos16', 't_word', 't_char']), 'text_word8k': dict(l1=['p_dinos16', 't_word8k']),
    'text_all3':       dict(l1=['p_dinos16', 't_word', 't_char', 't_word8k']), 'desc_facts': dict(l1=['p_dinos16', 't_word'], desc=True),
    'te_state_breed':  dict(l1=['p_dinos16', 't_word'] + TES), 'te_interactions': dict(l1=['p_dinos16', 't_word'] + TES + TEX),
    'ordinal_l1':      dict(l1=['p_dinos16', 't_word', 'p_dinos16_ord', 't_word_ord']),
    'mono_off':        dict(l1=['p_dinos16', 't_word'], mono=False), 'multiclass': dict(l1=['p_dinos16', 't_word'], mono=False, obj='multiclass'),
    'seeds3':          dict(l1=['p_dinos16', 't_word'], seeds=[0, 1, 2]), 'logistic_stack': dict(l1=['p_dinos16', 't_word'], logistic=True),
    'combo_A':         dict(l1=['p_cat4', 't_word', 't_char']), 'combo_B': dict(l1=['p_cat2', 't_word', 't_char']),
    'combo_C':         dict(l1=['p_cat4', 't_word', 't_char'] + TES + TEX, desc=True), 'combo_D': dict(l1=['p_cat4', 't_word', 't_char'], seeds=[0, 1, 2]),
    'combo_E':         dict(l1=['p_dinos16', 'p_dinov2s', 't_word', 't_char']), 'combo_F': dict(l1=['p_cat4', 't_word', 't_char', 'te_breed_age', 'te_type_age_gender']),
    'photo_d16_tclip': dict(l1=['p_d16_tclip', 't_word']), 'photo_d16_mci': dict(l1=['p_d16_mci', 't_word']), 'photo_d16_v2_tclip': dict(l1=['p_d16_v2_tclip', 't_word']),
    'photo_2cols_d16_tclip': dict(l1=['p_dinos16', 'p_tclip39', 't_word']), 'photo_cat4_seeds3': dict(l1=['p_cat4', 't_word'], seeds=[0, 1, 2]),
    'combo_G':         dict(l1=['p_cat2', 't_word', 't_char'], seeds=[0, 1, 2]),
}


def predict(v, i):
    tr, va = SPLITS[i]; S_tr = np.hstack([L1[k][i][0] for k in v['l1']]); S_va = np.hstack([L1[k][i][1] for k in v['l1']])
    names = sum([[k] * L1[k][i][0].shape[1] for k in v['l1']], []); isp = np.array([k.startswith('p_') for k in names])
    def hid(S): H = S.copy(); H[:, isp] = NO_PHOTO; return H
    F = np.c_[Xn, DF] if v.get('desc') else Xn; cols = FORM_NR + (['d'] * DF.shape[1] if v.get('desc') else []) + names
    if v.get('logistic'):                                              # logistic stack of [nested form-model score, text, photo, has photo]
        Pf = {**P_NR, 'random_state': SEED, 'monotone_constraints': [MONO.get(c, 0) for c in FORM_NR], 'monotone_constraints_method': 'advanced'}
        f_tr = np.zeros(len(tr))
        for a, b in GroupKFold(4).split(tr, y[tr], INNER[tr]): f_tr[b] = lgb.LGBMClassifier(**Pf).fit(Xn[tr[a]], y[tr[a]]).predict_proba(Xn[tr[b]])[:, 1]
        f_va = lgb.LGBMClassifier(**Pf).fit(Xn[tr], y[tr]).predict_proba(Xn[va])[:, 1]
        Z = lambda f, S: np.c_[logit(f), logit(np.clip(S[:, 1], 1e-6, 1)), np.where(S[:, 0] < 0, 0, logit(np.clip(S[:, 0], 1e-6, 1))), S[:, 0] < 0]
        return LogisticRegression(C=10, max_iter=1000).fit(np.r_[Z(f_tr, S_tr), Z(f_tr, hid(S_tr))], np.r_[y[tr], y[tr]]).predict_proba(Z(f_va, S_va))[:, 1]
    P = dict(P_NR)
    if v.get('mono', True): P.update(monotone_constraints=[MONO.get(c, 0) for c in cols], monotone_constraints_method='advanced')
    out = []
    for s in v.get('seeds', [SEED]):
        if v.get('obj') == 'multiclass':
            m = lgb.LGBMClassifier(**{**P, 'random_state': s, 'objective': 'multiclass'}).fit(np.r_[np.c_[F[tr], S_tr], np.c_[F[tr], hid(S_tr)]], np.r_[spd[tr], spd[tr]])
            out.append(m.predict_proba(np.c_[F[va], S_va])[:, 4])
        else:
            m = lgb.LGBMClassifier(**{**P, 'random_state': s}).fit(np.r_[np.c_[F[tr], S_tr], np.c_[F[tr], hid(S_tr)]], np.r_[y[tr], y[tr]])
            out.append(m.predict_proba(np.c_[F[va], S_va])[:, 1])
    return np.mean(out, 0)


if __name__ == '__main__':
    for name in sys.argv[1:]:
        f = '%s/pred_%s.npy' % (OUTDIR, name)
        if os.path.exists(f): continue
        o = np.full((n, 2), np.nan)
        for i, (tr, va) in enumerate(SPLITS): o[va, 0 if i < 5 else 1] = predict(V[name], i)
        np.save(f, o); log('%-20s CV auc %.4f  set-aside auc %.4f' % (name, roc_auc_score(y, o[:, 0]), roc_auc_score(y[held], o[held, 1])))
