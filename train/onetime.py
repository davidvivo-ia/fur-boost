"""Accounts with a single listing: how much of the long-stay problem sits with them, and what happens to their animals after day 30.

Run from the data folder (1 to 3 minutes on 2 cores):  python train/onetime.py docs/model/onetime.json

A "one-time lister" is a RescuerID that appears exactly once in data/adopt_train.csv; everyone else is a "repeat lister".
AdoptionSpeed is a class: 0 same day, 1 within a week, 2 within a month, 3 within 90 days, 4 not adopted after 100 days
(a long-stayer). "Still waiting at day 30" is class 3 or 4; "adopted by day 90" among them is class 3.

Reported, each for one-time and repeat listers, with the difference:
  share_of_listings, share_of_long_stayers   parts of the whole (the two groups sum to 100)
  long_stay_rate                             long-stayers / listings in the group
  adopted_by_day_90_if_waiting_at_day_30     class 3 / (class 3 + class 4) in the group
  adjusted                                   the one-time minus repeat difference of the last two after holding the animal's
                                             own traits fixed (age, species, breed, sex, colour, size, fur, health, how many
                                             animals in the listing, state): a logistic regression with a one-time flag, and
                                             the average change in predicted probability when the flag is switched on and off
                                             for every listing (average marginal effect)
  by_listings_per_account                    the same rates for accounts with 1, 2-4, 5-19, 20-99 and 100+ listings
  repeat_listers_by_threshold                the day-90 figure for accounts with at least 2, 5 and 10 listings: an earlier draft
                                             quoted 62.7% for "repeat listers"; that is the 10+ figure, not the all-repeat one
Intervals: whole rescuers resampled BOOT times (default 1000; 300 for the regressions), percentiles 2.5 and 97.5. An account
keeps its one-time label when it is drawn twice.

Observational. What cannot be derived: whether a one-time lister listed again later or in the test table (the count is over
this table only); whether they are private owners or small shelters; whether some of their "long-stayers" were rehomed
without the listing being closed; anything after day 100; real days.
"""
import json, os, sys, time, warnings
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings('ignore')
OUT = sys.argv[1]; t0 = time.time(); SEED = 0; BOOT = int(os.environ.get('BOOT', 1000)); BOOT_REG = int(os.environ.get('BOOT_REG', 300))
d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv'))
spd = d.AdoptionSpeed.values; n = len(d); g = d.RescuerID.values; rc = d.groupby('RescuerID').PetID.transform('count').values
one = rc == 1; long_ = spd == 4; wait = spd >= 3; mid = spd == 3


def traits(d):
    """The animal itself, nothing the lister chooses (no fee, photos, text, vaccination) and nothing about the account."""
    X = pd.DataFrame({'lage': np.log1p(d.Age), 'lqty': np.log(d.Quantity), 'mixed': (d.Breed1 == 307) * 1.0, 'second_breed': (d.Breed2 > 0) * 1.0}); X['lage2'] = X.lage ** 2
    rare = lambda s, k: s.where(s.map(s.value_counts()) >= k, -1)
    cats = {'type': d.Type, 'sex': d.Gender, 'colour': d.Color1, 'size': d.MaturitySize, 'fur': d.FurLength, 'health': d.Health, 'state': rare(d.State, 100), 'breed': rare(d.Breed1, 40),
            'ageband': pd.cut(d.Age, [-1, 1, 2, 3, 6, 12, 24, 60, 999], labels=False)}
    return pd.concat([X] + [pd.get_dummies(v.astype(int), prefix=k, drop_first=True).astype(float) for k, v in cats.items()], axis=1).values


A = traits(d)
code = pd.factorize(g)[0]; order = np.argsort(code, kind='stable'); start = np.r_[0, np.cumsum(np.bincount(code))]; G = len(start) - 1
rng = np.random.default_rng(SEED); DRAWS = [rng.integers(0, G, G) for _ in range(BOOT)]
resample = lambda s: np.concatenate([order[start[k]:start[k + 1]] for k in s])


def with_ci(f, draws=DRAWS, digits=2, scale=100):
    pt = np.atleast_1d(f(np.arange(n))); bs = np.array([np.atleast_1d(f(resample(s))) for s in draws])
    return [{'pct': round(scale * float(p), digits), 'se': round(scale * float(s), digits), 'ci95': [round(scale * float(l), digits), round(scale * float(h), digits)]}
            for p, s, l, h in zip(pt, np.nanstd(bs, 0), np.nanpercentile(bs, 2.5, 0), np.nanpercentile(bs, 97.5, 0))]   # nan: a resample that drew no account of a small band


def raw(ix):
    o, L, w, m = one[ix], long_[ix], wait[ix], mid[ix]
    a = [o.mean(), (o & L).sum() / L.sum(), L[o].mean(), L[~o].mean(), L[o].mean() - L[~o].mean(),
         (m & o).sum() / (w & o).sum(), (m & ~o).sum() / (w & ~o).sum(), (m & o).sum() / (w & o).sum() - (m & ~o).sum() / (w & ~o).sum(), (o & w).sum() / w.sum()]
    return np.array(a)


v = with_ci(raw); comp = lambda x: {'pct': round(100 - x['pct'], 2), 'se': x['se'], 'ci95': [round(100 - x['ci95'][1], 2), round(100 - x['ci95'][0], 2)]}
res = {'listings': n, 'rescuers': int(G), 'bootstrap_resamples': BOOT, 'seed': SEED,
       'definition': {'one_time': 'RescuerID with exactly one listing in this table', 'repeat': 'RescuerID with two or more', 'long_stayer': 'AdoptionSpeed 4 (not adopted after 100 days)',
                      'waiting_at_day_30': 'AdoptionSpeed 3 or 4', 'adopted_by_day_90': 'AdoptionSpeed 3'},
       'counts': {'one_time': {'accounts': int((pd.Series(g).value_counts() == 1).sum()), 'listings': int(one.sum()), 'long_stayers': int((one & long_).sum()), 'waiting_at_day_30': int((one & wait).sum()), 'adopted_day_31_to_90': int((one & mid).sum())},
                  'repeat': {'accounts': int((pd.Series(g).value_counts() > 1).sum()), 'listings': int((~one).sum()), 'long_stayers': int((~one & long_).sum()), 'waiting_at_day_30': int((~one & wait).sum()), 'adopted_day_31_to_90': int((~one & mid).sum())}},
       'share_of_listings': {'one_time': v[0], 'repeat': comp(v[0])},
       'share_of_long_stayers': {'one_time': v[1], 'repeat': comp(v[1])},
       'share_of_waiting_at_day_30': {'one_time': v[8], 'repeat': comp(v[8])},
       'long_stay_rate': {'one_time': v[2], 'repeat': v[3], 'difference': v[4]},
       'adopted_by_day_90_if_waiting_at_day_30': {'one_time': v[5], 'repeat': v[6], 'difference': v[7]}}
print('[%3d s] one-time: %.1f%% of listings, %.1f%% of long-stayers; long-stay rate %.1f against %.1f; home by day 90 if waiting at 30: %.1f against %.1f' % (
    time.time() - t0, v[0]['pct'], v[1]['pct'], v[2]['pct'], v[3]['pct'], v[5]['pct'], v[6]['pct']))


def ame(rows, target):
    """One-time minus repeat, animal traits held fixed: average marginal effect of the flag in a logistic regression."""
    Z = np.c_[one[rows] * 1.0, A[rows]]; m = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=500)).fit(Z, target[rows])
    Z1 = Z.copy(); Z1[:, 0] = 1; Z0 = Z.copy(); Z0[:, 0] = 0
    return m.predict_proba(Z1)[:, 1].mean() - m.predict_proba(Z0)[:, 1].mean()


adj = with_ci(lambda ix: np.array([ame(ix[wait[ix]], mid), ame(ix, long_)]), DRAWS[:BOOT_REG])
res['adjusted'] = {'controls': 'age (log, squared, bands), species, primary breed (40+ listings), second breed, sex, colour, size, fur, health, animals in the listing, state (100+ listings)',
                   'method': 'logistic regression with a one-time flag; average marginal effect of the flag; %d rescuer resamples' % BOOT_REG,
                   'adopted_by_day_90_if_waiting_at_day_30_difference': adj[0], 'long_stay_rate_difference': adj[1],
                   'note': 'One-time minus repeat, in points. Holding the animal fixed does not make this causal: the two kinds of account differ in ways the table does not record '
                           '(reach, experience, whether the listing is kept up to date).'}
print('[%3d s] adjusted for the animal: day-90 difference %+.1f (%.1f to %.1f); long-stay difference %+.1f (%.1f to %.1f)' % (time.time() - t0, adj[0]['pct'], *adj[0]['ci95'], adj[1]['pct'], *adj[1]['ci95']))

bands = {}
for name, lo, hi in (('1', 1, 1), ('2-4', 2, 4), ('5-19', 5, 19), ('20-99', 20, 99), ('100+', 100, 10 ** 9)):
    b = (rc >= lo) & (rc <= hi); q = with_ci(lambda ix: np.array([b[ix].mean(), (b & long_)[ix].sum() / long_[ix].sum(), long_[ix][b[ix]].mean() if b[ix].any() else np.nan, (mid & b)[ix].sum() / (wait & b)[ix].sum() if (wait & b)[ix].any() else np.nan]))
    bands[name] = {'accounts': int(pd.Series(g[b]).nunique()), 'listings': int(b.sum()), 'few_accounts': bool(pd.Series(g[b]).nunique() < 30), 'share_of_listings': q[0], 'share_of_long_stayers': q[1], 'long_stay_rate': q[2], 'adopted_by_day_90_if_waiting_at_day_30': q[3]}
res['by_listings_per_account'] = bands
res['by_listings_per_account_note'] = 'few_accounts marks a band with fewer than 30 accounts: its intervals come from resampling a handful of accounts and are rough.'
thr = {}
for k in (2, 5, 10):
    b = rc >= k; thr[f'{k}_or_more'] = {'listings': int(b.sum()), 'waiting_at_day_30': int((b & wait).sum()), **with_ci(lambda ix: (mid & b)[ix].sum() / (wait & b)[ix].sum())[0]}
res['repeat_listers_by_threshold'] = {'what': 'adopted by day 90 among those waiting at day 30, accounts with at least this many listings', **thr,
                                      'correction': 'An earlier draft gave 62.7% for repeat listers. That is close to the 10-or-more figure; for all repeat listers (2 or more) use the 2_or_more figure.'}
res['cannot_be_derived'] = ['whether a one-time lister listed again later or in the test table: the count is over this table only',
                            'whether they are private owners or small shelters',
                            'whether some of their long-stayers were rehomed without the listing being closed (a stale listing looks like a long stay)',
                            'anything between day 90 and day 100, anything after day 100, real days']
res['note'] = ('WHAT IT IS: a description of 14,993 PetFinder.my listings split by whether the account listed once or more than once in this table, with rescuer-bootstrap intervals, '
               'and the same differences with the animal\'s traits held fixed. WHAT IT IS NOT: not an effect of being a one-time lister and not evidence that any help for them shortens a wait. '
               'Observational; "one-time" is defined inside this table; stale listings cannot be told from long stays.')
res['keys'] = {'pct/se/ci95': 'percent (differences: points), rescuer-bootstrap standard error, 95% percentile interval', 'share_of_*': 'one_time + repeat = 100',
               'difference': 'one_time minus repeat', 'adjusted': 'the same difference with the animal held fixed (average marginal effect)'}
json.dump(res, open(OUT, 'w'), indent=1); print('wrote', OUT, '%d s' % (time.time() - t0))
for k, q in thr.items(): print(k, q['pct'], q['ci95'])
for k, q in bands.items(): print(k, q['listings'], q['long_stay_rate']['pct'], q['adopted_by_day_90_if_waiting_at_day_30']['pct'])
