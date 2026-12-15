import nbformat as nbf
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))
md("""
# Fur Boost: photo embeddings
Extracts image embeddings from the first photo of every adoption listing and from every Pawpularity photo, with small pretrained MobileNetV3 networks that can also run in a web browser.
The embeddings feed the photo analysis in the main Fur Boost notebook.
""")
code("""
import glob, os, time, numpy as np, pandas as pd, torch, torchvision
from torchvision import transforms as T
from PIL import Image
from torch.utils.data import Dataset, DataLoader
root = '/kaggle/input'
adopt_csv = sorted(glob.glob(root + '/**/petfinder-adoption-prediction/train/train.csv', recursive=True))[0]
paw_csv = sorted(glob.glob(root + '/**/petfinder-pawpularity-score/train.csv', recursive=True))[0]
A = os.path.dirname(os.path.dirname(adopt_csv)); Pw = os.path.dirname(paw_csv)
d = pd.read_csv(adopt_csv); paw = pd.read_csv(paw_csv)
adopt_files = [f'{A}/train_images/{p}-1.jpg' for p in d.PetID]
paw_files = [f'{Pw}/train/{i}.jpg' for i in paw.Id]
print(len(adopt_files), sum(os.path.exists(f) for f in adopt_files), len(paw_files), sum(os.path.exists(f) for f in paw_files))
dev = 'cuda' if torch.cuda.is_available() else 'cpu'; print(dev, torch.__version__, torchvision.__version__, os.cpu_count())
""")
code("""
tf = T.Compose([T.Resize(256), T.CenterCrop(224), T.ToTensor(), T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
class DS(Dataset):
    def __init__(s, files): s.f = files
    def __len__(s): return len(s.f)
    def __getitem__(s, i):
        try: return tf(Image.open(s.f[i]).convert('RGB')), 1
        except Exception: return torch.zeros(3, 224, 224), 0
def load(name):
    m = getattr(torchvision.models, name)(weights='IMAGENET1K_V2' if name.endswith('large') else 'IMAGENET1K_V1')
    if name.startswith('convnext'): m.classifier = torch.nn.Sequential(m.classifier[0], m.classifier[1])\n    else: m.classifier = torch.nn.Identity()\n    return m.eval().to(dev)
@torch.no_grad()
def embed(m, files):
    out, ok = [], []
    for x, o in DataLoader(DS(files), batch_size=64, num_workers=os.cpu_count()):
        out.append(m(x.to(dev)).float().cpu().numpy()); ok.append(o.numpy())
    return np.concatenate(out), np.concatenate(ok)
for name in ['mobilenet_v3_small', 'mobilenet_v3_large', 'convnext_tiny']:
    m = load(name)
    for tag, files in [('adopt', adopt_files), ('paw', paw_files)]:
        t = time.time(); E, ok = embed(m, files)
        np.save(f'{tag}_{name}.npy', E.astype(np.float16)); np.save(f'{tag}_ok.npy', ok.astype(np.uint8))
        print(name, tag, E.shape, 'has photo:', ok.mean().round(3), 'sec:', round(time.time() - t))
d[['PetID']].to_csv('adopt_ids.csv', index=False); paw[['Id']].to_csv('paw_ids.csv', index=False)
""")
code("""
# Export the small backbone to ONNX so the same features can be computed in a browser.
m = load('mobilenet_v3_small').cpu()
kw = dict(input_names=['x'], output_names=['emb'], opset_version=17, dynamic_axes={'x': {0: 'n'}, 'emb': {0: 'n'}})
try: torch.onnx.export(m, torch.zeros(1, 3, 224, 224), 'mnv3_small_backbone.onnx', dynamo=False, **kw)
except TypeError: torch.onnx.export(m, torch.zeros(1, 3, 224, 224), 'mnv3_small_backbone.onnx', **kw)
print(os.path.getsize('mnv3_small_backbone.onnx') / 1e6, 'MB'); print(sorted(os.listdir('.')))
""")
nb = nbf.v4.new_notebook(); nb.cells = C
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
nbf.write(nb, '/home/claude/repo/notebook/fur-boost-photo-embeddings.ipynb')
