"""Sample sizes for the experiment PetFinder.my could run: randomise listings inside rescuers, or randomise whole rescuers?

Run from the data folder (under a minute):  python train/pilot_design.py docs/model/pilot.json

Two populations, each with its own outcome (AdoptionSpeed is a class: 0 same day, 1 within a week, 2 within a month,
3 within 90 days, 4 not adopted after 100 days):
  new_listings        every new listing; outcome: long stay (class 4). An effect of 2, 5 or 10 points is a FALL of the rate.
  waiting_at_day_30   listings still open at day 30 (class 3 or 4); outcome: adopted by day 90 (class 3). An effect is a RISE.
Power 80%, two-sided 5%, two equal arms, normal approximation for two proportions (pooled variance under the null).

Two designs:
  listing_level   each listing is drawn into boost or no boost, independently of its rescuer's other listings (for a rescuer
                  with several listings this is randomisation inside the rescuer). The plain two-proportion size applies.
                  "blocked_lower_bound" multiplies it by (1 - ICC): what an analysis with a term per rescuer could reach if
                  every rescuer had many listings in both arms. Most have one, so the truth lies between the two figures.
  rescuer_level   a rescuer and all its listings go to one arm. Outcomes of one rescuer resemble each other (the intraclass
                  correlation, ICC, one-way ANOVA estimator on this table), so the size is multiplied by the design effect
                  1 + (m - 1) * ICC with m = sum(size^2) / sum(size), the cluster size a random listing sits in (this is the
                  usual 1 + ((cv^2 + 1) * mean - 1) * ICC for unequal clusters). The formula is checked against the data:
                  "simulated" is the variance of the difference in means when rescuers are split at random 2,000 times,
                  over the same variance when listings are split at random (no effect added, so it is a check of the null variance).
                  The two do not agree exactly (the formula assumes one common correlation for rescuers of every size, and a few
                  rescuers here have hundreds of listings), so both sizes are given: read the rescuer-level cost as a range.

Weeks. The table has no dates (no listing date, no adoption date, no period covered), so the listing rate cannot be derived
and no number of weeks is given: "weeks" is null and "listings_needed_as_share_of_this_table" is given instead. The platform
knows its monthly volume; dividing by it is the missing step.

What it is not: not a prediction of the effect of a boost (none is measured here; 2, 5 and 10 points are inputs), and not a
full protocol. Listing-level randomisation assumes that boosting one listing does not take adopters from the same rescuer's
other listings; if it does, the rescuer-level design is the one that measures the net effect, at the price shown.
"""
import json, os, sys, time
import numpy as np, pandas as pd
from scipy.stats import norm

OUT = sys.argv[1]; t0 = time.time(); SEED = 0; SIMS = int(os.environ.get('SIMS', 2000)); BOOT = int(os.environ.get('BOOT', 1000))
ALPHA, POWER, EFFECTS = 0.05, 0.80, (2, 5, 10)
d = pd.read_csv(os.environ.get('ADOPT_CSV', 'data/adopt_train.csv')); spd = d.AdoptionSpeed.values; n_all = len(d)
za, zb = norm.ppf(1 - ALPHA / 2), norm.ppf(POWER)


def per_arm(p0, p1):
    """Listings per arm to tell p0 from p1 (two proportions, pooled variance under the null)."""
    pb = (p0 + p1) / 2
    return ((za * np.sqrt(2 * pb * (1 - pb)) + zb * np.sqrt(p0 * (1 - p0) + p1 * (1 - p1))) / (p1 - p0)) ** 2


def clusters(y, code):
    """ICC (one-way ANOVA estimator), mean cluster size, and the cluster size a random listing sits in."""
    G = code.max() + 1; m = np.bincount(code, minlength=G).astype(float); s = np.bincount(code, y, G); N = m.sum()
    msb = (m * (s / m - y.mean()) ** 2).sum() / (G - 1); msw = ((y - (s / m)[code]) ** 2).sum() / (N - G); n0 = (N - (m ** 2).sum() / N) / (G - 1)
    return (msb - msw) / (msb + (n0 - 1) * msw), m.mean(), (m ** 2).sum() / N


def simulated_design_effect(y, code, rng):
    """Variance of the difference in means with rescuers split at random, over the same with listings split at random."""
    G = code.max() + 1; N = len(y); dr = np.empty(SIMS); dl = np.empty(SIMS)
    for i in range(SIMS):
        a = rng.permutation(G)[: G // 2]; t = np.zeros(G, bool); t[a] = True; t = t[code]; dr[i] = y[t].mean() - y[~t].mean()
        t = np.zeros(N, bool); t[rng.permutation(N)[: N // 2]] = True; dl[i] = y[t].mean() - y[~t].mean()
    return float(dr.var() / dl.var())


rng = np.random.default_rng(SEED)
POP = {'new_listings': {'rows': np.ones(n_all, bool), 'y': (spd == 4) * 1.0, 'sign': -1, 'who': 'every new listing', 'outcome': 'long stay (not adopted after 100 days)',
                        'follow_up_days': 100, 'direction': 'the rate falls by the effect'},
       'waiting_at_day_30': {'rows': spd >= 3, 'y': (spd == 3) * 1.0, 'sign': +1, 'who': 'listings still open at day 30 (AdoptionSpeed 3 or 4)', 'outcome': 'adopted by day 90',
                             'follow_up_days': 60, 'direction': 'the rate rises by the effect'}}
res = {'alpha_two_sided': ALPHA, 'power': POWER, 'arms': 2, 'effects_points': list(EFFECTS), 'listings_in_table': n_all, 'rescuers_in_table': int(d.RescuerID.nunique()), 'seed': SEED, 'populations': {}}
for name, q in POP.items():
    rows = q['rows']; y = q['y'][rows]; code = pd.factorize(d.RescuerID.values[rows])[0]; G = code.max() + 1; N = len(y); p0 = float(y.mean())
    icc, mbar, mw = clusters(y, code)
    # interval for the ICC and the design effect: whole rescuers resampled
    order = np.argsort(code, kind='stable'); start = np.r_[0, np.cumsum(np.bincount(code))]; sizes = np.diff(start); bs = []
    for _ in range(BOOT):
        s = rng.integers(0, G, G); ix = np.concatenate([order[start[k]:start[k + 1]] for k in s]); i2, _, w2 = clusters(y[ix], np.repeat(np.arange(G), sizes[s])); bs.append((i2, 1 + (w2 - 1) * i2))
    bs = np.array(bs); deff = 1 + (mw - 1) * icc; sim = simulated_design_effect(y, code, rng)
    P = {'who': q['who'], 'outcome': q['outcome'], 'direction': q['direction'], 'follow_up_days': q['follow_up_days'], 'listings': int(N), 'rescuers': int(G), 'base_rate_pct': round(100 * p0, 2),
         'icc_by_rescuer': {'value': round(float(icc), 3), 'ci95': [round(float(np.percentile(bs[:, 0], 2.5)), 3), round(float(np.percentile(bs[:, 0], 97.5)), 3)]},
         'cluster_size': {'mean': round(float(mbar), 2), 'seen_by_a_random_listing': round(float(mw), 1), 'largest': int(sizes.max()), 'rescuers_with_one_listing_pct': round(100 * float((sizes == 1).mean()), 1)},
         'design_effect': {'formula': round(float(deff), 2), 'ci95': [round(float(np.percentile(bs[:, 1], 2.5)), 2), round(float(np.percentile(bs[:, 1], 97.5)), 2)], 'simulated': round(sim, 2), 'simulations': SIMS},
         'effects': {}}
    for e in EFFECTS:
        p1 = p0 + q['sign'] * e / 100; k = per_arm(p0, p1); kr = k * deff; tot = lambda v: int(np.ceil(v)) * 2
        P['effects'][str(e)] = {'from_pct': round(100 * p0, 2), 'to_pct': round(100 * p1, 2),
                                'listing_level': {'per_arm': int(np.ceil(k)), 'total': tot(k), 'blocked_lower_bound_per_arm': int(np.ceil(k * (1 - icc))), 'listings_needed_as_share_of_this_table': round(tot(k) / N, 2), 'weeks': None},
                                'rescuer_level': {'per_arm': int(np.ceil(kr)), 'total': tot(kr), 'per_arm_simulated_design_effect': int(np.ceil(k * sim)), 'rescuers_per_arm': int(np.ceil(kr / mbar)), 'listings_needed_as_share_of_this_table': round(tot(kr) / N, 2), 'weeks': None,
                                                  'times_the_listing_level_size': round(float(deff), 2)}}
        print('[%3d s] %-18s %2d points (%.1f -> %.1f): listing level %6d per arm; rescuer level %7d per arm (x%.1f; simulated x%.1f), %.1f tables' % (
            time.time() - t0, name, e, 100 * p0, 100 * p1, np.ceil(k), np.ceil(kr), deff, sim, 2 * kr / N))
    res['populations'][name] = P
res['cover_test_check'] = {'from_pct': 28.0, 'to_pct': 26.3, 'listing_level_per_arm': int(np.ceil(per_arm(0.28, 0.263))),
                           'rescuer_level_per_arm': [int(np.ceil(per_arm(0.28, 0.263) * v)) for v in sorted((res['populations']['new_listings']['design_effect']['formula'], res['populations']['new_listings']['design_effect']['simulated']))],
                           'note': 'ANALYSIS.md quotes about 11,000 listings per half for a 1.7-point fall of the long-stay rate. That holds only when listings are randomised; with a random half of RESCUERS the size is multiplied by the design effect (the two figures: simulated and formula).'}
res['weeks'] = {'value': None, 'why': 'The table has no listing date, no adoption date and no statement of the period it covers, so listings per week cannot be derived. '
                                      'listings_needed_as_share_of_this_table says how many tables of this size (for that population) the test needs; weeks = total / (the platform\'s eligible listings per week) + follow_up_days / 7.'}
res['note'] = ('WHAT IT IS: arithmetic for a two-arm test at 80% power and two-sided 5%, with the base rates, the intraclass correlation by rescuer and the cluster sizes measured on 14,993 PetFinder.my listings. '
               'The effects (2, 5, 10 points) are inputs, not findings. Listing-level sizes assume no spill-over between listings of one rescuer; rescuer-level sizes use the design effect for unequal clusters, '
               'checked by re-randomising this table. WHAT IT IS NOT: not evidence that a boost works, not a number of weeks (no dates in the data), and the cluster sizes are those of this table: '
               'a test window shorter than the period the table covers would see smaller clusters and a smaller design effect, so the rescuer-level figures are an upper guide.')
res['keys'] = {'per_arm/total': 'listings', 'blocked_lower_bound_per_arm': 'listing-level size times (1 - ICC): the floor if every rescuer had listings in both arms and the analysis had a term per rescuer',
               'design_effect.formula': '1 + (m - 1) * ICC, m = sum(size^2)/sum(size)', 'per_arm_simulated_design_effect': 'listing-level size times the simulated design effect', 'design_effect.simulated': 'variance ratio of the difference in means, rescuers split at random against listings split at random',
               'rescuers_per_arm': 'rescuer-level listings per arm divided by the mean cluster size', 'listings_needed_as_share_of_this_table': 'total / listings of that population in the table'}
json.dump(res, open(OUT, 'w'), indent=1); print('wrote', OUT, '%d s' % (time.time() - t0))
