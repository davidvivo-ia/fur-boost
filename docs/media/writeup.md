
**Live demo:** [https://davidvivo-ia.github.io/fur-boost/](https://davidvivo-ia.github.io/fur-boost/)  
**Code (MIT):** [https://github.com/davidvivo-ia/fur-boost](https://github.com/davidvivo-ia/fur-boost)  
**Notebook:** [https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps)  
**Video:** [https://youtu.be/sfXzIGaJgMk](https://youtu.be/sfXzIGaJgMk)  

## The problem
In the PetFinder.my adoption data, 28% of listed pets are still waiting after 100 days. Shelters have little time and less money, so help goes to whoever asks loudest, not to the animals who need it most. And donors respond far better to one named animal with a clear goal than to a general "Donate now" button.

Fur Boost answers two questions on day one of a listing:
1. **Which pets are likely to become long-stayers?** Then sponsors and volunteers can focus on them.
2. **Which edits to a listing are worth trying?** Without promising more than the data can prove.

## What we built
Fur Boost is a static web app with three modules. Everything, including the model, runs in the visitor's browser.

- **Profile Doctor (premium feature for shelters).** A rescuer fills in a listing form. The long-stay risk updates as they type, and the app ranks edits to try (more photos, a fuller description, mentioning litter training, a video, deworming). One click saves an A/B plan: alternate listings get the edit, so the shelter measures the real effect on its own animals.
- **Sponsor a Long-Stayer (fundraising).** Each week the model ranks a shelter's animals by risk. Supporters fund a small, concrete boost for the highest-risk pets: a photo session, a featured slot, a vet check. A progress bar per pet shows the goal. Payments are simulated, as the rules require.
- **Paw Quest (community engagement).** Small missions put long-stayers in front of more people: share a listing, volunteer for a photo day, rewrite a weak description, foster for a weekend. An on-device check pauses bursts of clicks that look automated (very short, very regular intervals, no pointer movement), so points and leaderboards stay honest without collecting personal data.

The demo uses synthetic animals and no live PetFinder.my data. Nothing is scraped.

## Who pays, and how the money moves
- **Individual sponsors (RM 10 to 50).** They fund a boost for one named long-stayer. The money goes straight to the shelter's own payment account (FPX, DuitNow or card); Fur Boost never holds funds. *Checkout is simulated in the demo.*
- **Shelters and pet owners.** Profile Doctor is free to try. A small pay-what-you-want fee to PetFinder.my unlocks the A/B plan. *Simulated.*
- **Corporate sponsors.** They fund a matching pool, and each verified Paw Quest action releases a fixed amount to a shelter. The bot check protects that pool. *Simulated.*

## Data science

### Data and validation
We used the 14,993 labelled profiles from the PetFinder.my Adoption Prediction data, plus the 9,912 Pawpularity records for a side analysis.

The most important design choice was the validation scheme. One rescuer can post hundreds of listings (the largest posted 459). The ten biggest rescuers account for 12.7% of all listings. With random folds, a model can learn who posted a listing instead of what helps, and its score overstates how it will do for a new shelter. All results below use **5-fold cross-validation grouped by RescuerID**, so no rescuer is ever in both train and test.

### Features
We kept only fields a shelter can type into a listing form: species, age, breed, gender, colours, size, fur, health, quantity, fee, state, vaccination, deworming and sterilisation, number of photos and videos, description length, whether the pet has a name, six keyword flags (for example toilet/litter trained, gentle/friendly, good with kids), and the number of listings the shelter has posted.

### Models and results
| Task | Model | Metric (rescuer-grouped CV) |
|---|---|---|
| Adoption speed, 5 classes | LightGBM regression with class thresholds tuned for QWK; TF-IDF→SVD text components fitted inside each fold | QWK 0.379 |
| Long stay (AdoptionSpeed = 4) | LightGBM classifier, monotone constraints, form inputs only | AUC 0.764, Brier 0.165 (base 0.202) |

The long-stay model is **well calibrated**. By decile, predicted 0.20 maps to an observed rate of 0.20, 0.41 to 0.41, and 0.69 to 0.67. This matters because the app shows probabilities to people. Among the top 10% of pets it flags, 67% really wait 100+ days, against a 28% base rate. Performance is similar for dogs (AUC 0.759) and cats (0.769).

We added **monotone constraints** on the levers a shelter controls (photos, videos, description length, name, health treatments). The model can never claim that adding a photo makes a pet wait longer. This costs only 0.006 AUC compared with the unconstrained model (0.770) and makes the advice consistent.

### The key finding: is it the photos, or the rescuer?
Asked "what if this listing had 5 photos?", the model answers that risk drops by about 5 points. The raw data agrees: listings with 5 or more photos are 9.2 points less likely to wait 100+ days.

We then compared pets **from the same rescuer, of the same species and age band** (797 matched groups, 6,108 pets). The gap almost disappears:

| Edit | Model what-if | Raw gap | Within same rescuer |
|---|---|---|---|
| 5+ photos | −5.3 pp | −9.2 pp | +0.1 pp |
| 80+ words | −5.1 pp | −2.7 pp | −0.7 pp |
| A video | −1.9 pp | −7.2 pp | −0.6 pp |

Photos and long descriptions mostly signal a careful, well-organised rescuer. They are not proven causes of faster adoption. Many tools would show the naive number as a promise. We changed the product instead:

- The model is used for what it does well: **ranking** pets by risk, to target sponsorship and volunteer time.
- Profile Doctor shows **"edits to try"**, explains why, and offers a built-in A/B plan so each shelter can measure the real effect.

### Does the ranking raise more help per ringgit?
A shelter can only boost a few animals. With a 20% budget, ranking by the model reaches 42% of all true long-stayers, against 28% for "oldest first" and 20% at random. The strictest test compares animals **inside the same shelter** (200 shelters, 5,972 pets): the model reaches **1.74× more long-stayers** than random choice with the same money. The app's Impact tab turns this measured curve into adoptions and cost under assumptions each shelter can edit.

### Pawpularity flags
The 12 photo-composition flags (eyes, face, blur and so on) explain essentially none of the variance in Pawpularity (out-of-fold R² ≈ 0.00). So we do not sell checklist-style photo advice; real photo feedback needs image models (in progress).

## Cost per 1,000 active users versus funds raised
| Item | Monthly cost per 1,000 users |
|---|---|
| Hosting (GitHub Pages, static; about 12 MB first load, then cached) | $0 |
| Inference (ONNX Runtime Web in the visitor's browser, 437 KB model) | $0 |
| Retraining (the Kaggle notebook, about 2 minutes) | $0 |

There is no server, database or tracking; a shelter's A/B plan, sponsorship progress and quest points live in the browser. The browser model matches Python to within 2×10⁻⁷.

**Expected funds.** M+R Benchmarks 2026 reports that 1.6% of nonprofit website visitors donate. At that rate and our RM 20 default gift, 1,000 active users raise about **RM 320 (roughly US$70) a month at zero running cost**. This is conservative: the same benchmark averages US$1.33 per visitor in the US.

## Impact
- **Targeted fundraising.** Donors respond to one named animal with a clear goal. Fur Boost picks the animals for whom a boost matters most, and the ranking is calibrated, so a shelter can plan with it (for example, "about 6 of our 24 animals are expected to wait 100+ days").
- **Better listings, measured honestly.** Shelters get concrete edits and a simple way to learn what works for them, rather than generic tips.
- **Community without bots.** Volunteer missions turn attention into action, and the on-device check keeps rewards fair without collecting data.
- **Zero cost** means any rescuer can use it, including the many one-person rescuers in the data.

## Limitations and next steps
- The training data is historical and from one platform. Before a launch, the model should be retrained on recent listings and monitored for drift.
- Observational data cannot prove that an edit causes faster adoption; that is exactly why the A/B plan exists. The next step is to aggregate those experiments across shelters.
- Image models for photo feedback, Malay-language text features, a real payment sandbox and shelter accounts.

## Reproducibility
The Kaggle notebook runs end to end on the competition data and rebuilds every number in this writeup, then exports the ONNX model. The repository holds the app, training scripts and the video pipeline. Competition data is not redistributed.
