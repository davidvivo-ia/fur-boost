"""Figures and paired rescuer-bootstrap differences against the current no-rescuer model for every cached variant. Writes /tmp/webmodel/results.json."""
from web_common import *
import glob
W_all, W_held = boot(); out = {}
ld = lambda k: np.load('%s/pred_%s.npy' % (OUTDIR, k))
b = ld('base'); base = report('base', b[:, 0], b[:, 1], None, W_all, W_held, out)
for f in sorted(glob.glob(OUTDIR + '/pred_*.npy')):
    k = os.path.basename(f)[5:-4]
    if k != 'base': p = ld(k); report(k, p[:, 0], p[:, 1], base, W_all, W_held, out)
json.dump(out, open(OUTDIR + '/results.json', 'w'), indent=1)
