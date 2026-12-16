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

The [main notebook](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps) shows that the cover photo is the largest single step in predicting which pets will still be waiting after 100 days. It uses one photo per listing and a small ImageNet network. This notebook asks three questions:

1. **Does a stronger backbone help?** We compare the two networks used so far with four larger ones pretrained on far more images (DINOv2, CLIP, Swin-L and ConvNeXt-B on ImageNet-22k).
2. **Do the other photos help?** Listings have up to 30 photos. We compare the cover alone, the mean over all photos, and both.
3. **Is the gain honest?** A network trained on images with captions can read. If rescuers write "ADOPTED" on a photo, the outcome would leak into the features, as it did in the descriptions. Section 3 tests this before any number is trusted.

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
else: print('The photo notebook output is not attached: section 5 will be skipped.')
del EMB
""")
md("""## 3. Could a network be reading the outcome off the photo?
CLIP was trained on images with their captions, so it can read words in a picture. The description text had this kind of leak (words such as "adopted" or "reserved" added after the fact), and the project removed it there. Photos could carry the same words. Three checks, all on CLIP ViT-L, the network most able to read:

1. **A detector for words on a photo.** We write words on 3,000 real photos ourselves: outcome words ("ADOPTED", "RESERVED", ...) and neutral ones ("FOR ADOPTION", a phone number, ...), in several fonts, sizes, colours and positions. A logistic model on the CLIP features learns to tell a photo with words from the same photo without, and a second one to tell outcome words from neutral words. Both are tested on photos they have not seen, then run over every photo in the data.
2. **Counting without those listings.** Section 4 repeats its scores on the listings where no words were detected on any photo.
3. **Removing the directions.** The 64 directions in feature space that writing words moves the most are removed from the CLIP features. The result enters section 4 as an extra backbone, `clipl_nostamp`. If the gain came from reading, it would fall here.""")
code("""
import traceback, matplotlib, matplotlib.pyplot as plt
from PIL import ImageDraw, ImageFont
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
FONT_DIR = os.path.join(matplotlib.get_data_path(), 'fonts', 'ttf')
FONTS = [os.path.join(FONT_DIR, f) for f in ('DejaVuSans-Bold.ttf', 'DejaVuSans.ttf', 'DejaVuSerif-Bold.ttf', 'DejaVuSansMono-Bold.ttf')]
OUTCOME = ['ADOPTED', 'Adopted', 'ADOPTED!', 'adopted', 'REHOMED', 'Rehomed', 'RESERVED', 'BOOKED', 'SOLD', 'Adopted, thank you']
NEUTRAL = ['FOR ADOPTION', 'Adopt me', 'PLEASE HELP', 'Lucky', 'Call 012 345 6789', 'Vaccinated', 'URGENT', 'Male, 2 months', 'Free to good home', 'Thank you']
INKS = [(255, 255, 255), (255, 235, 0), (230, 0, 0), (0, 0, 0), (0, 90, 255)]
view = T.Compose([T.Resize(256), T.CenterCrop(224)])

def stamp(im, word, rng):
    # Writes a word on a 224 x 224 crop: random font, size, colour and place, sometimes on a band, sometimes tilted.
    im = im.convert('RGBA'); size = int(rng.integers(18, 56)); path = FONTS[int(rng.integers(len(FONTS)))]; font = ImageFont.truetype(path, size)
    while font.getlength(word) > 204 and size > 10: size -= 2; font = ImageFont.truetype(path, size)
    w = int(font.getlength(word)) + 14; h = int(size * 1.45); ink = INKS[int(rng.integers(len(INKS)))]
    layer = Image.new('RGBA', (w, h), (0, 0, 0, 0)); dr = ImageDraw.Draw(layer)
    if rng.random() < 0.35: dr.rectangle([0, 0, w, h], fill=(255 - ink[0], 255 - ink[1], 255 - ink[2], 200))
    dr.text((7, int(size * 0.12)), word, font=font, fill=ink + (255,), stroke_width=2, stroke_fill=(0, 0, 0, 255) if sum(ink) > 380 else (255, 255, 255, 255))
    if rng.random() < 0.4: layer = layer.rotate(float(rng.uniform(-30, 30)), expand=True, resample=Image.BICUBIC)
    at = (int(rng.integers(0, max(1, 224 - layer.width))), int(rng.integers(0, max(1, 224 - layer.height))))
    im.alpha_composite(layer, at); return im.convert('RGB')

def embed(ims, key='clipl'):
    m, mean, std = M[key]; outs = []
    with torch.no_grad(), torch.autocast('cuda', dtype=torch.float16):
        for i in range(0, len(ims), 96):
            x = torch.stack([T.functional.pil_to_tensor(im) for im in ims[i:i + 96]]).to(dev).float().div_(255); outs.append(m((x - mean) / std).float().cpu().numpy())
    return np.concatenate(outs)

def words_check(n=3000, k=64):
    rng = np.random.default_rng(0); E = np.load('img_clipl.npy').astype(np.float32); y4 = d.AdoptionSpeed.values == 4
    pick = rng.choice(np.flatnonzero(use), n, replace=False); crops = [view(Image.open(img.file[i]).convert('RGB')) for i in pick]
    S_out = [stamp(c, OUTCOME[i % len(OUTCOME)], rng) for i, c in enumerate(crops)]; S_neu = [stamp(c, NEUTRAL[i % len(NEUTRAL)], rng) for i, c in enumerate(crops)]
    fig, ax = plt.subplots(2, 8, figsize=(16, 4.3))
    for j in range(8): ax[0, j].imshow(S_out[j]); ax[1, j].imshow(S_neu[j]); ax[0, j].axis('off'); ax[1, j].axis('off')
    fig.suptitle('Words we wrote on real photos: outcome words (top row) and neutral words (bottom row)'); plt.tight_layout(); plt.show()
    Fo = embed(crops); Fa = embed(S_out); Fb = embed(S_neu)
    print('re-embedding the untouched photos gives the stored features: correlation %.4f' % np.corrcoef(Fo.ravel()[::11], E[pick].ravel()[::11])[0, 1])
    mu, sd = E[use].mean(0), E[use].std(0) + 1e-6; z = lambda F: (F - mu) / sd; tr = np.arange(n) < n * 2 // 3; te = ~tr

    def detectors(f, tag):
        any_ = LogisticRegression(C=0.01, max_iter=2000, class_weight='balanced').fit(np.r_[f(Fo[tr]), f(Fa[tr]), f(Fb[tr])], np.r_[np.zeros(tr.sum()), np.ones(2 * tr.sum())])
        out_ = LogisticRegression(C=0.01, max_iter=2000).fit(np.r_[f(Fa[tr]), f(Fb[tr])], np.r_[np.ones(tr.sum()), np.zeros(tr.sum())])
        pa = any_.predict_proba(np.r_[f(Fo[te]), f(Fa[te]), f(Fb[te])])[:, 1]; lab = np.r_[np.zeros(te.sum()), np.ones(2 * te.sum())]
        po = out_.predict_proba(np.r_[f(Fa[te]), f(Fb[te])])[:, 1]; lo = np.r_[np.ones(te.sum()), np.zeros(te.sum())]
        r = dict(any_auc=float(roc_auc_score(lab, pa)), any_recall=float((pa[lab == 1] > 0.5).mean()), any_false=float((pa[lab == 0] > 0.5).mean()),
                 outcome_auc=float(roc_auc_score(lo, po)), outcome_acc=float(((po > 0.5) == lo).mean()))
        print('%-34s words or none: AUC %.4f, finds %.1f%% of written photos, flags %.1f%% of untouched ones | outcome or neutral word: AUC %.4f, right %.1f%% of the time'
              % (tag, r['any_auc'], 100 * r['any_recall'], 100 * r['any_false'], r['outcome_auc'], 100 * r['outcome_acc']))
        return any_, out_, r

    any_, out_, r_full = detectors(z, 'CLIP features, unseen photos:')
    # Every photo in the data
    pa = any_.predict_proba(z(E))[:, 1]; po = out_.predict_proba(z(E))[:, 1]; has = use & (pa > 0.5); outc = has & (po > 0.5)
    L_has = np.bincount(row[has], minlength=len(d)) > 0; L_out = np.bincount(row[outc], minlength=len(d)) > 0; seen = cnt > 0
    grp = np.where(L_out, 'words, outcome-like', np.where(L_has, 'words, neutral-like', 'no words detected'))
    tab = pd.DataFrame({'group': grp[seen], 'long_stay': y4[seen]}).groupby('group').long_stay.agg(listings='size', long_stay_rate='mean')
    tab['share_of_listings'] = tab.listings / tab.listings.sum()
    print('\\nphotos with words detected: %d of %d (%.2f%%), of which outcome-like: %d' % (has.sum(), use.sum(), 100 * has.sum() / use.sum(), outc.sum()))
    display(tab.round(4))
    # What the detector found: the photos it is surest carry an outcome word, and a random sample of the rest it flagged
    top = np.argsort(-(pa * po) * use)[:16]; rest = rng.choice(np.flatnonzero(has), min(16, int(has.sum())), replace=False)
    fig, ax = plt.subplots(4, 8, figsize=(16, 8.6))
    for a, i in zip(ax.ravel(), np.r_[top, rest]):
        a.imshow(view(Image.open(img.file[i]).convert('RGB'))); a.axis('off'); a.set_title('%s | words %.2f | outcome %.2f' % ('long stay' if y4[row[i]] else 'adopted', pa[i], po[i]), fontsize=7)
    for a in ax.ravel()[len(top) + len(rest):]: a.axis('off')
    fig.suptitle('Real photos. Rows 1-2: the 16 most likely to carry an outcome word. Rows 3-4: 16 random photos with words detected.'); plt.tight_layout(); plt.show()
    # Remove the k directions that writing words moves the most
    D = np.r_[Fa[tr] - Fo[tr], Fb[tr] - Fo[tr]]; B = np.linalg.svd(D, full_matrices=False)[2][:k]; proj = lambda F: F - (F @ B.T) @ B
    mu2, sd2 = proj(E[use]).mean(0), proj(E[use]).std(0) + 1e-6; _, _, r_proj = detectors(lambda F: (proj(F) - mu2) / sd2, 'after removing %d directions:' % k)
    for v in ('cover', 'mean'): np.save(f'views/clipl_nostamp_{v}.npy', proj(np.load(f'views/clipl_{v}.npy').astype(np.float32)).astype(np.float16))
    np.save('words_flag.npy', L_has.astype(np.int8))
    json.dump(dict(photos=int(use.sum()), photos_with_words=int(has.sum()), photos_outcome_like=int(outc.sum()), listings_with_words=int(L_has.sum()), listings_outcome_like=int(L_out.sum()),
                   detector=r_full, detector_after_removal=r_proj, groups=tab.reset_index().to_dict('records')), open('words_check.json', 'w'), indent=1)
    os.environ['FLAGS'] = 'words_flag.npy'

try: words_check()
except Exception: traceback.print_exc(); print('The words check failed; sections 4 and 5 run without it.')
""")
md("## 4. Which features find long-stayers best?\n`photo_views.py` first scores each view alone, then puts the best view of each backbone into the app-style model: 29 form inputs + description score + photo score. It then repeats the count on the listings with no words detected on a photo (section 3).")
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
if 'no_words' in R:
    nw = R['no_words']; a, b = R['stack']['no photo'], R['stack'][R['order'][0]]; a2, b2 = nw['no photo'], nw[R['order'][0]]
    print('Gain of the best backbone over no photo, all listings:           AUC %+.4f | same-shelter AUC %+.4f' % (b['auc'] - a['auc'], b['within_auc'] - a['within_auc']))
    print('Same gain on the %d listings with no words detected on a photo: AUC %+.4f | same-shelter AUC %+.4f' % (nw['listings'], b2['auc'] - a2['auc'], b2['within_auc'] - a2['within_auc']))
    if 'clipl_nostamp' in R['stack'] and 'clipl' in R['stack']:
        c, e = R['stack']['clipl'], R['stack']['clipl_nostamp']
        print('CLIP with the word directions removed:                          AUC %.4f (was %.4f) | same-shelter AUC %.4f (was %.4f)' % (e['auc'], c['auc'], e['within_auc'], c['within_auc']))
""")
md("## 5. The full model with the two best photo views\nThe same script as in the main notebook, with its two photo backbones swapped for the winners above. It reports the ladder, three different splits of the rescuers and the history scenario.")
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
