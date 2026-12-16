"""Turn the long-stay ONNX tree ensemble into a compact JSON the web app evaluates in plain JavaScript.

The app then needs no ONNX runtime for the risk model (the 11 MB WebAssembly runtime is only fetched
when the photo picker is used). Checks that the plain evaluator matches ONNX Runtime before writing.

Usage: python train/onnx_to_trees.py docs/model/longstay.onnx docs/model/longstay_trees.json
"""
import json, sys
import numpy as np, onnx, onnxruntime as ort

src, dst = sys.argv[1], sys.argv[2]
node = next(n for n in onnx.load(src).graph.node if n.op_type == 'TreeEnsembleClassifier')
a = {x.name: x for x in node.attribute}
assert a['post_transform'].s == b'LOGISTIC' and set(a['nodes_modes'].strings) == {b'BRANCH_LEQ', b'LEAF'}
assert set(a['class_ids'].ints) == {0} and 'base_values' not in a

tree, nid = np.array(a['nodes_treeids'].ints), np.array(a['nodes_nodeids'].ints)
pos = {(t, n): i for i, (t, n) in enumerate(zip(tree, nid))}           # (tree, node id) -> flat index
leaf = {(t, n): w for t, n, w in zip(a['class_treeids'].ints, a['class_nodeids'].ints, a['class_weights'].floats)}
modes, feat, val = a['nodes_modes'].strings, a['nodes_featureids'].ints, a['nodes_values'].floats
yes, no, nan_yes = a['nodes_truenodeids'].ints, a['nodes_falsenodeids'].ints, a['nodes_missing_value_tracks_true'].ints
f, t, y, n, m = [], [], [], [], []
for i, (tr, k) in enumerate(zip(tree, nid)):
    if modes[i] == b'LEAF':
        f.append(-1); t.append(leaf[(tr, k)]); y.append(0); n.append(0); m.append(0)
    else:
        f.append(feat[i]); t.append(val[i]); y.append(pos[(tr, yes[i])]); n.append(pos[(tr, no[i])]); m.append(nan_yes[i])
assert all(m[i] for i in range(len(f)) if f[i] >= 0)   # a missing value always takes the 'yes' branch; the app does the same
roots = [pos[(tr, 0)] for tr in sorted(set(tree))]
f, t, y, n = np.array(f), np.array(t, np.float32), np.array(y), np.array(n)


def predict(X):
    out = np.zeros(len(X))
    for r, x in enumerate(X.astype(np.float32)):
        s = 0.0
        for i in roots:
            while f[i] >= 0:
                i = y[i] if x[f[i]] <= t[i] else n[i]
            s += float(t[i])
        out[r] = 1 / (1 + np.exp(-s))
    return out


# Parity check against ONNX Runtime on random listings that cover the input ranges.
sess = ort.InferenceSession(src)
d = sess.get_inputs()[0].shape[1]
rng = np.random.default_rng(0)
X = np.concatenate([rng.integers(0, 4, (1500, d)), rng.integers(0, 320, (1500, d)), rng.exponential(30, (1000, d))]).astype(np.float32)
ref = sess.run(['probabilities'], {'x': X})[0][:, 1]
gap = float(np.abs(predict(X) - ref).max())
assert gap < 1e-5, gap
json.dump({'features': d, 'roots': roots, 'f': f.tolist(), 't': [float(format(v, '.9g')) for v in t], 'y': y.tolist(), 'n': n.tolist(),
           'check': {'rows': len(X), 'max_abs_gap_vs_onnxruntime': gap}}, open(dst, 'w'), separators=(',', ':'))
print(f'{len(roots)} trees, {len(f)} nodes, max gap vs ONNX Runtime {gap:.2e} on {len(X)} rows -> {dst}')
