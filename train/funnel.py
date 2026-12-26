"""The cost model: what reaches shelters per 1,000 monthly users, and what it costs to run. Writes docs/model/funnel.json.

    python3 train/funnel.py                      # reads docs/model/impact.json, writes docs/model/funnel.json

Nothing here is measured on Fur Boost: it has no users and no gift has been made. Every input below is either
  'source'      a published figure, with where and when it was read (the reads were made on 24 Dec 2026 by the cost and
                performance reviews; this script cannot re-read them),
  'measured'    a size measured on a local copy of this site, or
  'assumption'  our own guess, with no source. Each one is an explicit input a pilot would replace.

Rules of the model
- The headline is GIFTS ONLY: gifts minus the payment fee. It is plain arithmetic a calculator reproduces:
  1,000 users x share who give x mean gift - fee. A sponsor matching pool is a separate, hypothetical line and is in no total.
- Three cases for the share who give: 0.3% (low, an assumption), 1.3% (expected, M+R Benchmarks 2026, animal welfare) and
  1.6% (high, the same study across all sectors).
- "Share reaching shelters" is computed on gifts: (gifts - fees) / gifts.
- The simulation (fixed seed) only adds how much one month differs from the next: donors are a binomial draw and each gift
  is one of the three buttons. Its mean must agree with the arithmetic, which tests/test_cost.py checks.
- Failed charges, refunds, moderation and support are priced as explicit inputs. Labour is shown in hours and in ringgit.
"""
import json
import sys

import numpy as np

SEED, MONTHS, USERS = 11, 20000, 1000
READ = '24 Dec 2026'          # the day the cost and performance reviews read every source below
BOOST_RM = 60.0               # assumption: the price of one boost, the default of the Impact calculator

CASES = [   # share of monthly users who give
    dict(name='Low', share_pct=0.3, kind='assumption', source='Our own low case: no pilot has measured giving on a pet-listing site', url=None, read=None),
    dict(name='Expected', share_pct=1.3, kind='source', source='M+R Benchmarks 2026, share of website visitors who donate, Wildlife/Animal Welfare',
         url='https://mrbenchmarks.com/website-performance/', read=READ),
    dict(name='High', share_pct=1.6, kind='source', source='M+R Benchmarks 2026, share of website visitors who donate, all sectors',
         url='https://mrbenchmarks.com/website-performance/', read=READ),
]
GIFT_BUTTONS, GIFT_MIX = [10, 20, 50], [0.45, 0.40, 0.15]     # assumption: who presses which button. Mean RM 20.

# Payment rails for a gift paid now. fee = flat_rm per gift + pct of the gift.
RAILS = {
    'fpx': dict(label='FPX online banking, RM 1 per gift', flat_rm=1.0, pct=0.0, pay_now=True, charge_later=False, kind='source',
                source='toyyibPay pricing: RM 1.00 per transaction (B2C)', url='https://www.toyyibpay.com/pricing-plans/', read=READ),
    'qr': dict(label="DuitNow QR / Touch 'n Go, 0.5% of the gift", flat_rm=0.0, pct=0.5, pay_now=True, charge_later=False, kind='source',
               source="Touch 'n Go eWallet merchant rate for QR payments from 1 Jan 2027: 0.5%, rebated in full for a merchant taking RM 4,000 or less a month",
               url='https://www.lowyat.net/2026/411374/tng-ewallet-mdr-qr-payments-jan-2027/', read=READ,
               rebate_under_rm_per_month=4000,
               also='toyyibPay lists DuitNow QR through its gateway at 1.00% or RM 1.00 (https://www.toyyibpay.com/pricing-plans/): dearer than the direct rate used here'),
    'covered': dict(label='A partner brand pays the fees', flat_rm=0.0, pct=0.0, pay_now=True, charge_later=False, kind='assumption',
                    source='Hypothetical: no partner has agreed to pay fees', url=None, read=None),
}
CARD = dict(label='Card, 3% + RM 1 per gift', flat_rm=1.0, pct=3.0, pay_now=True, charge_later=True, kind='source',
            source='Stripe Malaysia pricing: 3% + MYR 1.00 per successful card charge', url='https://stripe.com/en-my/pricing', read=READ)
PLEDGE_RULE = dict(kind='source', source='FPX needs the payer to authorise each payment at their bank, so a charge made later needs a card on file or an FPX e-mandate',
                   url='https://www.xendit.co/en-my/blog/top-payment-gateways-for-subscription-businesses-in-malaysia/', read=READ)

# Costs the first version left unpriced. All assumptions, none has a source.
FAILED_LATER_CHARGE_PCT = 10.0    # of pledges charged later on a card: expired card, no funds, dispute
REFUND_PCT = 1.0                  # of gifts paid now that are refunded; the payment fee is assumed not to come back
VERIFIED_USERS_PCT = [5.0, 10.0, 15.0]   # users with one verified Paw Quest action a month: low, expected, high
MINUTES_PER_CONFIRMATION = 1.0    # shelter staff confirming one action
SAMPLED_ONE_IN = 5                # the cheaper design: confirm one action in five
SUPPORT_QUERIES_PER_GIFT = 0.05   # one donor question for every 20 gifts
MINUTES_PER_QUERY = 5.0
LABOUR_RM_PER_HOUR = 15.0         # what an hour would cost if it were paid; today it is unpaid shelter time
UPKEEP_RM_PER_MONTH = 1200.0      # fixed upkeep for the break-even example: retraining, monitoring, a maintainer's hours

# Hypothetical sponsor matching pool: not in any total.
MATCH_RM_PER_ACTION, POOL_CAP_RM_PER_MONTH = 2.0, 300.0

# Hosting. Sizes measured on a local copy with the text files compressed (performance review, 24 Dec 2026).
SHELL_MB, PHOTO_MB, PHOTO_SHARE = 0.36, 26.3, 0.10
PAGES_SOFT_LIMIT_GB = 100.0
CDN_RM_PER_GB = 0.40              # assumption, not a quote: a paid CDN past the free limits
SCALES = [1000, 100000, 1000000]


def fee(rail, donors, gifts):
    return rail['flat_rm'] * donors + rail['pct'] / 100 * gifts


def r2(v):
    """Two decimals, so the file reads like the arithmetic it is."""
    if isinstance(v, (list, tuple)):
        return [r2(x) for x in v]
    return round(float(v), 2)


def main(impact_path, out):
    rng = np.random.default_rng(SEED)
    mean_gift = float(np.dot(GIFT_BUTTONS, GIFT_MIX))
    shares = [c['share_pct'] for c in CASES]
    donors = [USERS * s / 100 for s in shares]
    gifts = [d * mean_gift for d in donors]

    def by_rail(rail):
        fees = [fee(rail, d, g) for d, g in zip(donors, gifts)]
        net = [g - f for g, f in zip(gifts, fees)]
        return dict(fees_rm=r2(fees), net_to_shelters_rm=r2(net), fee_share_pct=r2([100 * f / g for f, g in zip(fees, gifts)]),
                    share_reaching_shelters_pct=r2([100 * n / g for n, g in zip(net, gifts)]))

    rails = {name: {**rail, **by_rail(rail)} for name, rail in RAILS.items()}
    # The QR fee comes back in full to a shelter under the monthly threshold: every shelter in this model is far below it.
    rails['qr']['net_with_rebate_rm'] = r2(gifts)
    rails['qr']['share_reaching_shelters_with_rebate_pct'] = [100.0] * 3
    fpx = rails['fpx']
    net = fpx['net_to_shelters_rm']

    # Month-to-month spread around each case, on FPX: the only part that is simulated.
    cases = []
    for case, d, g, n in zip(CASES, donors, gifts, net):
        sim_donors = rng.binomial(USERS, case['share_pct'] / 100, MONTHS)
        sim_gifts = np.array([rng.choice(GIFT_BUTTONS, k, p=GIFT_MIX).sum() for k in sim_donors], dtype=float)
        sim_net = sim_gifts - fee(RAILS['fpx'], sim_donors, sim_gifts)
        cases.append({**case, 'donors': r2(d), 'gifts_rm': r2(g), 'fees_rm': r2(g - n), 'net_to_shelters_rm': r2(n),
                      'share_reaching_shelters_pct': r2(100 * n / g), 'boosts_funded': r2(n / BOOST_RM),
                      'simulated_month_rm': dict(mean=r2(sim_net.mean()), p5=r2(np.percentile(sim_net, 5)), p50=r2(np.percentile(sim_net, 50)), p95=r2(np.percentile(sim_net, 95)))})

    # A pledge charged later runs on a card: fee 3% + RM 1, and an assumed share of charges fails.
    pledge_gift = mean_gift
    card_fee = fee(CARD, 1, pledge_gift)
    arrives = (1 - FAILED_LATER_CHARGE_PCT / 100) * (pledge_gift - card_fee)
    pledge = {**CARD, **by_rail(CARD), 'rule': PLEDGE_RULE, 'rails_that_can_charge_later': ['a card on file (priced here)', 'an FPX e-mandate (not priced: no public price read)'],
              'alternative': 'a reminder link the pledger pays then, by FPX or QR at the rates above',
              'failed_charge_pct': FAILED_LATER_CHARGE_PCT, 'pledge_rm': pledge_gift, 'fee_rm': r2(card_fee),
              'expected_to_arrive_rm': r2(arrives), 'share_of_pledge_arriving_pct': r2(100 * arrives / pledge_gift)}

    # Refunds on gifts paid now: the gift goes back and the fee is assumed lost.
    refunds = [g * REFUND_PCT / 100 for g in gifts]
    leakage = dict(refund_pct=REFUND_PCT, refunds_rm=r2(refunds), net_after_refunds_rm=r2([n - x for n, x in zip(net, refunds)]),
                   share_reaching_shelters_after_refunds_pct=r2([100 * (n - x) / g for n, x, g in zip(net, refunds, gifts)]),
                   failed_later_charge_pct=FAILED_LATER_CHARGE_PCT, kind='assumption')

    # Labour, at the expected case: confirming Paw Quest actions and answering donors.
    actions = USERS * VERIFIED_USERS_PCT[1] / 100
    moderation_h = actions * MINUTES_PER_CONFIRMATION / 60
    support_h = donors[1] * SUPPORT_QUERIES_PER_GIFT * MINUTES_PER_QUERY / 60
    hours = moderation_h + support_h
    hours_sampled = moderation_h / SAMPLED_ONE_IN + support_h
    labour = dict(kind='assumption', verified_users_pct=VERIFIED_USERS_PCT[1], actions_to_confirm=actions, minutes_per_confirmation=MINUTES_PER_CONFIRMATION,
                  moderation_hours=r2(moderation_h), support_queries_per_gift=SUPPORT_QUERIES_PER_GIFT, minutes_per_query=MINUTES_PER_QUERY, support_hours=r2(support_h),
                  hours=r2(hours), rm_per_hour_if_paid=LABOUR_RM_PER_HOUR, cost_if_paid_rm=r2(hours * LABOUR_RM_PER_HOUR),
                  sampled_one_in=SAMPLED_ONE_IN, hours_if_sampled=r2(hours_sampled), cost_if_sampled_and_paid_rm=r2(hours_sampled * LABOUR_RM_PER_HOUR),
                  paid_today=False, note='Today this is unpaid shelter time. It is priced so that nobody reads it as free.')

    # Hosting: data served = users x (first visit + share x photo model), against the free hosts' published limits.
    per_user_mb = SHELL_MB + PHOTO_SHARE * PHOTO_MB
    ceiling = lambda mb: int(PAGES_SOFT_LIMIT_GB * 1000 / mb)
    scales = []
    for users in SCALES:
        gb = users * per_user_mb / 1000
        scales.append(dict(users=users, gb_per_month=r2(gb), share_of_pages_soft_limit_pct=r2(100 * gb / PAGES_SOFT_LIMIT_GB), within_github_pages=gb <= PAGES_SOFT_LIMIT_GB,
                           github_pages_rm=0 if gb <= PAGES_SOFT_LIMIT_GB else None, cloudflare_pages_free_rm=0, paid_cdn_assumed_rm=r2(gb * CDN_RM_PER_GB),
                           gifts_expected_rm=r2(users * shares[1] / 100 * mean_gift), net_expected_rm=r2(users / USERS * net[1]),
                           pool_per_1000_users_rm=r2(min(POOL_CAP_RM_PER_MONTH, users * VERIFIED_USERS_PCT[1] / 100 * MATCH_RM_PER_ACTION) / users * 1000),
                           labour_hours=r2(users / USERS * hours)))
    hosting = dict(
        read=READ, shell_mb=SHELL_MB, photo_mb=PHOTO_MB, photo_share=PHOTO_SHARE, mb_per_user=r2(per_user_mb), sizes_kind='measured',
        sizes_source='Performance review: sizes measured on a local copy of this site with the text files compressed', assumed='Every monthly user is a first visit (the worst case: the service worker serves repeat visits from the device) and one in ten opens the photo picker',
        pages_soft_limit_gb=PAGES_SOFT_LIMIT_GB, pages_source='GitHub Pages limits: soft bandwidth limit of 100 GB a month; not intended for sites facilitating commercial transactions, and not for sensitive transactions such as card numbers',
        pages_url='https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits',
        ceiling_users=ceiling(per_user_mb), ceiling_users_rounded=ceiling(per_user_mb) // 1000 * 1000,
        ceiling_users_no_photos=ceiling(SHELL_MB), ceiling_users_all_photos=ceiling(SHELL_MB + PHOTO_MB), cost_rm_up_to_ceiling=0,
        payments='GitHub Pages is not meant for sites handling transactions. A real gift is paid at the payment provider and recorded by the platform (PetFinder.my), never on this page; the page is a demo and takes no money.',
        cloudflare_source='Cloudflare Pages limits: files up to 25 MiB on the Free plan (the photo model is 22.14 MiB)', cloudflare_url='https://developers.cloudflare.com/pages/platform/limits/',
        cloudflare_bandwidth='That Cloudflare Pages does not meter bandwidth comes from a third-party summary (https://temps.sh/blog/cloudflare-pages-free-tier-limits-2026), not from Cloudflare\'s own page',
        cdn_rm_per_gb_assumed=CDN_RM_PER_GB, scales=scales)

    # Hypothetical matching pool.
    pool = [min(POOL_CAP_RM_PER_MONTH, USERS * v / 100 * MATCH_RM_PER_ACTION) for v in VERIFIED_USERS_PCT]
    uncapped = lambda users: users * VERIFIED_USERS_PCT[1] / 100 * MATCH_RM_PER_ACTION
    matching = dict(kind='assumption', hypothetical=True, in_headline=False, rm_per_verified_action=MATCH_RM_PER_ACTION, cap_rm_per_month=POOL_CAP_RM_PER_MONTH,
                    verified_users_pct=VERIFIED_USERS_PCT, pool_rm=r2(pool), payer='a corporate sponsor; none has signed',
                    cap_note='The cap is for the whole site, not per 1,000 users', per_1000_users_at_100k_rm=r2(POOL_CAP_RM_PER_MONTH / 100), per_1000_users_at_1m_rm=r2(POOL_CAP_RM_PER_MONTH / 1000),
                    sponsor_cost_uncapped_rm={'100000': r2(uncapped(100000)), '1000000': r2(uncapped(1000000))})

    # Unit economics, on FPX.
    boosts = [n / BOOST_RM for n in net]
    fee_per_boost = BOOST_RM / (fpx['share_reaching_shelters_pct'][1] / 100) - BOOST_RM
    labour_per_boost = hours * LABOUR_RM_PER_HOUR / boosts[1]
    per_user = [n / USERS for n in net]
    per_user_paid_labour = (net[1] - hours * LABOUR_RM_PER_HOUR) / USERS
    unit = dict(boost_price_rm=BOOST_RM, boosts_per_1000_users=r2(boosts), gifts_needed_per_boost_rm=r2(BOOST_RM + fee_per_boost),
                cost_per_boost_rm=dict(payment_fee=r2(fee_per_boost), hosting=0, labour_if_paid=r2(labour_per_boost), total_labour_unpaid=r2(fee_per_boost), total_labour_paid=r2(fee_per_boost + labour_per_boost)),
                break_even=dict(kind='assumption', upkeep_rm_per_month=UPKEEP_RM_PER_MONTH, meaning='the audience at which shelters receive more than the upkeep costs',
                                users=[int(np.ceil(UPKEEP_RM_PER_MONTH / p)) for p in per_user], users_if_labour_paid_expected=int(np.ceil(UPKEEP_RM_PER_MONTH / per_user_paid_labour))))

    imp = json.load(open(impact_path))
    reach, frac = imp['within']['20']
    lift = reach / frac     # the shipped model, cross-validated: long-stayers reached against random choice at a 20% budget

    assumptions = [
        dict(what='Share who give, low case', value='0.3%', kind='assumption', source=CASES[0]['source'], read=None),
        dict(what='Share who give, expected case', value='1.3%', kind='source', source=CASES[1]['source'] + ' (mrbenchmarks.com). Those are visitors of US charity sites; that it transfers to a pet-listing site in Malaysia is an assumption', read=READ),
        dict(what='Share who give, high case', value='1.6%', kind='source', source=CASES[2]['source'] + ' (mrbenchmarks.com)', read=READ),
        dict(what='Mean gift', value=f'RM {mean_gift:.0f}', kind='assumption', source='The three buttons RM 10 / 20 / 50, pressed 45 / 40 / 15% of the time', read=None),
        dict(what='Fee, FPX', value='RM 1 per gift', kind='source', source=RAILS['fpx']['source'] + ' (toyyibpay.com)', read=READ),
        dict(what="Fee, DuitNow QR / Touch 'n Go", value='0.5% of the gift', kind='source', source=RAILS['qr']['source'] + ' (lowyat.net). ' + RAILS['qr']['also'].split(' (')[0] + ' (toyyibpay.com)', read=READ),
        dict(what='Fee, card', value='3% + RM 1 per gift', kind='source', source=CARD['source'] + ' (stripe.com/en-my/pricing)', read=READ),
        dict(what='A pledge charged later cannot run on FPX', value='card on file or e-mandate', kind='source', source=PLEDGE_RULE['source'] + ' (xendit.co)', read=READ),
        dict(what='Later charges that fail', value=f'{FAILED_LATER_CHARGE_PCT:.0f}%', kind='assumption', source='No source', read=None),
        dict(what='Gifts refunded', value=f'{REFUND_PCT:.0f}%, fee not returned', kind='assumption', source='No source', read=None),
        dict(what='Users with one verified Paw Quest action a month', value=f'{VERIFIED_USERS_PCT[1]:.0f}%', kind='assumption', source='No source', read=None),
        dict(what='Shelter time to confirm one action', value=f'{MINUTES_PER_CONFIRMATION:.0f} minute', kind='assumption', source='No source', read=None),
        dict(what='Donor questions', value=f'1 for every {1 / SUPPORT_QUERIES_PER_GIFT:.0f} gifts, {MINUTES_PER_QUERY:.0f} minutes each', kind='assumption', source='No source', read=None),
        dict(what='An hour of labour, if it were paid', value=f'RM {LABOUR_RM_PER_HOUR:.0f}', kind='assumption', source='No source', read=None),
        dict(what='Price of one boost', value=f'RM {BOOST_RM:.0f}', kind='assumption', source='The default of the calculator above; no shelter has set it', read=None),
        dict(what='Fixed upkeep a month, for the break-even example', value=f'RM {UPKEEP_RM_PER_MONTH:,.0f}', kind='assumption', source='No source', read=None),
        dict(what='Sponsor matching pool', value=f'RM {MATCH_RM_PER_ACTION:.0f} per verified action, capped at RM {POOL_CAP_RM_PER_MONTH:.0f} a month', kind='assumption', source='Hypothetical: no sponsor has signed. In no total', read=None),
        dict(what='Data served per user', value=f'{SHELL_MB} MB, plus {PHOTO_MB} MB with photos', kind='measured', source='Measured on a local copy of this site, text files compressed', read=READ),
        dict(what='Users who open the photo picker', value=f'{100 * PHOTO_SHARE:.0f}%', kind='assumption', source='No source', read=None),
        dict(what='GitHub Pages limit', value=f'{PAGES_SOFT_LIMIT_GB:.0f} GB a month (soft); not for sites handling transactions', kind='source', source='GitHub Pages limits (docs.github.com)', read=READ),
        dict(what='Cloudflare Pages, free plan', value='files up to 25 MiB', kind='source', source='Cloudflare Pages limits (developers.cloudflare.com). Unmetered bandwidth: a third-party summary only (temps.sh)', read=READ),
        dict(what='A paid CDN past the free limits', value=f'RM {CDN_RM_PER_GB:.2f} per GB', kind='assumption', source='No source: not a quote', read=None),
    ]

    res = {
        'generated_by': 'train/funnel.py', 'seed': SEED, 'months_simulated': MONTHS, 'users': USERS, 'sources_read': READ,
        'note': 'Nothing here is measured on Fur Boost. The headline is gifts only, by FPX: low, expected and high case. Lists of three are always [low, expected, high].',
        'mean_gift_rm': mean_gift, 'gift_buttons_rm': GIFT_BUTTONS, 'gift_mix': GIFT_MIX,
        'conversion_pct': shares, 'cases': cases,
        'donors': r2(donors), 'gifts_rm': r2(gifts), 'fees_rm': fpx['fees_rm'], 'net_to_shelters_rm': net, 'fee_share_pct': fpx['fee_share_pct'],
        'share_reaching_shelters_pct': fpx['share_reaching_shelters_pct'], 'boosts_funded': r2(boosts),
        'rails': rails, 'pledge': pledge, 'partner_cost_to_cover_fees_rm': {'fpx': fpx['fees_rm'], 'qr': rails['qr']['fees_rm']},
        'leakage': leakage, 'labour': labour, 'hosting': hosting, 'running_cost_rm': 0,
        'matching_pool_hypothetical': matching, 'match_rm': r2(pool),
        'unit_economics': unit,
        'lift_vs_random_at_20pct': lift, 'lift_is': 'the shipped model, cross-validated (impact.json: all long-stayers reached over all animals boosted, so it differs slightly from the mean over shelters in headline.json); not the test on the rescuers set aside',
        'long_stayers_reached': {'random': r2([b * imp['within_base_rate'] for b in boosts]), 'fur_boost': r2([b * imp['within_base_rate'] * lift for b in boosts])},
        'assumptions': assumptions,
    }
    json.dump(res, open(out, 'w'), indent=1)
    print('per 1,000 monthly users, gifts only, FPX [low, expected, high]')
    for k in ('conversion_pct', 'donors', 'gifts_rm', 'fees_rm', 'net_to_shelters_rm', 'share_reaching_shelters_pct', 'boosts_funded'):
        print(f'{k:30s}', res[k])
    print(f"{'hosting ceiling (users)':30s}", hosting['ceiling_users'], '| labour hours', labour['hours'], '| break-even users', unit['break_even']['users'])


if __name__ == '__main__':
    main(*(sys.argv[1:] or ['docs/model/impact.json', 'docs/model/funnel.json']))
