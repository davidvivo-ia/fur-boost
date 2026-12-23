"""Funds raised per 1,000 monthly active users: a Monte Carlo over stated assumptions.

Nothing here is measured on Fur Boost (it has no users yet). Each input is a range
taken from a public benchmark or a stated assumption, so the output is a range too.

Inputs
- Donor conversion: M+R Benchmarks reports 1.6% of nonprofit website visitors donate.
  We draw from a Beta with that mean and a 90% interval of roughly 0.7% to 2.8%.
- Gift size: the three buttons in the app (RM 10 / 20 / 50) with shares 45/40/15%.
- Payment fee: RM 1 per FPX transaction (toyyibPay public price list), paid by the shelter. This is the headline rail
  because it is the dearest. Two cheaper rails are reported beside it, on the same simulated months: a QR payment at 0.5%
  of the gift (the merchant rate Touch 'n Go eWallet announced from 1 January 2027; approved NGOs are waived, and the large
  banks waive DuitNow QR for micro and small merchants), and a partner brand that pays the fees so every ringgit arrives.
- Matching pool: a corporate sponsor pays RM 2 per verified Paw Quest action,
  5-15% of users complete one verified action a month, pool capped at RM 300.
- Running cost: static hosting and in-browser inference, RM 0.
"""
import json, sys
import numpy as np

rng = np.random.default_rng(11)
N, USERS, FEE, MATCH, POOL_CAP, BOOST = 20000, 1000, 1.0, 2.0, 300.0, 60.0


def main(impact_path, out):
    conv = rng.beta(5.5, 338, N)                               # mean 1.6%
    donors = rng.binomial(USERS, conv)
    gifts = np.array([rng.choice([10, 20, 50], d, p=[.45, .40, .15]).sum() for d in donors])
    fees = donors * FEE
    verified = rng.binomial(USERS, rng.uniform(0.05, 0.15, N))
    match = np.minimum(POOL_CAP, verified * MATCH)
    net = gifts - fees + match
    q = lambda v: [float(np.percentile(v, p)) for p in (5, 50, 95)]
    imp = json.load(open(impact_path))
    reach, frac = imp['within']['20']
    lift = reach / frac                                        # long-stayers reached vs random, same money
    boosts = net / BOOST
    res = {
        'users': USERS, 'conversion_pct': q(100 * conv), 'donors': q(donors), 'gifts_rm': q(gifts), 'fees_rm': q(fees),
        'match_rm': q(match), 'net_to_shelters_rm': q(net), 'fee_share_pct': q(100 * fees / np.maximum(gifts, 1)),
        'boosts_funded': q(boosts), 'lift_vs_random_at_20pct': lift, 'running_cost_rm': 0,
        'rails': {name: {'fees_rm': q(f), 'net_to_shelters_rm': q(gifts - f + match), 'fee_share_pct': q(100 * f / np.maximum(gifts, 1))}
                  for name, f in (('fpx', fees), ('qr', 0.005 * gifts), ('covered', 0 * gifts))},
        'partner_cost_to_cover_fees_rm': {'fpx': q(fees), 'qr': q(0.005 * gifts)},
        'long_stayers_reached': {'random': q(boosts * imp['within_base_rate']), 'fur_boost': q(boosts * imp['within_base_rate'] * lift)},
    }
    json.dump(res, open(out, 'w'), indent=1)
    for k, v in res.items():
        print(f'{k:30s}', [round(x, 1) for x in v] if isinstance(v, list) else v)


if __name__ == '__main__':
    main(*(sys.argv[1:] or ['docs/model/impact.json', 'docs/model/funnel.json']))
