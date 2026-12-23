"""Builds notebook/fur-boost-cover-swap.ipynb: does it matter WHICH of an animal's own photos leads the listing?

The app's photo score on the cover goes with a shorter wait, but a cover photo shows two things at once: the animal and the
picture. This notebook scores every photo of every listing (not only the cover) with the network the app ships, so the two can
be separated: the same animal, its cover against its other photos.

Needs a GPU and internet (timm downloads the weights). Usage: python train/make_nb_cover.py
The analysis cell is kept in ANALYSIS so that tests can run it on stand-in data without the photos.
"""
import json, os
cells = []
md = lambda s: cells.append({'cell_type': 'markdown', 'metadata': {}, 'source': s.strip('\n')})
code = lambda s: cells.append({'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [], 'source': s.strip('\n')})

md("""
# Fur Boost: the same animal, a different cover

A cover photo that the model likes goes with a shorter wait. That can mean two different things: the animal is one adopters like,
or the picture is a good one. Only the second can be changed. This notebook separates them by scoring **every** photo of every
listing and comparing each animal's cover with its own other photos.

Written down before looking at any result:

1. **Whose score counts.** For listings with three or more photos, the long stay is explained by the scores of the cover, the
   second photo and the third photo, all at once, inside the same rescuer. If only the animal mattered, the cover would count no
   more than the second photo. If the cover matters as a cover, its weight is the larger one, and the second photo counts no more
   than the third. (If the weights simply fell with position, earlier photos would just be cleaner pictures of the animal.)
2. **How much there is to gain.** How often the cover is not the animal's best-scoring photo, and by how much.

A test that was dropped before running: "holding the animal's best photo fixed, do listings whose cover falls short of it wait
longer?" On stand-in data in which no photo was special that comparison still came out positive, because the best of several
noisy scores is not a fixed thing to hold. The first test does not have that flaw: on the same stand-in data it found nothing.

Each question is asked with two scores: the long-stay photo score (fitted on covers, always on other rescuers) and the appeal
score (fitted on the separate Pawpularity photos, which never saw an adoption outcome). All of it is observational.
""")
code("""
import subprocess, sys
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-U', 'timm'], check=False)
import glob, os, time, json, warnings, numpy as np, pandas as pd, torch, timm
from torchvision import transforms as T
from PIL import Image
from torch.utils.data import Dataset, DataLoader
warnings.filterwarnings('ignore')
def find(tail):
    hits = [p for k in range(6) for p in glob.glob('/kaggle/input' + '/*' * k + '/' + tail)]
    return sorted(hits)[0]
adopt_csv = find('petfinder-adoption-prediction/train/train.csv'); paw_csv = find('petfinder-pawpularity-score/train.csv')
A = os.path.dirname(os.path.dirname(adopt_csv)); Pw = os.path.dirname(paw_csv)
d = pd.read_csv(adopt_csv); paw = pd.read_csv(paw_csv)
pet = np.repeat(np.arange(len(d)), d.PhotoAmt.astype(int).values); k = np.concatenate([np.arange(1, n + 1) for n in d.PhotoAmt.astype(int).values])
files = {'adopt': [f'{A}/train_images/{d.PetID.values[i]}-{j}.jpg' for i, j in zip(pet, k)], 'paw': [f'{Pw}/train/{i}.jpg' for i in paw.Id]}
dev = 'cuda' if torch.cuda.is_available() else 'cpu'; print({n: len(v) for n, v in files.items()}, dev)
""")
md("## 1. Every photo through the network the app ships\nDINO ViT-S/16, same crop as the browser (shorter side to 256, centre 224).")
code("""
class Wrap(torch.nn.Module):
    def __init__(s, m):
        super().__init__(); s.m = m; c = m.pretrained_cfg
        s.register_buffer('mean', torch.tensor(c['mean']).view(1, 3, 1, 1)); s.register_buffer('std', torch.tensor(c['std']).view(1, 3, 1, 1))
    def forward(s, x): return s.m((x - s.mean) / s.std)
net = Wrap(timm.create_model('vit_small_patch16_224.dino', pretrained=True, num_classes=0)).eval().to(dev)
crop = T.Compose([T.Resize(256), T.CenterCrop(224), T.PILToTensor()])
class DS(Dataset):
    def __init__(s, f): s.f = f
    def __len__(s): return len(s.f)
    def __getitem__(s, i):
        try: return crop(Image.open(s.f[i]).convert('RGB')), 1
        except Exception: return torch.zeros(3, 224, 224, dtype=torch.uint8), 0
EMB = {}; OK = {}
for tag, fl in files.items():
    t = time.time(); out = []; ok = []
    with torch.no_grad():
        for x, o in DataLoader(DS(fl), batch_size=128, num_workers=os.cpu_count()):
            out.append(net(x.to(dev).float() / 255).float().cpu().numpy()); ok.append(o.numpy())
    EMB[tag] = np.concatenate(out); OK[tag] = np.concatenate(ok).astype(bool); EMB[tag][~OK[tag]] = 0
    print(tag, len(fl), 'photos, readable %.3f, %d s' % (OK[tag].mean(), time.time() - t))
E, ok, P, pok = EMB['adopt'], OK['adopt'], EMB['paw'], OK['paw']
np.save('photos_dinos16.npy', E.astype(np.float16)); np.save('photos_pet.npy', pet.astype(np.int32)); np.save('photos_k.npy', k.astype(np.int16)); np.save('photos_ok.npy', ok)
np.save('paw_dinos16.npy', P.astype(np.float16)); np.save('paw_ok.npy', pok)
""")
md("## 2. The comparison\nEverything below runs on the saved embeddings and the two tables.")
ANALYSIS = r'''
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
y = (d.AdoptionSpeed.values == 4).astype(float); g = d.RescuerID.values; R = {}

# -- two scores for every photo -------------------------------------------------------------------------------------------
# (a) long-stay photo score, as in the app model: logistic head on the cover embedding, fitted on other rescuers only
cover = (k == 1) & ok; risk = np.full(len(pet), np.nan)
for tr, te in GroupKFold(5).split(d, y, g):
    ctr = cover & np.isin(pet, tr); sc = StandardScaler().fit(E[ctr]); m = LogisticRegression(C=0.001, max_iter=400).fit(sc.transform(E[ctr]), y[pet[ctr]])
    ate = ok & np.isin(pet, te); risk[ate] = m.predict_proba(sc.transform(E[ate]))[:, 1]
# (b) appeal: ridge head on the Pawpularity photos, leaving out any Pawpularity photo that is also an adoption photo
Un = lambda X: X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9); Up = Un(P[pok]); shared = np.zeros(pok.sum(), bool); Ua = Un(E[ok])
for s in range(0, len(Ua), 4000): shared |= ((Ua[s:s + 4000] @ Up.T) >= 0.95).any(0)
keep = np.flatnonzero(pok)[~shared]; scp = StandardScaler().fit(P[keep]); head = Ridge(alpha=3000).fit(scp.transform(P[keep]), paw.Pawpularity.values[keep])
appeal = np.full(len(pet), np.nan); appeal[ok] = head.predict(scp.transform(E[ok]))
R['photos'] = int(ok.sum()); R['pawpularity_photos_shared_and_left_out'] = int(shared.sum())
print('photos scored', R['photos'], '| Pawpularity photos that are also adoption photos, left out of the appeal head:', R['pawpularity_photos_shared_and_left_out'])

# -- one row per listing ----------------------------------------------------------------------------------------------------
def per_listing(score, good_is_low):
    """Cover, second photo, mean of the rest and the animal's own best, in standard-deviation units of the cover score."""
    s = pd.DataFrame({'pet': pet, 'k': k, 's': score})[~np.isnan(score)]; n = s.groupby('pet').s.transform('count')
    sd = s.s[s.k == 1].std(); s['s'] = s.s / sd
    c = s[s.k == 1].set_index('pet').s; s2 = s[s.k == 2].set_index('pet').s
    others = s[s.k > 1].groupby('pet').s.mean(); third = s[s.k == 3].set_index('pet').s
    best = (s.groupby('pet').s.min() if good_is_low else s.groupby('pet').s.max())
    L = pd.DataFrame({'cover': c, 'second': s2, 'others': others, 'third': third, 'best': best, 'n': s.groupby('pet').s.count()}).dropna(subset=['cover'])
    L['short'] = (L.cover - L.best) if good_is_low else (L.best - L.cover)          # how far the cover falls short of the animal's best, >= 0
    L['y'] = y[L.index]; L['r'] = g[L.index]; x = d.loc[L.index]
    L['lage'] = np.log1p(x.Age.values); L['dog'] = (x.Type.values == 1) * 1.0; L['lqty'] = np.log(x.Quantity.values); L['ln'] = np.log(L.n)
    for c_ in ('Vaccinated', 'Dewormed', 'Sterilized'): L[c_] = (x[c_].values == 1) * 1.0
    L['free'] = (x.Fee.values == 0) * 1.0; L['healthy'] = (x.Health.values == 1) * 1.0
    return L, sd
CTL = ['lage', 'dog', 'lqty', 'ln', 'Vaccinated', 'Dewormed', 'Sterilized', 'free', 'healthy']
def fe(L, cols):
    """Long stay on cols inside the same rescuer, animal fields held fixed; points per unit and clustered standard errors."""
    cols = cols + CTL; s = L.dropna(subset=cols); s = s[s.groupby('r').y.transform('count') >= 2]
    X = (s[cols] - s.groupby('r')[cols].transform('mean')).values; yd = (s.y - s.groupby('r').y.transform('mean')).values
    b, *_ = np.linalg.lstsq(X, yd, rcond=None); res = yd - X @ b; br = np.linalg.pinv(X.T @ X); meat = np.zeros((len(cols),) * 2)
    for idx in s.groupby('r').indices.values(): u = X[idx].T @ res[idx]; meat += np.outer(u, u)
    V = br @ meat @ br; se = np.sqrt(np.diag(V))
    out = {c: {'points': 100 * float(b[i]), 'se': 100 * float(se[i])} for i, c in enumerate(cols) if c not in CTL}
    out['listings'] = len(s); out['rescuers'] = int(s.r.nunique())
    if 'cover' in cols and 'second' in cols:   # is the cover's weight larger than the second photo's?
        for a_, b_ in (('cover', 'second'), ('second', 'third')):
            if b_ in cols:
                i, j = cols.index(a_), cols.index(b_); sed = np.sqrt(V[i, i] + V[j, j] - 2 * V[i, j])
                out[f'{a_}_minus_{b_}'] = {'points': 100 * float(b[i] - b[j]), 'se': 100 * float(sed)}
    return out
for name, score, low in (('long_stay_score', risk, True), ('appeal_score', appeal, False)):
    L, sd = per_listing(score, low); sign = 1 if low else -1; M = L[L.n >= 2]; r = {'listings_with_2_plus': len(M), 'sd_of_cover_score': float(sd)}
    r['cover_alone'] = fe(L, ['cover'])
    r['whose_score_counts_3_plus'] = fe(L[L.n >= 3], ['cover', 'second', 'third'])
    r['whose_score_counts_2_plus'] = fe(M, ['cover', 'others'])
    gap = M.short; r['cover_is_own_best_share'] = float((gap < 1e-9).mean()); r['short_quantiles_sd'] = {q: float(gap.quantile(q / 100)) for q in (25, 50, 75, 90)}
    r['short_mean_sd'] = float(gap.mean()); r['short_over_quarter_sd_share'] = float((gap > 0.25).mean())
    if name == 'long_stay_score':   # the same gap in the units the app model reads (the score itself, 0 to 1)
        r['short_quantiles_score'] = {q: float((gap * sd).quantile(q / 100)) for q in (25, 50, 75, 90)}; r['short_mean_score'] = float((gap * sd).mean())
        M2 = M.assign(q=pd.qcut(M.short, 4, labels=False, duplicates='drop')); r['long_stay_by_quarter_of_short'] = [float(v) for v in M2.groupby('q').y.mean()]
    R[name] = r
    f = lambda e: '%+.2f (%.2f)' % (e['points'], e['se'])
    w = r['whose_score_counts_3_plus']
    print('\n==', name, '(per standard deviation of the cover score; long-stay points; a %s score is the good one)' % ('low' if low else 'high'))
    print(' cover alone:', f(r['cover_alone']['cover']), '| listings', r['cover_alone']['listings'])
    print(' 3+ photos, all at once: cover', f(w['cover']), ' second photo', f(w['second']), ' third photo', f(w['third']), '| cover minus second', f(w['cover_minus_second']), '| second minus third', f(w['second_minus_third']), '| listings', w['listings'])
    print(' 2+ photos: cover', f(r['whose_score_counts_2_plus']['cover']), ' mean of the others', f(r['whose_score_counts_2_plus']['others']))
    print(' cover is the animal\'s own best photo in %.0f%% of listings; median shortfall %.2f SD, mean %.2f SD; more than a quarter SD short in %.0f%%'
          % (100 * r['cover_is_own_best_share'], r['short_quantiles_sd'][50], r['short_mean_sd'], 100 * r['short_over_quarter_sd_share']))
json.dump(R, open('cover_swap.json', 'w'), indent=1); print('\nwrote cover_swap.json')
'''
code(ANALYSIS)
md("""
## 3. Slot or measurement? Two checks added after the first run

The first run found that the cover's score predicts the wait better than the second photo's. That has two readings: the first
slot is special, or the cover is simply a cleaner measurement of the animal (rescuers lead with the clearest picture, and the
score above was fitted on covers). Written down before running these:

1. **A score fitted on second photos, and one fitted on third photos.** If the slot is special, the cover keeps the largest
   weight whichever photos trained the score. If it is measurement, the advantage shrinks or moves to the slot that trained it.
2. **How well each slot measures the animal.** For listings with five or more photos, how closely the score of photo 1, 2 and 3
   follows the mean score of photos 4 and later. A cover that follows it much more closely is a cleaner measurement.
A third check was dropped before running. "Choose the photo to lead with one half of the rescuers, measure its gap to the cover
with the other half" was meant to remove the winner's curse from the gain. On stand-in data in which no photo was special, 97% of
the gap survived: two scores fitted on different rescuers agree about a photo because they read the same picture, not because
the picture matters. So the gain stays an upper bound, and only the random-half test on the platform can measure it.
""")
CHECKS = r'''
C = {}
def head_on(slot_mask):
    """Long-stay score for every photo from a head fitted on the photos in slot_mask, always on other rescuers."""
    out = np.full(len(pet), np.nan)
    for tr, te in GroupKFold(5).split(d, y, g):
        m_ = slot_mask & ok & np.isin(pet, tr); sc = StandardScaler().fit(E[m_]); m = LogisticRegression(C=0.001, max_iter=400).fit(sc.transform(E[m_]), y[pet[m_]])
        ate = ok & np.isin(pet, te); out[ate] = m.predict_proba(sc.transform(E[ate]))[:, 1]
    return out
f = lambda e: '%+.2f (%.2f)' % (e['points'], e['se'])
# 1. the three-slot comparison with the head fitted on each slot
for label, mask in (('covers', k == 1), ('second photos', k == 2), ('third photos', k == 3)):
    sc_ = risk if label == 'covers' else head_on(mask); L, sd = per_listing(sc_, True); w = fe(L[L.n >= 3], ['cover', 'second', 'third'])
    C['head fitted on ' + label] = w
    print('head fitted on %-13s: cover %s  second %s  third %s | cover minus second %s | second minus third %s | listings %d'
          % (label, f(w['cover']), f(w['second']), f(w['third']), f(w['cover_minus_second']), f(w['second_minus_third']), w['listings']))
# 2. how closely each slot follows the rest of the animal's photos
S = pd.DataFrame({'pet': pet, 'k': k, 's': risk}).dropna(); wide = S[S.k <= 3].pivot(index='pet', columns='k', values='s'); rest = S[S.k >= 4].groupby('pet').s.agg(['mean', 'count'])
W = wide.join(rest).dropna(); W = W[W['count'] >= 2]; C['slot_reliability'] = {'listings': len(W)}
for j in (1, 2, 3):
    r_ = float(np.corrcoef(W[j], W['mean'])[0, 1]); z = np.arctanh(r_); h = 1.96 / np.sqrt(len(W) - 3)
    C['slot_reliability'][f'photo_{j}'] = {'r': r_, 'low': float(np.tanh(z - h)), 'high': float(np.tanh(z + h))}
    print('photo %d against the mean of photos 4 and later: r = %.3f (%.3f to %.3f), %d listings' % (j, r_, np.tanh(z - h), np.tanh(z + h), len(W)))
json.dump(C, open('cover_checks.json', 'w'), indent=1); print('wrote cover_checks.json')
'''
code(CHECKS)
md("## Files written\n`cover_swap.json` (every number printed above), `photos_dinos16.npy` with `photos_pet.npy`, `photos_k.npy`, `photos_ok.npy` (one row per photo), and the Pawpularity embeddings.")

if __name__ == '__main__':
    nb = {'cells': cells, 'metadata': {'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'}, 'language_info': {'name': 'python'}}, 'nbformat': 4, 'nbformat_minor': 5}
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'notebook', 'fur-boost-cover-swap.ipynb')
    json.dump(nb, open(out, 'w'), indent=1); print('wrote', out, len(cells), 'cells')
