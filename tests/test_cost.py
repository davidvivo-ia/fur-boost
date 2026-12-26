"""
The cost model, checked with a calculator: docs/model/funnel.json against plain arithmetic and against a fresh run of train/funnel.py.

    python3 tests/test_cost.py            (no browser and no site needed; an address on the command line is accepted and ignored)

What it holds the model to
- The headline is gifts only: 1,000 users x share who give x mean gift, less the fee. The matching pool is in no total.
- Low, expected and high are 0.3%, 1.3% and 1.6%, and the low case is called an assumption.
- Fees by rail: FPX RM 1, DuitNow QR / Touch 'n Go 0.5% with the small-merchant rebate, card 3% + RM 1.
- "Share reaching shelters" is computed on gifts.
- Refunds, failed later charges and labour are explicit inputs, each marked as an assumption.
- Hosting: RM 0 up to the ceiling worked out from the measured sizes; the 100,000 and 1,000,000 rows.
- Every rate in the "Assumptions and sources" list is either a published figure with the day it was read, a measurement, or an assumption.
- A fresh run of train/funnel.py (fixed seed) writes the same file, and its simulated mean agrees with the arithmetic.

Prints "ok name" or "FAIL name" for every check and exits non-zero when one fails.
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from common import finish

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / 'docs' / 'model'
results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok or not detail else f'  [{str(detail)[:400]}]'}")


def close(a, b, tolerance=0.006):
    """Equal to the two decimals the file stores."""
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(close(x, y, tolerance) for x, y in zip(a, b))
    return abs(a - b) <= tolerance


f = json.loads((MODEL / 'funnel.json').read_text())
USERS = f['users']

# 1. The headline: gifts only.
mean_gift = sum(b * p for b, p in zip(f['gift_buttons_rm'], f['gift_mix']))
shares = f['conversion_pct']
donors = [USERS * s / 100 for s in shares]
gifts = [d * mean_gift for d in donors]
check('cases: the share who give is 0.3% (low), 1.3% (expected) and 1.6% (high)', shares == [0.3, 1.3, 1.6] and [c['share_pct'] for c in f['cases']] == shares
      and [c['name'] for c in f['cases']] == ['Low', 'Expected', 'High'], shares)
check('cases: the low case is an assumption with no source; expected and high name M+R Benchmarks 2026, their address and the day they were read',
      f['cases'][0]['kind'] == 'assumption' and f['cases'][0]['url'] is None and f['cases'][0]['read'] is None
      and all(c['kind'] == 'source' and 'M+R Benchmarks 2026' in c['source'] and c['url'].startswith('https://mrbenchmarks.com/') and c['read'] == f['sources_read'] for c in f['cases'][1:])
      and 'Animal Welfare' in f['cases'][1]['source'] and 'all sectors' in f['cases'][2]['source'])
check('gift: the mean gift is RM 20, from the three buttons and their mix', close(mean_gift, 20) and close(f['mean_gift_rm'], mean_gift) and close(sum(f['gift_mix']), 1), mean_gift)
check('headline: donors and gifts are users x share x mean gift', close(f['donors'], donors) and close(f['gifts_rm'], gifts), [f['donors'], f['gifts_rm']])
check('headline: what reaches shelters is gifts less RM 1 per FPX gift: RM 57, 247 and 304',
      close(f['fees_rm'], donors) and close(f['net_to_shelters_rm'], [g - d for g, d in zip(gifts, donors)]) and f['net_to_shelters_rm'] == [57.0, 247.0, 304.0], f['net_to_shelters_rm'])
check('headline: the matching pool is in no total',
      all(close(n + fee, g) for n, fee, g in zip(f['net_to_shelters_rm'], f['fees_rm'], f['gifts_rm']))
      and all(close(c['net_to_shelters_rm'] + c['fees_rm'], c['gifts_rm']) for c in f['cases'])
      and all(close([n + fee for n, fee in zip(r['net_to_shelters_rm'], r['fees_rm'])], gifts) for r in f['rails'].values()))
check('share reaching shelters: computed on gifts, 95% by FPX in every case',
      close(f['share_reaching_shelters_pct'], [100 * n / g for n, g in zip(f['net_to_shelters_rm'], gifts)]) and f['share_reaching_shelters_pct'] == [95.0, 95.0, 95.0]
      and close(f['fee_share_pct'], [5, 5, 5]), f['share_reaching_shelters_pct'])

# 2. Fees by rail.
rails = {**f['rails'], 'card': f['pledge']}
check('rails: FPX is RM 1 per gift, QR 0.5% of the gift, card 3% + RM 1, and a partner paying the fees leaves nothing to pay',
      [(r['flat_rm'], r['pct']) for r in (rails['fpx'], rails['qr'], rails['card'], rails['covered'])] == [(1, 0), (0, 0.5), (1, 3), (0, 0)])
for name, rail in rails.items():
    fees = [rail['flat_rm'] * d + rail['pct'] / 100 * g for d, g in zip(donors, gifts)]
    check(f'rails ({name}): fees, what reaches shelters and its share of gifts follow from the fee',
          close(rail['fees_rm'], fees) and close(rail['net_to_shelters_rm'], [g - x for g, x in zip(gifts, fees)])
          and close(rail['share_reaching_shelters_pct'], [100 * (g - x) / g for g, x in zip(gifts, fees)]), rail['net_to_shelters_rm'])
check('rails: by card RM 239.20 of RM 260 reaches shelters (92%), by QR RM 258.70 (99.5%)',
      rails['card']['net_to_shelters_rm'][1] == 239.2 and rails['card']['share_reaching_shelters_pct'][1] == 92.0
      and rails['qr']['net_to_shelters_rm'][1] == 258.7 and rails['qr']['share_reaching_shelters_pct'][1] == 99.5)
check('rails (qr): the small-merchant rebate gives the fee back, and every case is far below its threshold',
      rails['qr']['rebate_under_rm_per_month'] == 4000 and max(gifts) < 4000 and close(rails['qr']['net_with_rebate_rm'], gifts)
      and rails['qr']['share_reaching_shelters_with_rebate_pct'] == [100.0] * 3 and '1 Jan 2027' in rails['qr']['source'])
check('rails: every published fee names its source, its address and the day it was read; the partner-paid rail is an assumption',
      all(r['kind'] == 'source' and r['url'].startswith('https://') and r['read'] == f['sources_read'] for r in (rails['fpx'], rails['qr'], rails['card']))
      and rails['covered']['kind'] == 'assumption' and rails['covered']['url'] is None)
check('rails: only the card can be charged later, and the rule that FPX cannot is sourced',
      [name for name, r in rails.items() if r['charge_later']] == ['card'] and f['pledge']['rule']['kind'] == 'source' and f['pledge']['rule']['url'].startswith('https://')
      and 'authorise each payment' in f['pledge']['rule']['source'] and len(f['pledge']['rails_that_can_charge_later']) == 2)

# 3. Costs that are not a fee.
p = f['pledge']
arrives = (1 - p['failed_charge_pct'] / 100) * (p['pledge_rm'] - (1 + 0.03 * p['pledge_rm']))
check('pledge: with the assumed share of failed charges, RM 16.56 of a RM 20 pledge arrives',
      close(p['fee_rm'], 1 + 0.03 * p['pledge_rm']) and close(p['expected_to_arrive_rm'], arrives) and p['expected_to_arrive_rm'] == 16.56
      and close(p['share_of_pledge_arriving_pct'], 100 * arrives / p['pledge_rm']) and f['leakage']['failed_later_charge_pct'] == p['failed_charge_pct'], p['expected_to_arrive_rm'])
leak = f['leakage']
check('refunds: the refunded gifts go back and the fee stays lost; the share reaching shelters after refunds is computed on gifts',
      leak['kind'] == 'assumption' and close(leak['refunds_rm'], [g * leak['refund_pct'] / 100 for g in gifts])
      and close(leak['net_after_refunds_rm'], [n - r for n, r in zip(f['net_to_shelters_rm'], leak['refunds_rm'])])
      and close(leak['share_reaching_shelters_after_refunds_pct'], [100 * n / g for n, g in zip(leak['net_after_refunds_rm'], gifts)]), leak)
lab = f['labour']
moderation = USERS * lab['verified_users_pct'] / 100 * lab['minutes_per_confirmation'] / 60
support = donors[1] * lab['support_queries_per_gift'] * lab['minutes_per_query'] / 60
check('labour: hours of confirming actions and answering donors, and their price if they were paid, are explicit and marked as an assumption',
      lab['kind'] == 'assumption' and lab['paid_today'] is False and close(lab['moderation_hours'], moderation) and close(lab['support_hours'], support) and close(lab['hours'], moderation + support)
      and close(lab['cost_if_paid_rm'], (moderation + support) * lab['rm_per_hour_if_paid'], 0.01) and close(lab['hours_if_sampled'], moderation / lab['sampled_one_in'] + support), lab)

# 4. The matching pool: hypothetical and apart.
pool = f['matching_pool_hypothetical']
check('pool: hypothetical, outside the headline, capped for the whole site, with what it is worth per 1,000 users at 100,000 and what it would cost uncapped',
      pool['hypothetical'] is True and pool['in_headline'] is False and pool['kind'] == 'assumption'
      and close(pool['pool_rm'], [min(pool['cap_rm_per_month'], USERS * v / 100 * pool['rm_per_verified_action']) for v in pool['verified_users_pct']])
      and close(pool['per_1000_users_at_100k_rm'], pool['cap_rm_per_month'] / 100)
      and close(pool['sponsor_cost_uncapped_rm']['100000'], 100000 * pool['verified_users_pct'][1] / 100 * pool['rm_per_verified_action']) and f['match_rm'] == pool['pool_rm'], pool)

# 5. Hosting.
h = f['hosting']
per_user = h['shell_mb'] + h['photo_share'] * h['photo_mb']
check('hosting: RM 0 up to the ceiling, which is the soft limit over the data one user takes: about 33,000 monthly users when one in ten uses photos',
      h['cost_rm_up_to_ceiling'] == 0 and f['running_cost_rm'] == 0 and h['ceiling_users'] == int(h['pages_soft_limit_gb'] * 1000 / per_user)
      and h['ceiling_users_rounded'] == 33000 and h['photo_share'] == 0.1 and h['pages_soft_limit_gb'] == 100
      and h['ceiling_users_no_photos'] == int(100000 / h['shell_mb']) and h['ceiling_users_all_photos'] == int(100000 / (h['shell_mb'] + h['photo_mb'])), h['ceiling_users'])
check('hosting: the note says GitHub Pages is not meant for sites handling transactions and where a real payment runs, with the source and its date',
      'not intended for sites facilitating commercial transactions' in h['pages_source'] and h['pages_url'].startswith('https://docs.github.com/') and h['read'] == f['sources_read']
      and 'paid at the payment provider' in h['payments'] and 'never on this page' in h['payments'])
check('hosting: the 1,000, 100,000 and 1,000,000 rows follow from the measured sizes; past the limit GitHub Pages has no price and the paid CDN is an assumed rate',
      [s['users'] for s in h['scales']] == [1000, 100000, 1000000] and all(close(s['gb_per_month'], s['users'] * per_user / 1000, 0.01) for s in h['scales'])
      and [s['within_github_pages'] for s in h['scales']] == [True, False, False] and [s['github_pages_rm'] for s in h['scales']] == [0, None, None]
      and all(close(s['paid_cdn_assumed_rm'], s['gb_per_month'] * h['cdn_rm_per_gb_assumed'], 0.01) for s in h['scales'])
      and all(close(s['net_expected_rm'], s['users'] / USERS * f['net_to_shelters_rm'][1]) for s in h['scales']), h['scales'])

# 6. Unit economics.
u = f['unit_economics']
boosts = [n / u['boost_price_rm'] for n in f['net_to_shelters_rm']]
fee_per_boost = u['boost_price_rm'] / 0.95 - u['boost_price_rm']
check('unit economics: boosts per 1,000 users are what reaches shelters over the price of a boost',
      close(u['boosts_per_1000_users'], boosts) and f['boosts_funded'] == u['boosts_per_1000_users'], u['boosts_per_1000_users'])
check('unit economics: the cost per boost is the fee on the gifts one boost takes, plus the labour if it were paid',
      close(u['gifts_needed_per_boost_rm'], u['boost_price_rm'] + fee_per_boost) and close(u['cost_per_boost_rm']['payment_fee'], fee_per_boost) and u['cost_per_boost_rm']['hosting'] == 0
      and close(u['cost_per_boost_rm']['labour_if_paid'], (moderation + support) * lab['rm_per_hour_if_paid'] / boosts[1], 0.01)
      and close(u['cost_per_boost_rm']['total_labour_paid'], u['cost_per_boost_rm']['payment_fee'] + u['cost_per_boost_rm']['labour_if_paid'], 0.011), u['cost_per_boost_rm'])
even = u['break_even']
check('unit economics: break-even is the assumed upkeep over what one user sends to shelters',
      even['kind'] == 'assumption' and even['users'] == [math.ceil(even['upkeep_rm_per_month'] / (n / USERS)) for n in f['net_to_shelters_rm']]
      and even['users_if_labour_paid_expected'] > even['users'][1], even)

# 7. Every rate is labelled.
rates = f['assumptions']
check('sources: every rate is a published figure, a measurement or an assumption',
      len(rates) >= 20 and all(a['kind'] in ('source', 'measured', 'assumption') and a['what'] and a['value'] and a['source'] for a in rates))
check('sources: a published figure or a measurement carries the day it was read, and an assumption carries none',
      all((a['read'] == f['sources_read']) if a['kind'] != 'assumption' else a['read'] is None for a in rates), [a['what'] for a in rates if (a['kind'] == 'assumption') != (a['read'] is None)])
needed = ['low case', 'Mean gift', 'Later charges that fail', 'Gifts refunded', 'verified Paw Quest action', 'confirm one action', 'Donor questions', 'hour of labour', 'Price of one boost',
          'upkeep', 'matching pool', 'photo picker', 'paid CDN']
missing = [n for n in needed if not any(n in a['what'] and a['kind'] == 'assumption' for a in rates)]
check('sources: each input that nobody measured or published is listed as an assumption', not missing, missing)

# 8. A fresh run writes the same file, and the simulated months agree with the arithmetic.
with tempfile.TemporaryDirectory() as folder:
    out = Path(folder) / 'funnel.json'
    run = subprocess.run([sys.executable, str(ROOT / 'train' / 'funnel.py'), str(MODEL / 'impact.json'), str(out)], capture_output=True, text=True)
    fresh = json.loads(out.read_text()) if run.returncode == 0 and out.exists() else None
why = run.stderr[-300:]
if 'No module named' in run.stderr:   # the one module train/funnel.py needs; .github/workflows/test.yml installs it
    why = 'train/funnel.py needs numpy: pip install numpy==2.5.3 (the version in requirements.txt). ' + run.stderr.strip().splitlines()[-1]
check('reproducible: train/funnel.py runs', fresh is not None, why)
check('reproducible: a fresh run with the fixed seed writes exactly docs/model/funnel.json', fresh == f,
      [k for k in f if fresh is None or fresh.get(k) != f[k]])
check('simulation: the mean of the simulated months is within 1% of the arithmetic in every case, and the months spread around it',
      f['seed'] == 11 and f['months_simulated'] == 20000
      and all(abs(c['simulated_month_rm']['mean'] - c['net_to_shelters_rm']) <= 0.01 * c['net_to_shelters_rm'] and c['simulated_month_rm']['p5'] < c['net_to_shelters_rm'] < c['simulated_month_rm']['p95'] for c in f['cases']),
      [c['simulated_month_rm'] for c in f['cases']])

finish(results)
