"""When to boost: at listing, or at day 30 among the animals still waiting? Same number of boosts, share of long-stayers reached.

Run from the data folder (about 1 minute on 2 cores):  python train/timing.py docs/model/timing.json

What is known at day 30. AdoptionSpeed is a class, not a date: 0 adopted the same day, 1 within a week (days 1 to 7),
2 within a month (days 8 to 30), 3 within 90 days (days 31 to 90), 4 not adopted after 100 days (the long-stayers).
On day 30 a platform knows one new thing about a listing: whether it is still open. In classes that is exactly
"AdoptionSpeed is 3 or 4" (an adoption on day 30 itself is class 2 and counts as gone). Nothing else from the outcome is used:
the script never looks at whether a waiting animal is a 3 or a 4 when it ranks.

The comparison. Budget = the same NUMBER of boosts in both arms: 20% of all listings (10% and 30% also reported).
  at listing   the boosts go to the listings with the highest score among all listings
  at day 30    the boosts go to the listings with the highest score among those still waiting at day 30
               (if fewer are waiting than the budget, the rest of the budget is left unspent)
Reach = long-stayers boosted / all long-stayers. The score is the same in both arms: a listing-time model of "long stay"
that sees the form and the text but NOT the rescuer (no listing count, no rescuer history, no rescuer id), LightGBM on the
form inputs of train/listing.py plus a text score, all fitted out of fold with folds grouped by RescuerID (the text score
is nested inside each training part). It is fitted here so that this file does not depend on the app model.
Also reported: a random pick in each arm (no model at all), a model refitted on the waiting stock only, and the same
comparison inside each shelter with 10 or more listings (20% of that shelter's listings, at least one, ranked inside the shelter).
Intervals: whole rescuers resampled BOOT times (default 1000), scores held fixed, percentiles 2.5 and 97.5.

What it is not. Not an effect of boosting: nothing here says a boost shortens any wait. It is a count of who would be
reached. Part of the gain is mechanical: the animals adopted in the first month have left the pool, so no boost can land
on them. That is the point of waiting, and "random_pick" shows how much of the gain it is. The price: help starts 30 days
later, and the animals of class 3 (adopted between day 31 and day 90) cannot be told from class 4 on day 30.
"""
import json, os, sys, time, warnings
import numpy as np, pandas as pd, lightgbm as lgb
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from listing import FORM, feats, tokens, texts, shared_terms

OUT = sys.argv[1]; t0 = time.time(); SEED = 0; BOOT = int(os.environ.get('BOOT', 1000)); BUDGETS = (10, 20, 30); MAIN = 20; MIN_SHELTER = 10
d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv')); d['Description'] = d['Description'].fillna('')
spd = d.AdoptionSpeed.values; y = (spd == 4).astype(int); wait = spd >= 3; g = d.RescuerID.values; n = len(d)
NO_RESCUER = [c for c in FORM if c != 'rescuer_listings']          # the only rescuer input of the form model is dropped
X = feats(d)[NO_RESCUER].values
txt = texts(d); terms, _ = shared_terms(txt, d.RescuerID, 2000, tokenizer=tokens, token_pattern=None, ngram_range=(1, 2), min_df=5)   # label-free vocabulary
T = TfidfVectorizer(tokenizer=tokens, token_pattern=None, lowercase=False, ngram_range=(1, 2), sublinear_tf=True, vocabulary=terms).fit_transform(txt)
P = dict(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=40, subsample=0.8, subsample_freq=1, colsample_bytree=0.7, random_state=SEED, n_jobs=2, verbose=-1)


def oof(rows, target):
    """Out-of-fold score for `rows` (indices): text logistic nested inside each training part, then LightGBM on form + text score."""
    p = np.full(n, np.nan); gr = g[rows]
    for tr, te in GroupKFold(5).split(rows, groups=gr):
        tr, te = rows[tr], rows[te]; ts = np.zeros(len(tr))
        for a, b in GroupKFold(5).split(tr, groups=g[tr]):
            ts[b] = LogisticRegression(C=0.5, max_iter=300).fit(T[tr[a]], target[tr[a]]).decision_function(T[tr[b]])
        tm = LogisticRegression(C=0.5, max_iter=300).fit(T[tr], target[tr])
        m = lgb.LGBMClassifier(**P).fit(np.c_[X[tr], ts], target[tr]); p[te] = m.predict_proba(np.c_[X[te], tm.decision_function(T[te])])[:, 1]
    return p


r = oof(np.arange(n), y)                                            # listing-time score, every listing
c = oof(np.flatnonzero(wait), y)                                    # sensitivity: the same model refitted on the waiting stock only
c = np.where(wait, c, -1.0)
print('[%3d s] scores fitted; AUC all listings %.3f, among the waiting %.3f (refit %.3f)' % (time.time() - t0, roc_auc_score(y, r), roc_auc_score(y[wait], r[wait]), roc_auc_score(y[wait], c[wait])))


def pick(score, elig, ix, budget):
    """Rows of the resample ix that get a boost: top round(budget% * len) by score among the eligible."""
    k = int(round(budget / 100 * len(ix))); s = np.where(elig[ix], score[ix], -np.inf); top = np.argsort(-s, kind='stable')[:k]
    return ix[top[elig[ix][top]]]


def arms(ix, budget, day30_score=r):
    a = pick(r, np.ones(n, bool), ix, budget); b = pick(day30_score, wait, ix, budget); L = y[ix].sum(); k = int(round(budget / 100 * len(ix))); w = wait[ix].sum()
    return np.array([y[a].sum() / L, y[b].sum() / L, y[b].sum() / L - y[a].sum() / L, y[a].mean(), y[b].mean(), (spd[a] <= 2).mean(),
                     k * y[ix].mean() / L, min(k, w) * y[ix][wait[ix]].mean() / L, len(b) / len(ix)])


NAMES = ['reach_at_listing', 'reach_at_day_30', 'gap', 'precision_at_listing', 'precision_at_day_30', 'boosts_at_listing_on_animals_home_within_30_days',
         'random_pick_at_listing', 'random_pick_at_day_30', 'share_of_listings_boosted_at_day_30']
code = pd.factorize(g)[0]; order = np.argsort(code, kind='stable'); start = np.r_[0, np.cumsum(np.bincount(code))]; G = len(start) - 1
rng = np.random.default_rng(SEED); DRAWS = [rng.integers(0, G, G) for _ in range(BOOT)]
resample = lambda s: np.concatenate([order[start[k]:start[k + 1]] for k in s])


def with_ci(f):
    pt = f(np.arange(n)); bs = np.array([f(resample(s)) for s in DRAWS])
    return pt, bs.std(0), np.percentile(bs, 2.5, 0), np.percentile(bs, 97.5, 0)


def pack(pt, se, lo, hi, names=NAMES):
    return {k: {'pct': round(100 * float(a), 2), 'se': round(100 * float(b), 2), 'ci95': [round(100 * float(l), 2), round(100 * float(h), 2)]} for k, a, b, l, h in zip(names, pt, se, lo, hi)}


res = {'listings': n, 'rescuers': int(G), 'long_stayers': int(y.sum()), 'bootstrap_resamples': BOOT, 'seed': SEED,
       'classes': {str(k): int((spd == k).sum()) for k in range(5)},
       'still_waiting_at_day_30': {'definition': 'AdoptionSpeed 3 or 4', 'listings': int(wait.sum()), 'share_of_listings_pct': round(100 * wait.mean(), 2),
                                   'of_them_long_stayers_pct': round(100 * y[wait].mean(), 2), 'of_them_adopted_day_31_to_90_pct': round(100 * (spd[wait] == 3).mean(), 2)},
       'score': {'what': 'LightGBM on the form inputs without rescuer_listings, plus a nested text score; out of fold, 5 folds grouped by RescuerID',
                 'inputs': NO_RESCUER + ['text_score'], 'auc_all_listings': round(roc_auc_score(y, r), 4), 'auc_among_still_waiting': round(roc_auc_score(y[wait], r[wait]), 4),
                 'auc_among_still_waiting_refit_on_waiting_stock': round(roc_auc_score(y[wait], c[wait]), 4)},
       'budgets': {}}
for b in BUDGETS:
    res['budgets'][str(b)] = pack(*with_ci(lambda ix: arms(ix, b))); v = res['budgets'][str(b)]
    print('[%3d s] budget %d%%: at listing %.1f, at day 30 %.1f, gap %+.1f (%.1f to %.1f); random pick %.1f / %.1f' % (time.time() - t0, b, v['reach_at_listing']['pct'], v['reach_at_day_30']['pct'],
          v['gap']['pct'], *v['gap']['ci95'], v['random_pick_at_listing']['pct'], v['random_pick_at_day_30']['pct']))
m = res['budgets'][str(MAIN)]
# how much of the gap needs no model: the same budget spent at random in each arm
res['decomposition_at_20'] = {'gap_with_the_score_pct': m['gap']['pct'], 'gap_with_a_random_pick_pct': round(m['random_pick_at_day_30']['pct'] - m['random_pick_at_listing']['pct'], 2),
                              'score_over_random_at_listing_pct': round(m['reach_at_listing']['pct'] - m['random_pick_at_listing']['pct'], 2),
                              'score_over_random_at_day_30_pct': round(m['reach_at_day_30']['pct'] - m['random_pick_at_day_30']['pct'], 2),
                              'note': 'A random pick among the waiting needs no model: its reach is budget x (long-stay rate among the waiting) / (long-stay rate overall), '
                                      'so that gap is purely the first-month adoptions leaving the pool. It is LARGER than the gap with the score: the whole gain of waiting is mechanical, '
                                      'and the score adds less on top at day 30 than at listing, because part of what it knows (who goes fast) has by then been revealed.'}
pt, se, lo, hi = with_ci(lambda ix: arms(ix, MAIN, c)[[1, 2, 4]])
res['refit_on_waiting_stock_at_20'] = pack(pt, se, lo, hi, ['reach_at_day_30', 'gap', 'precision_at_day_30'])

# inside each shelter with 10+ listings: ranking does not change under resampling, so count once per shelter and resample the counts
rows = []
for _, idx in pd.Series(np.arange(n)).groupby(code).indices.items():
    if len(idx) < MIN_SHELTER: continue
    k = max(1, int(round(MAIN / 100 * len(idx)))); a = idx[np.argsort(-r[idx], kind='stable')[:k]]; w = idx[wait[idx]]; b = w[np.argsort(-r[w], kind='stable')[:k]]
    rows.append((y[a].sum(), y[b].sum(), y[idx].sum(), k, len(b), len(idx), k * y[idx].mean(), min(k, len(w)) * (y[w].mean() if len(w) else 0)))
S = np.array(rows, float); bs = []
f = lambda Q: np.array([Q[0] / Q[2], Q[1] / Q[2], (Q[1] - Q[0]) / Q[2], Q[0] / Q[3], Q[1] / Q[4], Q[6] / Q[2], Q[7] / Q[2]])
for _ in range(BOOT): bs.append(f(S[rng.integers(0, len(S), len(S))].sum(0)))
bs = np.array(bs)
res['inside_shelters_10_plus_at_20'] = {'shelters': len(S), 'listings': int(S[:, 5].sum()), 'long_stayers': int(S[:, 2].sum()), 'share_of_all_long_stayers_pct': round(100 * S[:, 2].sum() / y.sum(), 2),
                                        'boosts_at_listing': int(S[:, 3].sum()), 'boosts_at_day_30': int(S[:, 4].sum()),
                                        **pack(f(S.sum(0)), bs.std(0), np.percentile(bs, 2.5, 0), np.percentile(bs, 97.5, 0),
                                               ['reach_at_listing', 'reach_at_day_30', 'gap', 'precision_at_listing', 'precision_at_day_30', 'random_pick_at_listing', 'random_pick_at_day_30'])}
v = res['inside_shelters_10_plus_at_20']; print('[%3d s] inside %d shelters: %.1f against %.1f, gap %+.1f (%.1f to %.1f)' % (time.time() - t0, len(S), v['reach_at_listing']['pct'], v['reach_at_day_30']['pct'], v['gap']['pct'], *v['gap']['ci95']))

# what waiting costs. Days are not in the data: band midpoints 0/4/19/60, capped at 100, with the band edges as bounds
days = {}
for name, D in (('midpoint', [0, 4, 19, 60, 100]), ('adopted_on_first_day_of_band', [0, 1, 8, 31, 100]), ('adopted_on_last_day_of_band', [0, 7, 30, 90, 100])):
    dy = np.array(D, float)[spd]; days[name] = round(100 * float(np.where(wait, dy - 30, 0).sum() / dy.sum()), 2)
res['cost_of_waiting'] = {'delay_days': 30, 'days_in_care_still_ahead_at_day_30_pct_of_first_100_days': days,
                          'long_stayers_days_already_spent_pct': 30.0,
                          'note': 'Every boost starts 30 days later. A long-stayer has by then spent 30 of its first 100 days waiting; the share of all days in care (first 100 days, '
                                  'band midpoints, edges as bounds) that still lie ahead of the waiting stock is given. Animals adopted in days 1 to 30 get no boost under this rule; '
                                  'whether a boost at listing would have helped them sooner is not measurable here.'}
res['note'] = ('WHAT IT IS: a count, on 14,993 PetFinder.my listings, of the share of long-stayers (not adopted after 100 days) that the same number of boosts would land on, '
               'if spent at listing or at day 30 on animals still waiting (AdoptionSpeed 3 or 4, the only thing day 30 reveals). Same score in both arms, without any rescuer input, out of fold; '
               'intervals resample whole rescuers. WHAT IT IS NOT: not an effect of a boost (no boost was ever given in these data), not a statement that later help works as well as earlier help, '
               'and not real days (the data hold classes, no dates). Part of the gain is mechanical, see decomposition_at_20: animals adopted in the first month have left the pool. '
               'Observational, one platform, one period.')
res['keys'] = {'budgets': 'per budget (boosts as % of all listings): reach = long-stayers boosted / all long-stayers; precision = long-stayers among the boosted; random_pick = expected reach with no model',
               'gap': 'reach_at_day_30 minus reach_at_listing, paired within each resample', 'pct/se/ci95': 'point estimate in percent (gap: points), rescuer-bootstrap standard error and 95% percentile interval',
               'refit_on_waiting_stock_at_20': 'day-30 arm ranked by a model fitted only on waiting animals (out of fold); the listing arm is unchanged',
               'inside_shelters_10_plus_at_20': 'each shelter with 10+ listings gets boosts for 20% of its listings (at least one) and ranks inside itself; shelters resampled'}
json.dump(res, open(OUT, 'w'), indent=1); print('wrote', OUT, '%d s' % (time.time() - t0))
