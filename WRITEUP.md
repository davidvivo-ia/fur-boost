> Working draft on branch `mejora/autonoma`. README and the live site carry the shipped figures.

# Fur Boost: find the pets who will wait longest, and fund the help they need

**Live demo:** https://davidvivo-ia.github.io/fur-boost/  
**Code (MIT):** https://github.com/davidvivo-ia/fur-boost  
**Notebooks:** [main analysis](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps) · [cover photo](https://www.kaggle.com/code/davidvib/fur-boost-photo-embeddings) · [every photo](https://www.kaggle.com/code/davidvib/fur-boost-every-photo-six-image-networks)  
**Video:** https://youtu.be/rlUAKN8oXdU

## The problem
In the PetFinder.my adoption data, **28%** of listed pets are still waiting after 100 days (4,197 of 14,993). Shelters cannot help every animal at once, and donors respond better to one named animal with a clear goal. Fur Boost spots likely long-stayers and turns that ranking into funding — **inside the same shelter**, so the budget hits more true long-stayers.

## What we built
A static web app. Everything, AI models included, runs in the visitor's browser. No server, no tracking. Demo animals only; no real money moves.

- **Profile Doctor** — live long-stay risk from form + description + cover photo; ranked edits; cover photo picker (DINO on-device).
- **Sponsor a Long-Stayer** — rank a shelter's animals by risk; sponsor boosts or fee pledges; sandbox ledger.
- **Paw Quest** — small verified tasks (share, rewrite, foster offer, cover choice); matching pool (simulated).
- **Impact** — calculators for reach at any budget and funds per 1,000 users.
- **Tour for judges · 2 min** — guided walk: problem → Doctor sample → cover → Sponsor → Impact → limits.

## Three numbers (shipped model)

| Metric | Cross-validation (linked-rescuer groups) | Locked fifth of rescuers |
|--------|------------------------------------------|---------------------------|
| AUC | **0.769** (0.755–0.782) | **0.748** (0.713–0.781) |
| Reach @20% within-shelter | **1.88×** random (1.66–2.13) | **1.55×** (1.22–2.05) |
| Base rate still waiting 100+ days | 28% | — |

The model does **not** use RescuerPetCount (or any who-listed signal). Removing it cost ~0.01 AUC in CV and left within-shelter reach unchanged. Fairer for new and one-time rescuers.

Source: `docs/model/headline.json`. Linked groups (shared photo or description), fixed seed, lock before final figures.

## Vs AutMatch (public rival)

| Criterion | Fur Boost | AutMatch |
|-----------|-----------|----------|
| Validation | Linked-rescuer groups + locked fifth | Standard (details on their site) |
| Rescuer count in model | **No** (fairness / cold-start) | Yes (among 16 inputs) |
| Photo / text in shipped model | Yes (DINO cover + TF-IDF/char) | Not in shipped core |
| Reach metric | **Within-shelter** 1.88× @20% | Global top-20% 2.15× (different definition) |
| Cost / hosting | RM 0 (GitHub Pages ~33k users) | Similar static |
| Judge tour | **Yes · 2 min** | Yes |
| Honesty on limits | Calibration gap on unseen, puppies under-reached, stated | — |

We report within-shelter reach because that is how a shelter would use the ranking. Global top-20% mixes shelter size and is easier to inflate.

## Data science (summary)

- **Inputs the shelter can control:** form fields (monotone constraints), description, cover photo. Nothing about who lists.
- **CV:** 5-fold grouped by linked rescuers (not only RescuerID), so copied listings do not leak.
- **Baselines:** plain logistic on the same form is beaten on AUC in CV and on the lock; reach gap is clear in CV, not always on the lock.
- **Limits we state:** weaker on unseen rescuers; level miscalibration by rescuer size; puppies/kittens under-reached at listing time; observational findings (day-30 boost timing, one-time accounts) are not causal.

Full tables, intervals and notebooks: [ANALYSIS.md](ANALYSIS.md), [MODEL_CARD.md](MODEL_CARD.md), [REPRODUCE.md](REPRODUCE.md).

## Cost per 1,000 monthly users
Hosting RM 0. Inference in-browser RM 0. Gifts: if 1.3% give RM 20, about RM 247 reaches shelters after payment fees (range in [COST.md](COST.md)). Nothing measured yet — zero users.

## Why this can win for shelters and the contest
1. **Honest ranking inside the shelter** without leaning on who listed.
2. **Demo a judge can finish in two minutes** (tour + live Doctor + numbers).
3. **Zero run cost** and privacy by design (CSP, on-device photo).
4. **Every claim tied to a file and a test.**

## Limitations
Historical one-platform data; no dates; bot and fundraising rates simulated; edits are not proven causal. Pilot path in README.

## Reproducibility
Public notebooks and repo scripts rebuild the models. Unit + browser + accessibility tests on every push. No competition data redistributed.

## When to help (day 30)
On a 20% budget, ranking animals still waiting at day 30 reaches **52.8%** of long-stayers versus **41.4%** at listing (+11.3 points, 10.1–12.8). Partly mechanical (early adopters have left); the price is a 30-day delay. Shown in the Impact tab. Source: `docs/model/timing.json`. Observational.
