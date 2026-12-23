"""Two ways of giving each animal its own margin of error, both measured and both dropped (see README, "How long, not only whether").

  1. Venn-Abers band: a calibration guarantee around each risk. Valid, but far too narrow to tell a shelter anything.
  2. Disagreement between eight app models trained on resampled rescuers. Wider, but it does not mark the animals the model gets wrong.

It reuses the first part of train/app_model_v2.py (data, text and photo scores, level 2) by running it up to its evaluation section.
Usage (from a folder holding data/ and the embeddings; about 3 minutes):  python train/margin.py emb
"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); E_DIR = sys.argv[1]
sys.argv = [sys.argv[0], E_DIR, os.devnull, os.devnull]; __file__ = os.path.join(HERE, 'app_model_v2.py')
exec(open(__file__).read().split("# ---- honest evaluation")[0])
from sklearn.isotonic import IsotonicRegression
B = 8; folds = list(GroupKFold(5).split(X, y, g)); Pb = np.zeros((len(y), B)); rng = np.random.default_rng(0)
for tr, va in folds:
    S = oof_scores(tr, 4); Sva = level1(tr, va); codes = pd.factorize(g[tr])[0]; rows = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]
    for b in range(B):
        i = np.concatenate([rows[k] for k in rng.integers(0, len(rows), len(rows))])
        Pb[va, b] = fit_level2(X[tr][i], S[i], y[tr][i]).predict_proba(np.c_[X[va], Sva])[:, 1]
m = Pb.mean(1); lg = np.log(Pb / (1 - Pb)); sd = lg.std(1); lo, hi = np.quantile(Pb, .1, axis=1), np.quantile(Pb, .9, axis=1)
print('bagged AUC %.4f; mean 10-90 band width %.3f; median %.3f; 90th pct %.3f' % (roc_auc_score(y, m), (hi - lo).mean(), np.median(hi - lo), np.quantile(hi - lo, .9)))
t = pd.qcut(sd, 3, labels=['agree', 'middle', 'disagree'])
for k in ['agree', 'middle', 'disagree']:
    mk = t == k; print('%-9s n %5d  AUC %.4f  Brier %.4f  mean risk %.3f  observed %.3f  band %.3f' % (k, mk.sum(), roc_auc_score(y[mk], m[mk]), brier_score_loss(y[mk], m[mk]), m[mk].mean(), y[mk].mean(), (hi - lo)[mk].mean()))
# is the spread more than a function of the risk itself? AUC inside risk bands
rb = pd.qcut(m, 4, labels=False)
for q in range(4):
    mk = rb == q; s2 = sd[mk] > np.median(sd[mk]); print('risk quartile %d: AUC where models agree %.3f, where they disagree %.3f' % (q, roc_auc_score(y[mk][~s2], m[mk][~s2]), roc_auc_score(y[mk][s2], m[mk][s2])))

# ---- Venn-Abers band around the bagged risk: calibrate on half of the rescuers, test on the other half, both ways
r = m
def band(s_cal, y_cal, grid):
    lo, hi = [], []
    for s in grid:
        for lab, out in ((0, lo), (1, hi)):
            out.append(IsotonicRegression(y_min=0, y_max=1, out_of_bounds='clip').fit(np.r_[s_cal, s], np.r_[y_cal, lab]).predict([s])[0])
    return np.array(lo), np.array(hi)
grid = np.quantile(r, np.linspace(0, 1, 101))
# validity: calibrate on half of the rescuers, test on the other half, both ways
codes = pd.factorize(g)[0]; half = (np.random.default_rng(0).permutation(codes.max() + 1)[codes] % 2).astype(bool); rows = []
for cal, te in ((half, ~half), (~half, half)):
    lo, hi = band(r[cal], y[cal], grid); i = np.clip(np.searchsorted(grid, r[te]), 0, 100); p0, p1 = lo[i], hi[i]; p = p1 / (1 - p0 + p1)
    b = pd.qcut(r[te], 10, labels=False); t = pd.DataFrame({'lo': p0, 'hi': p1, 'o': y[te], 'b': b}).groupby('b').mean()
    se = pd.DataFrame({'o': y[te], 'b': b}).groupby('b').o.apply(lambda v: v.std() / np.sqrt(len(v)))
    rows.append(dict(width=float((p1 - p0).mean()), max_width=float((p1 - p0).max()), inside=int(((t.o >= t.lo - 2 * se) & (t.o <= t.hi + 2 * se)).sum()),
                     brier_raw=brier_score_loss(y[te], r[te]), brier_va=brier_score_loss(y[te], p), ll_raw=float('nan'), ll_va=float('nan')))
    print(t.round(3).T.to_string())
print(pd.DataFrame(rows).round(4).to_string())
