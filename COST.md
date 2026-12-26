# Cost model

What reaches shelters per 1,000 monthly users, and what Fur Boost costs to run. One page; a calculator is enough to check it.

**Nothing here is measured.** Fur Boost has no users and no gift has been made. Each input is a published figure (with its source and the day it was read), a size measured on this site, or an assumption. Assumptions are marked **(A)**.

Everything is computed by `train/funnel.py` (seed 11) and stored in `docs/model/funnel.json`. The Impact tab reads that file, and its fold "Assumptions and sources" lists every rate. `tests/test_cost.py` redoes the arithmetic and checks that a fresh run writes the same file.

## Headline: gifts only

Reaches shelters = 1,000 users × share who give × RM 20 mean gift − payment fee (FPX, RM 1 per gift).

| Case | Share who give | Gifts | FPX fees | Reaches shelters | Share of gifts |
|---|---|---|---|---|---|
| Low **(A)** | 0.3% | RM 60 | RM 3 | **RM 57** | 95% |
| Expected | 1.3% | RM 260 | RM 13 | **RM 247** | 95% |
| High | 1.6% | RM 320 | RM 16 | **RM 304** | 95% |

- 1.3% and 1.6% are the share of website visitors who donate in M+R Benchmarks 2026: Wildlife/Animal Welfare, and all sectors (https://mrbenchmarks.com/website-performance/, read 24 Dec 2026). Those are visitors of US charity sites. That the rate carries over to people browsing pets in Malaysia is **(A)**.
- 0.3% is our own low case **(A)**. No pilot has measured giving on a pet-listing site.
- Mean gift RM 20 **(A)**: the three buttons RM 10 / 20 / 50, pressed 45 / 40 / 15% of the time.
- "Share reaching shelters" is computed on gifts: (gifts − fees) ÷ gifts.
- One month differs from the next. In 20,000 simulated months of the expected case, nine in ten fall between RM 122 and RM 394. The simulation adds only this spread; its mean agrees with the arithmetic.

## Fees by rail

| Rail | Fee | Of RM 260 given | Can charge a pledge later? | Source, read 24 Dec 2026 |
|---|---|---|---|---|
| FPX online banking | RM 1 per gift | RM 247 (95%) | No | toyyibPay pricing, https://www.toyyibpay.com/pricing-plans/ |
| DuitNow QR / Touch 'n Go | 0.5% of the gift | RM 258.70 (99.5%); RM 260 with the rebate | No | Touch 'n Go eWallet rate from 1 Jan 2027, rebated in full for a merchant taking RM 4,000 or less a month, https://www.lowyat.net/2026/411374/tng-ewallet-mdr-qr-payments-jan-2027/ |
| Card | 3% + RM 1 per gift | RM 239.20 (92%) | Yes | Stripe Malaysia, https://stripe.com/en-my/pricing |

Through a gateway, toyyibPay lists DuitNow QR at 1.00% or RM 1.00, which is dearer than the direct rate above.

**Pledges.** A pledge charged after the adoption cannot run on FPX: the payer must authorise each FPX payment at their bank. It needs a card on file or an FPX e-mandate (https://www.xendit.co/en-my/blog/top-payment-gateways-for-subscription-businesses-in-malaysia/, read 24 Dec 2026), or a reminder link the pledger pays then. No public price for an e-mandate was read, so pledges are priced by card. If 10% of later charges fail **(A)**, RM 16.56 of a RM 20 pledge arrives (82.8%).

## Costs that are not a fee

All **(A)**, none has a source. Per 1,000 monthly users, expected case:

- **Refunds**: 1% of gifts go back and the fee is not returned: RM 2.60. After refunds 94% of gifts reach shelters.
- **Moderation**: 10% of users complete one verified Paw Quest action, and a shelter takes 1 minute to confirm each: 1.67 hours. Confirming one in five instead would take 0.33 hours.
- **Donor support**: one question for every 20 gifts, 5 minutes each: 0.05 hours.
- **Labour in ringgit**: those 1.72 hours at RM 15 an hour would be RM 25.81. Today they are unpaid shelter time. They are priced so that nobody reads them as free.

## Hosting

RM 0 up to a measured ceiling, on GitHub Pages.

- A first visit downloads 0.36 MB and the photo model adds 26.3 MB, measured on a local copy with text files compressed (24 Dec 2026). If every monthly user is a first visit and 10% open the photo picker **(A)**, a user takes 2.99 MB.
- GitHub Pages has a soft limit of 100 GB a month (https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits, read 24 Dec 2026). So the ceiling is **about 33,000 monthly users** (277,000 if nobody uses photos, 3,700 if everybody does).
- The same page says GitHub Pages is not intended for sites that facilitate commercial transactions. So no payment runs on this page. A real gift is paid at the payment provider and recorded by the platform (PetFinder.my). The page is a demo and takes no money.

| Monthly users | Data served | GitHub Pages | Cloudflare Pages, free | Paid CDN at RM 0.40 per GB **(A)** |
|---|---|---|---|---|
| 1,000 | 3.0 GB | RM 0 (3% of the limit) | RM 0 | RM 1.20 |
| 100,000 | 299 GB | 3 times the limit | RM 0 by its published limits | RM 120 |
| 1,000,000 | 2,990 GB | Not viable | RM 0 by its published limits | RM 1,196 |

Cloudflare Pages takes files up to 25 MiB on its free plan (https://developers.cloudflare.com/pages/platform/limits/, read 24 Dec 2026); the photo model is 22.14 MiB. That it does not meter bandwidth comes from a third-party summary, not from Cloudflare's own page. RM 0.40 per GB is not a quote.

## Unit economics

A boost costs RM 60 **(A)**.

- **Boosts per 1,000 users**: 0.95 low, 4.1 expected, 5.1 high.
- **Cost per boost**: RM 3.16 of payment fees, because one boost takes RM 63.16 of gifts by FPX. RM 9.43 if the labour were paid. Hosting adds RM 0.
- **Break-even**: hosting is RM 0, so what must be recovered is fixed upkeep. If upkeep costs RM 1,200 a month **(A)**, shelters receive more than that from about 4,900 monthly users in the expected case, and from about 21,100 in the low case.

## Not in any total: a sponsor matching pool

Hypothetical **(A)**. A company would pay RM 2 for each verified Paw Quest action, capped at RM 300 a month for the whole site. No sponsor has signed. At 1,000 users it would add RM 200. The cap does not grow with the audience: at 100,000 users it is worth RM 3 per 1,000 users. Without the cap the sponsor would owe RM 20,000 a month at 100,000 users.

## Assumptions with no source

Low-case share (0.3%); that the M+R rates carry over; gift mix; failed later charges (10%); refunds (1%); users with a verified action (10%); minutes per confirmation; donor questions; RM 15 an hour; boost price (RM 60); upkeep (RM 1,200); the matching pool; share who use photos (10%); RM 0.40 per GB.
