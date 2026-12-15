# 🐾 Fur Boost

Fur Boost finds the rescue pets most likely to wait the longest, and helps shelters, sponsors and the community get them adopted.
It was built for the Kaggle **PetFinder.my AI Fur Good** hackathon.

Demo video: https://youtu.be/sfXzIGaJgMk

Everything runs in the browser: a 437 KB ONNX model, no server and no tracking. Hosting on GitHub Pages costs $0.

## Modules
- **Profile Doctor** (premium for shelters): estimates the chance a listing is still waiting after 100 days, and ranks edits to try. A built-in A/B plan measures whether an edit really helps.
- **Sponsor a Long-Stayer**: ranks a shelter's animals by risk each week, so sponsors can fund a boost for the ones who need it most. Payments are simulated.
- **Paw Quest**: community missions, with an on-device check that pauses clicks that look automated.

## Model
| Model | Metric | Value |
|---|---|---|
| Adoption speed (LightGBM + TF-IDF→SVD text) | QWK | 0.379 |
| Long stay (AdoptionSpeed = 4), app model, monotone | AUC / Brier | 0.764 / 0.165 (base 0.202) |

Validation uses 5-fold cross-validation grouped by `RescuerID`, so no shelter appears in both train and test.
Calibration by decile: predicted 0.20 → observed 0.20, predicted 0.41 → observed 0.41, predicted 0.69 → observed 0.67.

### An honest finding
Listings with 5 or more photos are 9.2 points less likely to wait 100+ days. Comparing pets from the **same rescuer**, species and age band, the gap is +0.1 points.
Photos and long descriptions mostly signal a good rescuer. That is why Profile Doctor calls its tips "edits to try" and offers an A/B test instead of promising an effect.

## Notebook
The full analysis, end to end: [notebook/fur-boost-analysis.ipynb](notebook/fur-boost-analysis.ipynb).

## Reproduce
1. Download the competition data into `data/` (it is not included here, by the competition rules).
2. `pip install pandas scikit-learn lightgbm onnxmltools onnxruntime`
3. `python train/baseline.py`, then `python train/export_app.py` (writes `app/longstay.onnx`; copy it to `docs/model/`).
4. Serve `docs/` with any static server, for example `python -m http.server -d docs`.

## License
Code: MIT. Documentation: CC BY 4.0. ONNX Runtime Web (vendored in `docs/vendor/`) is MIT licensed by Microsoft.
