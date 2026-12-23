"""Builds notebook/fur-boost-small-photo-networks.ipynb: which photo network small enough for a browser predicts a long stay best?

The notebook needs a GPU and internet (timm downloads the weights). It embeds every cover photo and every Pawpularity photo with
several small networks, exports each one to ONNX (plain and with 8-bit weights), checks that the exported files give the same
embeddings, and saves everything train/app_model_v2.py needs to pick one (PHOTO_FEATURES=adopt_<name>.npy).

Usage: python train/make_nb_small.py
"""
import json, os
cells = []
md = lambda s: cells.append({'cell_type': 'markdown', 'metadata': {}, 'source': s.strip('\n')})
code = lambda s: cells.append({'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [], 'source': s.strip('\n')})

md("""
# Fur Boost: a better photo network that still fits in a browser

The Fur Boost web app scores the cover photo on the visitor's device with MobileNetV3-small (3.7 MB). Larger networks read more from a
photo, but most are far too big to download. This notebook compares networks of 8 to 40 million parameters on the same photos:

1. embed every adoption cover photo and every Pawpularity photo with each network (same crop as the browser: shorter side to 256, centre 224);
2. score each network alone on the long-stay question, with folds grouped by rescuer;
3. export each network to ONNX, plain and with 8-bit weights, and check the exported files against PyTorch;
4. check that a head trained on the PyTorch embeddings still works on the embeddings of the 8-bit file.

The app model itself is fitted afterwards with `train/app_model_v2.py` from the repository, on the files saved here.
""")
code("""
import subprocess, sys
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-U', 'timm', 'onnx', 'onnxruntime', 'onnxscript'], check=False)
import glob, os, time, json, warnings, numpy as np, pandas as pd, torch, timm
from torchvision import transforms as T
from PIL import Image
from torch.utils.data import Dataset, DataLoader
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
warnings.filterwarnings('ignore')
def find(tail):
    hits = [p for k in range(6) for p in glob.glob('/kaggle/input' + '/*' * k + '/' + tail)]
    return sorted(hits)[0]
adopt_csv = find('petfinder-adoption-prediction/train/train.csv'); paw_csv = find('petfinder-pawpularity-score/train.csv')
A = os.path.dirname(os.path.dirname(adopt_csv)); Pw = os.path.dirname(paw_csv)
d = pd.read_csv(adopt_csv); paw = pd.read_csv(paw_csv)
files = {'adopt': [f'{A}/train_images/{p}-1.jpg' for p in d.PetID], 'paw': [f'{Pw}/train/{i}.jpg' for i in paw.Id]}
dev = 'cuda' if torch.cuda.is_available() else 'cpu'; print({k: len(v) for k, v in files.items()}, dev, torch.__version__, 'timm', timm.__version__)
""")
md("## 1. The candidates\nEach network is wrapped so that it takes a photo as numbers between 0 and 1 and does its own normalisation: the browser then needs no per-network constants.")
code("""
SPECS = [('mnv3s', 'mobilenetv3_small_100.lamb_in1k', {}),                      # the kind of network the app uses today
         ('dinov2s', 'vit_small_patch14_dinov2.lvd142m', {'img_size': 224}),
         ('dinos16', 'vit_small_patch16_224.dino', {}),
         ('tclip8', 'vit_xsmall_patch16_clip_224.tinyclip_yfcc15m', {}),
         ('tclip39', 'vit_medium_patch32_clip_224.tinyclip_laion400m', {}),
         ('mci0', 'fastvit_mci0.apple_mclip', {}),
         ('mci1', 'fastvit_mci1.apple_mclip', {}),
         ('effb0', 'efficientnet_b0.ra_in1k', {})]
class Wrap(torch.nn.Module):
    def __init__(s, m):
        super().__init__(); s.m = m; c = m.pretrained_cfg
        s.register_buffer('mean', torch.tensor(c['mean']).view(1, 3, 1, 1)); s.register_buffer('std', torch.tensor(c['std']).view(1, 3, 1, 1))
    def forward(s, x): return s.m((x - s.mean) / s.std)
M = {}
for short, name, kw in SPECS:
    try:
        M[short] = Wrap(timm.create_model(name, pretrained=True, num_classes=0, **kw)).eval().to(dev)
        print('%-8s %-52s %5.1f M parameters, %d numbers per photo' % (short, name, sum(p.numel() for p in M[short].parameters()) / 1e6, M[short](torch.zeros(1, 3, 224, 224, device=dev)).shape[1]))
    except Exception as e: print('%-8s %-52s SKIPPED: %s' % (short, name, str(e)[:200]))
""")
md("## 2. One pass over the photos")
code("""
crop = T.Compose([T.Resize(256), T.CenterCrop(224), T.PILToTensor()])
class DS(Dataset):
    def __init__(s, f): s.f = f
    def __len__(s): return len(s.f)
    def __getitem__(s, i):
        try: return crop(Image.open(s.f[i]).convert('RGB')), 1
        except Exception: return torch.zeros(3, 224, 224, dtype=torch.uint8), 0
EMB = {}; OK = {}
for tag, fl in files.items():
    t = time.time(); out = {k: [] for k in M}; ok = []
    with torch.no_grad():
        for x, o in DataLoader(DS(fl), batch_size=96, num_workers=os.cpu_count()):
            x = x.to(dev).float() / 255; ok.append(o.numpy())
            for k, m in M.items(): out[k].append(m(x).float().cpu().numpy())
    OK[tag] = np.concatenate(ok).astype(bool)
    for k in M: EMB[tag, k] = np.concatenate(out[k]); EMB[tag, k][~OK[tag]] = 0; np.save(f'{tag}_{k}.npy', EMB[tag, k].astype(np.float16))
    np.save(f'{tag}_ok.npy', OK[tag].astype(np.uint8)); print(tag, len(fl), 'photos, readable %.3f, %d s' % (OK[tag].mean(), time.time() - t))
d[['PetID']].to_csv('adopt_ids.csv', index=False); paw[['Id']].to_csv('paw_ids.csv', index=False)
""")
md("## 3. Each network alone\nA logistic model on the standardised embedding, five folds grouped by rescuer. This is only a first look: the number that matters is the app model fitted afterwards, where the photo score joins the form and the description.")
code("""
y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values; FOLDS = list(GroupKFold(5).split(d, y, g)); RES = {}
from sklearn.linear_model import Ridge
for k in M:
    E = StandardScaler().fit_transform(EMB['adopt', k]); best = None
    for C in (0.0003, 0.001, 0.003):
        p = np.zeros(len(y))
        for tr, va in FOLDS: p[va] = LogisticRegression(C=C, max_iter=300).fit(E[tr], y[tr]).predict_proba(E[va])[:, 1]
        a = roc_auc_score(y[OK['adopt']], p[OK['adopt']])
        if best is None or a > best[0]: best = (a, C)
    P = StandardScaler().fit_transform(EMB['paw', k]); t = paw.Pawpularity.values; r = np.zeros(len(t)); idx = np.arange(len(t)) % 5
    for f in range(5): r[idx == f] = Ridge(alpha=3000).fit(P[idx != f], t[idx != f]).predict(P[idx == f])
    RES[k] = dict(auc_alone=float(best[0]), C=best[1], appeal_r2=float(1 - ((r - t) ** 2).sum() / ((t - t.mean()) ** 2).sum()), dim=int(E.shape[1]))
    print('%-8s long stay from the cover alone: AUC %.4f (C %g) | Pawpularity appeal R2 %.3f' % (k, best[0], best[1], RES[k]['appeal_r2']))
""")
md("## 4. Export for the browser\nEach network is saved as an ONNX file, then again with its large weight tables stored as 8-bit numbers (a quarter of the size). Both files are run on the CPU, as a browser would, on 256 photos and compared with PyTorch. Then the real test: a long-stay head trained on PyTorch embeddings is scored on 2,000 other listings twice, once with PyTorch embeddings and once with the 8-bit file's.")
code(r'''
import onnx, onnxruntime as ort
from onnxruntime.quantization import quantize_dynamic, QuantType
rng = np.random.default_rng(0); okidx = np.flatnonzero(OK['adopt']); sub = np.sort(rng.choice(okidx, 2000, replace=False)); np.save('sub_idx.npy', sub)
rest = np.setdiff1d(np.flatnonzero(~np.isin(g, g[sub]) & OK['adopt']), sub)          # train the head on other rescuers only
X_sub = torch.stack([crop(Image.open(files['adopt'][i]).convert('RGB')) for i in sub]).float().numpy() / 255
def run(path, X, bs=50):
    s = ort.InferenceSession(path, providers=['CPUExecutionProvider']); return np.concatenate([s.run(None, {'x': X[i:i + bs]})[0] for i in range(0, len(X), bs)])
cos = lambda a, b: float(np.mean((a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1) + 1e-9)))
for k, m in M.items():
    try:
        t = time.time(); mc = m.cpu(); kw = dict(input_names=['x'], output_names=['emb'], opset_version=17, dynamic_axes={'x': {0: 'n'}, 'emb': {0: 'n'}})
        try: torch.onnx.export(mc, torch.zeros(1, 3, 224, 224), f'{k}.onnx', dynamo=False, **kw)
        except TypeError: torch.onnx.export(mc, torch.zeros(1, 3, 224, 224), f'{k}.onnx', **kw)
        quantize_dynamic(f'{k}.onnx', f'{k}_int8.onnx', weight_type=QuantType.QUInt8, op_types_to_quantize=['MatMul', 'Gemm'])
        ref = EMB['adopt', k][sub]; e32 = run(f'{k}.onnx', X_sub[:256]); t8 = time.time(); e8 = run(f'{k}_int8.onnx', X_sub); per = (time.time() - t8) / len(sub)
        np.save(f'sub_int8_{k}.npy', e8.astype(np.float16))
        sc = StandardScaler().fit(EMB['adopt', k][rest]); h = LogisticRegression(C=RES[k]['C'], max_iter=300).fit(sc.transform(EMB['adopt', k][rest]), y[rest])
        a_ref = roc_auc_score(y[sub], h.predict_proba(sc.transform(ref))[:, 1]); a_8 = roc_auc_score(y[sub], h.predict_proba(sc.transform(e8))[:, 1])
        RES[k] |= dict(mb=os.path.getsize(f'{k}.onnx') / 1e6, mb_int8=os.path.getsize(f'{k}_int8.onnx') / 1e6, cos_onnx=cos(e32, ref[:256]), cos_int8=cos(e8, ref),
                       auc_sub_torch=float(a_ref), auc_sub_int8=float(a_8), cpu_ms_int8=1000 * per)
        print('%-8s %5.1f MB, 8-bit %5.1f MB | same as PyTorch: plain %.5f, 8-bit %.4f | head on 2,000 held-out listings: AUC %.4f PyTorch, %.4f 8-bit | %.0f ms per photo on this CPU (%d s)'
              % (k, RES[k]['mb'], RES[k]['mb_int8'], RES[k]['cos_onnx'], RES[k]['cos_int8'], a_ref, a_8, 1000 * per, time.time() - t))
    except Exception as e: print('%-8s export failed: %s' % (k, str(e)[:300])); RES[k]['export_error'] = str(e)[:300]
json.dump(RES, open('small_networks.json', 'w'), indent=1)
pd.DataFrame(RES).T
''')
md("## Files written\n`adopt_<name>.npy` and `paw_<name>.npy` (one row per photo, 16-bit floats, zero rows for unreadable photos), `<name>.onnx` and `<name>_int8.onnx`, `sub_idx.npy` and `sub_int8_<name>.npy` (the 2,000 held-out listings scored with the 8-bit file), `small_networks.json`.")
nb = {'cells': cells, 'metadata': {'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'}, 'language_info': {'name': 'python'}}, 'nbformat': 4, 'nbformat_minor': 5}
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'notebook', 'fur-boost-small-photo-networks.ipynb')
json.dump(nb, open(out, 'w'), indent=1); print('wrote', out, len(cells), 'cells')
