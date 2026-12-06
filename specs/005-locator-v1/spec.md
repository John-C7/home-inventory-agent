# 005: Locator v1 ("likely now" probabilities)

**Repo:** lastseen   **Status:** done (iteration 1). **Learner rewrite encouraged** (see tasks)   **Date:** 2026-09-30

## Why
"Last seen" is a fact. "Where is it now?" is a probability. Keys seen 3 days ago are probably not in the same place, but a passport seen 3 weeks ago probably is. And if you already checked your bag, the answer should stop suggesting the bag.

## Model (per item *i*, evaluated at time *now*)
Candidate places **Z** = every location where the item has ever been seen, plus the virtual `elsewhere` (created on first start if missing).

1. **Stickiness** κ = the effective `stickiness_hours` of the item's category (001), default 48.
2. **Recency weight of the last sighting:** `a = exp(−Δt / κ)` where Δt = hours since `last_seen.at` (0 if negative).
3. **Habit prior** h(z): for each past sighting *s* at z, weight `w_s = 0.5^(age_days / 14) × (1.5 if s is in the same time-of-day bucket as now else 1.0)`. Buckets: night 00–06, morning 06–12, afternoon 12–18, evening 18–24.
   `h(z) = (Σ w_s at z + β) / (Σ all w + β·|Z|)` with β = 0.1. So `elsewhere` gets only the smoothing mass unless the item was seen there.
4. **Blend:** `b(z) = a · 1[z = last] + (1 − a) · h(z)`.
5. **Residual:** mix in `ε = 0.03` for `elsewhere`: `b ← (1 − ε)·b + ε·1[z = elsewhere]`.
6. **Negative evidence:** for every check of item *i* at place *c* with `checked_at` after `last_seen.at`, each z equal to *c* or under *c* is multiplied by `(1 − r)`, where r = the effective `search_recall` of the category (default 0.85). Checks before the last sighting are ignored.
7. **Normalise** to sum to 1. Return places with p ≥ 0.01 (at most 6), sorted by p.
8. **Search order:** sort the same places by `p / effective_search_cost_s` (002), highest first. For independent places this minimises the expected time to find the item.

## API
`GET /api/items/{id}` includes:
```json
"likely": [{"location":"room-1-desk-top-shelf","phrase":"Top shelf of the desk, Room 1","p":0.81}, …],
"search_order": ["room-1-desk-top-shelf","bag", …],
"locator": {"model":"v1","stickiness_hours":24,"search_recall":0.8,"hours_since_seen":5.2}
```
Items never seen return `"likely": []` and `"status": "never_seen"`.

## Scenarios

### SC-005-01 Just seen means probably still there
Given the watch was seen at the desk top shelf 5 minutes ago
Then  p(desk top shelf) ≥ 0.9

### SC-005-02 Confidence decays toward habits
Given the keys (κ = 12 h) were last seen at the key bowl, but are usually on the desk
When  I evaluate at +1 h, +12 h and +72 h
Then  p(key bowl) strictly decreases and p(desk) strictly increases across the three times

### SC-005-03 "Checked, not there" lowers that place
Given the AirPods were last seen in the bag 2 h ago
When  I record a check at the bag
Then  p(bag) drops to about (1 − r) of its previous weight before normalisation, and the other places rise

### SC-005-04 Checking a zone covers its spots
Given an item last seen on `room-1-desk-top-shelf`
When  I check the zone `room-1-desk`
Then  p(room-1-desk-top-shelf) decreases

### SC-005-05 There's always an "elsewhere"
Then  for any seen item, `elsewhere` has p > 0 before the ≥ 0.01 cut-off

### SC-005-06 Search order uses cost
Given two places with p 0.4 (cost 120 s) and 0.3 (cost 10 s)
Then  the 10 s place comes first in `search_order`

### SC-005-07 Never seen
Given an item with no sightings
Then  `likely` is empty and `status` is `never_seen`

## Non-goals
- Coverage from photo sessions (spec 010 turns "photographed but not detected" into negative evidence).
- A learned transition matrix (spec 010 stretch goal).
