# 🐾 Fur Boost

[![tests](https://github.com/davidvivo-ia/fur-boost/actions/workflows/test.yml/badge.svg)](https://github.com/davidvivo-ia/fur-boost/actions/workflows/test.yml)

Fur Boost finds the rescue pets most likely to wait the longest, and helps shelters, sponsors and the community get them adopted.
It was built for the Kaggle **PetFinder.my AI Fur Good** hackathon.
For scale: 80,412 stray dogs were caught in Malaysia in 2025, the deputy housing and local government minister said ([Bernama, 16 November 2026](https://www.bernama.com/en/general/news.php?id=2635168)).

Demo video: https://youtu.be/rlUAKN8oXdU

Everything runs in the browser, with no server and no tracking. The first visit downloads about 0.3 MB compressed (0.8 MB uncompressed): the risk model and the description model are scored by plain JavaScript. The photo network and the ONNX runtime (about 26 MB together) are fetched only when someone uses the photo picker, and are then kept in the browser's Cache storage. Hosting on GitHub Pages costs $0.

## Modules
- **Profile Doctor** (premium for shelters): reads the form, the description and the cover photo, estimates the chance a listing is still waiting after 100 days, shows which parts of the listing move the estimate compared with a typical one, and ranks edits to try. It writes the description out with the lines those edits ask for, ready to copy. One-click examples fill the form, and **My shelter list** ranks the listings a shelter saves, flags who to boost first with a 20% budget, lets the shelter record which saved animals were adopted (its own record, not a test of the model) and exports the list as CSV (kept on the device). The **cover photo picker** scores a pet's photos on the device, stars the one to lead with and says what moving it to the front is worth, using the figure measured on real listings (see "The same animal, a different cover"); the photo it stars feeds the risk estimate.
- **Sponsor a Long-Stayer** (fundraising): ranks a shelter's animals by risk each week. Donors read a plain label ("Likely to wait 100+ days", "May wait 100+ days", "Likely to find a home sooner"), with the percentage only in small print beside it. A boost starts with a check of the cover photo, because in the data the look of the photo predicts the wait and it costs nothing to change; whether more page views shorten the wait cannot be told from these data (see "Is it the page views or the picture?"). A sponsor can also **pledge toward the adoption fee** of a paid listing, alone or pooled from part pledges. Once the whole fee is pledged the card reads "Fee sponsored"; interview and home check still apply. The pledge is charged only when a 14-day return window after the adoption has closed. It stands again if the animal is returned, is cancelled on a transfer or death, and lapses after 90 days without an adoption. Charging later needs a card authorisation or a bank e-mandate; FPX and DuitNow QR are pay-now and cannot charge later. Outcomes (adopted, returned, transferred, died) are recorded by shelter staff in a dialog that shows what each does to gifts and pledges; a real version needs a staff sign-in, which the demo lacks. Each goal is priced from the animal alone (age, breed, health, care: need × expected extra days in care), never from how the listing is written, so deleting photos or the description cannot raise the money a listing asks for. When an animal leaves, unspent gifts move down the list, capped at each goal, and the ledger shows every move. The sandbox checkout issues a receipt. No real money moves. The animals are drawn portraits built from each listing, so the demo shows no real pet and no competition photo.
- **Paw Quest** (community): small tasks that release a sponsor's matching pool only after the shelter confirms them. The device checks what it can: a share or copy that completed, a rewritten description of 30 words or more that is not the old text again, a weekend foster offer with real dates. A photo-day sign-up cannot be checked and says so. In **Second Look** a volunteer goes through a long-stayer's photos and says which should lead: the cover's score predicts the wait best, and only one listing in three leads with its best-scoring photo (see "The same animal, a different cover"). The photo network checks that at least two of the photos can be judged (not too dark, blurry or small) and that they are different pictures not handed in before. It then names the cover and the measured gain, or says the current cover is fine. The device cannot tell whether it is the right animal, so every paw waits for the shelter. A behaviour model, a daily cap and that confirmation keep scripts out; the tab shows the stress test, including the attacks the model misses.
- **Impact**: a calculator built on the measured targeting gain (1.92× more long-stayers reached inside the same shelter; 1.73× to 2.14× when whole shelters are resampled), the measured curve at every budget against two simpler rules (with a 20% budget the ranking reaches 38% of a shelter's long-stayers, boosting the oldest first 29%, random choice 20%), and funds raised per 1,000 monthly users.
- **How it works**: the model's validation, a calibration chart and the step-by-step table below, all drawn from the model files.

The interface works on phones, follows the device's light or dark theme (with a switch in the header) and passes an automated WCAG 2 A/AA scan in both themes.

## What a pilot would take

For PetFinder.my, in the order we would run it. The effort column is our guess from outside.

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

## Model
| Model | Metric | Value |
|---|---|---|
| Adoption speed (LightGBM + TF-IDF→SVD text) | QWK | 0.379 |
| Long stay (AdoptionSpeed = 4), form only (29 inputs, monotone) | AUC / within-shelter AUC / Brier | 0.764 / 0.737 / 0.165 |
| Long stay, app model: form + description score, no photo | AUC / within-shelter AUC / Brier | 0.765 / 0.777 / 0.165 |
| Long stay, app model: form + description score + cover photo score | AUC / within-shelter AUC / Brier | 0.784 / 0.814 / 0.160 |
| Long stay, full offline model (35 more listing features, shelter profile, text scores, CLIP ViT-L and Swin-L features of the cover and of all the photos, LightGBM + CatBoost) | AUC / within-shelter AUC | 0.819 / 0.861 (three splits: 0.817 / 0.862) |
| Scenario: the platform also knows how each rescuer's other listings ended | AUC | 0.85 to 0.87 |

The target everywhere is `AdoptionSpeed` = 4: not adopted within 100 days of listing. That includes animals never adopted in the data window.
Validation uses 5-fold cross-validation grouped by `RescuerID`, so no shelter appears in both train and test. The description score (a logistic model on 2,000 words and word pairs; words that give away the outcome, such as "adopted", are removed, and a term must be used by at least 20 different rescuers) and the cover photo score (a logistic model on the embedding of a DINO ViT-S/16 network) are fitted inside each training fold, so the final model never sees a score that knew the answer.
Within-shelter AUC compares animals of the same shelter only (shelters with 10 or more listings), which is what a shelter's own ranking needs. The Brier score of always predicting the base rate is 0.202.
Calibration by decile (app model with cover photo): predicted 0.191 → observed 0.191, predicted 0.428 → observed 0.432, predicted 0.714 → observed 0.688.
With a 20% budget inside each shelter, the ranking reaches 1.92× more long-stayers than random choice (1.81× with no photos, 1.74× from the form alone). The full offline model reaches 2.05× in the Kaggle run (2.05× averaged over three splits) and 2.03× in the laptop rerun (`docs/model/audit.json`).

**How much the within-shelter numbers rest on a few shelters** (`python train/within.py oof.npy docs/model/within.json`, on the app model's held-out scores). The within-shelter AUC and the reach pool every pair of one long-stayer and one other animal of the same shelter, so large shelters with both kinds dominate: of the 200 shelters with 10 or more listings, one supplies 33% of the pairs and five supply 64% (as much weight as about 7 equal shelters), and 68 shelters (1,287 listings) have a single outcome and say nothing about the ordering.

| Inside the same shelter, app model | Value | 95% interval, whole shelters resampled 2,000 times | Without the five largest shelters |
|---|---|---|---|
| Within-shelter AUC as published (every pair counts once) | 0.814 | 0.775 to 0.834 | 0.770 |
| Within-shelter AUC, every listing counts once | 0.778 | 0.742 to 0.806 | 0.750 |
| Within-shelter AUC, every shelter counts once | 0.737 | 0.700 to 0.774 | 0.733 |
| Reach with a 20% budget, against random choice | 1.92× | 1.73× to 2.14× | 1.83× |

So a typical shelter should expect less than the headline 0.814: the pooled figure is carried by a handful of large shelters. The same weighting applies to the full model's 0.861 and 2.05×.

What each step adds, on the same folds (`train/full_model.py`):

| Step | AUC | Within-shelter AUC | Reach, 20% budget |
|---|---|---|---|
| Form only: 29 inputs, monotone | 0.764 | 0.733 | 1.71× |
| + 35 more listing features | 0.773 | 0.756 | 1.73× |
| + shelter profile (no outcomes) | 0.775 | 0.780 | 1.77× |
| + description text | 0.777 | 0.793 | 1.81× |
| + photos: cover and all photos (CLIP ViT-L, Swin-L) | 0.817 | 0.861 | 2.04× |
| Full model: slower LightGBM + CatBoost, ranks averaged | 0.819 | 0.861 | 2.05× |

This table is the Kaggle run of `notebook/fur-boost-photo-views.ipynb` ([executed on Kaggle](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks)), where the large image networks need a GPU. Kaggle's library versions differ from the ones behind the first table, which is why the form-only row moves in the third decimal.
Photos are the largest single step. Alone, with no form data, they rank animals inside a shelter better than the whole form does (within-shelter AUC 0.840 against 0.733).

### Where the model is weaker

The app model's held-out predictions, split four ways (`train/app_model_v2.py` writes the table into `docs/model/model_meta.json`, and the "How it works" tab shows it).

| Group | Listings | Waited 100+ days | Predicted | AUC |
|---|---|---|---|---|
| Species: dogs | 8,132 | 29.7% | 29.7% | 0.784 |
| Species: cats | 6,861 | 26.0% | 25.7% | 0.782 |
| Age: under 3 months | 5,986 | 16.7% | 16.6% | 0.777 |
| Age: 3 to 11 months | 5,258 | 31.6% | 31.9% | 0.743 |
| Age: 1 to 2 years | 2,374 | 43.2% | 42.9% | 0.733 |
| Age: 3 years or older | 1,375 | 37.0% | 35.5% | 0.780 |
| Listings by the same rescuer: 1 to 3 | 6,353 | 38.9% | 38.6% | 0.750 |
| Listings by the same rescuer: 4 to 20 | 4,281 | 22.3% | 22.5% | 0.774 |
| Listings by the same rescuer: 21 or more | 4,359 | 17.7% | 17.6% | 0.767 |
| Cover photo: has one | 14,652 | 27.2% | 27.1% | 0.780 |
| Cover photo: none | 341 | 62.5% | 59.9% | 0.717 |

The estimate stays within 2.6 points of reality in every group. The ordering is weakest for listings with no cover photo and for pets aged 1 to 2 years. It is a ranking, not a verdict: of the listings placed in the lowest third, 8% still waited 100+ days, against 53% in the highest third.

### Could the score be flattering?

Two checks (`train/leakage.py` and `train/app_model_v2.py`; the "How it works" tab shows both).

| How the form-only model is tested | AUC |
|---|---|
| Random folds, rescuer identity as an input | 0.826 |
| Random folds, form inputs only | 0.810 |
| **Folds grouped by rescuer, form inputs only** (every number in this repository) | **0.764** |

One rescuer often posts many animals. With random folds, 73% of the test listings come from a rescuer that is also in the training part, so the model can learn who posted, and the same model looks 0.05 better than it will be for a shelter it has never seen.

Grouped folds keep a rescuer on one side of the split, but the same animal can be posted from two accounts. The photo embedding the app already computes finds them: two covers with a cosine similarity of 0.95 or more are the same picture (95% of covers have no other cover above 0.89). 237 of 14,652 listings share a cover photo, in 123 pairs, and both listings of a pair end the same way in 90% of pairs (60% expected by chance). 99 of those listings were posted by two different rescuers. Without them the app model's AUC is 0.783, against 0.784 with every listing, so the published score does not lean on them. In the app the same check points out near-identical shots in the photo picker.

### We attacked our own number

A score above 0.80 on rescuers the model has never seen deserves suspicion, so `train/audit.py` reruns the full model from scratch five ways (about 20 minutes) and `train/photo_twins.py` rechecks the cover-photo finding. The "How it works" tab shows the same table from `docs/model/audit.json`.

| What was changed | AUC | Same-shelter AUC |
|---|---|---|
| **As published**: 5 folds grouped by rescuer | **0.820** | **0.860** |
| Rescuers who share a cover photo or a copied description are kept together (65 rescuers, 1,690 listings) | 0.817 | 0.859 |
| The model is told nothing about the rescuer: no listing count, no shelter profile | 0.795 | 0.846 |
| Control: every listing gets the photos of another, random listing | 0.779 | 0.792 |
| One rescuer in five, picked by a hash of its id and set aside (2,603 listings), scored once | 0.798 | 0.798 |

The first row is this rerun on a laptop (`docs/model/audit.json`: 0.8202 / 0.8599, reach 2.03×); the Kaggle run behind the two tables above gives 0.819 / 0.861 (`docs/model/ladder.json`: 0.8194 / 0.8609, reach 2.05×). They are two runs of the same code on different library versions, and both are shown as their own file has them.

- **Margin of error.** Resampling whole rescuers 1,000 times puts the published AUC between 0.801 and 0.841. On the locked rescuers it is between 0.771 and 0.823. The locked fifth was chosen by a hash, not by us, but it was set aside after the model had been designed, so it is a check and not a pre-registration.
- **The photo gain is real.** With shuffled photos the score falls back to 0.779, the level of the model with no photos at all.
- **What the rescuer is worth.** Knowing nothing about the rescuer costs 0.025. The listing count is taken over the whole table, so for an early listing it includes animals posted later; a live platform would only know the count up to today. In the app model the same input is worth 0.018 (AUC 0.766 without it) and little inside a shelter, where every animal has the same count: the reach with a 20% budget is 1.89× without it.
- **Shared photos.** 1,663 cover photos also appear among the 9,912 Pawpularity photos that train the appeal score (they match 1,648 Pawpularity photos; the cover-swap notebook, which looks at every adoption photo and not only covers, finds and leaves out 1,664). Retrained without them, one standard deviation of appeal still goes with −4.0 points of long-stay risk inside the same rescuer (se 0.5; −4.0 before), and −3.8 when those listings are left out as well. The app's risk model does not use Pawpularity.

### How long, not only whether

Two more models with the same inputs answer "home within a week?" (AUC 0.700) and "home within a month?" (AUC 0.715). With the 100-day risk they give each animal a waiting curve (chance of being home by day 7, 30 and 90) and the expected days of waiting, counted up to day 100 because the data stops there. The data give bands, not days, so every error in days below is against band midpoints (0, 4, 19 and 60 days for the adopted bands) capped at 100 for animals not adopted by then. Profile Doctor shows the curve and each sponsor card shows the days.

- Out of fold, grouped by rescuer, the expected days are off by 29.6 days on average, against 35.3 when everyone gets the same number. Reading the days off the 100-day risk alone is just as close (29.6), so the curve does not shrink the error.
- What it adds is order among the pets who do get adopted: rank agreement with the real wait is 0.44, against 0.39 for the risk alone.
- Split in ten groups by expected days, predicted and observed means differ by at most 1.2 days.
- Two ways of giving each animal its own margin were tried and dropped. A Venn-Abers band, calibrated on half of the rescuers and checked on the other half, is valid but less than one point wide on average, so it says nothing. The disagreement between eight models trained on resampled rescuers is wider (11 points between the 10th and 90th percentile), but the model is no less accurate where they disagree (AUC 0.771 where they agree most, 0.771 where they disagree most, measured with the earlier photo network), so showing it as a per-animal warning would be decoration. `python train/margin.py emb` reruns both.

### What we tried and did not keep

A model that is tuned until the score stops rising reports its luck as skill. So every idea below was run once on the published folds, compared with the same model without it, and kept only if the gain was more than twice its noise (resampling whole rescuers 300 times). `TRIED=1 python train/full_model.py emb docs/model/tried.json` reruns the log in about 6 minutes.

| Idea | AUC | Gain | Noise (1 SE) | Kept |
|---|---|---|---|---|
| Baseline: one slow LightGBM on the published inputs | 0.818 | | | |
| Five questions per view instead of three (also "same day" and "within a month") | 0.819 | +0.001 | 0.001 | No |
| Plus a small neural net and nearest neighbours on the photos | 0.819 | +0.001 | 0.001 | No |
| Three seeds averaged | 0.818 | +0.000 | 0.001 | No |
| Extra-random trees, more of them | 0.818 | −0.000 | 0.003 | No |
| Blend with a model of the full 0 to 4 speed scale | 0.817 | −0.001 | 0.003 | No |

None passed, so the full offline model is unchanged. The only lever that moved the app model is the photo network, and that one did pass the same rule: see "A better photo network that still fits in a browser" below.

### Where RM 1,000 of boosts lands

A replay on the held-out predictions (5,972 listings in 200 shelters with 10 or more listings): each shelter boosts one animal in five, chosen by five rules.

| Who gets the boosts | Of RM 1,000, reaches a pet that really waited 100+ days |
|---|---|
| **Fur Boost ranking** | **RM 337** |
| Oldest animals first | RM 254 |
| Fewest photos first | RM 183 |
| Most photos first | RM 172 |
| Random choice | RM 175 |

The same replay with whole shelters resampled 2,000 times (`train/within.py`): the ranking lands RM 269 to 411, oldest first RM 201 to 322, random choice RM 136 to 224. The levels are uncertain because a few large shelters weigh heavily; the order is not: the ranking beats oldest-first by RM 83 (RM 46 to 122).

### Is it the page views or the picture?

A boost can buy two things: more people seeing a listing, or a better listing. We hoped the data could tell them apart in one place, and it cannot. 1,663 adoption covers are also in the Pawpularity data, so for those listings we know the real Pawpularity score, which PetFinder.my derives from page views (`python train/traffic.py emb docs/model/traffic.json`).

- Raw, popularity and waiting go together: 47% of the least popular fifth (Pawpularity 15) waited 100+ days, against 30% of the most popular fifth (Pawpularity 72).
- Inside the same rescuer and with the animal held fixed (1,001 listings of 201 rescuers), ten more points of real popularity go with −0.6 points of long-stay risk (standard error 0.8): no clear link.
- Add the look of the photo, scored by a head that never saw these pictures, and real popularity is worth +0.05 points (0.76), while ten points of predicted appeal go with −6.6 points (1.8).

That does not show that views do not matter. Four things stand in the way:

- **The sample is selected on the outcome.** 43% of the 1,663 listings with a known score waited 100+ days, against 26% of the other 13,330.
- **The real score is noisy.** The same picture appears twice inside the Pawpularity data 39 times, and the two scores correlate only 0.48 (95% interval 0.19 to 0.69; they differ by 12 points on average). Noise in a score pulls its coefficient towards zero.
- **So the interval understates what views could do.** As measured, the animal-fixed row allows up to −2.1 points per ten points of popularity; divided by that reliability, up to −4.3; and more inside a rescuer, where only 59% of the score's variation is left for the same noise. Without holding the animal fixed the same row is −1.8 (0.8).
- **The third row is close to zero almost by construction.** The look-of-the-photo score is trained to predict Pawpularity (the two correlate 0.32), so with both in the regression the real score keeps little but its noise.

What can be said: the look of the photo predicts the wait, and the noisy real page-view score adds nothing beyond it. Whether the views themselves shorten the wait is not identified here, and a long wait can itself add views. It is not an experiment. A boost here still starts with the cover photo, because that is the part with evidence behind it and it costs nothing; whether promotion works is a question only PetFinder.my can test.

### The same animal, a different cover

"A better picture goes with a shorter wait" can mean two things: adopters like the animal, or the picture is a good one. Only the second can be changed. To separate them, every photo of every listing was scored (58,311 photos, `notebook/fur-boost-cover-swap.ipynb`, built by `train/make_nb_cover.py`), and each animal's cover was compared with its own other photos.

The test was written down before the run. For the 6,518 listings with three or more photos (1,115 rescuers), the long stay is explained by the scores of the cover, the second and the third photo at once, inside the same rescuer and with the animal's fields held fixed. If only the animal mattered and every photo showed it equally well, the three would count the same. If photos simply mattered less the further down they sit, the second would count more than the third.

| One standard deviation worse on | Long-stay photo score | Appeal score (higher is better) |
|---|---|---|
| the cover photo | +5.81 points (±1.03) | −4.43 (±0.85) |
| the second photo | +1.95 (±0.68) | −1.59 (±0.70) |
| the third photo | +1.77 (±0.73) | −2.85 (±0.76) |
| **cover minus second** | **+3.86 (±1.33)** | **−2.84 (±1.22)** |
| second minus third | +0.18 (±1.06) | +1.26 (±1.10) |

The cover's score is the stronger predictor: it differs from the second photo's by 3.9 points (se 1.3), and the second counts like the third. Two dull explanations were open: the scoring head was fitted on covers and might simply suit them, and rescuers tend to lead with the photo that shows the animal best, so the cover's score might measure the animal with less noise. A second run of the same test (private Kaggle run, 23 December 2026; its figures are not yet in `docs/model/cover_swap.json`) fits the head on covers, on second photos and on third photos in turn.

| Scoring head fitted on | Cover minus second, points per standard deviation |
|---|---|
| covers (the table above) | 3.86 (±1.33) |
| second photos | 4.03 (±1.26) |
| third photos | 3.92 (±1.22) |

The gap is the same whichever slot the head learned from, and the score is as reliable in one slot as in another (0.69 for covers, 0.67 for second photos, 0.70 for third photos). So the gap is not an artefact of fitting on covers or of a cleaner measurement. It is still observational, and three limits remain:

- **The ratio is loose.** 5.81 / 1.95 is 3.0, with a 95% interval from 1.4 to 10 (Fieller, using the covariance implied by the standard error of the difference; 1.5 to 9.7 if the two were independent).
- **With the appeal score the pattern is weaker**: the difference is −2.8 (1.2), and the third photo (−2.9) counts more than the second (−1.6).
- **Against all the other photos together the cover is not ahead.** In the 8,491 listings with two or more photos, the cover's score (5.02, se 0.85) counts the same as the mean score of the others (5.10, se 0.90). `train/cover_check.py` repeats this locally with two networks, the score fitted once on covers and once on the other photos:

| Network, photo score fitted on | 2+ photos: cover minus mean of the others | Exactly 2 photos: cover minus second |
|---|---|---|
| MobileNetV3-small, covers | −0.4 (±1.0) | +1.4 (±2.3) |
| MobileNetV3-small, the other photos | −1.3 (±1.1) | −0.6 (±2.4) |
| CLIP ViT-L, covers | −0.1 (±1.2) | +3.7 (±2.9) |
| CLIP ViT-L, the other photos | −0.8 (±1.1) | +2.2 (±2.7) |

(8,491 and 1,372 listings; points per standard deviation of the cover score; `docs/model/cover_check.json`.) None of the eight differences is clear of its noise.

The long-stay score is fitted on covers of other rescuers only; the appeal score is fitted on the Pawpularity photos, leaving out the 1,664 that are also adoption photos (any photo of a listing, not only its cover, which is why this is not the 1,663 covers above), and it gives the same pattern, weaker.

What it is worth, said plainly:

- Only 34% of listings lead with their best-scoring photo.
- If the slot is what matters, a swap moves the better score into the cover slot and the worse one out, so it is worth at most the cover-minus-second figure times the gap between the two photos: about 0.9 points for the median listing and 1.7 on average, on a base of 28%.
- That is an upper estimate, and the true gain may be nothing: the best of several noisy scores always looks further ahead than it is. A third test ("holding the animal's best photo fixed, do listings whose cover falls short of it wait longer?") was dropped before the run for that reason: on stand-in data where no photo was special it still came out positive.
- It is a comparison, not an experiment. A rescuer who picks covers well may do other things well for that animal.

So the app no longer says a better cover could take "up to N points" off an estimate. The photo picker and Second Look quote this figure as an "at most", capped at the range seen in the listings, and call close scores a tie. The gain per animal is small; it is also free, needs no new photo, and PetFinder.my can check it directly: among listings whose cover is not their best-scoring photo, put that photo first on a random half and compare who is still waiting after 100 days. A gain of 1.7 points needs about 11,000 listings in each half to be seen four times out of five, and a gain of 1 point about 32,000.

### What a boost can buy that shortens the wait

A boost should pay for something that gets the animal home sooner. So everything a rescuer or a sponsor can change on a listing was compared inside the same rescuer, with the animal's age, species, mixed breed or not (one yes or no, breed code 307), sex, colour, size, coat and health held fixed (11,210 listings, 1,812 rescuers; `python train/levers.py docs/model/levers.json oof.npy`).

| What can be changed | Chance of waiting 100+ days | Reading |
|---|---|---|
| No adoption fee, against a fee | −5.2 points (±1.9) | Shorter wait, but it rests on few rescuers (see below) |
| Vaccinated | +1.9 (±1.6) | No difference seen |
| Dewormed | +1.7 (±1.5) | No difference seen |
| Sterilised | +9.7 (±2.5) | Longer wait |
| Listed as a group | +0.8 (±1.1) | No difference seen |
| Has a name | +1.0 (±2.4) | No difference seen |
| More photos (per 2.7 times as many) | −1.6 (±1.1) | No difference seen |
| Has a video | −1.0 (±2.2) | No difference seen |
| Longer description (per 2.7 times as many words) | −0.1 (±0.9) | No difference seen |
| A better photo in the cover slot (per standard deviation, see above) | −3.9 (±1.3) | Shorter wait |

Two things go with a shorter wait: the score of the photo that leads, and the adoption being free. Neither is proven to cause it. Vet care shows nothing, and sterilised animals wait longer, which is more likely about which animals a rescuer sterilises than about the operation. Vet care is still worth funding for the animal; it is just not what gets it home sooner, and the checkout now says so.

That is why a sponsor can cover the adoption fee, as a pledge charged only once an adoption has held for 14 days. The limits, stated plainly:

- 16% of listings ask a fee (median RM 100), so this lever exists for one animal in six.
- Small fees make no clear difference (+2.8 points, ±2.7, for fees up to RM 50 against free); larger ones do (+7.6, ±3.1, for RM 51 to 150).
- Split into the lower and the higher half of predicted risk, the effect keeps its sign and is no longer clear (−2.3, ±1.6, and −3.8, ±3.0).
- **It rests on a few dozen rescuers.** Only 361 of the 1,812 rescuers list both free and paid animals, and the regression weighs them like about 122 equal ones. Without the rescuers that carry most of the comparison the estimate shrinks: −4.9 (±2.2) without 5, −2.9 (±2.1) without 10, −1.0 (±2.1) without 20 (who hold 32% of it). Those intervals still include −5.2, so this shows how few rescuers decide the result, not that the effect is absent.
- **Twelve coefficients were tested in this regression**: the table's nine rows that come from it (the cover row is from the cover notebook) plus three "not sure" answers (vaccination, deworming, sterilisation) that the table leaves out. On its own the fee has p = 0.008 (0.007 when the fee is shuffled 2,000 times among each rescuer's listings); with Holm's correction for the twelve, p = 0.09, which no longer passes the usual 5% line. Sterilisation still does (0.002).
- **It does hold against more controls.** With a yes or no for every primary breed the figure is −5.8 (±1.9), and the same with age bands, state, colour and group size added. Leaving out one rescuer at a time gives a standard error of 2.0, close to the clustered 1.9.
- It is a comparison, not an experiment: a rescuer may waive the fee for animals that would have gone quickly anyway. Sponsored and waived fees are common in shelters elsewhere; what is added here is who gets it (the animals the model ranks as likely to wait) and when the money moves (only after an adoption has held for 14 days). Read the fee result as a lead worth an experiment, not as a measured effect.

### What other studies found, checked here

Published work on shelter listings comes from Australia and the United States. Before borrowing any of it, each claim was
repeated on the PetFinder.my listings, comparing animals of the same rescuer with the animal held fixed
(`train/outside.py`, 11,210 listings of 1,812 rescuers; the word rows use the 9,662 with an English description).

| Reported elsewhere | Chance of waiting 100+ days, here | Verdict |
|---|---|---|
| Words of restriction ("no kids", "only pet") go with a longer wait ([Nakamura et al. 2019](https://pmc.ncbi.nlm.nih.gov/articles/PMC6680599), 70,733 dogs) | −1.3 points (±4.6) | Not seen here |
| Words of risk ("protective", "shy") go with a longer wait ([ACM ACI, 38,694 profiles](https://dl.acm.org/doi/full/10.1145/3859975.3859976)) | +2.5 points (±1.7) | Not seen here |
| Saying who the animal gets along with goes with a shorter wait (same study) | +3.0 points (±2.4) | Not seen here |
| A listing with no adoption fee waits less ([programmes summarised by Best Friends](https://bestfriends.org/network/resources-tools/reduced-fee-adoptions-why-they-work)) | −4.8 points (±1.9) | Holds here |
| Black animals wait longer (mixed evidence) | +1.7 points (±0.7) | Holds here, small |

What it changed in the product. The wording results do not carry over, so the Profile Doctor does not police those words.
The fee result does (361 rescuers list both free and paid animals), so a boost for a paid listing can offer to cover its adoption fee. The −4.8 here and the −5.2 in the lever table are the same comparison with slightly different things held fixed (this script has no terms for a name, a video, colour or "not sure" answers, and codes size and coat more coarsely); the fragility checks under the lever table apply to both.
Black animals wait a little longer and the app model already sees it: it predicts 28.0% for them against 28.1% observed, and a
one-in-five budget reaches 43% of their long-stayers against 44% for the rest. These are comparisons, not experiments: a
rescuer may waive the fee for a different kind of animal.

### What a gift loses on the way, and how it is asked for

The funds simulation (`train/funnel.py`) charges RM 1 per FPX gift: a RM 10 gift loses 10% and the median month loses 5% of
its gifts. Two cheaper rails are reported on the same simulated months.

| Payment fee | Lost from gifts (median month) | Reaches shelters per 1,000 users (5th, median, 95th percentile) |
|---|---|---|
| FPX, RM 1 per gift | 5.0% | RM 261, 485, 809 |
| QR payment, 0.5% of the gift | 0.5% | RM 267, 499, 835 |
| A partner brand pays the fees | 0% | RM 268, 500, 838 |

This page used to call FPX at RM 1 the most expensive rail and 0.5% the price of QR. Published prices, read in December 2026, say otherwise:

- **FPX can cost more than RM 1.** Stripe Malaysia lists FPX at "3% + MYR 1.00" ([pricing](https://stripe.com/en-my/payments/pricing)): on the median simulated month (15 gifts, RM 300) that is RM 24, or 8%, not RM 15. [Billplz's comparison](https://main.billplz.com/blog/products/toyyibpay-billplz-payment-gateway-comparison) puts consumer FPX at MYR 1.00 on toyyibPay Standard (the simulation's price; free on its plan for non-profits) and MYR 1.25 on Billplz Basic.
- **0.5% by QR is a floor.** It is the rate Touch 'n Go eWallet charges merchants on each payment [from 1 January 2027](https://support.tngdigital.com.my/hc/en-my/articles/65451091281049-What-is-changing-for-me-as-a-merchant). Through a gateway QR is dearer: the same comparison gives DuitNow QR on toyyibPay at "1.00% or MYR 1.00 per transaction" and Billplz wallets at 1.5%. Read the QR row as 0.5% to 1.5%, or RM 1.50 to RM 4.50 on the median month.

Covering every fee would cost a partner RM 15 a month per 1,000 users by FPX at RM 1 and RM 1.50 by QR at 0.5% (RM 3 at 1%), and it lets the page say that every ringgit reaches
the animal. In a field experiment with 40,000 letters that message raised the share who gave from 3.4% to 8.6%
([Gneezy, Keenan and Gneezy, Science 2014](https://rady.ucsd.edu/_files/faculty-research/uri-gneezy/Science-2014-Gneezy-632-5.pdf));
the simulation does not count that lift, because it was measured on mail in the United States.

The checkout asks for whole things (a deworming dose, a week of food, a vaccination) with the price underneath,
and keeps a free amount behind a link. A study with 8,673 participants found that a whole monthly unit raised 57% more than
asking for cash and that a small daily unit raised less
([Epperson, reported by the Chronicle of Philanthropy](https://www.philanthropy.com/article/want-57-bigger-gifts-how-you-frame-the-ask-matters-research-shows)).
The prices are our examples and probably too high: SPCA Selangor says "RM30 feeds and shelters a rescued pet for one month" ([donate page](https://www.spca.org.my/what-you-can-do-to-help/donate/)), while the demo asks RM 20 for a week of food and prices its goals at RM 8 per shelter day (`docs/js/sponsor.js`). A real shelter must set its own.
When a goal is within RM 50, the card and the checkout offer to finish it; giving rises as a goal gets close
([Cryder, Loewenstein and Seltman](https://www.cmu.edu/dietrich/sds/docs/loewenstein/GoalGradBeh.pdf)). The receipt says
plainly that a gift is tax-deductible in Malaysia only through a shelter approved under subsection 44(6). SPCA Selangor, for one, states that cash donations are tax-exempt and mails an official receipt (same page).

### A better photo network that still fits in a browser

Until 23 December 2026 the app read the cover photo with MobileNetV3-small (3.7 MB). `notebook/fur-boost-small-photo-networks.ipynb` (Kaggle GPU, one hour) compares eight networks of 1.5 to 39 million parameters on the same photos, exports each to ONNX with 8-bit weights and checks the exported file against PyTorch. The four best were then put inside the app model, everything else equal (`PHOTO_FEATURES=... python train/app_model_v2.py`).

| Network | Parameters | File, 8-bit weights | Long stay from the cover alone (AUC) | Appeal head (R²) | App model (AUC) | App model without the rescuer count |
|---|---|---|---|---|---|---|
| MobileNetV3-small (before) | 1.5 M | 3.7 MB | 0.671 | 0.166 | 0.777 | 0.758 |
| TinyCLIP ViT-8M | 8.1 M | 9.2 MB | 0.666 | 0.158 | | |
| EfficientNet-B0 | 4.0 M | 16.0 MB | 0.692 | 0.202 | | |
| MobileCLIP-S0 image tower | 10.9 M | 37.5 MB | 0.700 | 0.211 | | |
| MobileCLIP-S1 image tower | 21.0 M | 71.9 MB | 0.710 | 0.241 | 0.783 | 0.766 |
| **DINO ViT-S/16 (the app now)** | 21.7 M | **23.2 MB** | 0.706 | 0.234 | **0.784** | **0.766** |
| DINOv2 ViT-S/14 | 21.6 M | 23.1 MB | 0.714 | 0.255 | 0.784 | 0.766 |
| TinyCLIP ViT-39M | 39.4 M | 44.7 MB | 0.710 | 0.216 | 0.786 | 0.769 |

- The gain of DINO ViT-S/16 over the old network is +0.007 with the rescuer count (standard error 0.002 over 300 resamples of whole rescuers) and +0.008 without it (0.001), so it passes the rule that rejected the five ideas above. Inside a shelter the AUC goes from 0.802 to 0.814 and the reach with a 20% budget from 1.86× to 1.92×.
- DINO ViT-S/16 and DINOv2 ViT-S/14 tie in the app model. The first was kept because its 8-bit file stays closer to the original (cosine similarity with the PyTorch embedding 0.997 against 0.981; a head trained on PyTorch embeddings scores 0.701 on the 8-bit ones against 0.703, where DINOv2 drops from 0.715 to 0.711) and it is faster (59 ms against 77 ms per photo on the notebook's CPU).
- TinyCLIP ViT-39M is 0.002 better at twice the download, which is inside the noise.
- The photo picker gains more than the risk model: its appeal head now explains 23% of the variance of the Pawpularity score out of sample, against 16% before, and orders two clearly different photos correctly 75% of the time, against 70%.
- The cost is the download: a 23 MB network file instead of 3.7 MB (about 26 MB with the runtime), fetched only when someone adds a photo and kept in the browser's Cache storage afterwards. The rest of the app is unchanged in size. The network now also calls a darkened copy of a photo the same picture, which the old one did not.

## Every photo, six image networks
The same notebook compares six pretrained networks, each fed the cover photo, the mean over all the listing's photos, or both, inside the app-style model (form + description score + photo score):

| Photo features | AUC | Within-shelter AUC | Reach, 20% budget |
|---|---|---|---|
| No photo | 0.767 | 0.784 | 1.74× |
| MobileNetV3-small, mean of all photos | 0.781 | 0.816 | 1.85× |
| ConvNeXt-tiny, cover + mean | 0.790 | 0.829 | 1.94× |
| DINOv2 ViT-B, cover + mean | 0.792 | 0.826 | 1.88× |
| ConvNeXt-B (ImageNet-22k), mean | 0.797 | 0.834 | 1.96× |
| Swin-L (ImageNet-22k), cover + mean | 0.797 | 0.835 | 1.93× |
| **CLIP ViT-L, cover + mean** | **0.804** | **0.859** | **2.01×** |

Is it the number of photos or the size of the network? The size. The app model retrained with other photo features and everything else equal (`PHOTO_FEATURES=... python train/app_model_v2.py`, local run):

| Photo score of the app model built on | AUC | Within-shelter AUC | Reach, 20% budget |
|---|---|---|---|
| MobileNetV3-small, cover photo (the app until 23 December 2026) | 0.777 | 0.802 | 1.86× |
| MobileNetV3-small, mean of all photos | 0.778 | 0.801 | 1.85× |
| CLIP ViT-L, cover photo | 0.793 | 0.837 | 2.01× |
| CLIP ViT-L, mean of all photos | 0.796 | 0.837 | 1.95× |

Averaging every photo adds nothing measurable over the cover alone, with the small network or the large one, so the app keeps reading the cover. A larger network does help, but CLIP ViT-L is about 300 MB of weights; the app's network was 3.7 MB when this table was made.

Is CLIP reading the answer? It was trained on images with captions and can read, and some rescuers write on their photos. We wrote "ADOPTED", "RESERVED" and neutral words on 3,000 real photos and trained a detector on the CLIP features. On photos it had not seen it finds 100% of the written ones and flags 0.1% of the untouched ones. Run over the data, it finds words on 95 of 58,311 photos (73 listings). It does find real cases (photos stamped "ADOPTED" or "BOOKED!"), but they are rare. Without those listings the gain from CLIP is the same: +0.037 AUC and +0.074 within-shelter AUC, against +0.037 and +0.075 on all listings. With the 64 directions that writing moves the most removed from the features, a detector can no longer tell written photos apart (AUC 0.53) and the model keeps 0.801 / 0.855. So the gain comes from what the photos show.

The scenario row is not a temporal test, because the data has no dates. Each rescuer's listings are split at random into two halves and a pet sees only how the other half ended: AUC 0.872 using every listing of the other half, 0.851 leaving out likely litter-mates and batch posts. That history does not help to rank animals inside one shelter, since they all share it.

### An honest finding
Listings with 5 or more photos are 9.2 points less likely to wait 100+ days. Comparing pets from the **same rescuer**, species and age band, the gap is +0.1 points.
Photos and long descriptions mostly signal a good rescuer. That is why Profile Doctor calls its tips "edits to try" and lets the shelter record which saved animals were adopted instead of promising an effect.

## Notebook
The full analysis, end to end: [notebook/fur-boost-analysis.ipynb](notebook/fur-boost-analysis.ipynb) ([executed on Kaggle](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps)).

## Reproduce
1. Download the competition data into `data/` (it is not included here, by the competition rules).
2. `pip install pandas scikit-learn lightgbm onnxmltools onnxruntime`
3. `python train/baseline.py`, then `python train/export_app.py` (writes `app/longstay.onnx`; copy it to `docs/model/`).
   Then `python train/onnx_to_trees.py docs/model/longstay.onnx docs/model/longstay_trees.json` writes the trees the app scores in JavaScript and checks them against ONNX Runtime.
4. `python train/botfilter.py` and `python train/funnel.py` rebuild the bot stress test and the funds simulation (no data needed).
   `python train/outside.py docs/model/outside.json oof.npy` repeats the outside-studies checks (`OOF_OUT=oof.npy python train/app_model_v2.py ...` writes the held-out scores it reads).
   `python train/leakage.py docs/model/leakage.json` rebuilds the random-folds comparison (20 seconds).
   `python train/within.py oof.npy docs/model/within.json` shows how much the within-shelter numbers rest on a few shelters (3 seconds), and
   `python train/cover_check.py docs/model/cover_check.json "MobileNetV3-small=emb/adopt_mobilenet_v3_small.npy,views/mnv3s_mean.npy" "CLIP ViT-L=views/clipl_cover.npy,views/clipl_mean.npy"`
   repeats the special-slot check (20 seconds; `views/` is the output of the every-photo notebook; `mnv3s_mean.npy` is the mean MobileNetV3-small embedding of each listing's photos, which no script in this repository writes yet).
   `python train/photo_twins.py emb docs/model/twins.json` rechecks the cover-photo finding without the photos shared with Pawpularity, and `python train/audit.py emb views/clipl_both.npy,views/swinl_both.npy docs/model/audit.json` reruns the full model five ways (it needs the photo views of the every-photo notebook).
5. Photo models: run `notebook/fur-boost-photo-embeddings.ipynb` and `notebook/fur-boost-small-photo-networks.ipynb` on Kaggle with a GPU and download their outputs to `emb/` (the second gives `adopt_dinos16.npy`, `paw_dinos16.npy` and `dinos16_int8.onnx`, which is the app's `docs/model/photo_backbone.onnx`), then `python train/photo_model.py emb` and `python train/photo_head.py emb data/paw_train.csv docs/model/photo_head.json`.
   With `emb/` in place, `python train/app_model_v2.py emb docs/model tests/fixtures/text_scores.json` trains the app model that reads the form, the description and the cover photo, prints the table above and writes every model file the app loads (about 50 seconds on 4 cores).
   `pip install catboost`, then `python train/full_model.py emb ladder.json` rebuilds the step-by-step table, the three-split check and the history scenario (about 4 minutes) with the ConvNeXt-tiny cover features: 0.800 / 0.827.
   `notebook/fur-boost-cover-swap.ipynb` (built by `python train/make_nb_cover.py`; Kaggle with a GPU, about 50 minutes) scores every photo and prints the cover, second and third photo comparison; its figures are in `docs/model/cover_swap.json`.
   For the published table, run `notebook/fur-boost-photo-views.ipynb` on Kaggle (GPU and internet, about an hour). It embeds every photo with six networks, runs the words-on-photo check and calls `full_model.py` with `PHOTO_VIEWS` set to its two best feature files.
6. Serve `docs/` with any static server, for example `python -m http.server -d docs`.

## Code
The app is plain HTML, CSS and JavaScript modules with no build step and no framework (`docs/`):

| File | What it does |
|---|---|
| `js/model.js` | The scorer: listing → model input, description score, 400 trees, and the explanation. No DOM code, so Node runs it too |
| `js/doctor.js`, `js/shelter.js`, `js/photo.js` | Profile Doctor, the saved shelter list, and the cover photo picker (the only part that loads ONNX Runtime) |
| `js/sponsor.js`, `js/quest.js` | Sponsorship demo with simulated checkout; Paw Quest with the bot check |
| `js/impact.js`, `js/about.js`, `js/home.js` | Calculators, model facts and the overview numbers, all read from `model/*.json` |
| `js/portrait.js` | Drawn pet portraits built from species, coat colour and name |
| `js/charts.js`, `js/icons.js`, `js/dom.js`, `js/tabs.js`, `js/main.js` | Line chart with hover and table view, icon set, helpers, navigation, start-up |
| `style.css` | Design tokens for the light and dark themes, then components |

## Tests
`node --test` runs the unit tests of the scorer (`tests/model.test.mjs`): the JavaScript trees against LightGBM, the description score against scikit-learn, and the explanation. No browser and no data are needed.

`tests/smoke.py` drives the app in a real browser on a desktop and a phone-sized screen: every tab, the examples and the explanation, the shelter list, the checkout, the Paw Quest limits, the calculators and charts, the photo picker (including a picture saved twice), a check that the JavaScript scorer matches ONNX Runtime, the theme switch, and an accessibility scan (WCAG 2 A and AA, with axe-core) in both themes.

```
node --test
python -m http.server 8765 -d docs &
pip install playwright && playwright install chromium
python tests/smoke.py http://localhost:8765/
```

Both run on every push (`.github/workflows/test.yml`).

## License
Code: MIT. Documentation: CC BY 4.0. ONNX Runtime Web (vendored in `docs/vendor/`) is MIT licensed by Microsoft. The line icons are from Feather (MIT).
