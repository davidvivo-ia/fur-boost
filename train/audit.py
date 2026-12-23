"""Five attacks on the full model's headline number, each rerun from scratch with train/full_model.py.

  as published        the published setting, for reference
  linked rescuers     rescuers who share a cover photo or a copied description are kept on the same side of every split
  nothing on rescuer  the listing count and the shelter profile are removed, so the model knows nothing about who posted
  photos shuffled     every listing gets the photos of another, random listing: if the photo gain were an artefact it would stay
  locked rescuers     one rescuer group in five (chosen by a hash of its id, not by us) is set aside, the model is trained
                      on the rest and scores them once

It also resamples rescuers 1,000 times to put an interval on the published AUC, and writes everything to one JSON file.

Usage (from a folder holding data/, the embeddings and the photo views; about 20 minutes on 4 cores):
  python train/audit.py emb views/clipl_both.npy,views/swinl_both.npy docs/model/audit.json
"""
import hashlib, json, os, subprocess, sys, tempfile
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score

E, VIEWS, OUT = sys.argv[1:4]; HERE = os.path.dirname(os.path.abspath(__file__)); TMP = tempfile.mkdtemp()
d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv')); d['Description'] = d.Description.fillna('')
g = d.RescuerID.values; y = (d.AdoptionSpeed.values == 4).astype(int)

# ---- rescuers linked by the same cover photo (cosine similarity 0.95 or more) or by an identical description of 10 words or more
ok = np.load(f'{E}/adopt_ok.npy').astype(bool); A = np.load(f'{E}/adopt_mobilenet_v3_small.npy').astype(np.float32)
U = A[ok] / np.linalg.norm(A[ok], axis=1, keepdims=True); at = np.flatnonzero(ok); links = []
for s in range(0, len(U), 2000):
    i, j = np.nonzero(U[s:s + 2000] @ U.T >= 0.95); links += [(a, b, 'photo') for a, b in zip(at[i + s], at[j]) if a < b]
norm = d.Description.str.lower().str.replace(r'[^a-z0-9]+', ' ', regex=True).str.strip(); long = norm.str.split().str.len() >= 10
for _, idx in d[long].groupby(norm[long]).indices.items():
    rows = d[long].index.values[idx]; links += [(rows[0], k, 'text') for k in rows[1:]]
parent = {r: r for r in set(g)}; merged = {'photo': 0, 'text': 0}


def find(x):
    while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
    return x


for a, b, kind in links:
    ra, rb = find(g[a]), find(g[b])
    if ra != rb: parent[max(ra, rb)] = min(ra, rb); merged[kind] += 1
grp = np.array([find(r) for r in g]); per = pd.Series(g).groupby(grp).nunique(); joined = per[per > 1]
held = np.array([int(hashlib.sha256(('furboost-holdout-1:' + r).encode()).hexdigest(), 16) % 5 == 0 for r in grp])
np.save(f'{TMP}/groups.npy', pd.factorize(grp)[0]); np.save(f'{TMP}/holdout.npy', held)
res = {'links': dict(rescuers=len(set(g)), groups=len(set(grp)), merged_by_photo=merged['photo'], merged_by_text=merged['text'], rescuers_linked=int(joined.sum()),
                     listings_linked=int(np.isin(grp, joined.index).sum()), largest_group=int(per.max())),
       'holdout': dict(listings=int(held.sum()), groups=int(pd.Series(grp[held]).nunique()), long_stay_rate=float(y[held].mean())), 'runs': {}}
print(res['links'], res['holdout'], flush=True)

RUNS = {'as published': {}, 'linked rescuers': {'SPLIT_GROUPS': f'{TMP}/groups.npy'}, 'nothing on rescuer': {'NO_RESCUER': '1'},
        'photos shuffled': {'SHUFFLE_PHOTOS': '1'}, 'locked rescuers': {'SPLIT_GROUPS': f'{TMP}/groups.npy', 'HOLDOUT': f'{TMP}/holdout.npy'}}
for name, env in RUNS.items():
    out = f'{TMP}/{name.replace(" ", "_")}.json'
    subprocess.run([sys.executable, f'{HERE}/full_model.py', E, out], check=True, stdout=subprocess.DEVNULL,
                   env={**os.environ, 'PHOTO_VIEWS': VIEWS, 'PHOTO_C': os.environ.get('PHOTO_C', '0.0003'), 'AUDIT': '1', **env})
    r = json.load(open(out)); res['runs'][name] = r
    print('%-20s' % name, ' | '.join('%s %.4f' % (k.split(':')[0].split(',')[0], v['auc']) for k, v in r['rungs'].items()), flush=True)
    if name == 'as published': base = np.load(out.replace('.json', '_oof.npy'))
    if name == 'locked rescuers': lock = np.load(out.replace('.json', '_oof.npy'))


def interval(p, mask):
    """95% interval of the AUC when whole rescuer groups are resampled with replacement."""
    idx = pd.Series(np.flatnonzero(mask)).groupby(grp[mask]).apply(np.array).values; rng = np.random.default_rng(0); a = []
    for _ in range(1000):
        s = np.concatenate(idx[rng.integers(0, len(idx), len(idx))]); a.append(roc_auc_score(y[s], p[s]))
    return [float(np.quantile(a, 0.025)), float(np.quantile(a, 0.975))]


res['interval_published'] = interval(base, np.ones(len(y), bool)); res['interval_locked'] = interval(lock, held)
print('published AUC, 95%% interval resampling rescuers: %.3f to %.3f; locked rescuers: %.3f to %.3f' % (*res['interval_published'], *res['interval_locked']))
json.dump(res, open(OUT, 'w'), indent=1); print('wrote', OUT)
