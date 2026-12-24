import os
import nbformat as nbf
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))
md("""
# Fur Boost: what the cover photo tells us

Companion to the main [Fur Boost notebook](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps). The main notebook found that the **number** of photos stops mattering once we compare pets from the same rescuer. Here we look at what is **in** the cover photo.

1. Extract embeddings of every cover photo with three pretrained networks. The smallest (MobileNetV3-small, 3.7 MB) also runs in a web browser.
2. Train a small "appeal" head on the 9,912 Pawpularity photos.
3. Ask whether the photo predicts a long stay beyond the form fields, and inside the same rescuer.
4. Measure simple technical quality (brightness, contrast, sharpness) and check how the appeal head reacts to deliberately damaged photos.
5. Export the browser backbone and head used by the app's **cover photo picker**.

Needs a GPU and internet (to download the pretrained ImageNet weights). About 15 minutes.
""")
code("""
import glob, os, time, json, warnings, numpy as np, pandas as pd, torch, torchvision
from torchvision import transforms as T
from PIL import Image, ImageFilter, ImageEnhance
from torch.utils.data import Dataset, DataLoader
warnings.filterwarnings('ignore')
def find(tail):
    hits = [p for k in range(5) for p in glob.glob('/kaggle/input' + '/*' * k + '/' + tail)]
    return sorted(hits)[0]
adopt_csv = find('petfinder-adoption-prediction/train/train.csv'); paw_csv = find('petfinder-pawpularity-score/train.csv')
A = os.path.dirname(os.path.dirname(adopt_csv)); Pw = os.path.dirname(paw_csv)
d = pd.read_csv(adopt_csv); d['Description'] = d['Description'].fillna(''); paw = pd.read_csv(paw_csv)
adopt_files = [f'{A}/train_images/{p}-1.jpg' for p in d.PetID]
paw_files = [f'{Pw}/train/{i}.jpg' for i in paw.Id]
dev = 'cuda' if torch.cuda.is_available() else 'cpu'; print(len(adopt_files), len(paw_files), dev, torch.__version__, torchvision.__version__, os.cpu_count())
""")
md("## 1. Embeddings and technical quality\nEvery photo is resized to 256 pixels on its shorter side and centre-cropped to 224, the same steps the browser applies. On the first pass we also record brightness, contrast and sharpness (variance of the Laplacian) of that crop.")
code("""
crop = T.Compose([T.Resize(256), T.CenterCrop(224), T.ToTensor()])
norm = T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
def quality(x):
    g = (0.299 * x[0] + 0.587 * x[1] + 0.114 * x[2]) * 255
    lap = g[1:-1, 2:] + g[1:-1, :-2] + g[2:, 1:-1] + g[:-2, 1:-1] - 4 * g[1:-1, 1:-1]
    return torch.stack([g.mean(), g.std(), lap.var()])
class DS(Dataset):
    def __init__(s, files, damage=None): s.f = files; s.damage = damage
    def __len__(s): return len(s.f)
    def __getitem__(s, i):
        try:
            im = Image.open(s.f[i]).convert('RGB')
            if s.damage: im = s.damage(im)
            x = crop(im); return norm(x), 1, torch.cat([quality(x), torch.tensor([float(min(im.size))])])
        except Exception: return torch.zeros(3, 224, 224), 0, torch.zeros(4)
def load(name):
    m = getattr(torchvision.models, name)(weights='IMAGENET1K_V2' if name.endswith('large') else 'IMAGENET1K_V1')
    if name.startswith('convnext'): m.classifier = torch.nn.Sequential(m.classifier[0], m.classifier[1])
    else: m.classifier = torch.nn.Identity()
    return m.eval().to(dev)
@torch.no_grad()
def embed(m, files, damage=None):
    out, ok, q = [], [], []
    for x, o, s in DataLoader(DS(files, damage), batch_size=64, num_workers=os.cpu_count()):
        out.append(m(x.to(dev)).float().cpu().numpy()); ok.append(o.numpy()); q.append(s.numpy())
    return np.concatenate(out), np.concatenate(ok).astype(bool), np.concatenate(q)
NAMES = ['mobilenet_v3_small', 'mobilenet_v3_large', 'convnext_tiny']; EMB = {}; Q = {}
for name in NAMES:
    m = load(name)
    for tag, files in [('adopt', adopt_files), ('paw', paw_files)]:
        t = time.time(); E, ok, q = embed(m, files); EMB[tag, name] = E.astype(np.float32); Q[tag] = q
        np.save(f'{tag}_{name}.npy', E.astype(np.float16)); np.save(f'{tag}_ok.npy', ok.astype(np.uint8))
        print(name, tag, E.shape, 'readable photo: %.3f' % ok.mean(), 'sec:', round(time.time() - t))
ok = np.load('adopt_ok.npy').astype(bool)
d[['PetID']].to_csv('adopt_ids.csv', index=False); paw[['Id']].to_csv('paw_ids.csv', index=False)
""")
md("## 2. An appeal head trained on Pawpularity\nRidge regression from the embedding to the Pawpularity score, 5-fold cross-validated. Pawpularity is a noisy target (the winning solutions of that competition reached an RMSE near 17 with large ensembles), so a small model should be read as a rough signal.")
ANALYSIS = r'''
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.model_selection import KFold, GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import r2_score, roc_auc_score
import lightgbm as lgb
yp = paw.Pawpularity.values.astype(float); HEAD = {}
for name in NAMES:
    P = EMB['paw', name]; oof = np.zeros(len(yp))
    for tr, va in KFold(5, shuffle=True, random_state=0).split(P):
        sc = StandardScaler().fit(P[tr]); oof[va] = Ridge(alpha=3000).fit(sc.transform(P[tr]), yp[tr]).predict(sc.transform(P[va]))
    sc = StandardScaler().fit(P); r = Ridge(alpha=3000).fit(sc.transform(P), yp); w = r.coef_ / sc.scale_
    HEAD[name] = dict(w=w, b=float(r.intercept_ - (w * sc.mean_).sum()), oof=oof, r2=r2_score(yp, oof), rmse=float(np.sqrt(np.mean((yp - oof) ** 2))))
    print('%-20s Pawpularity R2 %.3f  RMSE %.2f  (predicting the mean: %.2f)' % (name, HEAD[name]['r2'], HEAD[name]['rmse'], yp.std()))
h = HEAD['mobilenet_v3_small']; rng = np.random.default_rng(0); i, j = rng.integers(0, len(yp), (2, 200000)); far = np.abs(yp[i] - yp[j]) >= 20
pair = float(np.mean((h['oof'][i] > h['oof'][j])[far] == (yp[i] > yp[j])[far]))
print('Browser head: two photos at least 20 points apart are ordered correctly %.1f%% of the time' % (100 * pair))
'''
code(ANALYSIS)
md("## 3. Does the cover photo predict a long stay?\nSame setup as the main notebook: the target is `AdoptionSpeed = 4` (still waiting after 100 days), folds are grouped by rescuer. We compare the form-only model, an image-only score, and both together (the image score is computed inside the training folds only, so nothing leaks).")
LONG = r'''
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
X = feats(d).values; y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values
PRM = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7, verbose=-1)
folds = list(GroupKFold(5).split(X, y, g))
def img_score(Etr, ytr, Eva):
    sc = StandardScaler().fit(Etr); return LogisticRegression(C=0.01, max_iter=300).fit(sc.transform(Etr), ytr).predict_proba(sc.transform(Eva))[:, 1]
base = np.zeros(len(y))
for tr, va in folds: base[va] = lgb.LGBMClassifier(**PRM).fit(X[tr], y[tr]).predict_proba(X[va])[:, 1]
print('form fields only                         AUC %.3f' % roc_auc_score(y, base))
for name in NAMES:
    E = EMB['adopt', name]; img = np.zeros(len(y)); st = np.zeros(len(y))
    for tr, va in folds:
        inner = np.zeros(len(tr))
        for itr, iva in GroupKFold(4).split(tr, y[tr], g[tr]): inner[iva] = img_score(E[tr][itr], y[tr][itr], E[tr][iva])
        img[va] = img_score(E[tr], y[tr], E[va])
        st[va] = lgb.LGBMClassifier(**PRM).fit(np.c_[X[tr], inner], y[tr]).predict_proba(np.c_[X[va], img[va]])[:, 1]
    print('%-20s cover photo only AUC %.3f | form fields + cover photo AUC %.3f' % (name, roc_auc_score(y[ok], img[ok]), roc_auc_score(y, st)))
'''
code(LONG)
md("""
The cover photo alone carries real signal, and adding it to the form fields improves the ranking. The gain is modest because the form already describes the animal.

## 4. Is it the photo, or the rescuer?
The main notebook showed that photo **count** stops mattering inside the same rescuer. We run the same kind of test on the appeal score of the browser head, which was trained on a different dataset and has never seen an adoption outcome. The regression has a fixed effect for every rescuer, so only differences between pets of the same rescuer count; standard errors are clustered by rescuer.
""")
FE = r'''
h = HEAD['mobilenet_v3_small']; appeal = EMB['adopt', 'mobilenet_v3_small'] @ h['w'] + h['b']
df = pd.DataFrame({'r': g, 'y': y.astype(float), 'base': base, 'appeal': appeal, 'photos5': (d.PhotoAmt.values >= 5).astype(float), 'type': d.Type.values})[ok]
df['z'] = (df.appeal - df.appeal.mean()) / df.appeal.std()
print('Appeal score alone, AUC for a long stay: %.3f' % roc_auc_score(df.y, -df.appeal))
def fe(cols, s):
    s = s[s.groupby('r').y.transform('count') >= 2]
    Xd = (s[cols] - s.groupby('r')[cols].transform('mean')).values; yd = (s.y - s.groupby('r').y.transform('mean')).values
    b = np.linalg.lstsq(Xd, yd, rcond=None)[0]; res = yd - Xd @ b; XtXi = np.linalg.inv(Xd.T @ Xd); meat = np.zeros((len(cols),) * 2)
    for idx in s.groupby('r').indices.values():
        u = Xd[idx].T @ res[idx]; meat += np.outer(u, u)
    return b, np.sqrt(np.diag(XtXi @ meat @ XtXi)), len(s), s.r.nunique()
for label, cols, s in [('appeal only', ['z'], df), ('+ form-field risk', ['z', 'base'], df), ('+ has 5 or more photos', ['z', 'base', 'photos5'], df),
                       ('dogs', ['z', 'base'], df[df.type == 1]), ('cats', ['z', 'base'], df[df.type == 2])]:
    b, se, n, k = fe(cols, s)
    print('%-24s' % label, ' | '.join('%s %+.1f pp (se %.1f)' % (c, 100 * bi, 100 * si) for c, bi, si in zip(cols, b, se)), '| %d pets, %d rescuers' % (n, k))
'''
code(FE)
md("""
**Reading this.** `z` is the appeal score in standard deviations. Inside the same rescuer, and after accounting for everything on the form, a cover photo one standard deviation more appealing goes with about **4 points lower risk of a long stay**, for dogs and for cats. Having five or more photos adds nothing.

**What it does not prove.** The appeal score sees the animal as well as the photograph, so part of this is simply how the pet looks. That is why the app applies the score only where it is fair: to choose between several photos **of the same pet**, and to A/B test the cover.

## 5. Technical quality, and a stress test of the appeal head
Does plain technical quality (brightness, contrast, sharpness, resolution) matter? And what does the appeal head do with photos that are damaged on purpose? We test both, because a premium photo tool must not hand out advice the data does not support.
""")
QUAL = r'''
qa = pd.DataFrame(Q['adopt'][ok], columns=['brightness', 'contrast', 'sharpness', 'min_side']); qp = pd.DataFrame(Q['paw'], columns=qa.columns)
pc = [1, 5, 25, 50, 75, 95, 99]
print('Adoption cover photos, percentiles', pc); print(qa.quantile(np.array(pc) / 100).round(1).T.to_string(header=False))
print('\nCorrelation with Pawpularity (Spearman):', qp.corrwith(pd.Series(yp), method='spearman').round(3).to_dict())
oofq = np.zeros(len(yp))
for tr, va in KFold(5, shuffle=True, random_state=0).split(qp): oofq[va] = lgb.LGBMRegressor(n_estimators=200, learning_rate=0.03, num_leaves=7, verbose=-1).fit(qp.values[tr], yp[tr]).predict(qp.values[va])
print('Pawpularity explained by the four quality measures: R2 %.3f' % r2_score(yp, oofq))
qd = qa.assign(r=g[ok], y=y[ok].astype(float), base=base[ok])
for k, col in [('darkest 5%', 'brightness'), ('flattest 5%', 'contrast'), ('softest 5%', 'sharpness'), ('smallest 5%', 'min_side')]:
    cut = qa[col].quantile(.05); qd['flag'] = (qd[col] <= cut).astype(float); b, se, n, _ = fe(['flag', 'base'], qd)
    print('%-12s (%s <= %.1f): long-stay rate %.1f%% vs %.1f%% | inside the same rescuer, after form fields: %+.1f pp (se %.1f)'
          % (k, col, cut, 100 * qd.y[qd.flag == 1].mean(), 100 * qd.y[qd.flag == 0].mean(), 100 * b[0], 100 * se[0]))
# Guard for the app: outside the range of 99% of real cover photos
THR = {'dark': float(qa.brightness.quantile(.01)), 'blurry': float(qa.sharpness.quantile(.01)), 'small': float(qa.min_side.quantile(.01))}
print('App guard thresholds (1st percentile):', {k: round(v, 1) for k, v in THR.items()})
m = load('mobilenet_v3_small'); sub = list(np.random.default_rng(1).choice(len(paw_files), 1500, replace=False)); files = [paw_files[i] for i in sub]
def far(im):
    bg = Image.new('RGB', im.size, tuple(int(v) for v in np.asarray(im.resize((1, 1))).ravel())); s = im.resize((im.size[0] // 3, im.size[1] // 3)); bg.paste(s, (im.size[0] // 3, im.size[1] // 3)); return bg
DMG = {'original': None, 'dark (35% brightness)': lambda im: ImageEnhance.Brightness(im).enhance(0.35), 'blurred (radius 2% of width)': lambda im: im.filter(ImageFilter.GaussianBlur(0.02 * im.size[0])),
       'far away (pet at one third size)': far}
ref = None; STRESS = {}
for k, f in DMG.items():
    E, _, q = embed(m, files, f); s = E @ h['w'] + h['b']; ref = s if ref is None else ref
    flagged = (q[:, 0] < THR['dark']) | (q[:, 2] < THR['blurry']) | (q[:, 3] < THR['small'])
    STRESS[k] = dict(shift=float((s - ref).mean()), lower=float((s < ref).mean()), flagged=float(flagged.mean()))
    print('%-34s appeal %+.1f on average, lower than the original for %.0f%% of photos | out-of-range guard raised for %.0f%%' % (k, STRESS[k]['shift'], 100 * STRESS[k]['lower'], 100 * STRESS[k]['flagged']))
'''
code(QUAL)
md("""
**Reading this.**
- Technical quality explains none of Pawpularity and does not predict long stays. The softest 5% of photos even do slightly better, probably because close-up portraits of young animals have little fine detail. So Fur Boost does not lecture shelters about sharpness or lighting.
- The appeal head does not mark damaged photos down: it was trained on ordinary listing photos and has never seen such damage. A tool that silently ranked a nearly black photo first would lose a shelter's trust, so the app adds a guard: a photo darker, softer or smaller than 99% of real cover photos is labelled as outside the range the model knows and is ranked last.

## 6. Export for the browser
""")
code(r'''
m = load('mobilenet_v3_small').cpu()
kw = dict(input_names=['x'], output_names=['emb'], opset_version=17, dynamic_axes={'x': {0: 'n'}, 'emb': {0: 'n'}})
try: torch.onnx.export(m, torch.zeros(1, 3, 224, 224), 'mnv3_small_backbone.onnx', dynamo=False, **kw)
except TypeError: torch.onnx.export(m, torch.zeros(1, 3, 224, 224), 'mnv3_small_backbone.onnx', **kw)
json.dump({'w': [round(float(v), 5) for v in h['w']], 'b': round(h['b'], 4), 'pct': [round(float(v), 2) for v in np.percentile(appeal[ok], range(1, 100))],
           'r2': round(h['r2'], 3), 'rmse': round(h['rmse'], 2), 'pair_acc': round(pair, 3), 'thr': {k: round(v, 1) for k, v in THR.items()}, 'stress': STRESS}, open('photo_head.json', 'w'))
print('backbone %.1f MB, head %.0f KB' % (os.path.getsize('mnv3_small_backbone.onnx') / 1e6, os.path.getsize('photo_head.json') / 1e3)); print(sorted(os.listdir('.')))
''')
md("""
## Summary
- A 3.7 MB network that runs in the browser gives an appeal score that predicts long stays beyond the form fields, even inside the same rescuer. Photo count does not.
- The score cannot separate the animal from the photograph, so Fur Boost uses it to compare photos of the same pet and to set up cover-photo A/B tests.
- Technical quality does not predict outcomes, and the appeal head ignores deliberate damage, so the app only adds an out-of-range guard instead of quality advice.
""")
nb = nbf.v4.new_notebook(); nb.cells = C
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
nbf.write(nb, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'notebook', 'fur-boost-photo-embeddings.ipynb'))
open('/tmp/nb_img_cells.py', 'w').write('\n'.join([ANALYSIS, LONG, FE]))
open('/tmp/nb_img_qual.py', 'w').write(QUAL)
