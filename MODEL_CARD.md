# Model card: Fur Boost long-stay risk

## What it predicts

The chance that a pet listing is in class 4 of the PetFinder.my data: **not adopted within 100 days of being listed**. Class 4 includes animals that were never adopted inside the data window, so it means "still waiting after 100 days", not "adopted after day 100". The app also shows a rough waiting curve (home by day 7, 30, 90) from two helper models.

It is a ranking tool. Its use in the app is to choose which animals of one shelter get help first.

## The model

- 400 gradient-boosted trees (LightGBM), with seven inputs forced to push the risk one way only (more photos, a name, vaccination and so on can only lower it): `MONO` in `train/listing.py`.
- Inputs: 28 things a shelter types into the form, plus two scores worked out on the device: one from the words of the name and description (logistic model on 2,000 words and word pairs) and one from the cover photo (a small vision transformer, then a linear head).
- **No rescuer history.** The model reads nothing about who posted the listing. The first versions read how many listings the rescuer had; that input is removed (`train/app_model_v2.py`, `rescuer_inputs: none` in `docs/model/model_meta.json`). A new or one-time rescuer therefore gets the same treatment as a large shelter.
- Trained by `train/app_model_v2.py`. Scored in the browser by `docs/js/model.js`, which `tests/model.test.mjs` compares with LightGBM.

## Data

- 14,993 listings from the PetFinder.my adoption data (Kaggle competition data, used under its non-commercial terms). 4,197 are class 4.
- Dogs and cats in Malaysia only.
- No data ships with the site, only the trained models.

## Metrics: read them from the file

**This card does not quote figures.** The model is being retrained on 26 December 2026 without the rescuer count, and the evaluation file is regenerated after it. Figures typed here could be out of date within hours. The Overview and How it works tabs read the same file.

All figures are in [`docs/model/headline.json`](docs/model/headline.json), written by `train/headline.py`:

| What | Where in the file |
|---|---|
| AUC, same-shelter AUC, Brier score, reach at a 20% budget, each with a 95% interval; 5 folds with linked accounts kept together | `cross_validated` |
| The same on a fifth of rescuers locked away before the final figures | `locked` |
| Simpler models scored the same way (base rate, age alone, logistic regressions, form-only trees) | `baselines`, `locked_baselines` |
| Does 40% mean 40%: slope, intercept and error, overall and by group | `calibration` |
| Share of true long-stayers reached, by group | `fairness` |
| Error of the expected days against band midpoints | `expected_days` |
| How each figure was computed, and the corrections made | `notes`, `keys` |

Until `headline.json` is regenerated it may still describe the run that read the rescuer count. Its `settings` and `notes` say which run it holds.

"Reach" means: each shelter with 10 or more listings boosts the 20% of its own animals with the highest score; reach is how many more true long-stayers that finds than random choice.

## Subgroups

`headline.json` reports calibration and reach for species, four age bands, paid or free, mixed breed or not, health, the five largest states, and black coats or other colours. Groups whose calibration interval excludes a perfect slope are flagged in `calibration.subgroups[].flag`, and the app shows the flags in How it works. The model is not equally good for every group: read the table before relying on it for one.

## Intended use

- A shelter or PetFinder.my ranking its own animals to decide where a boost, a better photo or a volunteer's hour goes first.
- A lister seeing which parts of a listing go with a long wait.

## Not intended for

- **A public label on an animal** ("unlikely to be adopted"). A visible low score could become self-fulfilling.
- Decisions about an animal's life or care, such as euthanasia or refusing intake.
- Judging or ranking rescuers.
- Reading the tips as causes. The suggestions in Profile Doctor are associations in past listings, labelled as hypotheses. No experiment has tested them.
- Species, countries or platforms other than those in the data.

## Limits

- **The data has no dates.** Nothing was tested forward in time, and seasonal or yearly drift is unknown.
- The outcome is a band, not a day. "Expected days" is measured against band midpoints capped at 100.
- The photo score comes from one cover photo; on some devices the photo model cannot run, and the model then scores the listing as having no scored photo.
- The locked fifth is a stricter check, not a perfectly untouched one: the photo network was chosen earlier using all rescuers (`notes` in `headline.json`).
- The money figures of the Impact tab are a separate, unmeasured model: see [COST.md](COST.md).
- Nobody owns retraining yet. A pilot would need to record outcomes and refit.

## Reproduce

[REPRODUCE.md](REPRODUCE.md) lists each script, what it writes and how long it takes.
