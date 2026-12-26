# 🐾 Fur Boost

[![tests](https://github.com/davidvivo-ia/fur-boost/actions/workflows/test.yml/badge.svg)](https://github.com/davidvivo-ia/fur-boost/actions/workflows/test.yml)

Fur Boost finds the rescue pets most likely to wait the longest, and helps shelters, sponsors and the community get them adopted. Built for the Kaggle **PetFinder.my AI Fur Good** hackathon.

**[Live demo](https://davidvivo-ia.github.io/fur-boost/)** · [Video](https://youtu.be/rlUAKN8oXdU) · Kaggle notebooks: [main analysis](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps), [cover photo](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings), [every photo](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks) · [Writeup](WRITEUP.md) · [Analysis](ANALYSIS.md) · [Reproduce](REPRODUCE.md)

## Three numbers

The shipped model, from `docs/model/headline.json`:

- **28%** of listings still wait after 100 days (4,197 of 14,993).
- **AUC 0.769** in cross-validation (0.755 to 0.782) and **0.748** on a fifth of rescuers set aside (0.713 to 0.781).
- **1.88×** the long-stayers that random choice reaches with a 20% budget inside a shelter (1.66× to 2.13×) and **1.55×** on the fifth set aside (1.22× to 2.05×). On that fifth it is not shown to beat a plain logistic regression on reach.

## Run it locally

```
git clone https://github.com/davidvivo-ia/fur-boost
cd fur-boost
python -m http.server 8765 -d docs
```

Then open http://localhost:8765/. There is no build step. Retraining the models needs the competition data: see [REPRODUCE.md](REPRODUCE.md).

## More

- [MODEL_CARD.md](MODEL_CARD.md): what the model is for, what it must not be used for, its figures and limits
- [PRIVACY.md](PRIVACY.md): what stays in the browser
- [ACCESSIBILITY.md](ACCESSIBILITY.md): what is tested and the known gaps
- [ARCHITECTURE.md](ARCHITECTURE.md): how the page, the models and the training scripts fit together
- [COST.md](COST.md): what reaches shelters per 1,000 users and what it costs to run
- [CHANGELOG.md](CHANGELOG.md): what changed between versions, and why the figures moved

<img src="docs/media/shot-doctor.png" width="800" alt="Profile Doctor: a listing form on the left; on the right a 41% chance of waiting 100+ days, the waiting curve, and the parts of the listing that move the estimate">

<img src="docs/media/shot-sponsor.png" width="400" alt="Sponsor a Long-Stayer: animals ranked by risk, with the sandbox checkout open for one of them">

Everything runs in the browser, with no server and no tracking. The demo shows drawn animals, and no real money moves.

## The three numbers in full

1. **About 28% of listings still wait after 100 days**: 4,197 of 14,993 in the competition data.
2. **The app model ranks them with AUC 0.769** in cross-validation with folds grouped by linked rescuers (95% interval 0.755 to 0.782) **and 0.748 on a fifth of rescuers set aside** (0.713 to 0.781). It reads 28 things a shelter can type in, the description and the cover photo, and nothing about who is listing. A plain logistic regression on the same form reaches 0.731 in cross-validation and 0.721 on that fifth. The app model's AUC minus the regression's, with the same rescuers resampled for both, is +0.037 (0.027 to 0.048) in cross-validation and +0.026 (0.009 to 0.044) on the fifth set aside: small, and clear of zero.
3. **With a 20% budget, the ranking reaches 1.88× the long-stayers that random choice would inside the same shelter** in cross-validation (1.66× to 2.13×) **and 1.55× on the locked fifth** (1.22× to 2.05×). Reach is counted inside each shelter of 10 or more listings: its top 20% by score (at least one) against a random pick of the same size. **Against the plain logistic regression this gain is clear of zero in cross-validation and not on the locked fifth**: the regression reaches 1.72× and 1.42×, and the paired difference is +0.16× (+0.02× to +0.31×) and +0.13× (−0.07× to +0.31×).

Source: `docs/model/headline.json`. Accounts linked by a copied photo or description stay in one fold, and LightGBM's seed is fixed. The locked fifth was set aside before the final figures; the photo network had been chosen earlier using all rescuers, so this is a stricter check, not a perfectly untouched one. Across other fold assignments and seeds the figures move little (AUC 0.765 to 0.769, reach 1.87× to 1.91×).

**The model no longer reads how many pets the rescuer has listed.** An earlier version did, and scored AUC 0.779 (0.762 to 0.796) in cross-validation and 0.767 (0.737 to 0.797) on the fifth set aside, with the same reach (1.88× and 1.55×). It is not shipped: a new or one-time rescuer has no history, and a model that leans on who lists is less fair and harder to carry to another platform. Removing the count cost 0.010 of AUC in cross-validation (paired interval −0.024 to +0.004) and 0.020 on the fifth set aside (−0.037 to −0.005), and no reach inside a shelter, where every animal has the same count. The app shows the earlier figures in a row marked "not shipped", and labels the first published run (AUC 0.784, same-shelter AUC 0.814, reach 1.92×; rescuer-only folds, no fixed seed, with the count) wherever it still appears. Tables computed with the earlier model and not rerun are marked so in [ANALYSIS.md](ANALYSIS.md). Details: [ANALYSIS.md](ANALYSIS.md#the-app-model-on-rescuers-it-never-saw-and-simple-baselines).

## What it does

- **Profile Doctor** estimates the chance a listing still waits after 100 days, shows what moves the estimate, ranks edits to try and writes the description out with those lines added, ready to copy.
- **Sponsor a Long-Stayer** ranks a shelter's animals by risk. A sponsor can give, or pledge toward an adoption fee, alone or pooled with others. The pledge is charged 14 days after the adoption, and shelter staff record each outcome.
- **Paw Quest** offers small tasks (share, rewrite a description, offer a weekend of fostering, choose a better cover photo). The device checks what it can, and the shelter confirms.
- **Impact** has calculators for the long-stayers reached at any budget and the funds raised per 1,000 monthly users.

**What reaches shelters.** Per 1,000 monthly users, if 1.3% give RM 20 by FPX, RM 260 is given and RM 247 reaches shelters (95% of each gift; 99.5% by QR; 92% by card). The low case is RM 57 (0.3% give, our assumption) and the high case RM 304 (1.6%). These are gifts only. Nothing is measured yet: Fur Boost has no users. A sponsor matching pool is hypothetical and is in no total. Hosting is RM 0 up to about 33,000 monthly users on GitHub Pages; a real gift is paid at the payment provider, not on this page. The full model is in [COST.md](COST.md).

Each tab in full: [ANALYSIS.md](ANALYSIS.md#what-the-app-does-in-detail).

## What we found that is not flattering

- **It is weaker on rescuers it has not seen.** AUC falls from 0.769 to 0.748 and the reach from 1.88× to 1.55×, and its scores are too spread out there (calibration slope 0.82, 0.69 to 0.94). Inside a shelter the AUC is 0.812 in cross-validation and 0.727 on the locked fifth (0.604 to 0.822); it counts pairs, so one shelter holds a third of it, and the plain mean over shelters is 0.746.
- **On new rescuers it is not shown to reach more long-stayers than a plain logistic regression.** With a 20% budget the paired difference in reach is +0.16× in cross-validation (+0.02× to +0.31×), clear of zero, and +0.13× on the locked fifth (−0.07× to +0.31×), which is not. The AUC gap is clear of zero in both tests (+0.037 and +0.026); the same-shelter AUC gap is clear in cross-validation (+0.107, 0.027 to 0.149) and not on the locked fifth (+0.070, −0.018 to +0.129).
- **Its level is off by the size of the rescuer.** It reads nothing about who lists, so it predicts 32.1% for rescuers with 1 to 3 listings, where 38.9% waited, and 25.1% for rescuers with 21 or more, where 17.7% waited. The ranking inside one shelter is not affected.
- **The fee result is a lead, not an effect.** Listings with no adoption fee wait less (−5.2 points, ±2.0, one standard error), but that rests on about 122 effective rescuers (361 list both free and paid animals), shrinks to −1.0 without the 20 that carry most of it, and no longer passes the 5% line once the twelve coefficients tested are corrected for (p = 0.09).
- **Puppies and kittens under 3 months are under-reached.** A 20% budget over all listings reaches 14% of their long-stayers, against 43% overall.

Three later findings, all observational or arithmetic ([ANALYSIS.md](ANALYSIS.md#when-to-help-and-whom-the-list-misses)):

- **When to help.** On the same budget (20% of listings), boosts given at day 30 to animals still waiting would land on 52.8% of long-stayers against 41.4% at listing (+11.3 points, 10.1 to 12.8). The gain is mechanical (a random pick at day 30 already lands on 40.2%) and its price is a 30-day delay.
- **Whom a shelter list misses.** Accounts with a single listing hold 25.2% of listings but 39.4% of long-stayers, and of their animals still waiting at day 30 only 25.5% are adopted by day 90 against 51.4% for repeat listers.
- **What a real test needs.** A listing-level test needs 1,192 listings per arm to detect a 5-point fall in the 28.0% long-stay rate (80% power, two-sided 5%); randomising whole rescuers needs 12 to 21 times as many, and the data carry no dates, so no number of weeks can be given.

More in [Limitations](ANALYSIS.md#limitations).

## What a pilot would take

For PetFinder.my, in order. The effort column is our guess from outside.

| Step | Who | Effort | What it proves |
|---|---|---|---|
| 1. Cover suggestion at upload, opt-in ("this photo may work better first") | Platform front end; rescuers who opt in | Small | Whether rescuers accept the suggestion at all |
| 2. Log search-thumbnail click-through and enquiries for 4 weeks, with the suggestion switched on for a random half of rescuers (sample sizes: `docs/model/pilot.json`; a random half of listings needs 12 to 21 times fewer) | Platform analytics | Small | The fast metric, long before the 100-day outcome is known |
| 3. Score photos on the server at upload | Platform back end | Medium | Nothing about adoption; it takes the 26 MB download off phones |
| 4. Private long-stayer list for shelter admins | Platform; shelter admins | Medium | Whether shelters act on the ranking, with no public label on any animal |
| 5. Fee-sponsorship pilot with registered shelters, only after steps 1 to 4 pass and after legal review | Platform, payment provider, lawyer, shelters | Large | Whether a sponsored fee shortens the wait |

Risks:

- **A "Fee sponsored" label can attract impulse adopters or people who resell.** That is why screening stays and the charge waits for the return window. It lowers the risk and does not remove it.
- **Verifying Paw Quest actions is unpaid moderation for the shelter.** If nobody confirms, nothing is released.
- **Retraining has no owner.** The model is a snapshot.
- **The data has no dates.** Nothing here was tested forward in time.

## Tests

| File | What it covers |
|---|---|
| `tests/model.test.mjs` | The scorer, with no browser: the JavaScript trees against LightGBM, the description score against scikit-learn, the explanation |
| `tests/smoke.py` | The whole app in a browser, desktop and phone: every tab, the checkout, the photo picker, the scorer against ONNX Runtime, and a WCAG 2 A/AA scan in both themes |
| `tests/test_doctor_flows.py`, `tests/test_doctor_rules.py` | Profile Doctor, the shelter list, the Overview tiles and the shared helpers |
| `tests/test_sponsor_flows.py`, `tests/test_sponsor_rules.py` | Staff-recorded outcomes, pooled pledges, donor labels, the ledger and the demo checkout |
| `tests/test_quest_flows.py`, `tests/test_quest_rules.py`, `tests/test_photo.py` | The photo model download, Second Look and the Paw Quest tasks |
| `tests/test_layout.py`, `tests/test_shell.py` | Layout, copy and loading on phones, tablets and with enlarged text |
| `tests/test_status.py` | What a screen reader is told and what the keyboard can reach: status messages, focus and labels |
| `tests/test_about.py` | The slot-test table in "How it works" against `docs/model/cover_slot.json`, and the wording of the observational verdicts |
| `tests/test_figures.py` | Every figure on Overview, Impact and "How it works" against the file it comes from, including the baselines on the locked fifth and the paired intervals |
| `tests/test_cost.py` | The cost model: the arithmetic of `docs/model/funnel.json` redone, and a fresh run of `train/funnel.py` against the committed file |
| `tests/test_newfindings.py` | `timing.json`, `onetime.json` and `pilot.json` against themselves and each other: sums, intervals, what each file says it is and is not |

```
node --test
pip install playwright && playwright install chromium
npm install --no-save axe-core
python -m http.server 8765 -d docs &
AXE=node_modules/axe-core/axe.min.js python tests/smoke.py http://localhost:8765/
python tests/run_all.py http://localhost:8765/
```

All of them run on every push (`.github/workflows/test.yml`).

## Repository layout

| Path | What it is |
|---|---|
| `README.md`, `ANALYSIS.md`, `REPRODUCE.md`, `WRITEUP.md` | This page, the full analysis, the reproduction steps, the Kaggle writeup |
| `MODEL_CARD.md`, `PRIVACY.md`, `ACCESSIBILITY.md`, `ARCHITECTURE.md`, `COST.md`, `CHANGELOG.md` | The statements listed under [More](#more) |
| `docs/index.html`, `docs/style.css`, `docs/extra-*.css` | The app: one page, the main style sheet and four more (doctor, photo, quest, sponsor) |
| `docs/js/model.js` | The scorer. No DOM code, so Node runs it too |
| `docs/js/doctor.js`, `shelter.js`, `photo.js` | Profile Doctor, the shelter list, the cover photo picker |
| `docs/js/sponsor.js`, `quest.js`, `second.js` | Sponsorship, Paw Quest, the Second Look mission |
| `docs/js/impact.js`, `about.js`, `home.js` | Calculators, model facts, overview numbers |
| `docs/js/portrait.js`, `charts.js`, `icons.js`, `dom.js`, `tabs.js`, `reset.js`, `theme.js`, `main.js` | Drawn portraits, charts, icons, helpers, navigation, the demo reset, the saved theme, start-up |
| `docs/model/` | The model files the app loads and the result files behind every figure |
| `docs/vendor/`, `docs/media/` | ONNX Runtime Web; screenshots and cards |
| `train/app_model_v2.py`, `listing.py` | The app model and the inputs every model shares |
| `train/headline.py` | The evidence behind the headline number: `docs/model/headline.json` |
| `train/funnel.py` | The cost model: `docs/model/funnel.json` |
| `train/timing.py`, `onetime.py`, `pilot_design.py` | When to help, accounts with a single listing, the size of a real test: `timing.json`, `onetime.json`, `pilot.json` |
| `train/` (the rest) | The full offline model, the checks, the notebook builders |
| `notebook/` | Five notebooks |
| `tests/`, `.github/workflows/test.yml` | The tests and their workflow |
| `video/` | The scripts behind the video |
| `requirements.txt`, `LICENSE` | Pinned Python versions; the licence |

## Licence

MIT: see [LICENSE](LICENSE). It is the only licence file here and covers code and documentation alike. ONNX Runtime Web (vendored in `docs/vendor/`) is MIT licensed by Microsoft. The line icons are from Feather (MIT).
