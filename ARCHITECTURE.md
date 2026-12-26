# Architecture

Fur Boost is a static site. Python scripts train the models once and write small files; the browser loads those files and does all the scoring. There is no application server.

```
 DATA (not in this repository)
   PetFinder.my adoption listings, 14,993 rows      cover photos -> embeddings
            |                                              |
            v                                              v
 TRAIN (train/*.py, run offline)                                             
   app_model_v2.py   the model the app runs: trees + text model + waiting curve
   photo_head.py, species_head.py     heads on the photo embedding
   headline.py       the stricter evaluation: linked folds, locked rescuers, baselines
   audit.py, within.py, leakage.py, outside.py, levers.py, traffic.py, photo_twins.py,
   cover_check.py, full_model.py      checks and comparisons shown in "How it works"
   botfilter.py      stress test of the Paw Quest script check
   funnel.py         the cost model (COST.md)
            |
            v
 MODEL FILES (docs/model/)
   longstay_trees.json, text_model.json, home_week_trees.json, home_month_trees.json   scored by model.js
   photo_backbone.onnx (23 MB, loaded on first photo), photo_head.json, photo_risk.json, species_head.json
   model_meta.json, headline.json, impact.json, funnel.json, botfilter.json            figures the page quotes
   ladder, leakage, audit, within, outside, levers, traffic, twins, tried, cover_*     evidence tables
            |
            v
 BROWSER (docs/, plain ES modules, no build step)
   index.html + sw.js        the page and the service worker (offline after the first visit)
   main.js                   start-up: shell first, then screens and model files together
   theme.js, tabs.js, dom.js, icons.js, reset.js, charts.js, portrait.js    shared parts
   model.js                  the risk model: trees + text score, no DOM code
   photo.js -> photo-worker.js -> vendor/ort (ONNX Runtime Web, WebAssembly)   the photo score
            |
            v
 TABS
   Overview              home.js      reads headline.json, impact.json, funnel.json
   Profile Doctor        doctor.js, photo.js, shelter.js   uses model.js; saved list in localStorage
   Sponsor a Long-Stayer sponsor.js   demo gifts, pledges, ledger in localStorage; payments simulated
   Paw Quest             quest.js, second.js   tasks, script check (botfilter.json), Second Look
   Impact                impact.js    two calculators: impact.json + headline.json, funnel.json
   How it works          about.js     evidence tables from the files above
```

## Rules that hold it together

- **Every figure on the page comes from a file in `docs/model/`.** The tests recompute the expected text from the same files (`tests/test_figures.py`, `tests/test_cost.py`), so a retrained model needs no new wording.
- **One scorer.** `docs/js/model.js` has no DOM code. The browser and the Node tests run the same functions, and `tests/model.test.mjs` compares them with LightGBM.
- **Nothing leaves the device.** The Content-Security-Policy allows requests to this site only. See [PRIVACY.md](PRIVACY.md).
- **Heavy parts load late.** The page works after the shell and the small model files. The photo model and its runtime load only when a photo is added, in a worker.
- **One screen can fail alone.** `main.js` imports nothing statically, so a script that fails is reported in its own tab.

## Where to start reading

| To understand | Read |
|---|---|
| How a risk is computed | `docs/js/model.js`, then `train/app_model_v2.py` |
| How the figures were tested | `train/headline.py` and `docs/model/headline.json` (`notes`) |
| How to rebuild everything | [REPRODUCE.md](REPRODUCE.md) |
| What the model is for | [MODEL_CARD.md](MODEL_CARD.md) |
| The money | [COST.md](COST.md), `train/funnel.py` |
| The tests | `tests/run_all.py` |
