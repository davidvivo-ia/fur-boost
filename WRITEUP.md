# Fur Boost: find the pets who will wait longest, and fund the help they need

**Live demo:** https://davidvivo-ia.github.io/fur-boost/  
**Code (MIT):** https://github.com/davidvivo-ia/fur-boost  
**Notebooks:** [main analysis](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps) · [cover photo](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings)  
**Video:** https://youtu.be/74MOVLgquyM

## The problem
In the PetFinder.my adoption data, 28% of listed pets are still waiting after 100 days. Shelters cannot help every animal at once, and donors respond far better to one named animal with a clear goal than to a general "Donate" button. Fur Boost spots the likely long-stayers on day one and turns that ranking into funding.

## What we built
A static web app with four parts. Everything, including two AI models, runs in the visitor's browser. The demo uses synthetic animals; nothing is scraped from PetFinder.my.

- **Sponsor a Long-Stayer (fundraising).** Each week the model ranks a shelter's animals by risk. Each animal gets a goal priced from the model (risk × expected extra days in care). A supporter picks RM 10, 20 or 50, pays by FPX, DuitNow QR or card, and gets a receipt; every gift appears in a public ledger.
- **Profile Doctor (premium for shelters).** The long-stay risk updates as a rescuer types a listing, with ranked edits to try and a one-click A/B plan. The **cover photo picker** scores several photos of the same pet on the device, warns about dark or blurry shots, and suggests which to lead with.
- **Paw Quest (community).** Missions such as sharing a long-stayer or volunteering for a photo day. A corporate sponsor's matching pool releases RM 2 per **verified** action.
- **Impact.** Two calculators built on measured numbers: adoptions per ringgit, and funds per 1,000 users.

## Who pays, and how the money moves
- **Individual sponsors** fund a boost (photo session, featured week, vet check) for one named long-stayer. Money goes straight to the shelter's own payment account; Fur Boost never holds funds. *Simulated: the checkout, receipt and ledger are a sandbox.*
- **Shelters and pet owners** use Profile Doctor free; a pay-what-you-want fee to PetFinder.my unlocks the A/B plan and photo picker. *Simulated.*
- **Corporate sponsors** fund the matching pool, capped per month. *Simulated.*

## Data science

### Validation
We used the 14,993 labelled adoption profiles and the 9,912 Pawpularity photos. One rescuer can post hundreds of listings (the largest posted 459), so with random folds a model learns who posted a listing. All results use **5-fold cross-validation grouped by RescuerID**: no rescuer is in both train and test.

### Models
| Task | Model | Result (rescuer-grouped CV) |
|---|---|---|
| Adoption speed, 5 classes | LightGBM + TF-IDF→SVD text, thresholds tuned | QWK 0.379 |
| Long stay (100+ days), app model | LightGBM, monotone, 29 form inputs | AUC 0.764, Brier 0.165 (base 0.202) |
| Long stay, form + cover photo | adds a ConvNeXt-tiny image score | AUC 0.782 |
| Photo appeal, browser head | MobileNetV3-small + ridge on Pawpularity | R² 0.16, RMSE 18.9 |

The app model is **calibrated**: predicted 0.20, 0.41 and 0.69 map to observed 0.20, 0.41 and 0.67. Of the top 10% it flags, 67% really wait 100+ days. Dogs and cats score alike (AUC 0.759 and 0.769). Monotone constraints stop the model from ever saying that adding a photo or a vaccination makes a pet wait longer; they cost 0.006 AUC.

### Finding 1: photo count is the rescuer, not the photos
The model says five or more photos cut risk by 5 points, and the raw data shows a 9.2-point gap. Compared inside the **same rescuer, species and age band** (797 groups), the gap is +0.1 points. Long descriptions and videos shrink the same way (−0.7 and −0.6). Careful rescuers do everything well. So Profile Doctor says "edits to try" and gives each shelter an A/B plan instead of a promise.

### Finding 2: what is in the cover photo does matter
We trained a small appeal head on Pawpularity, a separate dataset with no adoption outcomes, and scored every adoption listing's cover photo. In a regression with a fixed effect per rescuer (1,767 rescuers, clustered errors) and the form-only risk as a control, a cover photo one standard deviation more appealing goes with **4.1 points lower long-stay risk** (standard error 0.5), for dogs and cats alike. Photo count adds nothing (+1.7, standard error 1.2). The score sees the animal as well as the photograph, so we apply it only where that is fair: choosing between photos of the same pet.

We also tested the tool against itself. Brightness, contrast and sharpness explain none of Pawpularity (R² 0.00) and do not predict long stays, so the picker gives no lighting advice. And when we darkened, blurred or shrank 1,500 photos on purpose, the head did not mark them down (its score rose 1 to 2 points on average), because it has never seen such damage. The picker therefore sets aside photos darker, blurrier or smaller than 99% of real listing photos and says their score is unreliable. That guard caught 88% of the darkened and 100% of the blurred photos, against 1% of originals; it does not catch a pet that is merely small in the frame.

### Does the ranking raise more help per ringgit?
With a 20% budget, the model reaches 42% of true long-stayers, against 28% for "oldest first" and 20% at random. Inside the same shelter (200 shelters, 5,972 pets) it reaches **1.74× more long-stayers** than random choice with the same money.

### Bot and abuse safeguards
There are no public click logs, so we do not claim real-world accuracy. We simulated honest and scripted sessions, trained a logistic model on three bot families and tested it on two it never saw. It stops all three cheap script types and pauses 0.01% of honest sessions, but **misses both unseen attacks** (a stealth bot and a sped-up replay). So money is protected by design: a cap of five actions per device per day, and the pool pays only for verified actions (a friend opened the link, or the shelter confirmed). In a scenario with 5% bot accounts, the share of the pool reaching bots falls from 84% to 51% (filter), 2.6% (plus cap) and 0.3% (plus verification). The app shows this table, failures included.

## Cost per 1,000 active users versus funds raised
| Monthly, per 1,000 users | RM |
|---|---|
| Hosting (GitHub Pages; 0.3 MB first visit, the photo picker adds 15 MB on first use, then cached) | 0 |
| AI inference in the browser (risk model in plain JavaScript, photo model with ONNX Runtime Web) | 0 |
| Payment fees (RM 1 per FPX transfer, paid from gifts) | about 15 |
| **Reaches shelters** | **about 490 (260 to 810)** |

The range is a 20,000-run simulation over stated inputs: 1.6% of visitors donate (M+R Benchmarks; we draw 0.7% to 2.8%), gifts of RM 10/20/50, and 5 to 15% of users completing one verified action. Fees take about 5% of gifts. There is no server, database or tracking: plans, ledger and points live in the browser.

## Impact and viability
- **A reason to give.** A named animal, a goal tied to its expected care cost, a receipt and a public ledger. The Impact tab turns the measured 1.74× into numbers a shelter can edit: with 100 animals, a 20% budget, RM 60 boosts and a boost that works 25% of the time, one extra adoption of a long-stayer costs sponsors about RM 790 with Fur Boost, against RM 1,370 when animals are picked at random.
- **Easy to adopt.** PetFinder.my needs no new infrastructure: the app is static files, the models need only fields a listing already has, and retraining is one free-CPU notebook that runs in minutes.
- **Honest by construction.** Calibrated risks, edits framed as experiments, a bot test that reports its own failures, and a funds estimate that comes with a range. Shelters and sponsors can check every claim.
- **Next step.** A four-week pilot with one shelter: A/B the cover photo and the boost on its next 40 listings, and replace our assumptions with its numbers.

## Limitations
- The data is historical and from one platform; retrain and monitor drift before launch.
- Bot thresholds and fundraising rates are simulated and must be recalibrated on real logs.
- Observational data cannot prove an edit causes faster adoption. The A/B plan exists for that, and a pilot with one shelter is the next step.

## Reproducibility
Two public notebooks rebuild every number here from the competition data and export the browser models. The repository holds the app, training scripts and the video pipeline. No competition data is redistributed.
