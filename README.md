# 🐾 Fur Boost

Fur Boost finds the rescue pets most likely to wait the longest, and helps shelters, sponsors and the community get them adopted.
It was built for the Kaggle **PetFinder.my AI Fur Good** hackathon.

Demo video: https://youtu.be/74MOVLgquyM

Everything runs in the browser, with no server and no tracking. The first visit downloads about 0.3 MB: the risk model is scored by plain JavaScript, and the ONNX runtime is fetched only when someone uses the photo picker. Hosting on GitHub Pages costs $0.

## Modules
- **Profile Doctor** (premium for shelters): estimates the chance a listing is still waiting after 100 days, and ranks edits to try. A built-in A/B plan measures whether an edit really helps. The **cover photo picker** scores a pet's photos on the device and suggests which one to lead with.
- **Sponsor a Long-Stayer** (fundraising): ranks a shelter's animals by risk each week. Each goal is priced from the model (risk × expected extra days in care). The sandbox checkout issues a receipt and writes to a transparent ledger. No real money moves.
- **Paw Quest** (community): missions that release a sponsor's matching pool only for verified actions. A behaviour model, a daily cap and verification keep scripts out; the tab shows the stress test, including the attacks the model misses.
- **Impact**: a calculator built on the measured targeting gain (1.74× more long-stayers reached inside the same shelter), and funds raised per 1,000 monthly users.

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
   Then `python train/onnx_to_trees.py docs/model/longstay.onnx docs/model/longstay_trees.json` writes the trees the app scores in JavaScript and checks them against ONNX Runtime.
4. `python train/botfilter.py` and `python train/funnel.py` rebuild the bot stress test and the funds simulation (no data needed).
5. Photo models: run `notebook/fur-boost-photo-embeddings.ipynb` on Kaggle with a GPU, download its outputs to `emb/`, then `python train/photo_model.py emb` and `python train/photo_head.py emb data/paw_train.csv docs/model/photo_head.json`.
6. Serve `docs/` with any static server, for example `python -m http.server -d docs`.

## Tests
`tests/smoke.py` drives the app in a real browser on a desktop and a phone-sized screen: every tab, the checkout, the Paw Quest limits, the calculators, the photo picker, a check that the JavaScript scorer matches ONNX Runtime, and an accessibility scan (WCAG 2 A and AA, with axe-core).

```
python -m http.server 8765 -d docs &
pip install playwright && playwright install chromium
python tests/smoke.py http://localhost:8765/
```

## License
Code: MIT. Documentation: CC BY 4.0. ONNX Runtime Web (vendored in `docs/vendor/`) is MIT licensed by Microsoft.
