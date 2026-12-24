# Does the cover photo's appeal score predict a long stay beyond the form fields, inside the same rescuer?
import pandas as pd, numpy as np, json, os, sys
E = sys.argv[1] if len(sys.argv) > 1 else 'emb'
exec(open('src/export_app.py').read().split("X = feats(d); y =")[0])
y = (d.AdoptionSpeed.values == 4).astype(float); ok = np.load(f'{E}/adopt_ok.npy').astype(bool)
o = np.load('oof_photo.npy'); base = o[:, 0]
hd = json.load(open(os.environ.get('PHOTO_HEAD') or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'model', 'photo_head.json')))  # PHOTO_HEAD overrides the repository's file
appeal = np.load(f'{E}/adopt_mobilenet_v3_small.npy').astype(np.float32) @ np.array(hd['w'], dtype=np.float32) + hd['b']
df = pd.DataFrame({'r': d.RescuerID.values, 'y': y, 'base': base, 'appeal': appeal, 'photos': d.PhotoAmt.values, 'type': d.Type.values, 'age': d.Age.values})[ok]
df['z'] = (df.appeal - df.appeal.mean()) / df.appeal.std()
print('appeal score (browser head) AUC for long stay: %.3f' % __import__('sklearn.metrics').metrics.roc_auc_score(df.y, -df.appeal))
def fe(cols, sub=df):
    g = sub.groupby('r'); keep = g.y.transform('count') >= 2; s = sub[keep]
    Xd = s[cols] - s.groupby('r')[cols].transform('mean'); yd = s.y - s.groupby('r').y.transform('mean')
    b, *_ = np.linalg.lstsq(Xd.values, yd.values, rcond=None); res = yd.values - Xd.values @ b
    # cluster-robust (by rescuer) standard errors
    XtXi = np.linalg.inv(Xd.values.T @ Xd.values); meat = np.zeros((len(cols), len(cols)))
    for _, idx in s.groupby('r').indices.items():
        u = Xd.values[idx].T @ res[idx]; meat += np.outer(u, u)
    se = np.sqrt(np.diag(XtXi @ meat @ XtXi)); return dict(zip(cols, zip(b, se))), len(s), s.r.nunique()
for cols in (['z'], ['z', 'base'], ['z', 'base', 'photos5']):
    df['photos5'] = (df.photos >= 5).astype(float)
    r, n, k = fe(cols)
    print(' + '.join(cols).ljust(22), ' | '.join('%s %.1f pp (se %.1f)' % (c, 100 * b, 100 * s) for c, (b, s) in r.items()), '| n=%d rescuers=%d' % (n, k))
# same, split by species
for t, nm in [(1, 'dogs'), (2, 'cats')]:
    r, n, k = fe(['z', 'base'], df[df.type == t]); print(nm, 'z %.1f pp (se %.1f) n=%d' % (100 * r['z'][0], 100 * r['z'][1], n))
