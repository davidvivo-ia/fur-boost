# Changelog

Grouped by day, from `git log`. Newest first. Work not yet committed is under "Unreleased".

## Unreleased (26 December 2026)

- Cost model rebuilt: gifts only in the headline, a low, expected and high case (0.3%, 1.3%, 1.6% give), fees by payment rail, refunds, failed charges and labour as explicit inputs, a hosting ceiling, unit economics. The sponsor matching pool is shown apart as hypothetical. See [COST.md](COST.md).
- The risk model was retrained without the rescuer's listing count, so it reads nothing about who posted a listing. Every figure on the site is now the shipped model's; the Impact page offers two tests of the gain (rescuers set aside, cross-validated) and names the first published run only in a note.
- New section "When to help, and whom the list misses": how the estimate changes with days waited, one-time posters, and a pilot design.
- New files: model card, privacy, accessibility, architecture, cost and this changelog.

## 25 December 2026

- Faster first tap; photos are scored off the page's main thread; the app works offline after the first visit.
- Clearer Sponsor, Paw Quest and Impact screens; sharing on WhatsApp.
- Fixes from an audit: one guided path through the app, honest stamps on Profile Doctor edits, texts that agree with each other, sturdier handling of stored data.

## 24 December 2026

- Stricter figures across the site: folds that keep linked accounts together, a locked fifth of rescuers, a fixed seed.
- The simple baseline scored on the locked rescuers, with paired intervals. Wording changed to say "goes with", not "causes".
- A check that a cover photo shows the right species.
- Sponsor: donor consent and undo; the money trail made consistent.
- Paw Quest: keyboard users are no longer mistaken for scripts; honest volunteers are no longer refused.
- Security fixes, design polish and plainer words. Status lines for screen readers.
- The notebook was shown to run from start to end. New video sources and screenshots.

## 23 December 2026

- The cover photo measured against the animal's own other photos, and the app rebuilt around that finding.
- The photo model changed to a small vision transformer with 8-bit weights.
- Second Look: a boost can buy a better photo; the volunteer chooses among the animals with most to gain.
- Sponsored adoption fee, charged only on adoption. A table of what a boost can buy.
- QR and partner-paid payment rails. Gifts asked for as whole units.
- Staff can record outcomes. Real Paw Quest tasks. A description to copy. Phone layout.
- A waiting curve: chance of being home by day 7, 30 and 90.
- Five attacks on the headline number; robustness of every headline figure; a log of ideas tried and rejected.
- Page views against the picture: Pawpularity of shared covers compared with the wait.
- Tests of which changeable parts of a listing go with a shorter wait inside the same rescuer.
- Locked-rescuer figures and baselines. Overclaims removed from notebooks, video and README.
- Scrolling tables can be reached with the keyboard.

## 17 December 2026

- Two more checks on the score. A note in the photo picker when a photo is repeated.
- One sentence on subgroup results in the writeup.

## 16 December 2026

- Risk model v2: the estimate now reads the description and the cover photo.
- A full offline model that reads every photo, with a check that it is not reading words written on photos.
- Where the model is weaker: results by species, age, rescuer size and cover photo.
- The web app redesigned: 40 times less to load on a first visit, readable modules, charts, own icons, dark theme, an explanation of each estimate.
- Profile Doctor: a ranked shelter list saved on the device, with CSV export.
- An end-to-end test. New video and Kaggle card image.

## 15 December 2026

- First version: a long-stay model that runs in the browser, Profile Doctor, Sponsor a Long-Stayer and Paw Quest.
- Impact calculator with the targeting gain measured inside shelters.
- Sponsor flow with model-priced goals, a sandbox checkout, receipts and a ledger.
- Paw Quest: a model-based script check with a stress test, a daily cap, verified pay-out and a matching pool.
- Funds per 1,000 users: first simulation and calculator.
- Cover photo picker running in the browser.
- Analysis notebook, photo notebooks, writeup draft, demo video and its pipeline.
