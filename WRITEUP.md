# Fur Boost: find the pets who will wait longest, and fund the help they need

**Live demo:** https://davidvivo-ia.github.io/fur-boost/  
**Code (MIT):** https://github.com/davidvivo-ia/fur-boost  
**Notebooks:** [main analysis](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps) · [cover photo](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings)  
**Video:** https://youtu.be/74MOVLgquyM

## The problem
In the PetFinder.my adoption data, 28% of listed pets are still waiting after 100 days. Shelters cannot help every animal at once, and donors respond better to one named animal with a clear goal than to a "Donate" button. Fur Boost spots likely long-stayers on day one and turns that ranking into funding.

## What we built
A static web app with four parts. Everything, including the AI models, runs in the visitor's browser. The demo uses synthetic animals; nothing is scraped.

- **Sponsor a Long-Stayer (fundraising).** Each week the model ranks a shelter's animals by risk. Each animal gets a goal priced from the model (risk × expected extra days in care). A supporter picks RM 10, 20 or 50, pays by FPX, DuitNow QR or card, and gets a receipt; every gift appears in a public ledger.
- **Profile Doctor (premium for shelters).** The long-stay risk updates as a rescuer types, reading the form, the description and the cover photo, with ranked edits to try and a one-click A/B plan. The **cover photo picker** scores several photos of the same pet on the device, warns about dark or blurry shots, and suggests which to lead with.
- **Paw Quest (community).** Missions such as sharing a long-stayer or volunteering for a photo day. A corporate sponsor's matching pool releases RM 2 per **verified** action.
- **Impact.** Two calculators built on measured numbers: adoptions per ringgit, and funds per 1,000 users.

## Who pays, and how the money moves
- **Individual sponsors** fund a boost (photo session, featured week, vet check) for one named long-stayer. Money goes straight to the shelter's own payment account; Fur Boost never holds funds. *Simulated: the checkout, receipt and ledger are a sandbox.*
- **Shelters and pet owners** use Profile Doctor free; a pay-what-you-want fee to PetFinder.my unlocks the A/B plan and photo picker. *Simulated.*
- **Corporate sponsors** fund the matching pool, capped per month. *Simulated.*

## Data science

### Validation
We used the 14,993 labelled adoption profiles and the 9,912 Pawpularity photos. One rescuer can post hundreds of listings (the largest posted 459), so random folds let a model learn who posted a listing. All results use **5-fold cross-validation grouped by RescuerID**.

### Models
| Long-stay model (100+ days) | AUC | Same-shelter AUC |
|---|---|---|
| Form only: LightGBM, monotone, 29 inputs | 0.764 | 0.737 |
| **App model**: + description score + cover photo score, all in the browser | **0.777** | **0.802** |
| Full offline model: + shelter profile, ConvNeXt photo scores, LightGBM + CatBoost | 0.800 | 0.827 |
| Scenario: + how each rescuer's other listings ended | 0.83 to 0.86 | no gain |

Same-shelter AUC ranks only animals of the same shelter, which is what a shelter's weekly list needs. The description score is a logistic model on 2,000 words and word pairs; the photo score is a logistic head on the MobileNetV3-small embedding the picker already ships. Both are fitted **inside each training fold**. Split three ways, the full model averages 0.802 (0.800 to 0.803). The cover photo is the largest step: alone it ranks a shelter's animals better than the whole form (0.763).

Two leaks we closed. Some descriptions were edited after the pet left: where "been adopted" appears, 13% are long-stayers against 28% overall, so outcome words are removed. And a text term must be used by 20+ rescuers, which keeps contact names out.

The scenario row is a range, not a test: the data has no dates, so each rescuer's listings were split at random in two and a pet saw how the other half ended (0.86), or that half without likely litter-mates (0.83). Only PetFinder.my has this history.

The app model is **calibrated**: predicted 0.20, 0.42 and 0.71 map to observed 0.20, 0.43 and 0.69. Monotone constraints stop it from ever saying that a photo or a vaccination makes a pet wait longer. A 5-class adoption speed model reaches QWK 0.379; the photo appeal head, R² 0.16 on Pawpularity.

### Finding 1: photo count is the rescuer, not the photos
Listings with five or more photos are 9.2 points less likely to wait. Compared inside the **same rescuer, species and age band** (797 groups), the gap is +0.1 points. Careful rescuers do everything well, so Profile Doctor says "edits to try" and gives each shelter an A/B plan instead of a promise.

### Finding 2: what is in the cover photo does matter
We trained an appeal head on Pawpularity, a separate dataset with no adoption outcomes, and scored every listing's cover photo. With a fixed effect per rescuer (1,767 rescuers, clustered errors) and the form-only risk as a control, a cover one standard deviation more appealing goes with **4.1 points lower long-stay risk** (standard error 0.5). Photo count adds nothing. The score sees the animal as well as the photograph, so the picker applies it only where that is fair: choosing between photos of the same pet.

Brightness and sharpness explain none of Pawpularity, so the picker gives no lighting advice. When we darkened or blurred 1,500 photos on purpose, the head did not mark them down, because it has never seen such damage. The picker therefore sets aside photos darker, blurrier or smaller than 99% of real listing photos. That guard caught 88% of the darkened and 100% of the blurred photos, against 1% of originals.

### Does the ranking raise more help per ringgit?
With a 20% budget, the app model reaches 43% of true long-stayers, against 28% for "oldest first" and 20% at random. Inside the same shelter (200 shelters, 5,972 pets) it reaches **1.86× more long-stayers** than random choice with the same money (1.77× with no photos; 1.95× for the full model).

### Bot and abuse safeguards
There are no public click logs, so we claim no real-world accuracy. We simulated honest and scripted sessions, trained a logistic model on three bot families and tested it on two it never saw. It stops the three cheap script types and pauses 0.01% of honest sessions, but **misses both unseen attacks**. So money is protected by design: five actions per device per day, and the pool pays only for verified actions. With 5% bot accounts, the share of the pool reaching bots falls from 84% to 51% (filter), 2.6% (plus cap) and 0.3% (plus verification). The app shows this table.

## Cost per 1,000 active users versus funds raised
| Monthly, per 1,000 users | RM |
|---|---|
| Hosting (GitHub Pages; 0.4 MB first visit, the photo picker adds 15 MB on first use, then cached) | 0 |
| AI inference in the browser (risk and text models in plain JavaScript, photo model with ONNX Runtime Web) | 0 |
| Payment fees (RM 1 per FPX transfer, paid from gifts) | about 15 |
| **Reaches shelters** | **about 490 (260 to 810)** |

The range is a 20,000-run simulation: 1.6% of visitors donate (M+R Benchmarks; we draw 0.7% to 2.8%), gifts of RM 10/20/50, and 5 to 15% of users completing one verified action. There is no server, database or tracking.

## Impact and viability
- **A reason to give.** A named animal, a goal tied to its expected care cost, a receipt and a public ledger. The Impact tab turns the measured 1.86× into numbers a shelter can edit: with 100 animals, a 20% budget, RM 60 boosts and a boost that works 25% of the time, one extra adoption of a long-stayer costs sponsors about RM 740 with Fur Boost, against RM 1,370 when animals are picked at random.
- **Easy to adopt.** PetFinder.my needs no new infrastructure: the app is static files, the models need only what a listing already has, and with its own outcome history the ranking gets better still.
- **Honest by construction.** Calibrated risks, edits framed as experiments, a bot test that reports its own failures, and a funds estimate that comes with a range.
- **Next step.** A four-week pilot with one shelter: A/B the cover photo and the boost on its next 40 listings, and replace our assumptions with its numbers.

## Limitations
- The data is historical and from one platform; retrain and monitor drift before launch.
- Bot thresholds and fundraising rates are simulated and must be recalibrated on real logs.
- Observational data cannot prove an edit causes faster adoption. The A/B plan exists for that.

## Reproducibility
Two public notebooks rebuild the baseline, the findings and the photo embeddings. In the repository, `train/app_model_v2.py` and `train/full_model.py` rebuild the app model and the model table from those embeddings, and a browser test runs the app end to end. No competition data is redistributed.
