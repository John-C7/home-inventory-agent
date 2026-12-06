# 010 plan: locator v2 and hide-and-seek

## Components
| Area | Change |
|---|---|
| `backend/lastseen/locator/` | Keep `v1.py` (005). Add `events.py` (merge sightings, sessions and checks into a time-ordered stream per item from the projection), `v2.py` (the time update, the session and check likelihoods, normalisation, explain steps), `recall.py` (load `recall.yaml`, r₀ table, shrinkage) |
| `backend/lastseen/evals/hs/` | `plan.py`, `score.py`, `metrics.py` (top-k with ties, Brier, log loss, reliability bins, ECE, search time, paired bootstrap), `fit_recall.py`, `report.py`. **Kept apart from `locator/`** (the leakage test) |
| CLI | `lastseen hs plan|placed|score|fit-recall`, `lastseen locator explain <item> [--at]` |
| Taxonomy | Optional `size_class` on categories and items (001 additive). Seeded values: jewellery/earbuds tiny; watches/keys/chargers/wallets small; headphones/bags/laptops medium |
| Web | The item page gets a "Why?" drawer (the steps from `explain`). The likely-now bars label their source "v2" |
| `synthetic-home/` | Trial generator for `make eval-locator` (needs the synthetic home; until then, a pure-simulation generator: sample truth, simulate detections with r and v, and false positives with rate f) |

## Implementation notes
- **Replay**, not an incrementally stored state: the belief is recomputed from events on demand and cached by `(item, head commit, at-bucket)`. Households are small (< 5,000 items, a few hundred sessions a year).
- **Numerical care:** work in log space when multiplying many factors, and renormalise after each event. Clamp L to ≥ 1e-9, so an item is never impossible anywhere (that keeps it recoverable if the evidence was wrong).
- **Leaf set Z** changes when locations are added or deleted. The replay uses the layout at each event's commit. Places added later start with habit-prior mass only.
- **The simulation generator** is also the fastest way to unit-test the maths. Simulate with the true r and v, and check that calibration (ECE) is small when the model's r equals the simulator's r, and that it degrades when they differ. It's a good self-check to put in the ADR.

## Risks
- **Overconfident negative evidence** when v is overstated. The declared `covers` values in `viewpoints.yaml` are guesses. The reliability diagram will show it: if "0.1" places contain the item 30% of the time, lower `covers` or r.
- **Too few real trials** give wide CIs. Report the CIs honestly, and keep running trials.
