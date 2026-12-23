"""How much do the within-shelter numbers rest on a few shelters?

The within-shelter AUC and the reach with a 20% budget (train/listing.py, scorecard) pool every pair of one long-stayer and one
other animal of the same shelter, so a shelter with many of both counts for much more than a small one. This script takes
held-out scores and reports, for the shelters with 10 or more listings:
  - how concentrated the pairs are (largest shelter, five largest, effective number of shelters, shelters with one outcome only);
  - the same AUC weighted three ways: by pairs (as published), by listings, and a plain mean over shelters;
  - 95% intervals from resampling whole shelters 2,000 times, for the AUC, the reach at 20% and the RM 1,000 replay
    (ranking, oldest first, random choice), and the same numbers without the five shelters that supply the most pairs.

Usage (from a folder holding data/):  python train/within.py oof.npy docs/model/within.json ["name of the model"]
oof.npy holds the app model's held-out scores (OOF_OUT=oof.npy python train/app_model_v2.py ...; first column) or any vector of 14,993 scores.
"""
import json, sys
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score

OOF, OUT = sys.argv[1], sys.argv[2]; NAME = sys.argv[3] if len(sys.argv) > 3 else 'app model: form + description + cover photo, held-out scores'
d = pd.read_csv('data/adopt_train.csv'); y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values
p = np.load(OOF); p = p[:, 0] if p.ndim == 2 else p
big = pd.Series(g).map(pd.Series(g).value_counts()).values >= 10
age = d.Age.values + np.random.default_rng(1).random(len(y)) * 1e-3          # same tie-break as the replay in train/app_model_v2.py
rows = []
for r, grp in pd.DataFrame({'r': g, 'p': p, 'y': y, 'age': age})[big].groupby('r'):
    k = max(1, int(round(.2 * len(grp)))); n1 = int(grp.y.sum()); n0 = len(grp) - n1
    rows.append(dict(n=len(grp), k=k, hit=grp.nlargest(k, 'p').y.sum(), old=grp.nlargest(k, 'age').y.sum(), rnd=k * grp.y.mean(), pairs=n1 * n0,
                     auc=roc_auc_score(grp.y, grp.p) if n1 and n0 else np.nan))
R = pd.DataFrame(rows).sort_values('pairs', ascending=False).reset_index(drop=True); A = R[['hit', 'old', 'rnd', 'k', 'pairs', 'n']].values; auc0 = R.auc.fillna(0).values


def stats(i):
    s = A[i].sum(0); w = A[i, 4] > 0
    return dict(within_auc=(auc0[i] * A[i, 4]).sum() / s[4], reach20=s[0] / s[2], ranking=s[0] / s[3], oldest_first=s[1] / s[3], random=s[2] / s[3],
                ranking_minus_oldest=(s[0] - s[1]) / s[3], auc_listing_weighted=(auc0[i] * A[i, 5])[w].sum() / A[i, 5][w].sum(), auc_mean_of_shelters=auc0[i][w].mean())


point = stats(np.arange(len(R))); rng = np.random.default_rng(0)
B = pd.DataFrame([stats(rng.integers(0, len(R), len(R))) for _ in range(2000)])
ci = {k: [float(B[k].quantile(.025)), float(B[k].quantile(.975))] for k in point}
both = R.pairs > 0; share = R.pairs / R.pairs.sum()
out = dict(scores=NAME, shelters=len(R), listings=int(R.n.sum()), shelters_with_one_outcome=int((~both).sum()), listings_in_them=int(R.n[~both].sum()),
           pairs=dict(largest_shelter_share=float(share.iloc[0]), largest_five_share=float(share.iloc[:5].sum()), largest_ten_share=float(share.iloc[:10].sum()),
                      effective_shelters=float(1 / (share ** 2).sum()), largest_shelter_listings=int(R.n.iloc[0]), largest_shelter_auc=float(R.auc.iloc[0])),
           point={k: float(v) for k, v in point.items()}, auc_median_of_shelters=float(R.auc[both].median()), interval_95=ci, resamples=2000,
           without_five_largest={k: float(v) for k, v in stats(np.arange(5, len(R))).items()})
print(NAME); print('%d shelters, %d listings; %d shelters (%d listings) have one outcome only and add nothing to the AUC' % (len(R), out['listings'], out['shelters_with_one_outcome'], out['listings_in_them']))
print('pairs: largest shelter %.1f%%, five largest %.1f%%, ten largest %.1f%%, effective number of shelters %.1f' % (100 * share.iloc[0], 100 * share.iloc[:5].sum(), 100 * share.iloc[:10].sum(), out['pairs']['effective_shelters']))
for k, v in point.items(): print('%-22s %.3f   95%% %.3f to %.3f   without the five largest %.3f' % (k, v, *ci[k], out['without_five_largest'][k]))
print('median shelter AUC %.3f' % out['auc_median_of_shelters'])
json.dump(out, open(OUT, 'w'), indent=1); print('wrote', OUT)
