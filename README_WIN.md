# How Fur Boost can win AI Fur Good

Deadline: **28 February 2027, 23:59 UTC**. Prize pool: $50,000.

## What the contest actually rewards

Judges score a working fundraising tool + public Kaggle Notebook + Writeup (≤1,500 words) + demo video (≤3 min) + cost estimate. Rubric emphasizes product usability for shelters, data science rigor, honesty, and low cost. Demo must stay online through judging. No scraping of PetFinder.my.

## Competitors we found (public as of 2026-12-29)

| Entry | What it does | Model | Differentiator | Weakness vs us |
|-------|--------------|-------|----------------|----------------|
| **AutMatch** (autismobrasil) | Browser app, LightGBM, shelter ranking, i18n EN/PT/MS, polished mobile | AUC ~0.768 on unseen rescuers; uses rescuer listing count | Strong i18n, polish, "for judges" section | Uses rescuer count (unfair for cold-start); no linked-group validation stated; no day-30 insight |
| **Waiting League** (kyisaiah47) | Fantasy-football style game: pick 11 animals, score when they get adopted | Model trained on contest data | Creative engagement loop | Game, not a fundraising tool a shelter staff uses daily; less direct impact path |
| Others | Mostly not yet public or still in notebook stage | — | — | — |

Most teams will ship a notebook + a simple ranking page. The ones that win will have a tool a shelter staff can finish a task in under 2 minutes and a story that is hard to copy.

## Where we are stronger (with evidence)

| Dimension | Fur Boost | AutMatch | Why it matters for the jury |
|-----------|-----------|----------|-----------------------------|
| Fairness / cold-start | **No RescuerPetCount** | Yes (among 16 inputs) | New or one-time rescuers are not penalized. Reach within-shelter unchanged. |
| Validation | Linked-rescuer groups (photo/desc copy) + locked fifth | Standard rescuer groups (stated) | Less leakage. Numbers are harder to game. |
| Reach metric | **Within-shelter** 1.88× CV / 1.55× locked | Global top-20% (different definition) | Matches how a shelter actually spends a budget. |
| Photo in shipped model | Yes (DINO ViT-S/16 on-device) | Not in core shipped model | Cover photo is something the shelter controls. |
| Day-30 insight | **+11 points reach** on same budget (timing.json) | Not shown | Concrete, measured operational advice. |
| Judge tour | 2 min guided walk (problem → Doctor → day-30 → limits) | Yes | A judge can finish without getting lost. |
| Cost | RM 0 hosting up to ~33k users; inference in browser | Similar static | Meets the "cheap enough for small shelters" bar. |
| Honesty on limits | Calibration gap, puppies under-reached, observational day-30 stated | — | Builds trust. |

## What still wins points (and only you can do)

1. **Publish the official Kaggle Writeup** (paste WRITEUP.md, attach Notebook + demo + video). Without this there is no valid submission.
2. **Merge `mejora/autonoma` to main** so the live demo has the tour, i18n EN/MS and day-30 card. Judges will open the live URL.
3. **A short pilot** (even 5–10 animals with one shelter). The biggest remaining differentiator. Qualitative is enough.
4. Keep the demo online through judging.

## One sentence for the jury

We are the only entry that ranks long-stayers **inside the same shelter**, without using who listed them, with a measured day-30 timing result, and a 2-minute tour a judge can finish on their phone.

Sources: `docs/model/headline.json`, `docs/model/timing.json`, AutMatch public README and notebook, Waiting League public video and repo.
