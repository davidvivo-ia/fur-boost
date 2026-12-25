"""Shared setup for the web_* research scripts (no-rescuer browser model). Runs the definitions of train/headline.py
(everything above its section 1: data, linked groups, the lock, folds, figures, bootstrap) without running its evaluation.
Run from /home/claude/pf:  python /home/claude/repo/train/web_xxx.py
"""
import os, sys, time, json, pickle
os.environ.setdefault('OMP_NUM_THREADS', '2'); os.environ.setdefault('OPENBLAS_NUM_THREADS', '2'); os.environ.setdefault('MKL_NUM_THREADS', '2')
HERE = os.path.dirname(os.path.abspath(__file__)); OUTDIR = '/tmp/webmodel'; os.makedirs(OUTDIR, exist_ok=True)
_argv = sys.argv; sys.argv = ['headline.py', 'emb', '/tmp/webmodel/_unused.json']
_src = open(os.path.join(HERE, 'headline.py')).read().split('# ---------------------------------------------------------------- 1. cross-validated and locked')[0]
_src = _src.replace("HERE = os.path.dirname(os.path.abspath(__file__))", "HERE = %r" % HERE)
exec(compile(_src, 'headline.py(prefix)', 'exec'), globals())
sys.argv = _argv
import numpy as np
NR = [c != 'rescuer_listings' for c in FORM]; FORM_NR = [c for c in FORM if c != 'rescuer_listings']; Xn = X[:, NR]
ALL = np.ones(n, bool); lock_split = [(np.flatnonzero(~held), np.flatnonzero(held))]
SPLITS = FOLDS + lock_split                       # 5 linked-group folds, then the set-aside fifth
P_NR = {k: v for k, v in P_BASE.items() if k != 'monotone_constraints'}; P_NR['n_jobs'] = 2


def boot():
    return draws(ALL), draws(held)


def report(name, p_cv, p_lock, base, W_all, W_held, out):
    """Figures for one variant and the paired rescuer-bootstrap difference against the base (same resamples)."""
    pt, bs = figures(p_cv, ALL, W_all); lp, lb = figures(p_lock, held, W_held)
    r = dict(cv={k: float(pt[i]) for i, k in enumerate(NAMES)}, lock={k: float(lp[i]) for i, k in enumerate(NAMES)})
    if base is not None:
        (bpt, bbs), (blp, blb) = base
        r['gain_cv'] = float(pt[0] - bpt[0]); r['se_cv'] = float((bs[:, 0] - bbs[:, 0]).std()); r['gain_lock'] = float(lp[0] - blp[0]); r['se_lock'] = float((lb[:, 0] - blb[:, 0]).std())
        r['gain_same_shelter_cv'] = float(pt[1] - bpt[1]); r['se_same_shelter_cv'] = float(np.nanstd(bs[:, 1] - bbs[:, 1]))
        r['passes'] = bool(r['gain_cv'] > 2 * r['se_cv'] and r['gain_lock'] >= 0)
    out[name] = r
    log('%-34s CV auc %.4f ss %.4f brier %.4f reach %.2f | lock auc %.4f ss %.4f | gain %+.4f se %.4f  lock %+.4f se %.4f %s' % (
        name, pt[0], pt[1], pt[2], pt[3], lp[0], lp[1], r.get('gain_cv', 0), r.get('se_cv', 0), r.get('gain_lock', 0), r.get('se_lock', 0), 'PASS' if r.get('passes') else ''))
    return (pt, bs), (lp, lb)
