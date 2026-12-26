# Fur Boost: the analysis

The long version of what the [README](README.md) summarises: how the model was built and validated, how we attacked our own number, and what the data can and cannot say about each thing a boost might pay for. To rerun any of it, see [REPRODUCE.md](REPRODUCE.md). Every figure is either in a file under `docs/model/` or printed by the script or notebook named beside it.

## Contents

1. [What the app does, in detail](#what-the-app-does-in-detail)
2. [Model](#model)
3. [The app model on rescuers it never saw, and simple baselines](#the-app-model-on-rescuers-it-never-saw-and-simple-baselines)
4. [Where the model is weaker](#where-the-model-is-weaker)
5. [Could the score be flattering?](#could-the-score-be-flattering)
6. [We attacked our own number](#we-attacked-our-own-number)
7. [How long, not only whether](#how-long-not-only-whether)
8. [What we tried and did not keep](#what-we-tried-and-did-not-keep)
9. [Where RM 1,000 of boosts lands](#where-rm-1000-of-boosts-lands)
10. [Is it the page views or the picture?](#is-it-the-page-views-or-the-picture)
11. [The same animal, a different cover](#the-same-animal-a-different-cover)
12. [What goes with a shorter wait, of the things a boost can buy](#what-goes-with-a-shorter-wait-of-the-things-a-boost-can-buy)
13. [What other studies found, checked here](#what-other-studies-found-checked-here)
14. [When to help, and whom the list misses](#when-to-help-and-whom-the-list-misses)
15. [What a gift loses on the way, and how it is asked for](#what-a-gift-loses-on-the-way-and-how-it-is-asked-for)
16. [A better photo network that still fits in a browser](#a-better-photo-network-that-still-fits-in-a-browser)
17. [Every photo, six image networks](#every-photo-six-image-networks)
18. [An honest finding](#an-honest-finding)
19. [Limitations](#limitations)

## What the app does, in detail

The short version is in the [README](README.md#what-it-does). This is the full description of each tab.

For scale: 80,412 stray dogs were caught in Malaysia in 2025, the deputy housing and local government minister said ([Bernama, 16 November 2026](https://www.bernama.com/en/general/news.php?id=2635168)).

Everything runs in the browser, with no server and no tracking. The first visit downloads about 0.3 MB compressed (0.8 MB uncompressed): the risk model and the description model are scored by plain JavaScript. The photo network and the ONNX runtime (about 26 MB together) are fetched only when someone uses the photo picker, and are then kept in the browser's Cache storage. Hosting costs RM 0 up to about 33,000 monthly users on GitHub Pages (see [COST.md](COST.md)); payments would run at a payment provider, not on this page.

- **Profile Doctor** (free for shelters; no price is set): reads the form, the description and the cover photo, estimates the chance a listing is still waiting after 100 days, shows which parts of the listing move the estimate compared with a typical one, and ranks edits to try. It writes the description out with the lines those edits ask for, ready to copy. One-click examples fill the form, and **My shelter list** ranks the listings a shelter saves, flags who to boost first with a 20% budget, lets the shelter record which saved animals were adopted (its own record, not a test of the model) and exports the list as CSV (kept on the device). The **cover photo picker** scores a pet's photos on the device, stars the one to lead with and says what moving it to the front is worth, using the figure measured on real listings (see [The same animal, a different cover](#the-same-animal-a-different-cover)); the photo it stars feeds the risk estimate.
- **Sponsor a Long-Stayer** (fundraising): ranks a shelter's animals by risk each week. Donors read a plain label ("Likely to wait 100+ days", "May wait 100+ days", "Likely to find a home sooner"), with the percentage only in small print beside it. A boost starts with a check of the cover photo, because in the data the look of the photo predicts the wait and it costs nothing to change; whether more page views shorten the wait cannot be told from these data (see [Is it the page views or the picture?](#is-it-the-page-views-or-the-picture)). A sponsor can also **pledge toward the adoption fee** of a paid listing, alone or pooled from part pledges. Once the whole fee is pledged the card reads "Fee sponsored"; interview and home check still apply. The pledge is charged only when a 14-day return window after the adoption has closed. It stands again if the animal is returned, is cancelled on a transfer or death, and lapses after 90 days without an adoption. Charging later needs a card authorisation or a bank e-mandate; FPX and DuitNow QR are pay-now and cannot charge later. Outcomes (adopted, returned, transferred, died) are recorded by shelter staff in a dialog that shows what each does to gifts and pledges; a real version needs a staff sign-in, which the demo lacks. Each goal is priced from the animal alone (age, breed, health, care: need × expected extra days in care), never from how the listing is written, so deleting photos or the description cannot raise the money a listing asks for. When an animal leaves, unspent gifts move down the list, capped at each goal, and the ledger shows every move. The sandbox checkout issues a receipt. No real money moves. The animals are drawn portraits built from each listing, so the demo shows no real pet and no competition photo.
- **Paw Quest** (community): small tasks that release a sponsor's matching pool only after the shelter confirms them (the pool is hypothetical: no sponsor has signed, and it is in no total). The device checks what it can: a share or copy that completed, a rewritten description of 15 words or more that is not the old text again, a weekend foster offer with real dates. A photo-day sign-up cannot be checked and says so. In **Second Look** a volunteer goes through a long-stayer's photos and says which should lead: the cover's score predicts the wait best, and only one listing in three leads with its best-scoring photo (see [The same animal, a different cover](#the-same-animal-a-different-cover)). The photo network checks that at least two of the photos can be judged (not too dark, blurry or small) and that they are different pictures not handed in before. It then names the cover and the measured gain, or says the current cover is fine. The device cannot tell whether it is the right animal, so every paw waits for the shelter. A timing check for scripted presses, a daily cap of five actions and the shelter's confirmation keep scripts out. An earlier behaviour model was removed (it missed careful scripts and could pause honest users); the tab shows its stress test. With the cap and the confirmation alone, the same simulation's arithmetic puts about 1% of the pool in bots' hands, against 84% with no control: 25 bot actions against 1,900 honest ones, worked out from `train/botfilter.py` with the model taken out, not a row of `docs/model/botfilter.json`.
- **Impact**: a calculator built on the measured targeting gain (the Impact calculator defaults to the cross-validated 1.88× the long-stayers random choice reaches inside the same shelter, 1.66× to 2.13×, and offers 1.55× on rescuers set aside; see [The app model on rescuers it never saw, and simple baselines](#the-app-model-on-rescuers-it-never-saw-and-simple-baselines)), the measured curve at every budget against two simpler rules (with a 20% budget the ranking reaches 38% of a shelter's long-stayers, boosting the oldest first 29%, random choice 20%), and funds raised per 1,000 monthly users: RM 247 from gifts alone in the expected case (RM 57 to RM 304), 95% of each gift by FPX ([COST.md](COST.md)).
- **How it works**: the model's validation, a calibration chart and the step-by-step table (in [Model](#model)), all drawn from the model files.

The interface works on phones, follows the device's light or dark theme (with a switch in the header) and passes an automated WCAG 2 A/AA scan in both themes.

## Model

| Model | Metric | Value |
|---|---|---|
| Adoption speed (LightGBM + TF-IDF→SVD text) | QWK | 0.379 |
| Long stay (AdoptionSpeed = 4), form only (28 inputs, nothing about the rescuer, monotone) | AUC / within-shelter AUC / Brier | 0.743 / 0.734 / 0.171 |
| Long stay, app model: form + description score, no photo | AUC / within-shelter AUC / Brier | 0.746 / 0.763 / 0.170 |
| Long stay, app model: form + description score + cover photo score (**the model the app ships**) | AUC / within-shelter AUC / Brier | 0.769 / 0.812 / 0.164 cross-validated with folds grouped by linked rescuers; 0.748 / 0.727 / 0.180 on the fifth of rescuers set aside |
| The earlier app model, which also read the rescuer's listing count (**not shipped**) | AUC / within-shelter AUC / Brier | 0.779 / 0.822 / 0.161 cross-validated; 0.767 / 0.725 / 0.174 on the fifth set aside. First published, with rescuer-only folds and no fixed seed, as 0.784 / 0.814 / 0.160 |
| Long stay, full offline model (35 more listing features, shelter profile, text scores, CLIP ViT-L and Swin-L features of the cover and of all the photos, LightGBM + CatBoost) | AUC / within-shelter AUC | 0.819 / 0.861 (three splits: 0.817 / 0.862). Laptop rerun: AUC 0.820 (95% interval 0.801 to 0.841) / 0.860. On the locked fifth of rescuers: AUC 0.798 (0.771 to 0.823) / 0.798. Only the AUC has an interval (`docs/model/headline.json`, `full_model_offline`, copied from `docs/model/audit.json`) |
| Scenario: the platform also knows how each rescuer's other listings ended | AUC | 0.85 to 0.87 |

The target everywhere is `AdoptionSpeed` = 4: not adopted within 100 days of listing. That includes animals never adopted in the data window.
Validation uses 5-fold cross-validation grouped by linked rescuers: accounts linked by a copied cover photo or a copied description count as one group, so no shelter and no pair of linked accounts appears in both train and test. LightGBM has a fixed seed (0). `train/app_model_v2.py`, which trains the shipped model once, and `train/headline.py`, which adds the intervals, the test on rescuers set aside and the baselines, use the same folds, seed and inputs, so `docs/model/model_meta.json`, `docs/model/impact.json` and `docs/model/headline.json` hold one set of numbers (`headline.json`, `shipped_check`: largest gap 4e-16). The full offline model's rows are from the first published run, with folds grouped by `RescuerID` only and no fixed seed. The description score (a logistic model on 2,000 words and word pairs; words that give away the outcome, such as "adopted", are removed, and a term must be used by at least 20 different rescuers) and the cover photo score (a logistic model on the embedding of a DINO ViT-S/16 network) are fitted inside each training fold, so the final model never sees a score that knew the answer.

**The app model reads nothing about who lists.** Until 26 December 2026 it had a 29th form input, the number of listings the rescuer has on the site. It was removed for three reasons. A new or one-time rescuer has no history, and 6,353 of the 14,993 listings come from rescuers with three listings or fewer. The count was taken over the whole table, so for an early listing it included animals posted later, which a live platform cannot know. And a model that leans on who lists is less fair and less portable: it scores the shelter, not the animal, and it does not carry over to another site. The cost, measured on the same folds with the same rescuers resampled for both models (`headline.json`, `with_rescuer_count_not_shipped`): 0.010 of AUC in cross-validation (−0.010 (−0.024 to +0.004), an interval that includes zero) and 0.020 on the fifth set aside (−0.020 (−0.037 to −0.005), clear of zero). The reach with a 20% budget, the figure the product is built on, did not fall: 1.88× with or without the count in cross-validation, and 1.55× without it on the fifth set aside against 1.55× as first reported with it. [What the rescuer's listing count was worth](#what-the-rescuers-listing-count-was-worth) has the table.

Within-shelter AUC compares animals of the same shelter only (shelters with 10 or more listings), which is what a shelter's own ranking needs. The Brier score of always predicting the base rate is 0.202.
Calibration by decile (app model with cover photo): predicted 0.202 → observed 0.190, predicted 0.419 → observed 0.398, predicted 0.705 → observed 0.678.
With a 20% budget inside each shelter, the ranking reaches 1.88× the long-stayers that random choice reaches (1.74× with no photos, 1.71× from the form alone): `docs/model/impact.json` (`within_shelter_lift_20`, `within_shelter_lift_20_no_photo`, `within_shelter_lift_20_form_only`) and `docs/model/model_meta.json` (`results`), which equal `docs/model/headline.json` (`cross_validated.reach20_x`, 1.66× to 2.13×; `baselines[].reach20_x`). Across six seeds the app model's reach runs from 1.87× to 1.90×, and across five ways of dealing the linked groups into folds from 1.88× to 1.91× (`reach_across_seeds`, `fold_assignment_check`), so the two smaller steps are close to that noise. On the fifth of rescuers locked away the app model reaches 1.55× (`locked.reach20_x`; 95% interval 1.22× to 2.05×). See [The app model on rescuers it never saw, and simple baselines](#the-app-model-on-rescuers-it-never-saw-and-simple-baselines). The full offline model reaches 2.05× in the Kaggle run (2.05× averaged over three splits) and 2.03× in the laptop rerun, and 1.85× on the locked fifth of rescuers, with no interval (`docs/model/audit.json`); it is the first published run and it reads the rescuer's listing count and shelter profile.

**How much the within-shelter numbers rest on a few shelters** (`python train/within.py oof.npy docs/model/within.json`, on the shipped model's held-out scores: linked-group folds, fixed seed, no rescuer input). The within-shelter AUC and the reach pool every pair of one long-stayer and one other animal of the same shelter, so large shelters with both kinds dominate: of the 200 shelters with 10 or more listings, one supplies 33% of the pairs and five supply 64% (as much weight as about 7 equal shelters), and 68 shelters (1,287 listings) have a single outcome and say nothing about the ordering.

| Inside the same shelter, app model | Value | 95% interval, whole shelters resampled 2,000 times | Without the five largest shelters | Locked fifth of rescuers (95% interval) |
|---|---|---|---|---|
| Within-shelter AUC (every pair counts once) | 0.812 | 0.783 to 0.832 | 0.783 | 0.727 (0.604 to 0.822) |
| Within-shelter AUC, every listing counts once | 0.787 | 0.756 to 0.812 | 0.767 | not computed |
| Within-shelter AUC, every shelter counts once | 0.746 | 0.709 to 0.783 | 0.742 | 0.699 |
| Reach with a 20% budget, against random choice | 1.88× | 1.69× to 2.09× | 1.79× | 1.55× (1.22× to 2.05×) |

The last column is from `docs/model/headline.json` (`locked.same_shelter_auc`, `locked.reach20_x`): the app model trained on the other four fifths of the rescuers and scored on the locked fifth, where only 37 shelters (797 listings) have 10 or more listings, which is why its interval is wide. The first three columns are from `docs/model/within.json`, which resamples whole shelters; `docs/model/headline.json` resamples linked rescuer groups and gives 0.774 to 0.832 for the pair-weighted AUC and 1.66× to 2.13× for the reach. Without the largest shelter the pair-weighted figure is 0.806.

So a typical shelter should expect less than the pooled 0.812: the pooled figure is carried by a handful of large shelters, the plain mean over the 132 shelters that have both outcomes is 0.746, and on rescuers the model never saw the pooled figure was 0.727. The same weighting applies to the full model's 0.861 and 2.05×.

What each step adds to the full offline model (`train/full_model.py`). This table is the first published run: folds grouped by `RescuerID` only, no fixed seed, and a form of 29 inputs that includes the rescuer's listing count, which the app model no longer reads. It is not like for like with the app model's rows above.

| Step | AUC | Within-shelter AUC | Reach, 20% budget |
|---|---|---|---|
| Form only: 29 inputs with the rescuer's listing count, monotone | 0.764 | 0.733 | 1.71× |
| + 35 more listing features | 0.773 | 0.756 | 1.73× |
| + shelter profile (no outcomes) | 0.775 | 0.780 | 1.77× |
| + description text | 0.777 | 0.793 | 1.81× |
| + photos: cover and all photos (CLIP ViT-L, Swin-L) | 0.817 | 0.861 | 2.04× |
| Full model: slower LightGBM + CatBoost, ranks averaged | 0.819 | 0.861 | 2.05× |

This table is the Kaggle run of `notebook/fur-boost-photo-views.ipynb` ([executed on Kaggle](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks)), where the large image networks need a GPU. Kaggle's library versions differ from the ones behind the first table, which is why the form-only row moves in the third decimal.
Photos are the largest single step. Alone, with no form data, they rank animals inside a shelter better than the whole form does (within-shelter AUC 0.840 against 0.733).

## The app model on rescuers it never saw, and simple baselines

Everything in this section is read from `docs/model/headline.json`, written by `python train/headline.py emb docs/model/headline.json`. The script rebuilds the app model in memory (the same 28 form inputs, text and photo scores refitted inside each training part, the same seed) and changes no shipped file. Its 5 folds are grouped by linked rescuers: accounts linked by a shared cover photo or a copied description count as one group, as in `train/audit.py`, and a group never falls on both sides of a fold. `train/app_model_v2.py` uses the same folds and seed when it trains the shipped model, so the cross-validated figures here are the ones in `docs/model/model_meta.json` (`shipped_check`). Intervals are 95%: the same linked groups resampled 1,000 times.

**What changed, and what the earlier figures were.** Three things, in order.

1. *Linked accounts.* The first version of this check let linked accounts fall on both sides of a fold: its folds were grouped by `RescuerID` alone, so 1,535 listings sat in 21 linked groups that straddled folds. An independent audit found it.
2. *The seed.* The first published run set no LightGBM seed. Its figures were AUC 0.784, same-shelter AUC 0.814, Brier 0.160 and reach 1.92× (`published_check`; recorded, not rerun). Between that run and a seeded one, a single listing's score moved by up to 0.14.
3. *The rescuer's listing count.* The model behind those figures, and behind the 0.779 / 0.767 that replaced them, read how many listings the rescuer has on the site. The shipped model does not ([below](#what-the-rescuers-listing-count-was-worth)).

The shipped model was trained once, with seed 0, on the linked-group folds and without the count: AUC 0.769, same-shelter AUC 0.812, Brier 0.164 and reach 1.88× (`cross_validated`). On folds grouped by `RescuerID` only the same model gives 0.766, 0.803, 0.164 and 1.89× (`cv_rescuer_folds_as_first_published`). Four other ways of dealing the same linked groups into 5 folds gave AUC 0.765 to 0.769, same-shelter AUC 0.801 to 0.813 and reach 1.88× to 1.91× (`fold_assignment_check`); the fold assignment moves the figures more than the seed does. With LightGBM seeds 0 to 5 the AUC runs from 0.768 to 0.769 and the reach from 1.87× to 1.90× (`reach_across_seeds`). One listing's held-out score moves with the seed by 1.1 points at the median, 4.9 at the 95th percentile and 17.8 at most (`score_movement_vs_seed_0`), so a risk shown as 54% is not known to the point. The audit's own rerun of the earlier model gave 0.776, 0.805 and 1.84×; this script did not reproduce those exactly, because the result depends on which groups share a fold.

**Definitions.** *Reach* is computed within each shelter (`RescuerID`) of 10 or more listings: the shelter boosts the top 20% of its own listings by score (rounded, at least one), and the long-stayers among them, summed over those shelters, are divided by the number a random pick of the same size inside each shelter reaches on average. 1.0× is random choice. *Same-shelter AUC* is pair-weighted: every pair of one long-stayer and one other animal of the same shelter counts once, so one shelter holds 33% of the pairs; the unweighted mean of the per-shelter AUCs is lower, 0.746 against 0.812 (`same_shelter_auc_unweighted_shelter_mean`), and without the largest shelter the pair-weighted figure is 0.806. The fairness table uses one global 20% budget over all listings unless a column says "inside the shelter".

**What the target is** (`target`). 4,197 of 14,993 listings are `AdoptionSpeed` 4 (28.0%): not adopted within 100 days of listing, which includes animals never adopted inside the data window.

### Cross-validation against rescuers locked away

One rescuer group in five was set aside by a hash of its id (the lock of `train/audit.py`). The app model was trained on the others (12,390 listings) and scored on the locked ones. The fifth was set aside before the final figures; the photo network had been chosen earlier using all rescuers, so this is a stricter check, not a perfectly untouched one.

| App model (shipped: no rescuer input) | Cross-validated, 5 folds grouped by linked rescuers (`cross_validated`) | Locked fifth, set aside before the final figures (`locked`) |
|---|---|---|
| Listings, rescuers | 14,993, 5,595 | 2,603, 1,096 |
| Long-stay rate | 28.0% | 30.9% |
| AUC | 0.769 (0.755 to 0.782) | 0.748 (0.713 to 0.781) |
| Same-shelter AUC | 0.812 (0.774 to 0.832) | 0.727 (0.604 to 0.822) |
| Brier score | 0.164 (0.152 to 0.175) | 0.180 (0.165 to 0.196) |
| Brier score of always predicting the base rate | 0.202 | 0.215 |
| Reach with a 20% budget inside each shelter, against random choice | 1.88× (1.66× to 2.13×) | 1.55× (1.22× to 2.05×) |
| Share of those shelters' long-stayers reached | 37.6% (33% to 43%) | 30.5% (24% to 41%) |
| Same-shelter AUC, unweighted mean over shelters with both outcomes (shelters) | 0.746 (132) | 0.699 (23) |
| Share of the same-shelter pairs held by the largest shelter | 33% | 23% |
| Calibration slope | 0.94 (0.88 to 1.01) | 0.82 (0.69 to 0.94) |
| Shelters with 10 or more listings (listings in them) | 200 (5,972) | 37 (797) |

How to read it:

- **The model is weaker on rescuers it never saw.** AUC falls from 0.769 to 0.748, the same-shelter AUC from 0.812 to 0.727 and the reach from 1.88× to 1.55×. The intervals overlap, and the locked same-shelter figures rest on 37 shelters, so the size of the drop is uncertain; its direction is the same on every row.
- **On the locked fifth the scores are too spread out.** The calibration slope there is 0.82 (0.69 to 0.94), an interval that excludes 1, against 0.94 (0.88 to 1.01) in cross-validation: on rescuers it never saw the model is overconfident at both ends.
- **The lock is a stricter check, not a perfectly untouched one.** The fifth was chosen by a hash and set aside before the final figures, but the photo network had been chosen earlier using all rescuers, the locked ones included. It is not a pre-registration. The locked model is trained on four fifths of the rescuers, so it is not the shipped model, which is trained on all of them.

### What the rescuer's listing count was worth

`with_rescuer_count_not_shipped`: the earlier app model, the same recipe with one more input (how many listings the rescuer has in the whole table). It is **not shipped**. Its figures are kept so that the cost of removing the input stays on the page.

| Model | AUC | Same-shelter AUC | Brier | Reach, 20% budget |
|---|---|---|---|---|
| **Shipped** (no rescuer input), cross-validated | 0.769 (0.755 to 0.782) | 0.812 (0.774 to 0.832) | 0.164 (0.152 to 0.175) | 1.88× (1.66× to 2.13×) |
| With the rescuer's listing count (not shipped), cross-validated, as first reported | 0.779 (0.762 to 0.796) | 0.822 (0.770 to 0.843) | 0.161 (0.148 to 0.173) | 1.88× (1.65× to 2.13×) |
| Shipped minus not shipped, cross-validated, paired | −0.010 (−0.024 to +0.004), includes zero | −0.010 (−0.023 to +0.008), includes zero | +0.003 (−0.002 to +0.006), includes zero | +0.00× (−0.07× to +0.07×), includes zero |
| **Shipped** (no rescuer input), locked fifth | 0.748 (0.713 to 0.781) | 0.727 (0.604 to 0.822) | 0.180 (0.165 to 0.196) | 1.55× (1.22× to 2.05×) |
| With the rescuer's listing count (not shipped), locked fifth, as first reported | 0.767 (0.737 to 0.797) | 0.725 (0.614 to 0.816) | 0.174 (0.158 to 0.189) | 1.55× (1.24× to 2.05×) |
| Shipped minus not shipped, locked fifth, paired | −0.020 (−0.037 to −0.005) | +0.005 (−0.019 to +0.023), includes zero | +0.007 (+0.002 to +0.012) | +0.07× (−0.10× to +0.25×), includes zero |

- **Why it was removed.** A new or one-time rescuer has no history: the count is 1 for a first listing, and the model then leans on a number that says nothing about the animal. The count was taken over the whole table, so it included listings posted later. And a model that leans on who lists is less fair and less portable: two identical animals got different scores because of the size of the shelter behind them, and the score would not carry over to a site with other rescuers.
- **What it cost.** 0.010 of AUC in cross-validation (−0.024 to +0.004; the interval includes zero) and 0.020 on the locked fifth (−0.037 to −0.005; clear of zero), and 0.007 of Brier score on the locked fifth (+0.002 to +0.012).
- **What it did not cost.** Inside a shelter every animal has the same count, so the ranking a shelter uses barely moves: the reach is 1.88× with or without it in cross-validation (paired difference +0.00× (−0.07× to +0.07×)) and the paired difference on the locked fifth is +0.07× (−0.10× to +0.25×).
- **What it leaves behind.** The level of the estimate is now off by the rescuer's size: for rescuers with 1 to 3 listings the model predicts 32.1% where 38.9% waited, and for rescuers with 21 or more listings 25.1% where 17.7% waited ([Where the model is weaker](#where-the-model-is-weaker)). A one-time rescuer's animal is under-estimated and a large shelter's over-estimated.
- The paired rows are against a rerun of the earlier model with the two LightGBM threads the shipped model uses (`rerun_two_threads`: AUC 0.779 and 0.767, reach 1.88× and 1.49×). The thread count moves a few scores slightly; on the locked fifth two boosted animals fewer are long-stayers, which is the whole gap between 1.55× as first reported and 1.49× in the rerun.

### Simple baselines, cross-validated and on the locked fifth

`baselines`: every model out of fold on the same 5 folds, grouped by linked rescuers. Like the app model, none of them reads the rescuer's listing count, so the comparison is like for like; the row for the count alone is a reference. The last two columns are the app model minus the row, for the AUC and for the reach at a 20% budget, each with a paired 95% interval: in every one of the 1,000 resamples both models are scored on the same resampled rescuer groups, and the interval is taken on the difference (`baselines[].app_minus_this`).

| Model | AUC | Same-shelter AUC | Brier | Reach, 20% budget | App model minus this, AUC | App model minus this, reach |
|---|---|---|---|---|---|---|
| Base rate only (long-stay rate of the training folds) | 0.500 | 0.500 | 0.202 | 1.00× |  |  |
| Age alone (logistic on log age) | 0.640 | 0.675 | 0.195 | 1.45× | +0.128 (+0.114 to +0.144) | +0.43× (+0.20× to +0.67×) |
| Rescuer listing count alone (logistic on log count; an input the app model does not read) | 0.644 | 0.516 | 0.192 | 0.99× | +0.125 (+0.078 to +0.175) | +0.89× (+0.64× to +1.15×) |
| Logistic regression on the 28 form inputs, codes as numbers (as train/baseline.py) | 0.674 | 0.659 | 0.187 | 1.58× | +0.095 (+0.079 to +0.111) | +0.30× (+0.14× to +0.46×) |
| Logistic regression on the 28 form inputs, categories one-hot | 0.731 | 0.705 | 0.175 | 1.72× | +0.037 (+0.027 to +0.048) | +0.16× (+0.02× to +0.31×) |
| LightGBM on the 28 form inputs (monotone) | 0.743 | 0.734 | 0.171 | 1.71× | +0.026 (+0.019 to +0.033) | +0.17× (+0.06× to +0.28×) |
| App model, photo hidden | 0.746 | 0.763 | 0.170 | 1.74× | +0.023 (+0.018 to +0.027) | +0.14× (+0.07× to +0.20×) |
| App model: form + description score + cover photo score | 0.769 | 0.812 | 0.164 | 1.88× |  |  |

`locked_baselines`: the same models, each trained on the four fifths of rescuers outside the lock (12,390 listings) and scored on the locked fifth (2,603 listings; the reach and the same-shelter AUC rest on its 37 shelters of 10 or more listings). The gaps are to the app model on the same locked rescuers, resampled in pairs in the same way.

| Model | AUC | Same-shelter AUC | Brier | Reach, 20% budget | App model minus this, AUC | App model minus this, reach |
|---|---|---|---|---|---|---|
| Base rate only (long-stay rate of the rescuers outside the lock) | 0.500 | 0.500 | 0.215 | 1.00× |  |  |
| Age alone (logistic on log age) | 0.635 | 0.696 | 0.207 | 1.39× | +0.113 (+0.077 to +0.148) | +0.17× (−0.20× to +0.53×) |
| Rescuer listing count alone (logistic on log count; an input the app model does not read) | 0.632 | 0.451 | 0.205 | 0.93× | +0.115 (+0.055 to +0.175) | +0.63× (+0.21× to +1.18×) |
| Logistic regression on the 28 form inputs, codes as numbers (as train/baseline.py) | 0.660 | 0.623 | 0.199 | 1.42× | +0.088 (+0.067 to +0.110) | +0.13× (−0.12× to +0.39×) |
| Logistic regression on the 28 form inputs, categories one-hot | 0.721 | 0.657 | 0.187 | 1.42× | +0.026 (+0.009 to +0.044) | +0.13× (−0.07× to +0.31×) |
| LightGBM on the 28 form inputs (monotone) | 0.729 | 0.710 | 0.185 | 1.49× | +0.019 (+0.010 to +0.029) | +0.07× (−0.15× to +0.36×) |
| App model, photo hidden | 0.730 | 0.655 | 0.184 | 1.39× | +0.018 (+0.008 to +0.029) | +0.17× (−0.02× to +0.43×) |
| App model: form + description score + cover photo score | 0.748 | 0.727 | 0.180 | 1.55× |  |  |

App model minus the one-hot logistic regression, paired (`app_minus_onehot_logistic`):

| Test | AUC | Same-shelter AUC | Brier | Reach, 20% budget |
|---|---|---|---|---|
| 5 folds, linked rescuers kept together | +0.037 (+0.027 to +0.048) | +0.107 (+0.027 to +0.149) | −0.011 (−0.013 to −0.009) | +0.16× (+0.02× to +0.31×) |
| Locked fifth | +0.026 (+0.009 to +0.044) | +0.070 (−0.018 to +0.129), includes zero | −0.007 (−0.012 to −0.001) | +0.13× (−0.07× to +0.31×), includes zero |

- **Against a plain logistic regression the AUC gain is clear of zero in both tests; the reach gain is clear in cross-validation and not on the locked fifth.** With the categories one-hot encoded the regression reaches AUC 0.731 in cross-validation, against 0.769 for the app model: a gap of 0.037 (0.027 to 0.048). On the locked fifth it is 0.721 against 0.748: a gap of 0.026 (0.009 to 0.044). For the reach at a 20% budget, the figure the product is built on, the gap is +0.16× in cross-validation (+0.02× to +0.31×) and +0.13× on the locked fifth (−0.07× to +0.31×). The second interval includes zero: on rescuers it never saw, these data do not show that the app model reaches more long-stayers with a 20% budget than a logistic regression on the form.
- **Why the gaps are wider than the ones first reported.** With the rescuer's listing count among the inputs the regression scored 0.762 and the app model 0.779, a gap of 0.017. Without the count the regression loses more than the app model does (0.731 against 0.769): the description and the cover photo carry part of what the count carried, and the regression has neither.
- **On the locked fifth no reach gap is clear of zero except against the listing count.** Against age alone it is +0.17× (−0.20× to +0.53×) and against LightGBM on the form +0.07× (−0.15× to +0.36×). Only 37 shelters carry the locked reach, so these intervals are wide. In cross-validation the reach gap is clear of zero against every baseline.
- **Inside a shelter the app model orders better in cross-validation, and the locked fifth cannot confirm it**: same-shelter AUC 0.812 against 0.705 for the one-hot regression and 0.734 for LightGBM on the form in cross-validation (gap to the regression +0.107 (+0.027 to +0.149)); 0.727 against 0.657 and 0.710 on the locked fifth, where the gap to the regression is +0.070 (−0.018 to +0.129) and its interval includes zero.
- The same regression with the category codes read as numbers, as `train/baseline.py` does, reaches only 0.674 (0.660 on the locked fifth).
- LightGBM on the form is 0.011 AUC above the one-hot regression in cross-validation (0.743 against 0.731) and 0.008 above it on the locked fifth (0.729 against 0.721). The description score adds 0.003 to the cross-validated AUC (0.746 with the photo hidden) and 0.029 to the same-shelter AUC (0.763 against 0.734). The cover photo adds 0.023 (0.018 to 0.027) in cross-validation and 0.018 (0.008 to 0.029) on the locked fifth.
- The rescuer's listing count alone has AUC 0.644 over all listings and 0.516 inside a shelter, where every animal has the same count; age alone has 0.640 and 0.675. No other row reads the count.

### What more download would buy

`more_download`: an experiment, **not shipped**. The app reads the cover photo with one small image network (DINO ViT-S/16, 23.2 MB with 8-bit weights). The same model was refitted with the cover read by two and by three networks, their embeddings joined under one logistic head (`train/web_level1.py`, `train/web_stack.py`, `train/web_report.py`; the same 28 form inputs, folds, lock, seed and resamples as above). Gains are paired against the shipped recipe, with the standard deviation of the paired difference.

| Cover photo read by | Extra download | AUC, cross-validated | Gain (±1 SE) | AUC, locked fifth | Gain (±1 SE) | Same-shelter AUC, cross-validated | Reach, cross-validated |
|---|---|---|---|---|---|---|---|
| **Shipped**: DINO ViT-S/16 | none | 0.769 |  | 0.748 |  | 0.812 | 1.88× |
| Not shipped: DINO ViT-S/16 (shipped) + TinyCLIP ViT-39M | +44.7 MB | 0.775 | +0.006 (±0.002) | 0.757 | +0.010 (±0.003) | 0.830 | 1.91× |
| Not shipped: DINO ViT-S/16 (shipped) + DINOv2 ViT-S + TinyCLIP ViT-39M | +67.8 MB | 0.778 | +0.009 (±0.002) | 0.760 | +0.013 (±0.003) | 0.830 | 1.93× |

- Two networks cost 44.7 MB more for AUC 0.7749; three cost 67.8 MB more for 0.7780. Both gains are more than twice their noise, and both are small: three networks do not win back what removing the rescuer's count cost on the locked fifth (0.760 against 0.767).
- They were computed on float embeddings. A browser would run 8-bit networks, which was not measured for these combinations, so read these as an upper estimate.
- Not shipped because the photo model is already the largest download of the app, and tripling it for less than 0.01 of AUC is a poor trade on a phone.

### Calibration slopes

`calibration`: the slope and intercept of a logistic recalibration of the held-out scores (a slope of 1 and an intercept of 0 are perfect; a slope under 1 means the scores are too spread out) and the expected calibration error over 10 equal-width bins. A subgroup is flagged when its slope is under 0.85 or over 1.15.

| Group | Listings | Waited 100+ days | Predicted | Slope (95% interval) | Calibration error | AUC |
|---|---|---|---|---|---|---|
| **All listings** | 14,993 | 28.0% | 28.5% | 0.94 (0.88 to 1.01) | 0.008 | 0.769 |
| Species: Dogs | 8,132 | 29.7% | 30.7% | 0.94 (0.84 to 1.05) | 0.012 | 0.779 |
| Species: Cats | 6,861 | 26.0% | 25.9% | 0.96 (0.89 to 1.04) | 0.007 | 0.754 |
| Age: Under 3 months | 5,986 | 16.7% | 17.1% | 0.96 (0.85 to 1.07) | 0.007 | 0.735 |
| Age: 3 to 11 months | 5,258 | 31.6% | 32.2% | 0.91 (0.83 to 1.00) | 0.014 | 0.721 |
| Age: 1 to 2 years | 2,374 | 43.2% | 44.5% | 0.94 (0.82 to 1.07) | 0.017 | 0.743 |
| Age: 3 years or older | 1,375 | 37.0% | 36.1% | 0.92 (0.80 to 1.05) | 0.024 | 0.779 |
| Fee: Paid | 2,330 | 30.9% | 30.6% | 0.93 (0.80 to 1.07) | 0.017 | 0.779 |
| Fee: Free | 12,663 | 27.5% | 28.1% | 0.94 (0.88 to 1.02) | 0.008 | 0.766 |
| Breed: Mixed breed (Breed1 = 307) | 5,927 | 34.3% | 35.2% | 0.92 (0.80 to 1.06) | 0.015 | 0.769 |
| Breed: Not mixed | 9,066 | 23.9% | 24.1% | 0.97 (0.90 to 1.03) | 0.006 | 0.757 |
| Health: Has a health issue (Health > 1) | 515 | 35.9% | 34.0% | 0.92 (0.73 to 1.14) | 0.042 | 0.768 |
| Health: Healthy | 14,478 | 27.7% | 28.3% | 0.94 (0.88 to 1.01) | 0.009 | 0.768 |
| State: State 41326 | 8,714 | 24.7% | 25.8% | 0.95 (0.88 to 1.02) | 0.011 | 0.770 |
| State: State 41401 | 3,845 | 31.0% | 30.6% | 1.00 (0.89 to 1.12) | 0.011 | 0.772 |
| State: State 41327 | 843 | 35.6% | 34.5% | 0.89 (0.72 to 1.17) | 0.033 | 0.759 |
| State: State 41336 (flagged) | 507 | 26.0% | 32.4% | 0.76 (0.55 to 1.01) | 0.065 | 0.719 |
| State: State 41330 (flagged) | 420 | 33.6% | 36.1% | 0.72 (0.41 to 1.16) | 0.062 | 0.699 |
| Colour: Black (Color1 = 1) | 7,427 | 28.1% | 28.5% | 0.90 (0.83 to 0.98) | 0.012 | 0.758 |
| Colour: Other colours | 7,566 | 27.9% | 28.5% | 0.98 (0.91 to 1.06) | 0.009 | 0.779 |

- Overall the slope is 0.94 (0.88 to 1.01) and the intercept -0.07 (-0.22 to 0.07): the interval of the slope includes 1.
- 2 subgroups are flagged (`calibration.flagged`): State 41336, slope 0.76 (0.55 to 1.01); State 41330, slope 0.72 (0.41 to 1.16). Both are small states, and both intervals still include 1.
- Not flagged, but with a slope whose interval excludes 1: pets aged 3 to 11 months, 0.91 (0.83 to 1.00); black animals, 0.90 (0.83 to 0.98).
- The level is furthest off by state: State 41336 is predicted 6.4 points too high and State 41330 2.5 points too high (see [Where the model is weaker](#where-the-model-is-weaker), which also has the split by the rescuer's size, where the level is off by more). The states appear in the file by their code in the data.
- On the locked fifth (`calibration.locked`) the slope is 0.82 (0.69 to 0.94), the intercept -0.06 (-0.28 to 0.15) and the calibration error 0.037, with 29.8% predicted against 30.9% observed. That slope is under 0.85 and its interval excludes 1.

### Reach by subgroup

`fairness`: of each subgroup's true long-stayers, the share a 20% budget reaches. "One budget" is one global budget: it boosts the 20% highest scores of all listings, whatever the shelter; "inside the shelter" boosts one animal in five inside each shelter with 10 or more listings. "Boosted" is the share of the whole subgroup that gets a boost.

| Group | Long-stayers | Reached, one budget (95% interval) | Boosted, one budget | Long-stayers in shelters of 10+ | Reached inside the shelter (95% interval) | Boosted inside the shelter |
|---|---|---|---|---|---|---|
| **All listings** | 4,197 | 43% | 20% | 1,045 | 38% | |
| Species: Dogs | 2,414 | 49% (46% to 53%) | 24% | 788 | 41% (35% to 47%) | 22% |
| Species: Cats | 1,783 | 34% (30% to 37%) | 15% | 257 | 27% (21% to 34%) | 17% |
| Age: Under 3 months | 998 | 14% (12% to 18%) | 4% | 269 | 13% (7% to 20%) | 6% |
| Age: 3 to 11 months | 1,664 | 39% (35% to 43%) | 22% | 402 | 38% (32% to 45%) | 28% |
| Age: 1 to 2 years | 1,026 | 69% (65% to 73%) | 48% | 271 | 55% (46% to 67%) | 49% |
| Age: 3 years or older | 509 | 58% (53% to 63%) | 33% | 103 | 53% (46% to 62%) | 31% |
| Fee: Paid | 721 | 48% (43% to 53%) | 23% | 219 | 42% (33% to 52%) | 22% |
| Fee: Free | 3,476 | 42% (39% to 45%) | 19% | 826 | 36% (31% to 42%) | 20% |
| Breed: Mixed breed (Breed1 = 307) | 2,031 | 55% (52% to 59%) | 31% | 699 | 43% (37% to 50%) | 25% |
| Breed: Not mixed | 2,166 | 31% (28% to 34%) | 13% | 346 | 27% (21% to 33%) | 15% |
| Health: Has a health issue (Health > 1) | 185 | 48% (41% to 55%) | 28% | 20 | 20% (5% to 38%) | 19% |
| Health: Healthy | 4,012 | 43% (40% to 45%) | 20% | 1,025 | 38% (33% to 43%) | 20% |
| State: State 41326 | 2,152 | 37% (34% to 41%) | 16% | 545 | 40% (34% to 45%) | 20% |
| State: State 41401 | 1,192 | 47% (42% to 51%) | 23% | 248 | 36% (28% to 50%) | 20% |
| State: State 41327 | 300 | 50% (40% to 60%) | 27% | 135 | 39% (29% to 61%) | 20% |
| State: State 41336 | 132 | 51% (41% to 62%) | 28% | 20 | 25% (0% to 38%) | 21% |
| State: State 41330 | 141 | 51% (42% to 61%) | 35% | 14 | 36% (17% to 100%) | 20% |
| Colour: Black (Color1 = 1) | 2,087 | 41% (39% to 44%) | 20% | 506 | 35% (31% to 40%) | 20% |
| Colour: Other colours | 2,110 | 44% (41% to 48%) | 20% | 539 | 40% (33% to 47%) | 20% |

- **Puppies and kittens under 3 months are under-reached.** They are 5,986 listings and 998 of them waited 100+ days. One budget reaches 14% of those long-stayers (12% to 18%), against 43% over all listings, because only 4% of the group is boosted. Inside a shelter it is 13% (7% to 20%) of 269 long-stayers, against 38% (`under_3_months_inside_shelter`).
- Cats are reached less than dogs (34% against 49% with one budget; 27% against 41% inside a shelter), and animals that are not mixed breed less than mixed-breed ones (31% against 55%).
- Several rows inside the shelter rest on very few animals (20, 20, 14 long-stayers in the smallest groups), and their intervals say so.
- A shelter that wants to reach its youngest long-stayers needs a separate budget for them; the ranking alone will not do it.

### Outcome-word probe

`leakage_probe`: the description model already drops words that give away the outcome, such as "adopted". Five more words and word pairs that might do the same were tested: "already", "found", "thanks", "home sweet", "sweet home". 4,003 listings (26.7%) have at least one in the name or the description, and they waited 100+ days less often (23.0% against 29.8%). In the shipped description model "already" and "found" have the 7th and 8th largest coefficients of 2,000 terms (`shipped_coefficients`).

The description score was refitted without them (14 vocabulary terms replaced) and the app model refitted on it:

| App model | AUC | Same-shelter AUC | Brier | Reach, 20% budget |
|---|---|---|---|---|
| As shipped | 0.769 | 0.812 | 0.164 | 1.88× |
| With the five also removed | 0.768 | 0.811 | 0.164 | 1.91× |
| Change (95% interval, paired resampling of rescuer groups) | −0.0008 (−0.003 to +0.001) | −0.001 (−0.004 to +0.003) | +0.0001 (−0.0004 to +0.0007) | +0.03× (−0.00× to +0.07×) |

Result: no measurable change. Every interval includes zero, and on the listings that contain one of the words the AUC goes from 0.762 to 0.763 (`on_listings_with_any`). The words carry weight in the description model, but the app model's score does not lean on them. They are still in the shipped model.

### Expected days

`expected_days`: the data give a band (same day, 1 to 7, 8 to 30, 31 to 90 days, 100+), never the day, so the error is against the band midpoints (0, 4, 19 and 60 days) with class 4 counted as exactly 100. The expected days are off by 29.9 days on average, against 29.7 when the days are read off the risk alone and 35.3 when everyone gets the same number. Split, it is 25.8 days on listings adopted within 100 days (28.5 with one number for everyone) and 40.6 on class 4 (53.0), where the real wait is unknown and longer.

## Where the model is weaker

The shipped model's held-out predictions, split four ways (`train/app_model_v2.py` writes the table into `docs/model/model_meta.json`, and the "How it works" tab shows it; folds grouped by linked rescuers, fixed seed).

| Group | Listings | Waited 100+ days | Predicted | AUC |
|---|---|---|---|---|
| Species: dogs | 8,132 | 29.7% | 30.7% | 0.779 |
| Species: cats | 6,861 | 26.0% | 25.9% | 0.754 |
| Age: under 3 months | 5,986 | 16.7% | 17.1% | 0.735 |
| Age: 3 to 11 months | 5,258 | 31.6% | 32.2% | 0.721 |
| Age: 1 to 2 years | 2,374 | 43.2% | 44.5% | 0.743 |
| Age: 3 years or older | 1,375 | 37.0% | 36.1% | 0.779 |
| Listings by the same rescuer: 1 to 3 | 6,353 | 38.9% | 32.1% | 0.742 |
| Listings by the same rescuer: 4 to 20 | 4,281 | 22.3% | 26.6% | 0.759 |
| Listings by the same rescuer: 21 or more | 4,359 | 17.7% | 25.1% | 0.804 |
| Cover photo: has one | 14,652 | 27.2% | 27.7% | 0.764 |
| Cover photo: none | 341 | 62.5% | 59.8% | 0.708 |

By species, age and cover photo the estimate stays within 2.6 points of reality. **By the rescuer's size it does not**, and that is the price of reading nothing about who lists: for rescuers with 1 to 3 listings the model predicts 32.1% where 38.9% waited (6.9 points too low), and for rescuers with 21 or more listings 25.1% where 17.7% waited (7.4 points too high). The earlier model, which read the listing count, was within 0.3 points on these three rows. Inside one shelter every animal shares the same offset, so the shelter's own ranking is not affected; a comparison of levels between a one-time rescuer and a large shelter is. Split by state (`docs/model/headline.json`, `calibration.subgroups`), State 41336 (507 listings) is predicted 32.4% and observed 26.0%, 6.4 points too high, and State 41330 (420 listings) is predicted 36.1% and observed 33.6%, 2.5 points too high. The full list is in [The app model on rescuers it never saw, and simple baselines](#the-app-model-on-rescuers-it-never-saw-and-simple-baselines). The ordering is weakest for cover photo none (AUC 0.708) and age 3 to 11 months (AUC 0.721). It is a ranking, not a verdict: of the listings placed in the lowest third, 9% still waited 100+ days, against 52% in the highest third.

## Could the score be flattering?

Two checks (`train/leakage.py` and `train/app_model_v2.py`; the "How it works" tab shows both). The table is `docs/model/leakage.json`, which was **not recomputed**: it uses the 29 form inputs of the earlier model, with the rescuer's listing count, and shows the size of the leak, not the score of the app.

| How the form-only model is tested | AUC |
|---|---|
| Random folds, rescuer identity as an input | 0.826 |
| Random folds, form inputs only | 0.810 |
| **Folds grouped by rescuer, form inputs only** (the kind of test this project reports; the app model's figures also keep linked rescuers in one fold) | **0.764** |

One rescuer often posts many animals. With random folds, 73% of the test listings come from a rescuer that is also in the training part, so the model can learn who posted, and the same model looks 0.05 better than it will be for a shelter it has never seen.

Grouped folds keep a rescuer on one side of the split, but the same animal can be posted from two accounts. The photo embedding the app already computes finds them: two covers with a cosine similarity of 0.95 or more are the same picture (95% of covers have no other cover above 0.89). 237 of 14,652 listings share a cover photo, in 123 pairs, and both listings of a pair end the same way in 90% of pairs (60% expected by chance). 99 of those listings were posted by two different rescuers, so they could sit on both sides of a split grouped by rescuer alone; the folds behind the app model's figures keep accounts linked in this way together. Without those listings the app model's AUC is 0.769, against 0.769 with every listing, so the score does not lean on them. In the app the same check points out near-identical shots in the photo picker.

## We attacked our own number

A score above 0.80 on rescuers the model has never seen deserves suspicion, so `train/audit.py` reruns the full model from scratch five ways (about 20 minutes) and `train/photo_twins.py` rechecks the cover-photo finding. The "How it works" tab shows the same table from `docs/model/audit.json`.

| What was changed | AUC | Same-shelter AUC |
|---|---|---|
| **As published**: 5 folds grouped by rescuer | **0.820** | **0.860** |
| Rescuers who share a cover photo or a copied description are kept together (65 rescuers, 1,690 listings) | 0.817 | 0.859 |
| The model is told nothing about the rescuer: no listing count, no shelter profile | 0.795 | 0.846 |
| Control: every listing gets the photos of another, random listing | 0.779 | 0.792 |
| One rescuer in five, picked by a hash of its id and set aside before the final figures (2,603 listings) | 0.798 | 0.798 |

The first row is this rerun on a laptop (`docs/model/audit.json`: 0.8202 / 0.8599, reach 2.03×); the Kaggle run behind the two tables above gives 0.819 / 0.861 (`docs/model/ladder.json`: 0.8194 / 0.8609, reach 2.05×). They are two runs of the same code on different library versions, and both are shown as their own file has them.

- **Margin of error.** Resampling whole rescuers 1,000 times puts the published AUC between 0.801 and 0.841. On the locked rescuers it is between 0.771 and 0.823. The locked fifth was chosen by a hash, not by us, and set aside before the final figures; the photo network had been chosen earlier using all rescuers, so this is a stricter check, not a perfectly untouched one, and not a pre-registration.
- **The gain comes from the photos.** With shuffled photos the score falls back to 0.779, the level of the model with no photos at all.
- **What the rescuer is worth.** Knowing nothing about the rescuer costs 0.025. The listing count is taken over the whole table, so for an early listing it includes animals posted later; a live platform would only know the count up to today. The app model no longer reads that input. Removing it cost 0.010 of AUC in cross-validation (0.769 without it, 0.779 with it) and 0.020 on the locked fifth (0.748 against 0.767), and nothing inside a shelter, where every animal has the same count: the reach with a 20% budget is 1.88× with or without it ([What the rescuer's listing count was worth](#what-the-rescuers-listing-count-was-worth)).
- **Shared photos.** 1,663 cover photos also appear among the 9,912 Pawpularity photos that train the appeal score (they match 1,648 Pawpularity photos; the cover-swap notebook, which looks at every adoption photo and not only covers, finds and leaves out 1,664). Retrained without them, one standard deviation of appeal still goes with −4.0 points of long-stay risk inside the same rescuer (se 0.5; −4.0 before), and −3.8 when those listings are left out as well. The app's risk model does not use Pawpularity.

## How long, not only whether

Two more models with the same inputs answer "home within a week?" (AUC 0.695) and "home within a month?" (AUC 0.706). With the 100-day risk they give each animal a waiting curve (chance of being home by day 7, 30 and 90) and the expected days of waiting, counted up to day 100 because the data stops there. The data give bands, not days, so every error in days below is against band midpoints (0, 4, 19 and 60 days for the adopted bands) capped at 100 for animals not adopted by then. Profile Doctor shows the curve and each sponsor card shows the days.

- The expected days are off by 29.9 days on average, against 35.3 when everyone gets the same number (`docs/model/model_meta.json`, `curve`, and `docs/model/headline.json`, `expected_days`: the same figures). Reading the days off the 100-day risk alone is just as close (29.7), so the curve does not shrink the error.
- What it adds is order among the pets who do get adopted: rank agreement with the real wait is 0.43, against 0.41 for the risk alone.
- Split in ten groups by expected days, predicted and observed means differ by at most 1.8 days.
- Two ways of giving each animal its own margin were tried and dropped. A Venn-Abers band, calibrated on half of the rescuers and checked on the other half, is valid but less than one point wide on average, so it says nothing. The disagreement between eight models trained on resampled rescuers is wider (11 points between the 10th and 90th percentile), but the model is no less accurate where they disagree (AUC 0.771 where they agree most, 0.771 where they disagree most, measured with the earlier photo network and the earlier model, which read the rescuer's listing count), so showing it as a per-animal warning would be decoration. `python train/margin.py emb` reruns both.

## What we tried and did not keep

A model that is tuned until the score stops rising reports its luck as skill. So every idea below was run once on the published folds, compared with the same model without it, and kept only if the gain was more than twice its noise (resampling whole rescuers 300 times). `TRIED=1 python train/full_model.py emb docs/model/tried.json` reruns the log in about 6 minutes.

| Idea | AUC | Gain | Noise (1 SE) | Kept |
|---|---|---|---|---|
| Baseline: one slow LightGBM on the published inputs | 0.818 | | | |
| Five questions per view instead of three (also "same day" and "within a month") | 0.819 | +0.001 | 0.001 | No |
| Plus a small neural net and nearest neighbours on the photos | 0.819 | +0.001 | 0.001 | No |
| Three seeds averaged | 0.818 | +0.000 | 0.001 | No |
| Extra-random trees, more of them | 0.818 | −0.000 | 0.003 | No |
| Blend with a model of the full 0 to 4 speed scale | 0.817 | −0.001 | 0.003 | No |

None passed, so the full offline model is unchanged. The only lever that moved the app model is the photo network, and that one did pass the same rule: see [A better photo network that still fits in a browser](#a-better-photo-network-that-still-fits-in-a-browser).

## Where RM 1,000 of boosts lands

A replay on the held-out predictions (5,972 listings in 200 shelters with 10 or more listings): each shelter boosts one animal in five, chosen by five rules.

| Who gets the boosts | Of RM 1,000, reaches a pet that really waited 100+ days |
|---|---|
| **Fur Boost ranking** | **RM 329** |
| Oldest animals first | RM 254 |
| Fewest photos first | RM 183 |
| Most photos first | RM 172 |
| Random choice | RM 175 |

The same replay with whole shelters resampled 2,000 times (`train/within.py`): the ranking lands RM 262 to 401, oldest first RM 201 to 322, random choice RM 136 to 224. The levels are uncertain because a few large shelters weigh heavily; the order is not: the ranking beats oldest-first by RM 75 (RM 41 to 113).

## Is it the page views or the picture?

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

## The same animal, a different cover

"A better picture goes with a shorter wait" can mean two things: adopters like the animal, or the picture is a good one. Only the second can be changed. To separate them, every photo of every listing was scored (58,311 photos, `notebook/fur-boost-cover-swap.ipynb`, built by `train/make_nb_cover.py`), and each animal's cover was compared with its own other photos.

The test was written down before the run. For the 6,518 listings with three or more photos (1,115 rescuers), the long stay is explained by the scores of the cover, the second and the third photo at once, inside the same rescuer and with the animal's fields held fixed. If only the animal mattered and every photo showed it equally well, the three would count the same. If photos simply mattered less the further down they sit, the second would count more than the third.

| One standard deviation worse on | Long-stay photo score | Appeal score (higher is better) |
|---|---|---|
| the cover photo | +5.81 points (±1.03) | −4.43 (±0.85) |
| the second photo | +1.95 (±0.68) | −1.59 (±0.70) |
| the third photo | +1.77 (±0.73) | −2.85 (±0.76) |
| **cover minus second** | **+3.86 (±1.33)** | **−2.84 (±1.22)** |
| second minus third | +0.18 (±1.06) | +1.26 (±1.10) |

The cover's score is the stronger predictor: it differs from the second photo's by 3.9 points (se 1.3), and the second counts like the third. Two dull explanations were open: the scoring head was fitted on covers and might simply suit them, and rescuers tend to lead with the photo that shows the animal best, so the cover's score might measure the animal with less noise. A second run of the same test (private Kaggle run, 23 December 2026; its figures were typed from the run's log into `docs/model/cover_slot.json`, not into `docs/model/cover_swap.json`) fits the head on covers, on second photos and on third photos in turn.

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

## What goes with a shorter wait, of the things a boost can buy

A boost should pay for something that gets the animal home sooner, and these listings can only show what goes with a shorter wait, not what brings it about. So everything a rescuer or a sponsor can change on a listing was compared inside the same rescuer, with the animal's age, species, mixed breed or not (one yes or no, breed code 307), sex, colour, size, coat and health held fixed (11,210 listings, 1,812 rescuers; `python train/levers.py docs/model/levers.json oof.npy`).

| What can be changed | Chance of waiting 100+ days | Reading |
|---|---|---|
| No adoption fee, against a fee | −5.2 points (±2.0) | Goes with a shorter wait, but it rests on few rescuers (see below) |
| Vaccinated | +1.9 (±1.6) | No difference seen |
| Dewormed | +1.7 (±1.5) | No difference seen |
| Sterilised | +9.7 (±2.5) | Goes with a longer wait |
| Listed as a group | +0.8 (±1.1) | No difference seen |
| Has a name | +1.0 (±2.4) | No difference seen |
| More photos (per 2.7 times as many) | −1.6 (±1.1) | No difference seen |
| Has a video | −1.0 (±2.2) | No difference seen |
| Longer description (per 2.7 times as many words) | −0.1 (±0.9) | No difference seen |
| A better-scoring photo in the cover slot (per standard deviation, see [The same animal, a different cover](#the-same-animal-a-different-cover)) | −3.9 (±1.3) | Goes with a shorter wait |

Two things go with a shorter wait: the score of the photo that leads, and the adoption being free. Neither is proven to cause it. Vet care shows nothing, and sterilised animals wait longer, which is more likely about which animals a rescuer sterilises than about the operation. Vet care is still worth funding for the animal; it is just not what gets it home sooner, and the checkout now says so.

That is why a sponsor can cover the adoption fee, as a pledge charged only once an adoption has held for 14 days. The limits, stated plainly:

- 16% of listings ask a fee (median RM 100), so this lever exists for one animal in six.
- Small fees make no clear difference (+2.8 points, ±2.7, for fees up to RM 50 against free); larger ones do (+7.6, ±3.1, for RM 51 to 150).
- Split into the lower and the higher half of predicted risk, the difference keeps its sign and is no longer clear (−1.0, ±1.4, and −5.2, ±3.1; the halves are cut on the shipped model's held-out risk).
- **It rests on about 122 effective rescuers.** Only 361 of the 1,812 rescuers list both free and paid animals, and the regression weighs them like about 122 equal ones. Without the rescuers that carry most of the comparison the estimate shrinks: −4.9 (±2.2) without 5, −2.9 (±2.1) without 10, −1.0 (±2.2) without 20 (who hold 32% of it). Those intervals still include −5.2, so this shows how few rescuers decide the result, not that the difference is absent.
- **Twelve coefficients were tested in this regression**: the table's nine rows that come from it (the cover row is from the cover notebook) plus three "not sure" answers (vaccination, deworming, sterilisation) that the table leaves out. On its own the fee has p = 0.008 (0.007 when the fee is shuffled 2,000 times among each rescuer's listings); with Holm's correction for the twelve, p = 0.09, which no longer passes the usual 5% line. Sterilisation still does (0.002).
- **It stays the same with more controls.** With a yes or no for every primary breed the figure is −5.8 (±1.9), and the same with age bands, state, colour and group size added. Leaving out one rescuer at a time gives a standard error of 1.98, close to the clustered 1.95.
- It is a comparison, not an experiment: a rescuer may waive the fee for animals that would have gone quickly anyway. Sponsored and waived fees are common in shelters elsewhere; what is added here is who gets it (the animals the model ranks as likely to wait) and when the money moves (only after an adoption has held for 14 days). Read the fee result as a lead worth an experiment, not as a measured effect.

## What other studies found, checked here

Published work on shelter listings comes from Australia and the United States. Before borrowing any of it, each claim was
repeated on the PetFinder.my listings, comparing animals of the same rescuer with the animal held fixed
(`train/outside.py`, 11,210 listings of 1,812 rescuers; the word rows use the 9,662 with an English description).

| Reported elsewhere | Chance of waiting 100+ days, here | Verdict |
|---|---|---|
| Words of restriction ("no kids", "only pet") go with a longer wait ([Nakamura et al. 2019](https://pmc.ncbi.nlm.nih.gov/articles/PMC6680599), 70,733 dogs) | −1.3 points (±4.6) | Not seen here |
| Words of risk ("protective", "shy") go with a longer wait ([ACM ACI, 38,694 profiles](https://dl.acm.org/doi/full/10.1145/3859975.3859976)) | +2.5 points (±1.7) | Not seen here |
| Saying who the animal gets along with goes with a shorter wait (same study) | +3.0 points (±2.4) | Not seen here |
| A listing with no adoption fee waits less ([programmes summarised by Best Friends](https://bestfriends.org/network/resources-tools/reduced-fee-adoptions-why-they-work)) | −4.8 points (±1.9) | Seen here |
| Black animals wait longer (mixed evidence) | +1.7 points (±0.7) | Seen here, small |

What it changed in the product. The wording results do not carry over, so the Profile Doctor does not police those words.
The fee result does (361 rescuers list both free and paid animals), so a boost for a paid listing can offer to cover its adoption fee. The −4.8 here and the −5.2 in the lever table are the same comparison with slightly different things held fixed (this script has no terms for a name, a video, colour or "not sure" answers, and codes size and coat more coarsely); the fragility checks under the lever table apply to both.
Black animals wait a little longer and the app model already sees it: it predicts 28.5% for them against 28.1% observed, and a
one-in-five budget reaches 41% of their long-stayers against 44% for the rest (`docs/model/outside.json`, on the shipped model's held-out scores). These are comparisons, not experiments: a
rescuer may waive the fee for a different kind of animal.

## When to help, and whom the list misses

Three later findings, each in its own file. All are counts or arithmetic on the 14,993 listings: none measures what a boost does. Intervals are 95%, from resampling whole rescuers.

- **When to boost** (`docs/model/timing.json`). On the same budget (20% of listings), boosts given at day 30 to animals still waiting would land on 52.8% of long-stayers against 41.4% at listing (+11.3 points, 95% interval 10.1 to 12.8), a counting result that is mechanical in origin (a random pick at day 30 already lands on 40.2%) and whose price is a 30-day delay. Inside shelters with 10+ listings the same comparison gives 44.7% against 35.9% (+8.8 points). The score here reads the form and the description and nothing about the rescuer.
- **Accounts with a single listing** (`docs/model/onetime.json`). Accounts with a single listing hold 25.2% of listings but 39.4% of long-stayers, and of their animals still waiting at day 30 only 25.5% are adopted by day 90 against 51.4% for repeat listers (−22.8 points with the animal's traits held fixed; observational, and stale listings cannot be separated from long waits). A private list for shelter admins does not reach these accounts.
- **The test PetFinder.my could run** (`docs/model/pilot.json`). A listing-level test needs 1,192 listings per arm to detect a 5-point fall in the 28.0% long-stay rate (80% power, two-sided 5%), while randomising whole rescuers needs 12 to 21 times as many because outcomes cluster by rescuer (ICC 0.487); the "about 11,000 per half" for 1.7 points in [The same animal, a different cover](#the-same-animal-a-different-cover) holds only for listing-level randomisation, and no duration in weeks can be given because the data carry no dates.

To reproduce, from a folder holding `data/` ([REPRODUCE.md](REPRODUCE.md)): `python train/timing.py docs/model/timing.json`, `python train/onetime.py docs/model/onetime.json`, `python train/pilot_design.py docs/model/pilot.json` (about one, three and one minute on 2 cores; none needs the held-out scores). `tests/test_newfindings.py` checks the three files against themselves and each other. The app shows them under "When to help, and whom the list misses" in How it works.

## What a gift loses on the way, and how it is asked for

The cost model (`train/funnel.py`, seed 11, `docs/model/funnel.json`; one page in [COST.md](COST.md)) counts gifts only. Per 1,000 monthly users, if 1.3% give RM 20 by FPX, RM 260 is given and RM 247 reaches shelters (95% of each gift; 99.5% by QR; 92% by card). The low case is RM 57 (0.3% give, our assumption) and the high case RM 304 (1.6%). Nothing is measured yet: Fur Boost has no users.

1.3% is the share of website visitors who donate to animal-welfare charities in M+R Benchmarks 2026; 1.6% is the same study across all sectors (read 24 Dec 2026).

| Payment fee | Lost from a RM 20 gift | Reaches shelters per 1,000 users (low, expected, high case: 0.3%, 1.3%, 1.6% give) |
|---|---|---|
| FPX, RM 1 per gift | 5.0% | RM 57, 247, 304 |
| QR payment, 0.5% of the gift | 0.5% | RM 60, 259, 318 |
| Card, 3% + RM 1 per gift | 8.0% | RM 55, 239, 294 |
| A partner brand pays the fees | 0% | RM 60, 260, 320 |

One month differs from the next: in 20,000 simulated months of the expected case by FPX, nine in ten fall between RM 122 and RM 394. The first published version of this section gave RM 261, 485 and 809 as the 5th percentile, median and 95th percentile of such months; those figures took 1.6% as the base case and counted a sponsor matching pool, and they are withdrawn.

- **A sponsor matching pool is hypothetical and is in no total.** It would add up to RM 200 per 1,000 users, capped at RM 300 a month for the whole site. No sponsor has signed.
- **A pledge charged after the adoption cannot run on FPX.** It needs a card on file (3% + RM 1) or an FPX e-mandate. If 10% of later charges fail (assumption), RM 16.56 of a RM 20 pledge arrives.
- **Hosting is RM 0 up to about 33,000 monthly users** on GitHub Pages (soft limit 100 GB a month, if one user in ten uses photos). GitHub Pages is not meant for sites handling transactions, so a real gift is paid at the payment provider and recorded by the platform, not on this page. Past the ceiling, Cloudflare Pages is RM 0 by its published limits; a paid CDN at an assumed RM 0.40 per GB would cost about RM 120 a month at 100,000 users and RM 1,196 at 1,000,000.
- **Labour.** Confirming Paw Quest actions and answering donors takes about 1.7 hours per 1,000 users (assumption). It is unpaid shelter time today; at RM 15 an hour it would be RM 26.
- **Unit economics.** One boost of RM 60 takes RM 63.16 of gifts by FPX. Per 1,000 users gifts fund about 4 boosts (1 to 5). With RM 1,200 of fixed upkeep a month (assumption), shelters receive more than the upkeep from about 4,900 monthly users.

Published prices, read in December 2026, also say that the two cheap rails can cost more:

- **FPX can cost more than RM 1.** Stripe Malaysia lists FPX at "3% + MYR 1.00" ([pricing](https://stripe.com/en-my/payments/pricing)): in the expected case (13 gifts, RM 260) that is RM 20.80, or 8%, not RM 13. [Billplz's comparison](https://main.billplz.com/blog/products/toyyibpay-billplz-payment-gateway-comparison) puts consumer FPX at MYR 1.00 on toyyibPay Standard (the price used here; free on its plan for non-profits) and MYR 1.25 on Billplz Basic.
- **0.5% by QR is a floor.** It is the rate Touch 'n Go eWallet charges merchants on each payment [from 1 January 2027](https://support.tngdigital.com.my/hc/en-my/articles/65451091281049-What-is-changing-for-me-as-a-merchant). Through a gateway QR is dearer: the same comparison gives DuitNow QR on toyyibPay at "1.00% or MYR 1.00 per transaction" and Billplz wallets at 1.5%. Read the QR row as 0.5% to 1.5%, or RM 1.30 to RM 3.90 in the expected case.

Covering every fee would cost a partner RM 13 a month per 1,000 users by FPX at RM 1 and RM 1.30 by QR at 0.5% (RM 2.60 at 1%), and it lets the page say that every ringgit reaches
the animal. In a field experiment with 40,000 letters that message raised the share who gave from 3.4% to 8.6%
([Gneezy, Keenan and Gneezy, Science 2014](https://rady.ucsd.edu/_files/faculty-research/uri-gneezy/Science-2014-Gneezy-632-5.pdf));
the cost model does not count that lift, because it was measured on mail in the United States.

The checkout asks for whole things (a deworming dose, a week of food, a vaccination) with the price underneath,
and keeps a free amount behind a link. A study with 8,673 participants found that a whole monthly unit raised 57% more than
asking for cash and that a small daily unit raised less
([Epperson, reported by the Chronicle of Philanthropy](https://www.philanthropy.com/article/want-57-bigger-gifts-how-you-frame-the-ask-matters-research-shows)).
The prices are our examples and probably too high: SPCA Selangor says "RM30 feeds and shelters a rescued pet for one month" ([donate page](https://www.spca.org.my/what-you-can-do-to-help/donate/)), while the demo asks RM 20 for a week of food and prices its goals at RM 8 per shelter day (`docs/js/sponsor.js`). A real shelter must set its own.
When a goal is within RM 50, the card and the checkout offer to finish it; giving rises as a goal gets close
([Cryder, Loewenstein and Seltman](https://www.cmu.edu/dietrich/sds/docs/loewenstein/GoalGradBeh.pdf)). The receipt says
plainly that a gift is tax-deductible in Malaysia only through a shelter approved under subsection 44(6). SPCA Selangor, for one, states that cash donations are tax-exempt and mails an official receipt (same page).

## A better photo network that still fits in a browser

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

- The gain of DINO ViT-S/16 over the old network is +0.007 with the rescuer count (standard error 0.002 over 300 resamples of whole rescuers) and +0.008 without it (0.001), so it passes the rule that rejected the five ideas in [What we tried and did not keep](#what-we-tried-and-did-not-keep). Inside a shelter the AUC goes from 0.802 to 0.814 and the reach with a 20% budget from 1.86× to 1.92×. Every figure of this comparison is from the first published setting and was not recomputed: rescuer-only folds, one unseeded run each. The "App model" column is the earlier model, with the rescuer's listing count; the last column, without it, is the recipe the app ships now (0.766 there; 0.769 with a fixed seed and folds grouped by linked rescuers).
- DINO ViT-S/16 and DINOv2 ViT-S/14 tie in the app model. The first was kept because its 8-bit file stays closer to the original (cosine similarity with the PyTorch embedding 0.997 against 0.981; a head trained on PyTorch embeddings scores 0.701 on the 8-bit ones against 0.703, where DINOv2 drops from 0.715 to 0.711) and it is faster (59 ms against 77 ms per photo on the notebook's CPU).
- TinyCLIP ViT-39M is 0.002 better at twice the download, which is inside the noise.
- The photo picker gains more than the risk model: its appeal head now explains 23% of the variance of the Pawpularity score out of sample, against 16% before, and orders two clearly different photos correctly 75% of the time, against 70%.
- The cost is the download: a 23 MB network file instead of 3.7 MB (about 26 MB with the runtime), fetched only when someone adds a photo and kept in the browser's Cache storage afterwards. The rest of the app is unchanged in size. The network now also calls a darkened copy of a photo the same picture, which the old one did not.

## Every photo, six image networks

`notebook/fur-boost-photo-views.ipynb` compares six pretrained networks, each fed the cover photo, the mean over all the listing's photos, or both, inside the app-style model (form + description score + photo score):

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

The scenario row of the first table in [Model](#model) is not a temporal test, because the data has no dates. Each rescuer's listings are split at random into two halves and a pet sees only how the other half ended: AUC 0.872 using every listing of the other half, 0.851 leaving out likely litter-mates and batch posts. That history does not help to rank animals inside one shelter, since they all share it.

## An honest finding

Listings with 5 or more photos are 9.2 points less likely to wait 100+ days. Comparing pets from the **same rescuer**, species and age band, the gap is +0.1 points.
Photos and long descriptions mostly signal a good rescuer. That is why Profile Doctor calls its tips "edits to try" and lets the shelter record which saved animals were adopted instead of promising an effect.

## Limitations

Each point is argued in the section it links to. Nothing here is new.

- **The data has no dates.** Nothing was tested forward in time. The rescuer's listing count included listings posted later, which a live platform would not know; that is one reason the app model no longer reads it ([What the rescuer's listing count was worth](#what-the-rescuers-listing-count-was-worth)).
- **It is weaker on rescuers it never saw.** AUC 0.748 on the locked fifth against 0.769 in cross-validation with folds grouped by linked rescuers, reach 1.55× against 1.88×, and a calibration slope of 0.82 (0.69 to 0.94) there: its scores are too spread out on new rescuers. The locked fifth is a stricter check, not a perfectly untouched one: the photo network had been chosen earlier using all rescuers ([The app model on rescuers it never saw, and simple baselines](#the-app-model-on-rescuers-it-never-saw-and-simple-baselines)).
- **The within-shelter figures rest on a few shelters.** One shelter supplies 33% of the pairs and five supply 64% ([Model](#model)).
- **A plain logistic regression is not far behind, and on new rescuers its reach is not shown to be lower.** Its AUC is 0.731 against 0.769 in cross-validation and 0.721 against 0.748 on the locked fifth; the paired gap is clear of zero for the AUC (+0.037 and +0.026). For the reach at a 20% budget it is clear in cross-validation (+0.16×, +0.02× to +0.31×) and not on the locked fifth (+0.13×, −0.07× to +0.31×) ([The app model on rescuers it never saw, and simple baselines](#the-app-model-on-rescuers-it-never-saw-and-simple-baselines)).
- **The level is off by the rescuer's size.** The model reads nothing about who lists, so it predicts 32.1% for rescuers with 1 to 3 listings, where 38.9% waited, and 25.1% for rescuers with 21 or more, where 17.7% waited. A shelter's own ranking is not affected; comparing levels across rescuers is ([Where the model is weaker](#where-the-model-is-weaker)).
- **One training, one seed.** With another LightGBM seed a listing's held-out score moves by 1.1 points at the median and 4.9 at the 95th percentile (largest 17.8), so a single percentage is not known to the point.
- **Young animals are under-reached**, and the calibration is off by state ([The app model on rescuers it never saw, and simple baselines](#the-app-model-on-rescuers-it-never-saw-and-simple-baselines), [Where the model is weaker](#where-the-model-is-weaker)).
- **The fee result is a lead, not an effect.** It rests on about 122 effective rescuers (361 list both free and paid animals), shrinks to −1.0 without the 20 that carry most of it, and does not pass a correction for the twelve coefficients tested ([What goes with a shorter wait, of the things a boost can buy](#what-goes-with-a-shorter-wait-of-the-things-a-boost-can-buy)).
- **The cover result is observational.** The gain per animal is small and may be nothing ([The same animal, a different cover](#the-same-animal-a-different-cover)).
- **Whether page views shorten the wait is not identified** ([Is it the page views or the picture?](#is-it-the-page-views-or-the-picture)).
- **Wording results from other countries do not carry over** ([What other studies found, checked here](#what-other-studies-found-checked-here)).
- **The target is "not adopted within 100 days"**, which includes animals never adopted in the data window, and the expected days are measured against band midpoints capped at 100 ([How long, not only whether](#how-long-not-only-whether)).
- **The payment prices and the unit prices are examples**, and the giving studies were run elsewhere ([What a gift loses on the way, and how it is asked for](#what-a-gift-loses-on-the-way-and-how-it-is-asked-for)).
- **The model is a snapshot.** Retraining has no owner, verifying Paw Quest actions is unpaid moderation for the shelter, and a "Fee sponsored" label can attract impulse adopters ([What a pilot would take](README.md#what-a-pilot-would-take)).
- **The demo is a demo.** No real money moves, the staff dialog has no sign-in, and the animals are drawn portraits ([What the app does, in detail](#what-the-app-does-in-detail)).
- **The photo network is a 26 MB download** with the runtime, fetched only when someone adds a photo ([A better photo network that still fits in a browser](#a-better-photo-network-that-still-fits-in-a-browser)).
