# Submission checklist — AI Fur Good

Deadline: **28 February 2027, 23:59 UTC**.

## Required pieces

| Piece | Status | Link / location |
|-------|--------|-----------------|
| Working fundraising tool | Live | https://davidvivo-ia.github.io/fur-boost/ |
| Public Kaggle Notebook | Live | [main analysis](https://www.kaggle.com/code/davidvib/fur-boost-who-will-wait-longest-and-what-helps) |
| Kaggle Writeup ≤ 1,500 words | Draft in repo (~753 words) | [WRITEUP.md](WRITEUP.md) — publish on Kaggle Writeup tab |
| Demo video ≤ 3 min | Live | https://youtu.be/rlUAKN8oXdU |
| Cost per 1,000 users | Documented | [COST.md](COST.md) and WRITEUP |
| No scraping of PetFinder.my | Declared | Offline models only |
| Demo stays online through judging | Planned | GitHub Pages |

## What a judge can do in 2 minutes

1. Open the demo.
2. Click **Tour for judges · 2 min** (or the MS version).
3. See the problem, a live Doctor sample, the day-30 insight, and the limits.

## Unique claims (with evidence)

- We do **not** use RescuerPetCount. Within-shelter reach stays the same; cold-start is fairer.
- Validation uses **linked-rescuer groups** (shared photo or description).
- **Day-30 ranking** reaches ~11 points more long-stayers on the same budget (timing.json).
- Cost is RM 0 up to ~33k monthly users.

## Before final submit

- [ ] Publish WRITEUP.md text as the official Kaggle Writeup (attach Notebook + demo URL + video).
- [ ] Confirm video duration ≤ 3 min.
- [ ] Keep Pages online.
- [ ] (Optional) pilot note with a real shelter.

Source of numbers: `docs/model/headline.json`, `docs/model/timing.json`, `docs/model/funnel.json`.
