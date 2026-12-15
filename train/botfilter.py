"""Paw Quest bot filter: a stress test on simulated sessions.

There are no public click logs for PetFinder.my, so this script does NOT claim
real-world accuracy. It simulates human and scripted sessions from documented
assumptions, trains a small logistic model on three bot families, and reports how
it does on two families it never saw. The thresholds must be recalibrated on
real, labelled logs before launch.

Assumptions
- Humans aim at a button with endpoint scatter sigma ~ W/4.133 (the effective
  target width of Fitts' law, 4% misses), so sigma is ~0.48 of the half-width.
  We draw each user's sigma in 0.25-0.60 and keep only clicks inside the button.
- Human gaps between actions are lognormal. Most users take seconds to minutes;
  15% are "impatient" and click through with a median of 0.6-1.5 s.
- 60% of humans are on touch screens, where almost no pointer-move events exist.
- Bots: A) script loop, B) timer with jitter, C) automation framework with
  human-like delays; held out: D) stealth (fake mouse path, random offsets),
  E) a recorded human session replayed 3x faster.

Outputs docs/model/botfilter.json (weights for the browser) and prints metrics.
"""
import json, sys
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

rng = np.random.default_rng(7)
FEATS = ['log_median_gap', 'gap_cv', 'log_moves', 'offset_sd', 'offset_mean', 'touch']


def feats(gaps, moves, off, touch):
    """gaps in ms (k-1), moves per click (k), off = normalised |offset| per click (k, 2)."""
    r = np.hypot(off[:, 0], off[:, 1])
    return [np.log10(np.median(gaps)), gaps.std() / gaps.mean(), np.log1p(moves.mean()) * (1 - touch),
            off.std(axis=0).mean(), r.mean(), touch]


def trunc_normal(sigma, k):
    out = np.empty((k, 2))
    for i in range(k):
        while True:
            v = rng.normal(0, sigma, 2)
            if np.all(np.abs(v) <= 1):
                out[i] = v
                break
    return out


def human(k, speed=1.0):
    touch = int(rng.random() < 0.6)
    impatient = rng.random() < 0.15
    med = rng.uniform(600, 1500) if impatient else 10 ** rng.uniform(np.log10(1500), np.log10(60000))
    sig = rng.uniform(0.3, 0.6) if impatient else rng.uniform(0.4, 1.0)
    gaps = np.maximum(250, med * np.exp(rng.normal(0, sig, k - 1))) / speed
    moves = rng.poisson(rng.uniform(0, 3), k) if touch else rng.poisson(rng.uniform(8, 150), k)
    off = trunc_normal(rng.uniform(0.3, 0.6) if touch else rng.uniform(0.25, 0.55), k)
    return feats(gaps, moves, off, touch)


def bot_a(k):  # script loop
    g = rng.uniform(20, 300)
    gaps = g + rng.normal(0, rng.uniform(1, 5), k - 1).clip(-g / 2, None)
    return feats(gaps, np.zeros(k), np.zeros((k, 2)), 0)


def bot_b(k):  # timer with uniform jitter
    a, j = rng.uniform(300, 3000), rng.uniform(0.1, 1.0)
    gaps = rng.uniform(a, a * (1 + j), k - 1)
    return feats(gaps, np.zeros(k), rng.normal(0, 0.01, (k, 2)), int(rng.random() < 0.3))


def bot_c(k):  # automation framework, human-like delays, one pointer jump per click
    gaps = np.maximum(250, rng.uniform(1000, 5000) * np.exp(rng.normal(0, rng.uniform(0.3, 0.8), k - 1)))
    return feats(gaps, rng.integers(0, 3, k), rng.normal(0, 0.005, (k, 2)), 0)


def bot_d(k):  # stealth: fake mouse path, offsets uniform in the box
    gaps = np.maximum(250, rng.uniform(800, 4000) * np.exp(rng.normal(0, rng.uniform(0.3, 0.8), k - 1)))
    return feats(gaps, rng.poisson(rng.uniform(10, 60), k), rng.uniform(-1, 1, (k, 2)), 0)


def bot_e(k):  # replayed human session, 3x faster
    return human(k, speed=3.0)


def sample(fn, n):
    return np.array([fn(int(rng.integers(4, 7))) for _ in range(n)])


def main(out):
    n = 20000
    H_tr, H_te = sample(human, n), sample(human, n)
    fam_tr = {'A script loop': bot_a, 'B jittered timer': bot_b, 'C automation framework': bot_c}
    fam_te = dict(fam_tr, **{'D stealth (unseen)': bot_d, 'E 3x replay (unseen)': bot_e})
    B_tr = np.vstack([sample(f, n // 3) for f in fam_tr.values()])
    X = np.vstack([H_tr, B_tr]); y = np.r_[np.zeros(len(H_tr)), np.ones(len(B_tr))]
    mu, sd = X.mean(0), X.std(0)
    clf = LogisticRegression(max_iter=2000).fit((X - mu) / sd, y)
    score = lambda Z: clf.predict_proba((Z - mu) / sd)[:, 1]

    sh = score(H_te)
    thr = 0.5
    res = {'threshold': thr, 'human_false_pause_rate': float((sh >= thr).mean()), 'families': {}}
    print(f'threshold {thr}: {100 * (sh >= thr).mean():.2f}% of honest sessions paused')
    for name, f in fam_te.items():
        sb = score(sample(f, n // 2))
        auc = roc_auc_score(np.r_[np.zeros(len(sh)), np.ones(len(sb))], np.r_[sh, sb])
        res['families'][name] = {'auc': float(auc), 'caught': float((sb >= thr).mean())}
        print(f'{name:28s} AUC {auc:.3f}  caught {100 * (sb >= thr).mean():5.1f}%')

    # Second layer: caps and verification, as plain arithmetic on a matching pool.
    # Assumed month: 1,000 accounts, 5% are bots. Honest users do 2 actions a day, bots try 200.
    # 80% of bots are cheap scripts (families A-C), 20% are stealth (family D).
    honest, per_bot, cap = 950 * 2 * (1 - res['human_false_pause_rate']), 200, 5
    fam = res['families']
    pass_cheap = 1 - np.mean([fam[k]['caught'] for k in fam_tr])
    pass_stealth = 1 - fam['D stealth (unseen)']['caught']
    through = lambda per: 40 * per * pass_cheap + 10 * per * pass_stealth
    leak = lambda b: b / (b + honest)
    layers = {
        'no control': leak(50 * per_bot),
        'behaviour filter': leak(through(per_bot)),
        'filter + cap of 5 actions per device per day': leak(through(cap)),
        'filter + cap + pay-out only on verified actions (assumes 90% of fake ones fail)': leak(through(cap) * 0.1),
    }
    res['pool_leak'] = layers
    for k, v in layers.items():
        print(f'{k:80s} {100 * v:5.1f}% of the matching pool goes to bots')

    res.update(features=FEATS, mean=mu.tolist(), scale=sd.tolist(), coef=clf.coef_[0].tolist(), intercept=float(clf.intercept_[0]))
    json.dump(res, open(out, 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'docs/model/botfilter.json')
