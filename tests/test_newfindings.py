"""
The three later findings, as the site serves them: timing.json (boost at listing or at day 30), onetime.json (accounts with a
single listing) and pilot.json (sample sizes for a real test). No browser: the files are read over HTTP and checked against
themselves.

    NO_PROXY=localhost python3 tests/test_newfindings.py http://localhost:8765/

Checked: every key the site and the writeup quote is there; parts sum to their whole; every interval contains its estimate
and has a positive width where one is expected; the figures that must agree across the three files do; each file says what
it is and is not. Every expected value is worked out from the files, so a rerun of train/timing.py, train/onetime.py or
train/pilot_design.py needs no new test.

Prints "ok name" or "FAIL name" for every check and exits non-zero when one fails.
"""
import json
import sys
import urllib.request

from common import finish

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8765/'
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok or not detail else f'  [{str(detail)[:400]}]'}")


def load(name):
    try:
        with urllib.request.urlopen(f'{URL}model/{name}.json') as response:
            text = response.read().decode()
        check(f'{name}.json is strict JSON (no NaN or Infinity, which a browser refuses)', 'NaN' not in text and 'Infinity' not in text)
        return json.loads(text)
    except Exception as error:   # a missing file fails its checks, it does not crash the run
        check(f'{name}.json is served and is JSON', False, error)
        return None


def estimates(node, path=''):
    """Every {'pct', 'se', 'ci95'} in a file, with its path."""
    if isinstance(node, dict):
        if 'ci95' in node and ('pct' in node or 'value' in node):
            yield path, node
        for key, value in node.items():
            yield from estimates(value, f'{path}.{key}' if path else key)


def intervals_hold(name, data):
    bad = [path for path, e in estimates(data) if not e['ci95'][0] <= e.get('pct', e.get('value')) <= e['ci95'][1]]
    found = len(list(estimates(data)))
    check(f'{name}: every interval contains its estimate ({found} of them)', found and not bad, bad)
    bad = [path for path, e in estimates(data) if 'se' in e and e['se'] < 0]
    check(f'{name}: no negative standard error', not bad, bad)


def says_what_it_is(name, data):
    note = data.get('note', '')
    check(f'{name}: the note says what it is and what it is not', 'WHAT IT IS:' in note and 'WHAT IT IS NOT:' in note, note[:120])
    check(f'{name}: the note does not claim an effect', all(w not in note.lower() for w in ('causes', 'proves', 'leads to', 'results in')), note)


near = lambda a, b, tol=0.02: abs(a - b) <= tol

# ------------------------------------------------------------------ timing.json
t = load('timing')
if t:
    check('timing: top-level keys', all(k in t for k in ('listings', 'rescuers', 'long_stayers', 'classes', 'still_waiting_at_day_30', 'score', 'budgets', 'decomposition_at_20',
                                                         'refit_on_waiting_stock_at_20', 'inside_shelters_10_plus_at_20', 'cost_of_waiting', 'note', 'keys')), list(t))
    intervals_hold('timing', t); says_what_it_is('timing', t)
    c = t['classes']; w = t['still_waiting_at_day_30']
    check('timing: the five classes sum to the listings', sum(c.values()) == t['listings'], c)
    check('timing: long-stayers are class 4', c['4'] == t['long_stayers'])
    check('timing: still waiting at day 30 is classes 3 and 4', w['listings'] == c['3'] + c['4'] and near(w['share_of_listings_pct'], 100 * w['listings'] / t['listings']), w)
    check('timing: the waiting split sums to 100', near(w['of_them_long_stayers_pct'] + w['of_them_adopted_day_31_to_90_pct'], 100) and near(w['of_them_long_stayers_pct'], 100 * c['4'] / w['listings']), w)
    check('timing: the score has no rescuer input', not [i for i in t['score']['inputs'] if 'rescuer' in i.lower()], t['score']['inputs'])
    check('timing: budgets 10, 20 and 30', sorted(t['budgets']) == ['10', '20', '30'], list(t['budgets']))
    names = ('reach_at_listing', 'reach_at_day_30', 'gap', 'precision_at_listing', 'precision_at_day_30', 'random_pick_at_listing', 'random_pick_at_day_30', 'share_of_listings_boosted_at_day_30')
    for b, v in t['budgets'].items():
        check(f'timing {b}%: keys', all(k in v for k in names), list(v))
        check(f'timing {b}%: gap = day 30 minus listing', near(v['gap']['pct'], v['reach_at_day_30']['pct'] - v['reach_at_listing']['pct']), v['gap'])
        check(f'timing {b}%: same number of boosts in both arms', near(v['share_of_listings_boosted_at_day_30']['pct'], float(b), 0.05) or float(b) > w['share_of_listings_pct'], v['share_of_listings_boosted_at_day_30'])
        check(f'timing {b}%: a random pick at listing reaches the budget', near(v['random_pick_at_listing']['pct'], float(b), 0.05))
        expected = min(float(b), w['share_of_listings_pct']) * t['listings'] / 100 * w['of_them_long_stayers_pct'] / 100 / t['long_stayers'] * 100
        check(f'timing {b}%: a random pick at day 30 is budget x rate among the waiting / long-stayers', near(v['random_pick_at_day_30']['pct'], expected, 0.1), (v['random_pick_at_day_30']['pct'], expected))
        boosts = round(float(b) / 100 * t['listings'])
        check(f'timing {b}%: reach and precision count the same animals', near(v['reach_at_listing']['pct'] * t['long_stayers'], v['precision_at_listing']['pct'] * boosts, 60)
              and near(v['reach_at_day_30']['pct'] * t['long_stayers'], v['precision_at_day_30']['pct'] * min(boosts, w['listings']), 60))
        check(f'timing {b}%: the gap interval excludes zero or the file does not call it a gain', v['gap']['ci95'][0] > 0 or v['gap']['ci95'][1] < 0 or 'gain' not in t['note'])
        check(f'timing {b}%: reach between 0 and 100', all(0 <= v[k]['pct'] <= 100 for k in names if k != 'gap'))
    m = t['budgets']['20']; dec = t['decomposition_at_20']
    check('timing: decomposition agrees with the 20% row', near(dec['gap_with_the_score_pct'], m['gap']['pct']) and near(dec['gap_with_a_random_pick_pct'], m['random_pick_at_day_30']['pct'] - m['random_pick_at_listing']['pct'])
          and near(dec['score_over_random_at_listing_pct'], m['reach_at_listing']['pct'] - m['random_pick_at_listing']['pct']) and near(dec['score_over_random_at_day_30_pct'], m['reach_at_day_30']['pct'] - m['random_pick_at_day_30']['pct']), dec)
    check('timing: the four parts of the decomposition close', near(dec['gap_with_the_score_pct'], dec['gap_with_a_random_pick_pct'] + dec['score_over_random_at_day_30_pct'] - dec['score_over_random_at_listing_pct'], 0.05), dec)
    s = t['inside_shelters_10_plus_at_20']
    check('timing: inside shelters, keys and gap', all(k in s for k in ('shelters', 'listings', 'long_stayers', 'reach_at_listing', 'reach_at_day_30', 'gap'))
          and near(s['gap']['pct'], s['reach_at_day_30']['pct'] - s['reach_at_listing']['pct']), list(s))
    check('timing: inside shelters, never more boosts at day 30 than at listing', s['boosts_at_day_30'] <= s['boosts_at_listing'], (s['boosts_at_day_30'], s['boosts_at_listing']))
    check('timing: inside shelters, share of all long-stayers', near(s['share_of_all_long_stayers_pct'], 100 * s['long_stayers'] / t['long_stayers']))
    r = t['refit_on_waiting_stock_at_20']
    check('timing: the refit row is a gap against the same listing arm', near(r['gap']['pct'], r['reach_at_day_30']['pct'] - m['reach_at_listing']['pct']), r)
    cost = t['cost_of_waiting']; days = cost['days_in_care_still_ahead_at_day_30_pct_of_first_100_days']
    check('timing: the cost of waiting is stated (30 days, days still ahead with bounds)', cost['delay_days'] == 30 and min(days.values()) <= days['midpoint'] <= max(days.values()) and len(cost['note']) > 40, cost)
    check('timing: the note names the mechanical part', 'mechanical' in t['note'])

# ------------------------------------------------------------------ onetime.json
o = load('onetime')
if o:
    check('onetime: top-level keys', all(k in o for k in ('listings', 'rescuers', 'definition', 'counts', 'share_of_listings', 'share_of_long_stayers', 'long_stay_rate', 'adopted_by_day_90_if_waiting_at_day_30',
                                                          'adjusted', 'by_listings_per_account', 'repeat_listers_by_threshold', 'cannot_be_derived', 'note', 'keys')), list(o))
    intervals_hold('onetime', o); says_what_it_is('onetime', o)
    check('onetime: labelled observational', 'observational' in o['note'].lower())
    a, b = o['counts']['one_time'], o['counts']['repeat']
    check('onetime: listings and accounts of the two groups sum to the table', a['listings'] + b['listings'] == o['listings'] and a['accounts'] + b['accounts'] == o['rescuers'], (a, b))
    check('onetime: one account, one listing', a['accounts'] == a['listings'])
    for key in ('share_of_listings', 'share_of_long_stayers', 'share_of_waiting_at_day_30'):
        check(f'onetime: {key} sums to 100', near(o[key]['one_time']['pct'] + o[key]['repeat']['pct'], 100), o[key])
    check('onetime: shares agree with the counts', near(o['share_of_listings']['one_time']['pct'], 100 * a['listings'] / o['listings'])
          and near(o['share_of_long_stayers']['one_time']['pct'], 100 * a['long_stayers'] / (a['long_stayers'] + b['long_stayers'])))
    for group, cnt in (('one_time', a), ('repeat', b)):
        check(f'onetime: {group} rates agree with the counts', near(o['long_stay_rate'][group]['pct'], 100 * cnt['long_stayers'] / cnt['listings'])
              and near(o['adopted_by_day_90_if_waiting_at_day_30'][group]['pct'], 100 * cnt['adopted_day_31_to_90'] / cnt['waiting_at_day_30']))
        check(f'onetime: {group} waiting at day 30 = long-stayers + adopted day 31 to 90', cnt['waiting_at_day_30'] == cnt['long_stayers'] + cnt['adopted_day_31_to_90'], cnt)
    for key in ('long_stay_rate', 'adopted_by_day_90_if_waiting_at_day_30'):
        check(f'onetime: {key} difference is one-time minus repeat', near(o[key]['difference']['pct'], o[key]['one_time']['pct'] - o[key]['repeat']['pct']), o[key])
    adj = o['adjusted']
    check('onetime: adjusted differences are there, with the same sign as the raw ones', adj['adopted_by_day_90_if_waiting_at_day_30_difference']['pct'] * o['adopted_by_day_90_if_waiting_at_day_30']['difference']['pct'] > 0
          and adj['long_stay_rate_difference']['pct'] * o['long_stay_rate']['difference']['pct'] > 0 and 'causal' in adj['note'], adj)
    bands = o['by_listings_per_account']
    check('onetime: the bands cover every listing and account', sum(v['listings'] for v in bands.values()) == o['listings'] and sum(v['accounts'] for v in bands.values()) == o['rescuers'])
    check('onetime: the bands\' shares sum to 100', near(sum(v['share_of_listings']['pct'] for v in bands.values()), 100, 0.05) and near(sum(v['share_of_long_stayers']['pct'] for v in bands.values()), 100, 0.05))
    check('onetime: the band of one listing is the one-time group', bands['1']['listings'] == a['listings'] and near(bands['1']['long_stay_rate']['pct'], o['long_stay_rate']['one_time']['pct']))
    thr = o['repeat_listers_by_threshold']
    check('onetime: "2 or more" is the repeat group (the corrected figure)', thr['2_or_more']['listings'] == b['listings'] and near(thr['2_or_more']['pct'], o['adopted_by_day_90_if_waiting_at_day_30']['repeat']['pct']), thr['2_or_more'])
    check('onetime: thresholds nest', thr['2_or_more']['listings'] >= thr['5_or_more']['listings'] >= thr['10_or_more']['listings'])
    check('onetime: says what cannot be derived', len(o['cannot_be_derived']) >= 3)

# ------------------------------------------------------------------ pilot.json
p = load('pilot')
if p:
    check('pilot: top-level keys', all(k in p for k in ('alpha_two_sided', 'power', 'effects_points', 'populations', 'cover_test_check', 'weeks', 'note', 'keys')), list(p))
    intervals_hold('pilot', p); says_what_it_is('pilot', p)
    check('pilot: 80% power, two-sided 5%, effects of 2, 5 and 10 points', p['power'] == 0.8 and p['alpha_two_sided'] == 0.05 and p['effects_points'] == [2, 5, 10], (p['power'], p['alpha_two_sided'], p['effects_points']))
    check('pilot: weeks are not invented', p['weeks']['value'] is None and 'no listing date' in p['weeks']['why'], p['weeks'])
    check('pilot: both populations', sorted(p['populations']) == ['new_listings', 'waiting_at_day_30'], list(p['populations']))
    for name, q in p['populations'].items():
        de = q['design_effect']; size = q['cluster_size']; icc = q['icc_by_rescuer']['value']
        check(f'pilot {name}: ICC between 0 and 1', 0 < icc < 1, icc)
        check(f'pilot {name}: design effect = 1 + (m - 1) x ICC', near(de['formula'], 1 + (size['seen_by_a_random_listing'] - 1) * icc, 0.05 * de['formula']), de)
        check(f'pilot {name}: the simulated design effect lies inside the formula\'s interval', de['ci95'][0] <= de['simulated'] <= de['ci95'][1], de)
        check(f'pilot {name}: mean cluster size = listings / rescuers', near(size['mean'], q['listings'] / q['rescuers'], 0.01), size)
        sizes = [q['effects'][str(e)] for e in (2, 5, 10)]
        check(f'pilot {name}: a smaller effect needs more listings', sizes[0]['listing_level']['per_arm'] > sizes[1]['listing_level']['per_arm'] > sizes[2]['listing_level']['per_arm'])
        for e, v in zip((2, 5, 10), sizes):
            L, R = v['listing_level'], v['rescuer_level']
            check(f'pilot {name} {e} points: rates are the base rate and the base rate moved by the effect', near(v['from_pct'], q['base_rate_pct']) and near(abs(v['to_pct'] - v['from_pct']), e), v)
            check(f'pilot {name} {e} points: total = 2 x per arm', L['total'] == 2 * L['per_arm'] and R['total'] == 2 * R['per_arm'])
            check(f'pilot {name} {e} points: rescuer level = listing level x design effect', near(R['per_arm'], L['per_arm'] * de['formula'], 0.01 * R['per_arm'] + 25)
                  and near(R['per_arm_simulated_design_effect'], L['per_arm'] * de['simulated'], 0.01 * R['per_arm_simulated_design_effect'] + 25), (L, R))
            check(f'pilot {name} {e} points: blocked lower bound below the plain size', L['blocked_lower_bound_per_arm'] < L['per_arm'] and near(L['blocked_lower_bound_per_arm'], L['per_arm'] * (1 - icc), 0.01 * L['per_arm'] + 2))
            check(f'pilot {name} {e} points: share of this table and no weeks', near(L['listings_needed_as_share_of_this_table'], L['total'] / q['listings'], 0.01) and L['weeks'] is None and R['weeks'] is None)
    cc = p['cover_test_check']
    check('pilot: the 1.7-point cover test is about 11,000 per half only with listings randomised', 10000 < cc['listing_level_per_arm'] < 12000 and min(cc['rescuer_level_per_arm']) > 5 * cc['listing_level_per_arm'], cc)

# ------------------------------------------------------------------ the three files against each other
if t and o and p:
    check('across files: same table', t['listings'] == o['listings'] == p['listings_in_table'] and t['rescuers'] == o['rescuers'] == p['rescuers_in_table'], (t['listings'], o['listings'], p['listings_in_table']))
    check('across files: long-stayers', t['long_stayers'] == o['counts']['one_time']['long_stayers'] + o['counts']['repeat']['long_stayers'])
    check('across files: waiting at day 30', t['still_waiting_at_day_30']['listings'] == o['counts']['one_time']['waiting_at_day_30'] + o['counts']['repeat']['waiting_at_day_30'] == p['populations']['waiting_at_day_30']['listings'])
    check('across files: base rates of the pilot are the rates of the other two', near(p['populations']['new_listings']['base_rate_pct'], 100 * t['long_stayers'] / t['listings'])
          and near(p['populations']['waiting_at_day_30']['base_rate_pct'], t['still_waiting_at_day_30']['of_them_adopted_day_31_to_90_pct']))

finish(results)
