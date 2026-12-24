"""Species head: is a photo clearly a dog, clearly a cat, or neither?

A regularised logistic regression on the 384 DINO ViT-S/16 numbers the browser already computes for every photo, fitted on
the cover photo of each adoption listing (Type: 1 dog, 2 cat). Validation is 5-fold with every rescuer's listings kept in
the same fold, because one rescuer photographs many animals in the same place.

The head answers "dog" at or below `dog_to` and "cat" at or above `cat_from` (both on the logit, positive = cat). The band
in between is "cannot tell": several animals, people, text, or a picture the head is simply unsure about.

How the two limits are set:
  1. the limit closest to zero at which, on held-out covers, the answers at or beyond it are wrong less often than TARGET
     (under 1% was asked for; the held-out covers allow 0.3%, and a few mislabelled listings keep it from going lower);
  2. moved outwards by the 99th percentile of the change in the logit when the same cover goes through the 8-bit ONNX file
     the browser runs instead of the float network the head was fitted on (2,000 held-out covers, written by
     notebook/fur-boost-small-photo-networks.ipynb to <data>/small).

Usage: python train/species_head.py <data folder> <output json> [browser logits json]
  <data folder> holds emb/adopt_dinos16.npy, emb/adopt_ids.csv, emb/adopt_ok.npy, data/adopt_train.csv and, optionally,
  small/sub_idx.npy and small/sub_int8_dinos16.npy.
  [browser logits json] is {"file name": logit} as printed by tests/r3_photo.py for the photos in tests/fixtures; with it
  the file also records how far the browser is from Python on the same 8-bit model.
"""
import json, sys, warnings
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score, log_loss

warnings.simplefilter('ignore', FutureWarning)
TARGET = 0.003          # share of wrong answers allowed among the "clearly" ones on held-out covers
STRENGTHS = [0.001, 0.003, 0.01, 0.03]
SIDE = 224

data, out = Path(sys.argv[1]), Path(sys.argv[2])
browser = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else None
repo = Path(__file__).resolve().parent.parent

A = np.load(data / 'emb/adopt_dinos16.npy').astype(np.float32)
ok = np.load(data / 'emb/adopt_ok.npy').astype(bool)
rows = pd.read_csv(data / 'data/adopt_train.csv').set_index('PetID').loc[pd.read_csv(data / 'emb/adopt_ids.csv').PetID]
X, y, groups = A[ok], (rows.Type.values == 2).astype(int)[ok], rows.RescuerID.values[ok]


def fit(X, y, C):
    scaler = StandardScaler().fit(X)
    return scaler, LogisticRegression(C=C, max_iter=3000).fit(scaler.transform(X), y)


best = None
for C in STRENGTHS:
    z = np.zeros(len(y))
    for train, held in GroupKFold(5).split(X, y, groups):
        scaler, model = fit(X[train], y[train], C)
        z[held] = model.decision_function(scaler.transform(X[held]))
    loss = log_loss(y, 1 / (1 + np.exp(-z)))
    print(f'C {C:<6} held-out accuracy {((z > 0) == y).mean():.4f}  AUC {roc_auc_score(y, z):.4f}  log loss {loss:.4f}')
    if best is None or loss < best[1]: best = (C, loss, z)
C, _, z = best
accuracy, auc = float(((z > 0) == y).mean()), float(roc_auc_score(y, z))

scaler, model = fit(X, y, C)
w = np.round(model.coef_[0] / scaler.scale_, 6)                       # the scaling is folded into the weights
b = round(float(model.intercept_[0] - (model.coef_[0] * scaler.mean_ / scaler.scale_).sum()), 4)
logit = lambda E: E @ w + b
rounding = float(np.abs(logit(X) - model.decision_function(scaler.transform(X))).max())


def limit(z, wrong):
    """The limit closest to zero from which the "clearly" answers at or beyond it are wrong less often than TARGET."""
    order = np.argsort(-z)
    rate = np.cumsum(wrong[order]) / np.arange(1, len(z) + 1)          # error among the k most confident answers
    good = np.flatnonzero(rate < TARGET)
    return max(float(z[order][good[-1]]), 0.0) if len(good) else float('inf')


raw_cat, raw_dog = limit(z, y == 0), -limit(-z, y == 1)

# What the 8-bit file changes: the same 2,000 covers through the float network and through the browser's ONNX file.
drift, margin = None, 0.0
if (data / 'small/sub_int8_dinos16.npy').exists():
    sub = np.load(data / 'small/sub_idx.npy')
    change = logit(np.load(data / 'small/sub_int8_dinos16.npy').astype(np.float32)) - logit(A[sub])
    margin = float(np.quantile(np.abs(change), 0.99))
    agree = float(((logit(A[sub]) > 0) == (logit(A[sub]) + change > 0)).mean())
    drift = {'covers': int(len(sub)), 'mean_change': round(float(change.mean()), 3), 'median_abs': round(float(np.median(np.abs(change))), 3),
             'p99_abs': round(margin, 3), 'same_side_share': round(agree, 4)}
    print(f'8-bit against float on {len(sub)} covers: logit changes by {drift["median_abs"]} (median), {drift["p99_abs"]} (99th percentile); same side of zero {agree:.2%}')

cat_from, dog_to = round(raw_cat + margin, 2), round(raw_dog - margin, 2)
clear_cat, clear_dog = z >= cat_from, z <= dog_to
shares = {'clearly_cat': float(clear_cat.mean()), 'clearly_dog': float(clear_dog.mean()), 'unsure': float(1 - clear_cat.mean() - clear_dog.mean())}
errors = {'clearly_cat_wrong': float((y[clear_cat] == 0).mean()), 'clearly_dog_wrong': float((y[clear_dog] == 1).mean())}
print(f'limits: dog at or below {dog_to}, cat at or above {cat_from} (before the 8-bit margin: {raw_dog:.2f}, {raw_cat:.2f})')
print(f'held-out covers: {shares["clearly_dog"]:.1%} clearly dog (wrong {errors["clearly_dog_wrong"]:.2%}), '
      f'{shares["clearly_cat"]:.1%} clearly cat (wrong {errors["clearly_cat_wrong"]:.2%}), {shares["unsure"]:.1%} cannot tell')

# The photos of tests/fixtures through the same 8-bit file in Python, for the browser test to compare with.
fixtures = {}
try:
    import onnxruntime
    from PIL import Image
    session = onnxruntime.InferenceSession(str(repo / 'docs/model/photo_backbone.onnx'), providers=['CPUExecutionProvider'])
    for path in sorted((repo / 'tests/fixtures').glob('*.jpg')):
        image = Image.open(path).convert('RGB')
        crop = min(image.size) * SIDE / 256                              # shorter side to 256, centre crop of 224, as in photo.js
        left, top = (image.width - crop) / 2, (image.height - crop) / 2
        image = image.resize((SIDE, SIDE), Image.BICUBIC, box=(left, top, left + crop, top + crop))
        pixels = (np.asarray(image, np.float32) / 255).transpose(2, 0, 1)[None]
        fixtures[path.name] = round(float(logit(session.run(None, {session.get_inputs()[0].name: pixels})[0][0])), 3)
    print('fixtures, 8-bit file in Python:', fixtures)
except ImportError:
    print('onnxruntime or Pillow missing: the fixtures were not scored in Python')

browser_drift = None
if browser and fixtures:
    gaps = [abs(browser[name] - fixtures[name]) for name in fixtures if name in browser]
    browser_drift = {'photos': len(gaps), 'browser_logits': {name: round(browser[name], 3) for name in fixtures if name in browser},
                     'mean_abs': round(float(np.mean(gaps)), 3), 'max_abs': round(float(np.max(gaps)), 3)}
    print(f'browser against Python on {len(gaps)} fixture photos: logit differs by {browser_drift["mean_abs"]} on average, {browser_drift["max_abs"]} at most')

json.dump({
    'w': [float(v) for v in w], 'b': b, 'dog_to': dog_to, 'cat_from': cat_from,
    'n': int(len(y)), 'dogs': int((y == 0).sum()), 'cats': int((y == 1).sum()), 'C': C,
    'validation': {'folds': 5, 'grouped_by': 'rescuer', 'accuracy': round(accuracy, 4), 'auc': round(auc, 4), 'target_wrong_share': TARGET,
                   **{key: round(value, 4) for key, value in {**shares, **errors}.items()}},
    'limits_before_8bit_margin': {'dog_to': round(raw_dog, 2), 'cat_from': round(raw_cat, 2)},
    'drift_8bit_vs_float': drift, 'fixtures_python_8bit': fixtures, 'drift_browser_vs_python': browser_drift,
    'rounding_max_logit_change': round(rounding, 4),
    'note': 'logit = b + sum(w[i] * embedding[i]), positive = cat. At or below dog_to the photo is clearly a dog, at or above cat_from clearly '
            'a cat, in between the head cannot tell (several animals, people, text). Fitted on float embeddings of listing covers; the browser '
            'runs an 8-bit copy of the network, whose embeddings differ slightly: drift_8bit_vs_float measures that on held-out covers and the '
            'limits are moved outwards by its 99th percentile. drift_browser_vs_python compares the browser with Python on the same 8-bit '
            'file for the cat photos in tests/fixtures (decoding and resizing differ). No float network was at hand for those photos.',
}, open(out, 'w'))
print('written', out)
