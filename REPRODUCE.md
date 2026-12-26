# Fur Boost: how to reproduce it

The [README](README.md) says what the project is and [ANALYSIS.md](ANALYSIS.md) what the numbers mean. This page is the steps.

## Contents

1. [What needs what](#what-needs-what)
2. [Set up](#set-up)
3. [Run the app and its tests](#run-the-app-and-its-tests)
4. [Scripts that need no data](#scripts-that-need-no-data)
5. [Photo embeddings, on Kaggle](#photo-embeddings-on-kaggle)
6. [The app model and every file the app loads](#the-app-model-and-every-file-the-app-loads)
7. [The evidence behind the headline number](#the-evidence-behind-the-headline-number)
8. [The checks on the app model](#the-checks-on-the-app-model)
9. [The full offline model and its audit](#the-full-offline-model-and-its-audit)
10. [The notebooks](#the-notebooks)
11. [The first version of the model](#the-first-version-of-the-model)
12. [The video](#the-video)
13. [What does not match the tree](#what-does-not-match-the-tree)

## What needs what

| To rerun | You need |
|---|---|
| The app and its tests | Nothing but this repository, Node 22 and, for the browser tests, Playwright |
| `train/botfilter.py`, `train/funnel.py` | Python and `requirements.txt` |
| Everything else under `train/` | The competition data in `data/` |
| Anything that reads a photo | Also the embeddings in `emb/` (and `views/` for the full model), which come from Kaggle notebooks with a GPU |

The competition data is not included here, by the competition rules. Files matching `data/`, `*.csv` and `*.npy` are ignored by git.

## Set up

Run every command from the repository root. The scripts read `data/adopt_train.csv` (the adoption table) and `data/paw_train.csv` (the Pawpularity table) by relative path; `ADOPT_CSV` and `PAW_CSV` point the scripts that honour them somewhere else.

```
pip install -r requirements.txt
```

[requirements.txt](requirements.txt) pins the versions installed on the machine that ran `train/headline.py` (Python 3.13.18), limited to what the `train/` scripts import. It does not pin `torch`, `torchvision` and `timm`, which only the Kaggle notebook cells import.

## Run the app and its tests

The app is static. No data and no build step are needed.

```
python -m http.server 8765 -d docs
```

Then open http://localhost:8765/. The tests and their commands are in the [README](README.md#tests).

## Scripts that need no data

```
python train/botfilter.py
python train/funnel.py
```

They rebuild the bot stress test (`docs/model/botfilter.json`) and the cost model (`docs/model/funnel.json`; gifts only, with a low, expected and high case; it reads `docs/model/impact.json` for the reach, see [COST.md](COST.md)).

## Photo embeddings, on Kaggle

Run these two notebooks on Kaggle with a GPU and download their outputs to `emb/`:

- `notebook/fur-boost-photo-embeddings.ipynb` ([on Kaggle](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings)).
- `notebook/fur-boost-small-photo-networks.ipynb` (about one hour). It gives `adopt_dinos16.npy`, `paw_dinos16.npy` and `dinos16_int8.onnx`, which is the app's `docs/model/photo_backbone.onnx`.

Then the appeal head of the photo picker:

```
python train/photo_head.py emb data/paw_train.csv docs/model/photo_head.json
```

The every-photo features in `views/` come from `notebook/fur-boost-photo-views.ipynb` ([on Kaggle](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks); GPU and internet, about an hour). It embeds every photo with six networks, runs the words-on-photo check and calls `full_model.py` with `PHOTO_VIEWS` set to its two best feature files. That run is the published step-by-step table.

## The app model and every file the app loads

```
python train/app_model_v2.py emb docs/model tests/fixtures/text_scores.json
```

About 65 seconds on 2 threads. It trains the model that reads the 28 form inputs, the description and the cover photo, and nothing about the rescuer. Folds are grouped by linked rescuers (accounts linked by a copied cover photo or a copied description, so it needs `emb/adopt_mobilenet_v3_small.npy`), LightGBM's seed is fixed at 0 and it runs on two threads; another thread count can move a few scores slightly. It prints the app-model rows of the [model table](ANALYSIS.md#model), and writes every model file the app loads into `docs/model/`: `longstay.onnx`, `longstay_trees.json`, `home_week_trees.json`, `home_month_trees.json`, `text_model.json`, `photo_risk.json`, `model_meta.json` and `impact.json`, plus the two test fixtures. It calls `train/onnx_to_trees.py` itself, which writes the trees the app scores in JavaScript and checks them against ONNX Runtime. Without `onnxmltools` it prints the numbers and skips the model files.

- `PHOTO_FEATURES=<file.npy>` scores the same model with other photo features. Write to a scratch folder then.
- `OOF_OUT=oof.npy python train/app_model_v2.py emb docs/model tests/fixtures/text_scores.json` writes only the held-out scores that the checks below read (two equal columns: the second used to be the model without the rescuer's listing count, which is now the only model).

## The evidence behind the headline number

```
python train/headline.py emb docs/model/headline.json
```

About 4 to 5 minutes on 2 threads. It changes no shipped file. It writes the cross-validated and locked figures of the shipped model with their intervals, the baselines in cross-validation and on the locked fifth with the paired interval of the app model minus each (`baselines`, `locked_baselines`, `app_minus_onehot_logistic`; none of them reads the rescuer's listing count), the calibration slopes, the reach by subgroup and the outcome-word probe, which are presented in [ANALYSIS.md](ANALYSIS.md#the-app-model-on-rescuers-it-never-saw-and-simple-baselines). `shipped_check` compares its seed-0 figures with `docs/model/model_meta.json`, so run `app_model_v2.py` first. `with_rescuer_count_not_shipped` keeps the earlier model, which also read the rescuer's listing count: its figures as first reported, a rerun on two threads and the paired gap to the shipped model. `published_check` holds the first published figures (rescuer-only folds, no seed) as recorded; they are not rerun. `more_download` (what two or three photo networks would buy) is read from the results file of `train/web_*.py` when `WEB_RESULTS=<results.json>` points at one, and is otherwise carried over from the existing output file.

The locked fifth of rescuers is the one of `train/audit.py`. It was set aside before the final figures; the photo network had been chosen earlier using all rescuers, so it is a stricter check, not a perfectly untouched one.

The script does not rerun the full offline model. Its `full_model_offline` entry (AUC with its interval, cross-validated and on the locked fifth) is copied from `docs/model/audit.json`, so run `train/audit.py` first if that file has changed ([below](#the-full-offline-model-and-its-audit)).

## The checks on the app model

With `oof.npy` from the step above:

| Command | What it rebuilds | Time |
|---|---|---|
| `python train/within.py oof.npy docs/model/within.json` | How much the within-shelter numbers rest on a few shelters | 3 seconds |
| `python train/leakage.py docs/model/leakage.json` | The random-folds comparison | 20 seconds |
| `python train/outside.py docs/model/outside.json oof.npy` | The outside-studies checks | |
| `python train/levers.py docs/model/levers.json oof.npy` | What a boost can buy, and the stress tests of the fee result | |
| `python train/traffic.py emb docs/model/traffic.json` | Page views or the picture | |
| `python train/photo_twins.py emb docs/model/twins.json` | The cover-photo finding without the photos shared with Pawpularity | |
| `python train/margin.py emb` | The two per-animal margins that were tried and dropped | |
| `python train/timing.py docs/model/timing.json` | The same boosts at listing or at day 30 (needs no `oof.npy`: it fits its own score) | 1 minute |
| `python train/onetime.py docs/model/onetime.json` | Accounts with a single listing against the rest (no `oof.npy`) | 1 to 3 minutes |
| `python train/pilot_design.py docs/model/pilot.json` | The listings a real test would need (no `oof.npy`) | under a minute |

The special-slot check takes 20 seconds:

```
python train/cover_check.py docs/model/cover_check.json "MobileNetV3-small=emb/adopt_mobilenet_v3_small.npy,views/mnv3s_mean.npy" "CLIP ViT-L=views/clipl_cover.npy,views/clipl_mean.npy"
```

`views/mnv3s_mean.npy` is the mean MobileNetV3-small embedding of each listing's photos. No script in this repository writes it yet.

## The full offline model and its audit

```
python train/full_model.py emb ladder.json
TRIED=1 python train/full_model.py emb docs/model/tried.json
python train/audit.py emb views/clipl_both.npy,views/swinl_both.npy docs/model/audit.json
```

- The first rebuilds the step-by-step table, the three-split check and the history scenario in about 4 minutes, with the ConvNeXt-tiny cover features: 0.800 / 0.827. The published table needs the every-photo notebook above.
- The second reruns the log of ideas that were tried and not kept, in about 6 minutes.
- The third reruns the full model five ways in about 20 minutes. It needs the photo views of the every-photo notebook.

## The notebooks

| Notebook | Built by | Where it runs |
|---|---|---|
| `notebook/fur-boost-analysis.ipynb`, the full analysis end to end | `python train/make_nb.py` | [Kaggle](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps) |
| `notebook/fur-boost-photo-embeddings.ipynb` | `python train/make_nb_img.py` | [Kaggle](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings), GPU |
| `notebook/fur-boost-photo-views.ipynb` | `python train/make_nb_views.py` | [Kaggle](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks), GPU and internet, about an hour |
| `notebook/fur-boost-small-photo-networks.ipynb` | `python train/make_nb_small.py` | Kaggle, GPU, about an hour |
| `notebook/fur-boost-cover-swap.ipynb` | `python train/make_nb_cover.py` | Kaggle, GPU, about 50 minutes |

The cover-swap notebook scores every photo and prints the cover, second and third photo comparison. Its figures are in `docs/model/cover_swap.json`; those of its second run, with the head fitted on each slot in turn, were typed from the run's log into `docs/model/cover_slot.json`.

## The first version of the model

`train/baseline.py` and `train/export_app.py` are the first, form-only version. They are kept for the record and are not what the app runs (that version still reads the rescuer's listing count, which the shipped model does not): the shipped `docs/model/longstay.onnx` is written by `train/app_model_v2.py`. `export_app.py` writes `app/longstay.onnx` and `app/model_meta.json`, and this repository has no `app/` folder, so create one first. If you want its trees:

```
mkdir -p app
python train/baseline.py
python train/export_app.py
python train/onnx_to_trees.py app/longstay.onnx app/longstay_trees.json
```

Do not copy the result over `docs/model/longstay.onnx`: the app and its tests expect the model of `app_model_v2.py`.

## The video

`video/tts.py` writes the narration with Kokoro. It reads `kokoro.onnx` and `voices.bin` from the folder named by the `KOKORO_DIR` environment variable, or from `video/tts/` when that is not set, and it is run from inside `video/`. `video/shots.py` takes the gallery screenshots and the cards (serve `docs/` on port 8765 first, then `python video/shots.py`); `video/rec.py` records the slides.

## What does not match the tree

These scripts still carry paths from an earlier layout. They were left as they are, and the commands above avoid them.

- `train/impact.py`, `train/photo_model.py` and `train/photo_fe.py` read `src/export_app.py`. The file is `train/export_app.py` and there is no `src/` folder.
- `train/impact.py` writes `app/impact.json`. The shipped `docs/model/impact.json` is written by `train/app_model_v2.py`.
- `train/photo_fe.py` reads `oof_photo.npy`, which `train/photo_model.py` writes.
- `train/make_nb_img.py` also writes two scratch files to `/tmp`.
