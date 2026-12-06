# 010: Negative evidence from coverage (locator v2) and the hide-and-seek evaluation

**Repo:** lastseen   **Status:** draft   **Date:** 2026-09-30
**Depends on:** 005 (locator v1), 007 (coverage records), 008 (calibrated p, review states), 009 (observations, per-item recall r̂ᵢ)
**Research:** none needed (maths + evaluation)

## Why
Locator v1 (005) uses negative evidence only from explicit checks ("I looked in the bag"). But every capture session is also a set of looks:
- If the nightstand was photographed well this morning and the watch wasn't detected, the nightstand should become less likely.
- It should drop *by how well it was seen* (`v_z`) and *by how often the detector finds this item when it's there* (`rᵢ`).

That's the likelihood `1 − rᵢ·v_z`. This spec turns v1 into a discrete **Bayes filter** over leaf locations. It also defines the **hide-and-seek** protocol, which proves the probabilities are worth having: top-1/top-3, Brier score, a reliability diagram, and baselines to beat.

## User stories
- As a householder, I want "photographed the nightstand this morning, not seen (good view)" to move the watch's probability away from the nightstand.
- As a householder, I want a dim or partial look to count for less than a clear one, and an unanalysed photo to count for nothing.
- As the learner, I want every probability to be explainable step by step ("×0.23 at 08:12 because v = 0.96, r = 0.8").
- As a reviewer of the repo, I want a table showing the locator beats "last seen" and "most frequent place" on real hide-and-seek trials.

## Model (per item *i*)
**State.** A belief `bᵢ(z)` over **Z = every leaf location**: spots, zones without spots, and virtual places (`bag`, `elsewhere`, …).

**Events** are replayed in time order from the item's first accepted sighting:
- accepted or pending sightings (003/009)
- processed capture sessions (007 coverage + 009 outcomes)
- checks (005)

**1. Time update** between events (the same form as v1):
```
b⁻(z) = α·b(z) + (1 − α)·h(z | time-of-day),     α = exp(−Δt / κᵢ)
```
κᵢ is the effective `stickiness_hours`, and h is the v1 habit prior over Z (β-smoothed).

**2. Session update** for a session S with coverage `v_z(S)` (007). The item's outcome in S decides which case applies:

| Item outcome in S | Likelihood L(z) |
|---|---|
| **Not seen:** no observation with outcome `match` for i, or its proposal was later **rejected** | `L(z) = 1 − rᵢ(z)·v_z` (covered z); `1` where `v_z = 0` (incl. every virtual place) |
| **Seen, accepted** (confirmed, auto-accepted, or manual/placed) at z* | `L(z*) = 1`; `L(z) = ε_acc·(1 − rᵢ·v_z)` for z ≠ z* (ε_acc = 0.01) |
| **Seen, pending** with calibrated p at z* | **The learner chooses** (HAND-WRITTEN). The default for tests: `L(z*) = rᵢ·v_{z*}·p`; `L(z) = (1 − p)·rᵢ·v_{z*}·(1 − rᵢ·v_z)` for z ≠ z* |
| **Abstain:** `ambiguous`, `near_miss` or `conflict` for i in S | `L(z) = 1` at the involved locations (no evidence either way). The not-seen rule applies elsewhere |

Then `b(z) ∝ L(z)·b⁻(z)`, normalised.

**Recall per location, `rᵢ(z)`:**
- Photo kind: `rᵢ(z) = r_{i,k*}`, where k* is the kind (`wide` or `surface`) of the photo that contributed the largest `e(p,z)` in S (the best look).
- Where r comes from: `r_{i,k} = (TPᵢ,ₖ + a·r₀(size, k)) / (Nᵢ,ₖ + a)` with prior strength a = 10.
  - TPᵢ,ₖ and Nᵢ,ₖ come from 009's eval (`r̂ᵢ`) or from hide-and-seek trials (below).
  - The prior `r₀` by size class:

    | size class | wide | surface |
    |---|---|---|
    | tiny | 0.35 | 0.75 |
    | small | 0.55 | 0.85 |
    | medium | 0.85 | 0.95 |
    | large | 0.95 | 0.98 |

- `size_class` is a new optional field on categories and items (item overrides category, default `small`).

**Alternative likelihood** (`locator.likelihood = "per_photo"`): `L(z) = Πₚ (1 − r_{i,k(p)}·e(p,z))`.
- It treats photos as independent looks.
- The default `"session"` form is more conservative, because repeated photos from one viewpoint share occlusions.
- Hide-and-seek decides between them.

**3. Checks** stay as in v1: `L(z) = 1 − search_recall` for z at or under the checked place.

**4. Answer:** places with p ≥ 0.01 (at most 6), and the search order by `p / effective_search_cost_s` (005).

## Data and API
- **Coverage** comes from 007 `coverage` records and outcomes from 009 `observation` records. Both are already in `sessions/**.jsonl`, so the belief is a pure function of the world repo at a commit plus `calibration.yaml` plus the recall table. **Nothing new is committed by default** (`locator.commit_beliefs = false`; when true, `beliefs/<session>.json` is written in the session commit).
- **Recall table** `world/recall.yaml` (committed, updated by `lastseen hs fit-recall` or the detection eval):
```yaml
source: hide-and-seek            # or detection-eval
computed_at: '2026-10-26T10:00:00+00:00'
prior_strength: 10
items:
  steve-madden-watch: {wide: {tp: 7, n: 11, r: 0.6}, surface: {tp: 5, n: 5, r: 0.9}}
```

| Method | Path | Success |
|---|---|---|
| GET | `/api/items/{id}` | `likely`, `search_order` as in 005; `locator.model` = `"v2"` |
| GET | `/api/items/{id}/belief?at=<iso>&explain=true` | 200 below |
| GET | `/api/locator/compare/{id}?at=<iso>` | 200 `{"v2":[…],"v1":[…],"last_seen":[…],"most_frequent":[…]}`, for the dashboard and debugging |

```json
{"item":"steve-madden-watch","at":"2026-10-03T21:00:00+01:00","model":"v2","likelihood":"session",
 "belief":[{"location":"bedroom-nightstand-top","p":0.26},{"location":"bag","p":0.24},{"location":"room-1-desk-top-shelf","p":0.19}],
 "steps":[
  {"t":"2026-10-02T22:10:00+01:00","kind":"sighting","sighting":"s_…","status":"accepted","location":"bedroom-nightstand-top"},
  {"t":"2026-10-03T08:12:00+01:00","kind":"time","dt_h":10.0,"alpha":0.81},
  {"t":"2026-10-03T08:12:00+01:00","kind":"session","session":"ses_…","outcome":"not_seen",
   "factors":[{"location":"bedroom-nightstand-top","v":0.96,"r":0.8,"L":0.232}],"uncovered":42}]}
```

## Config
```toml
[locator]
model = "v2"                     # "v1" keeps spec 005
likelihood = "session"           # "session" | "per_photo"
epsilon_accept = 0.01
recall_prior_strength = 10
commit_beliefs = false
min_p = 0.01
max_places = 6
```

## Hide-and-seek protocol (`evals/hide-and-seek/`)
**Real runs** live in `~/lastseen-private/hide-and-seek/<run-id>/`, never in the repo. The repo gets only the aggregate report.

1. **Plan:** `lastseen hs plan --n 8 --seed 4711` chooses items and target locations: 60% the item's habitual places, 30% other covered leaves, 10% virtual places. It writes a **sealed** `truth.yaml`. The capturer shouldn't read it; ideally someone else places the items.
2. **Place:** put the items. `lastseen hs placed --run <id>` stamps `placed_at`.
3. **Capture:** one or more normal sessions tagged `kind: hide-and-seek`. At least 1 run in 3 is **partial** (it skips ≥ 1 viewpoint, recorded as `skipped_viewpoints`).
4. **No reviews** of those sessions before scoring. That's the "unreviewed" condition. Optionally, rescore after reviewing ("reviewed" condition).
5. **Score:** `lastseen hs score --run <id> --at <queried_at>` queries each model with events up to `queried_at` only. The locator code can't read `truth.yaml`: the scorer is a separate module, and it passes the truth only to the metric functions.
6. **Return** the items and record `returned_at`.
7. Repeat: at least **3 runs over 2 weeks** (≥ 24 trials).

`truth.yaml`:
```yaml
run: hs-2026-10-12-a
layout_commit: <world repo sha at plan time>
seed: 4711
placer: person                   # person | script
placed_at: '2026-10-12T19:00:00+01:00'
queried_at: '2026-10-12T21:00:00+01:00'
items:
  - {item: steve-madden-watch, location: bedroom-nightstand-top}
  - {item: usb-c-charger, location: bag}
sessions:
  - {session: ses_20261012T193000_1a2b, partial: false}
  - {session: ses_20261012T203500_3c4d, partial: true, skipped_viewpoints: [vp-kitchen]}
```

**Synthetic runs** (CI): `make eval-locator` uses the synthetic home to generate 200 trials with the same structure (random placements, rendered sessions, the real 009 pipeline on CPU). That gives a regression signal with no real data.

### Metrics
For trial n, with truth zₙ*, belief pₙ over Z, and yₙ(z) = 1[z = zₙ*]:

| Metric | Formula |
|---|---|
| Top-k accuracy | `(1/N) Σₙ 1[zₙ* ∈ top-k(pₙ)]`. If there's a tie at rank k, the truth counts as `(slots left)/(tied count)` |
| Zone-level top-1 | as top-1, comparing the parent zone (or the virtual place itself) |
| Brier score | `BS = (1/N) Σₙ Σ_{z∈Z} (pₙ(z) − yₙ(z))²` (0 is best, 2 is worst), over **all** of Z, not only the listed places |
| Log loss | `−(1/N) Σₙ ln max(pₙ(zₙ*), 10⁻⁶)` |
| Reliability diagram | All pairs (n, z) with pₙ(z) ≥ 0.01, in 10 equal-width bins by p. Plot the mean p against the observed frequency ȳ in each bin, with the counts |
| ECE | `Σ_b (|B_b|/M)·|ȳ_b − p̄_b|` |
| Realised search time | For the order π: `Tₙ = Σ_{j ≤ rank(zₙ*)} cost(π_j)`. If zₙ* isn't listed, add the cost of every listed place + the cost of `elsewhere`. Report mean and median for the orders p/cost (suggested), p only, and last-seen-first |
| Recall MLE (per item, kind) | Maximise `Π_t (r·v_t)^{d_t} (1 − r·v_t)^{1−d_t}` over trials where the item was in a covered place (d_t = detected). This feeds `recall.yaml` |

**Baselines**, all scored on the same trials with the same event cut-off:
- **B1 last seen:** `p = 1 − 0.01` at `last_seen`, with the rest spread uniformly.
- **B2 most frequent:** `p ∝ accepted-sighting count + 0.1`.
- **B3 locator v1** (005).
- **B4 v2 without session negative evidence** (the not-seen `L = 1`).
- **B5 v2 `per_photo`.**

**"Beats":**
- v2 has a lower Brier score than B1 and B2, with the 95% paired-bootstrap CI of the difference (10,000 resamples, seed 0) excluding 0.
- Its top-3 is ≥ each baseline's.

The report `evals/locator.md` contains:
- a table of every model × metric (with CIs)
- the reliability diagram PNG
- the search-time table
- trial counts, broken down into partial and full runs

## Scenarios

### SC-010-01 Not seen in a well-covered place lowers it
Given b⁻ = {nightstand-top: 0.6, desk-top: 0.3, bag: 0.1}, v(nightstand-top) = 0.96, r = 0.8, and the other places uncovered
When  a processed session has no `match` for the watch
Then  L(nightstand-top) = 1 − 0.768 = 0.232, and the posterior nightstand-top = 0.1392/0.5392 = 0.2582 (± 1e-4)
And   desk-top and bag keep their 3:1 ratio

### SC-010-02 Uncovered places get no evidence
Given a session that covers only the kitchen
Then  the belief ratio between any two non-kitchen places is unchanged by that session

### SC-010-03 Virtual places are never "not seen"
Given the watch isn't seen in a session that covers every physical place
Then  `bag` and `elsewhere` gain probability, and their `L` is exactly 1

### SC-010-04 Hard-to-see items count for less
Given the same session and v = 0.96, earbuds (r = 0.3) vs a laptop (r = 0.95)
Then  L(earbuds) = 0.712 and L(laptop) = 0.088, and the earbuds' belief drops less

### SC-010-05 Unanalysed photos are not evidence
Given the only photo covering the nightstand has `processed: false`
Then  that session leaves the nightstand's ratio to other places unchanged

### SC-010-06 Abstain on ambiguous, near-miss and conflict
Given the watch's outcome in S is `ambiguous` at desk-top
Then  L(desk-top) = 1 for the watch in S, while other covered places still get `1 − r·v`

### SC-010-07 A rejected proposal becomes negative evidence
Given a proposed watch sighting at desk-top in S, later rejected
When  the belief is recomputed
Then  S is treated as "not seen" for the watch, so desk-top gets `1 − r·v`

### SC-010-08 Pending < accepted
Given the same session, once with a pending sighting (p = 0.7) and once with it accepted, at desk-top
Then  0 < p_pending(desk-top) < p_accepted(desk-top), and both are > the prior

### SC-010-09 Accepted sightings nearly reset
Given b⁻(desk-top) = 0.2 and an accepted sighting at desk-top (ε_acc = 0.01)
Then  p(desk-top) ≥ 0.2/(0.2 + 0.01·0.8) ≈ 0.96 immediately after it, whatever the other places' coverage

### SC-010-10 Time still decays toward habits
Then  SC-005-02 passes unchanged with `model = "v2"` and no sessions

### SC-010-11 Replay is exact and rebuildable
Given a world with 30 sessions, 50 sightings and 5 checks
Then  the belief at t computed by full replay equals the incremental one (± 1e-12)
And   after deleting the projection and rebuilding (SC-003-05), every item's belief is unchanged

### SC-010-12 Every number is explained
When  I GET `/api/items/steve-madden-watch/belief?explain=true`
Then  multiplying the step factors in order, and normalising after each step, reproduces the returned belief (± 1e-9)

### SC-010-13 v1 is still selectable
Given `locator.model = "v1"`
Then  all 005 scenarios pass, and sessions have no effect on the belief

### SC-010-14 Metric maths on a fixture
Given trial A with p = {a: 0.7, b: 0.2, c: 0.1} and truth a, and trial B with p = {a: 0.5, b: 0.3, c: 0.2} and truth c, where Z = {a, b, c}
Then  top-1 = 0.5, top-3 = 1.0, Brier = (0.14 + 0.98)/2 = 0.56, log loss = (−ln 0.7 − ln 0.2)/2 = 0.9831 (± 1e-4)

### SC-010-15 Search-time scoring
Given places a (p 0.4, cost 120 s) and b (p 0.3, cost 10 s), and truth a
Then  the suggested order is b, a with T = 130 s, and the p-only order has T = 120 s

### SC-010-16 No leakage into the locator
Then  a test asserts the locator package never imports the scorer and never opens `truth.yaml`
And   events after `queried_at` (e.g. a sighting when the item is returned) are excluded from scoring

### SC-010-17 Partial sessions
Given a partial run that skips `vp-kitchen`
Then  kitchen places have v = 0 in that session, and the report counts the trial under "partial"

### SC-010-18 Recall MLE
Given 4 trials of the watch in covered places with v = [0.9, 0.9, 0.5, 0.5] and detected = [1, 1, 0, 1]
Then  `fit-recall` returns the r̂ that maximises the stated likelihood (checked against a brute-force grid, ± 0.005), and writes `recall.yaml` in one commit

### SC-010-19 Real trial data stays private
When  `lastseen hs score` writes `evals/locator.md` for a real run
Then  it contains only aggregate metrics and counts, with no location names, item names, photos or timestamps

## Non-goals
- A learned transition matrix / HMM (the stretch goal after this spec, once ≥ 4 weeks of sessions exist).
- Correlations between items ("keys and wallet move together").
- Optimal search with non-independent places (the p/cost order assumes independence, which 005 documents).
- Active capture planning ("photograph the hall next").

## Metrics (targets, real runs)
| Metric | Target | Eval set |
|---|---|---|
| Top-3 accuracy (v2) | ≥ 0.85 and ≥ every baseline | real hide-and-seek, ≥ 24 trials |
| Brier (v2) | below B1 and B2, CI excluding 0 | same |
| ECE | ≤ 0.08 | same |
| Mean realised search time | suggested order ≤ last-seen-first | same |

## Open questions
- [ ] Positive-evidence form for pending sightings: this spec's default, or a likelihood-ratio form using the calibration base rate? (The learner decides; ADR.)
- [ ] Does `per_photo` beat `session` once viewpoints are diverse (surface shots + wide)?
- [ ] Should abstain also cover places *near* the ambiguous box (same zone)?
