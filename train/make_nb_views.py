"""Builds notebook/fur-boost-photo-views.ipynb: stronger image backbones and all the photos of each listing (Kaggle, GPU + internet)."""
import os
import nbformat as nbf
HERE = os.path.dirname(os.path.abspath(__file__))
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))
source = lambda path: '%%writefile ' + path + '\n' + open(os.path.join(HERE, path)).read().rstrip()

md("""
# Fur Boost: do stronger image models and more photos find long-stayers better?

The [main notebook](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps) shows that the cover photo is the largest single step in predicting which pets will still be waiting after 100 days. It uses one photo per listing and a small ImageNet network. This notebook asks two questions:

1. **Does a stronger backbone help?** We compare the two networks used so far with four larger ones pretrained on far more images (DINOv2, CLIP, Swin-L and ConvNeXt-B on ImageNet-22k).
2. **Do the other photos help?** Listings have up to 30 photos. We compare the cover alone, the mean over all photos, and both.

Everything is validated like the rest of the project: folds grouped by rescuer, and photo scores fitted inside each training fold.
Needs a GPU and internet (pretrained weights). The embedding pass reads every photo once and feeds it to all the networks.
""")
code("""
import glob, os, sys, time, json, warnings, numpy as np, pandas as pd, torch, torchvision
from torchvision import transforms as T
from PIL import Image
from torch.utils.data import Dataset, DataLoader
warnings.filterwarnings('ignore')
def find(tail):
    hits = [p for k in range(6) for p in glob.glob('/kaggle/input' + '/*' * k + '/' + tail)]
    return sorted(hits)[0] if hits else None
ADOPT = find('petfinder-adoption-prediction/train/train.csv'); PAW = find('petfinder-pawpularity-score/train.csv')
A = os.path.dirname(os.path.dirname(ADOPT)); d = pd.read_csv(ADOPT)
img = pd.DataFrame({'file': sorted(glob.glob(f'{A}/train_images/*.jpg'))})
img[['PetID', 'n']] = img.file.str.extract(r'([^/]+)-(\\d+)\\.jpg$'); img['n'] = img.n.astype(int)
img = img[img.PetID.isin(d.PetID)].sort_values(['PetID', 'n']).reset_index(drop=True)
dev = 'cuda' if torch.cuda.is_available() else 'cpu'
assert dev == 'cuda', 'Turn on the GPU accelerator: this notebook embeds about 58,000 photos with six networks.'
print(len(d), 'listings |', len(img), 'photos |', img.PetID.nunique(), 'listings with a photo |', torch.cuda.get_device_name(0), '| torch', torch.__version__, '| cpus', os.cpu_count())
print('photos per listing:', img.groupby('PetID').size().describe()[['mean', '50%', 'max']].round(1).to_dict())
""")
md("## 1. Six backbones\nThe first two are the ones the project already uses, so their cover-photo features can be checked against the earlier notebook. The other four come from `timm`. A backbone that cannot be downloaded is skipped, and the notebook goes on with the rest.")
code("""
import timm
SPECS = [('cnxt', 'tv', 'convnext_tiny', {}), ('mnv3s', 'tv', 'mobilenet_v3_small', {}),
         ('dinov2b', 'timm', 'vit_base_patch14_dinov2.lvd142m', {'img_size': 224}), ('clipl', 'timm', 'vit_large_patch14_clip_224.openai', {}),
         ('swinl', 'timm', 'swin_large_patch4_window7_224.ms_in22k', {}), ('cnxb22k', 'timm', 'convnext_base.fb_in22k_ft_in1k', {})]
def load(src, name, kw):
    if src == 'tv':
        m = getattr(torchvision.models, name)(weights='IMAGENET1K_V1')
        m.classifier = torch.nn.Sequential(m.classifier[0], m.classifier[1]) if name.startswith('convnext') else torch.nn.Identity()
        mean, std = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
    else:
        m = timm.create_model(name, pretrained=True, num_classes=0, **kw); mean, std = m.pretrained_cfg['mean'], m.pretrained_cfg['std']
    t = lambda v: torch.tensor(v, device=dev).view(1, 3, 1, 1)
    return m.eval().to(dev), t(mean), t(std)
M = {}
for short, src, name, kw in SPECS:
    try:
        M[short] = load(src, name, kw); print('%-8s %-45s %6.1f M parameters' % (short, name, sum(p.numel() for p in M[short][0].parameters()) / 1e6))
    except Exception as e:
        print('%-8s %-45s SKIPPED: %s' % (short, name, str(e)[:160]))
print('timm', timm.__version__)
""")
md("## 2. One pass over every photo\nEach photo is resized to 256 pixels on its shorter side and centre-cropped to 224, as in the browser. The crop goes to the GPU once and through every network.")
code("""
crop = T.Compose([T.Resize(256), T.CenterCrop(224), T.PILToTensor()])
class DS(Dataset):
    def __init__(s, files): s.f = files
    def __len__(s): return len(s.f)
    def __getitem__(s, i):
        try: return crop(Image.open(s.f[i]).convert('RGB')), 1
        except Exception: return torch.zeros(3, 224, 224, dtype=torch.uint8), 0
out = {k: [] for k in M}; okl = []; t0 = time.time()
with torch.no_grad():
    for b, (x, o) in enumerate(DataLoader(DS(img.file.tolist()), batch_size=96, num_workers=os.cpu_count())):
        x = x.to(dev, non_blocking=True).float().div_(255); okl.append(o.numpy())
        with torch.autocast('cuda', dtype=torch.float16):
            for k, (m, mean, std) in M.items(): out[k].append(m((x - mean) / std).float().cpu().numpy().astype(np.float16))
        if b % 100 == 0: print('batch', b, 'of', len(img) // 96 + 1, '| %d s' % (time.time() - t0), flush=True)
ok = np.concatenate(okl).astype(bool); EMB = {k: np.concatenate(v) for k, v in out.items()}; del out
print('readable photos: %.4f | %d s' % (ok.mean(), time.time() - t0)); print({k: v.shape for k, v in EMB.items()})
""")
code("""
# Pool to one row per listing, in the order of the adoption table: the cover (photo 1) and the mean of all readable photos.
os.makedirs('views', exist_ok=True); pos = pd.Series(np.arange(len(d)), index=d.PetID.values)
row = pos[img.PetID.values].values; use = ok & np.isfinite(row); first = use & (img.n.values == 1)
cnt = np.bincount(row[use], minlength=len(d)).astype(np.float32)
for k, E in EMB.items():
    E32 = E.astype(np.float32); cover = np.zeros((len(d), E.shape[1]), np.float32); cover[row[first]] = E32[first]
    mean = np.zeros_like(cover); np.add.at(mean, row[use], E32[use]); mean /= np.maximum(cnt, 1)[:, None]
    np.save(f'views/{k}_cover.npy', cover.astype(np.float16)); np.save(f'views/{k}_mean.npy', mean.astype(np.float16)); np.save(f'img_{k}.npy', E)
img.assign(ok=ok.astype(int))[['PetID', 'n', 'ok']].to_csv('img_index.csv', index=False); d[['PetID']].to_csv('adopt_ids.csv', index=False)
np.save('photos_used.npy', cnt); print('listings with no readable photo:', int((cnt == 0).sum()), '| mean photos used: %.2f' % cnt.mean())
# Check against the cover-photo features of the earlier notebook, if its output is attached
old = find('adopt_convnext_tiny.npy'); EMB_DIR = os.path.dirname(old) if old else None
if old:
    a = np.load(old).astype(np.float32); b = np.load('views/cnxt_cover.npy').astype(np.float32); has = cnt > 0
    print('ConvNeXt-tiny cover features vs the earlier notebook: correlation %.4f' % np.corrcoef(a[has].ravel()[::7], b[has].ravel()[::7])[0, 1])
else: print('The photo notebook output is not attached: section 4 will be skipped.')
del EMB
""")
md("## 3. Which features find long-stayers best?\n`photo_views.py` first scores each view alone, then puts the best view of each backbone into the app-style model: 29 form inputs + description score + photo score.")
code(source('listing.py'))
code(source('photo_views.py'))
code("""
os.environ.update(ADOPT_CSV=ADOPT, PYTHONWARNINGS='ignore')
!{sys.executable} photo_views.py views results_views.json
""")
code("""
R = json.load(open('results_views.json'))
alone = pd.DataFrame(R['alone']); best = alone.sort_values('within_auc').groupby(['backbone', 'view']).tail(1)
display(best.pivot(index='backbone', columns='view', values='auc').round(3).add_prefix('AUC, ').join(best.pivot(index='backbone', columns='view', values='within_auc').round(3).add_prefix('same-shelter AUC, ')))
display(pd.DataFrame(R['stack']).T.sort_values('within_auc', ascending=False))
""")
md("## 4. The full model with the two best photo views\nThe same script as in the main notebook, with its two photo backbones swapped for the winners above. It reports the ladder, three different splits of the rescuers and the history scenario.")
code(source('full_model.py'))
code("""
if EMB_DIR and PAW:
    os.environ.update(PAW_CSV=PAW, PHOTO_VIEWS=open('results_views.txt').read().strip(), PHOTO_C=str(R['stack'][R['order'][0]]['C']))
    !{sys.executable} full_model.py {EMB_DIR} ladder_views.json
    L = json.load(open('ladder_views.json')); display(pd.DataFrame(L['ladder']).round(4))
    display(pd.DataFrame({k: {m: '%.3f (%.3f to %.3f)' % (v[m]['mean'], v[m]['min'], v[m]['max']) for m in v} for k, v in L['summary'].items()}).T)
else: print('Attach the output of the photo notebook (cover-photo features and Pawpularity features) to run the full model.')
""")
nb = nbf.v4.new_notebook(); nb.cells = C
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
nbf.write(nb, os.path.join(HERE, '..', 'notebook', 'fur-boost-photo-views.ipynb')); print(len(C), 'cells')
