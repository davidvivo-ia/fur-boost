# 🐾 Fur Boost

[![tests](https://github.com/davidvivo-ia/fur-boost/actions/workflows/test.yml/badge.svg)](https://github.com/davidvivo-ia/fur-boost/actions/workflows/test.yml)

Fur Boost finds the rescue pets most likely to wait the longest, and helps shelters, sponsors and the community get them adopted. Built for the Kaggle **PetFinder.my AI Fur Good** hackathon.

**[Live demo](https://davidvivo-ia.github.io/fur-boost/)** · [Video](https://youtu.be/rlUAKN8oXdU) · Kaggle notebooks: [main analysis](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps), [cover photo](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings), [every photo](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks) · [Writeup](WRITEUP.md) · [Analysis](ANALYSIS.md) · [Reproduce](REPRODUCE.md)

<img src="docs/media/shot-doctor.png" width="800" alt="Profile Doctor: a listing form on the left; on the right a 41% chance of waiting 100+ days, the waiting curve, and the parts of the listing that move the estimate">

<img src="docs/media/shot-sponsor.png" width="400" alt="Sponsor a Long-Stayer: animals ranked by risk, with the sandbox checkout open for one of them">

Everything runs in the browser, with no server and no tracking. The demo shows drawn animals, and no real money moves.

## Three numbers

1. **About 28% of listings still wait after 100 days**: 4,197 of 14,993 in the competition data.
2. **The app model ranks them with AUC 0.779** in cross-validation with folds grouped by linked rescuers (95% interval 0.762 to 0.796) **and 0.767 on a fifth of rescuers set aside** (0.737 to 0.797). A plain logistic regression on the same form reaches 0.762 in cross-validation and 0.747 on that fifth. The app model's AUC minus the regression's, with the same rescuers resampled for both, is +0.017 (0.002 to 0.032) in cross-validation and +0.020 (0.002 to 0.038) on the fifth set aside: small, and clear of zero.
3. **With a 20% budget, the ranking reaches 1.88× the long-stayers that random choice would inside the same shelter** in cross-validation (1.65× to 2.13×) **and 1.55× on the locked fifth** (1.24× to 2.05×). Reach is counted inside each shelter of 10 or more listings: its top 20% by score (at least one) against a random pick of the same size. **Against the plain logistic regression this gain is not clear of zero**: the regression reaches 1.78× in cross-validation and 1.52× on the locked fifth, and the paired difference is +0.11× (−0.04× to +0.25×) and +0.03× (−0.23× to +0.23×). Both intervals include zero.

Source: `docs/model/headline.json`. Accounts linked by a copied photo or description stay in one fold. The locked fifth was set aside before the final figures; the photo network had been chosen earlier using all rescuers, so this is a stricter check, not a perfectly untouched one. The app leads with these figures and labels the first published run (AUC 0.784, same-shelter AUC 0.814, reach 1.92×) wherever it still appears: that run grouped folds by rescuer account only, with no fixed seed, which let linked accounts fall on both sides of a fold. Across other fold assignments and seeds the stricter figures move by about as much (AUC 0.777 to 0.785, reach 1.87× to 1.93×). Details: [ANALYSIS.md](ANALYSIS.md#the-app-model-on-rescuers-it-never-saw-and-simple-baselines).

## What it does

- **Profile Doctor** estimates the chance a listing still waits after 100 days, shows what moves the estimate, ranks edits to try and writes the description out with those lines added, ready to copy.
- **Sponsor a Long-Stayer** ranks a shelter's animals by risk. A sponsor can give, or pledge toward an adoption fee, alone or pooled with others. The pledge is charged 14 days after the adoption, and shelter staff record each outcome.
- **Paw Quest** offers small tasks (share, rewrite a description, offer a weekend of fostering, choose a better cover photo). The device checks what it can, and the shelter confirms.
- **Impact** has calculators for the long-stayers reached at any budget and the funds raised per 1,000 monthly users.

Each tab in full: [ANALYSIS.md](ANALYSIS.md#what-the-app-does-in-detail).

## What we found that is not flattering

- **It is weaker on rescuers it has not seen.** AUC falls from 0.779 to 0.767 and the reach from 1.88× to 1.55×. Inside a shelter the AUC is 0.822 in cross-validation and 0.725 on the locked fifth (0.614 to 0.816); it counts pairs, so one shelter holds a third of it, and the plain mean over shelters is 0.742.
- **It is not shown to reach more long-stayers than a plain logistic regression.** With a 20% budget the paired difference in reach is +0.11× in cross-validation (−0.04× to +0.25×) and +0.03× on the locked fifth (−0.23× to +0.23×). The AUC gap is clear of zero in both tests (+0.017 and +0.020); the same-shelter AUC gap is clear in cross-validation (+0.108, 0.031 to 0.147) and not on the locked fifth (+0.079, −0.024 to +0.141).
- **The fee result is a lead, not an effect.** Listings with no adoption fee wait less (−5.2 points, ±2.0, one standard error), but that rests on about 122 effective rescuers (361 list both free and paid animals), shrinks to −1.0 without the 20 that carry most of it, and no longer passes the 5% line once the twelve coefficients tested are corrected for (p = 0.09).
- **Puppies and kittens under 3 months are under-reached.** A 20% budget over all listings reaches 18% of their long-stayers, against 43% overall.

More in [Limitations](ANALYSIS.md#limitations).

## What a pilot would take

For PetFinder.my, in order. The effort column is our guess from outside.

| Step | Who | Effort | What it proves |
|---|---|---|---|
| 1. Cover suggestion at upload, opt-in ("this photo may work better first") | Platform front end; rescuers who opt in | Small | Whether rescuers accept the suggestion at all |
| 2. Log search-thumbnail click-through and enquiries for 4 weeks, with the suggestion switched on for a random half of rescuers | Platform analytics | Small | The fast metric, long before the 100-day outcome is known |
| 3. Score photos on the server at upload | Platform back end | Medium | Nothing about adoption; it takes the 26 MB download off phones |
| 4. Private long-stayer list for shelter admins | Platform; shelter admins | Medium | Whether shelters act on the ranking, with no public label on any animal |
| 5. Fee-sponsorship pilot with registered shelters, only after steps 1 to 4 pass and after legal review | Platform, payment provider, lawyer, shelters | Large | Whether a sponsored fee shortens the wait |

Risks:

- **A "Fee sponsored" label can attract impulse adopters or people who resell.** That is why screening stays and the charge waits for the return window. It lowers the risk and does not remove it.
- **Verifying Paw Quest actions is unpaid moderation for the shelter.** If nobody confirms, nothing is released.
- **Retraining has no owner.** The model is a snapshot.
- **The data has no dates.** Nothing here was tested forward in time.

## Run it locally

```
python -m http.server 8765 -d docs
```

Then open http://localhost:8765/. There is no build step. Retraining the models needs the competition data: see [REPRODUCE.md](REPRODUCE.md).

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
| `docs/index.html`, `docs/style.css`, `docs/extra-*.css` | The app: one page, the main style sheet and four more (doctor, photo, quest, sponsor) |
| `docs/js/model.js` | The scorer. No DOM code, so Node runs it too |
| `docs/js/doctor.js`, `shelter.js`, `photo.js` | Profile Doctor, the shelter list, the cover photo picker |
| `docs/js/sponsor.js`, `quest.js`, `second.js` | Sponsorship, Paw Quest, the Second Look mission |
| `docs/js/impact.js`, `about.js`, `home.js` | Calculators, model facts, overview numbers |
| `docs/js/portrait.js`, `charts.js`, `icons.js`, `dom.js`, `tabs.js`, `reset.js`, `main.js` | Drawn portraits, charts, icons, helpers, navigation, the demo reset, start-up |
| `docs/model/` | The model files the app loads and the result files behind every figure |
| `docs/vendor/`, `docs/media/` | ONNX Runtime Web; screenshots and cards |
| `train/app_model_v2.py`, `listing.py` | The app model and the inputs every model shares |
| `train/headline.py` | The evidence behind the headline number: `docs/model/headline.json` |
| `train/` (the rest) | The full offline model, the checks, the notebook builders |
| `notebook/` | Five notebooks |
| `tests/`, `.github/workflows/test.yml` | The tests and their workflow |
| `video/` | The scripts behind the video |
| `requirements.txt`, `LICENSE` | Pinned Python versions; the licence |

## Licence

MIT: see [LICENSE](LICENSE). It is the only licence file here and covers code and documentation alike. ONNX Runtime Web (vendored in `docs/vendor/`) is MIT licensed by Microsoft. The line icons are from Feather (MIT).
