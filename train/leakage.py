"""How much a careless validation would flatter the long-stay model.

The same LightGBM model on the 29 form inputs is scored three ways:

  1. random folds, with the rescuer's identity as an input   (what a model does when it is allowed to memorise who posted)
  2. random folds, form inputs only                          (the rescuer's other listings are still in the training part)
  3. folds grouped by rescuer, form inputs only              (what this repository reports: the shelter is new to the model)

Every published number in this repository comes from the third way. The gap to the first two is the size of the leak.

Usage (from a folder holding data/):  python train/leakage.py docs/model/leakage.json
"""
import json, os, sys
import numpy as np, pandas as pd, lightgbm as lgb
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedKFold

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from listing import FORM, MONO, feats

d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv')); d['Description'] = d['Description'].fillna('')
X = feats(d).values; y = (d.AdoptionSpeed.values == 4).astype(int); g = d.RescuerID.values
who = pd.factorize(g)[0].astype(np.float32)[:, None]            # the rescuer's identity as a number LightGBM treats as a category
P = dict(n_estimators=400, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7,
         monotone_constraints_method='advanced', verbose=-1)
mono = [MONO.get(c, 0) for c in FORM]


def oof(Z, folds, **fit_args):
    p = np.zeros(len(y))
    for tr, va in folds:
        p[va] = lgb.LGBMClassifier(**P, monotone_constraints=mono + [0] * (Z.shape[1] - len(FORM))).fit(Z[tr], y[tr], **fit_args).predict_proba(Z[va])[:, 1]
    return p


random_folds = list(StratifiedKFold(5, shuffle=True, random_state=0).split(X, y))
grouped_folds = list(GroupKFold(5).split(X, y, g))
# In a random fold, how many test listings come from a rescuer that is also in the training part?
seen = np.mean([np.isin(g[va], g[tr]).mean() for tr, va in random_folds])

rungs = [
    ('Random folds, rescuer identity as an input', oof(np.c_[X, who], random_folds, categorical_feature=[len(FORM)])),
    ('Random folds, form inputs only', oof(X, random_folds)),
    ('Folds grouped by rescuer, form inputs only', oof(X, grouped_folds)),
]
out = dict(seen_share=float(seen), rungs=[dict(name=n, auc=float(roc_auc_score(y, p))) for n, p in rungs])
for r in out['rungs']: print('%-46s AUC %.4f' % (r['name'], r['auc']))
print('test listings whose rescuer is also in the training part, random folds: %.1f%%' % (100 * seen))
json.dump(out, open(sys.argv[1], 'w'), indent=1)
