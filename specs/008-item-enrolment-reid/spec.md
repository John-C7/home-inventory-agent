# 008: Item enrolment and re-identification (open-set, calibrated)

**Repo:** lastseen   **Status:** draft   **Date:** 2026-09-30
**Depends on:** 001 (items, categories), 007 (ingest), 009 (the detector and SAM crops, and proposed sightings for the review queue)
**Used by:** 009 (it decides *which* item a detection is), 010 (`s(conf)` likelihood)
**Research:** `docs/research-notes-perception.md` §4–5

## Why
An open-vocabulary detector finds *a* charger. lastseen needs to know whether it's ***my*** USB-C charger, and to say "unknown" when it's someone else's.
- This is **open-set recognition**: most detections aren't catalogue items, and two items can share a category.
- We don't train a network. Each item gets a small **gallery** of close-up photos, and each detection crop is embedded with **DINOv2** and compared by cosine similarity.
- Each item gets its own threshold τᵢ, and the gap between the best and second-best item is a confidence signal.
- The user's confirm/reject decisions in a **review queue** are the labels that recalibrate τᵢ each week.

## User stories
- As a householder, I want to enrol my watch with 5–10 close-ups in a minute, so lastseen can recognise *it* specifically.
- As a householder with two similar chargers, I want lastseen to ask "which one?" rather than guess.
- As a householder, I want a 30-second daily review (confirm or reject with a swipe), so lastseen keeps getting better.
- As the learner, I want the threshold choice to be mine, based on genuine and impostor score distributions I can plot.

## Enrolment
| Rule | Value |
|---|---|
| Photo kinds | `closeup` (the item alone, plain background, several angles) and `in_place` (the item where it usually lives) |
| Minimum to be **ready** | ≥ 5 `closeup` photos that pass 007 ingest. The target is 10 closeups plus 3 in-place |
| Maximum | 30 gallery exemplars per item, including `confirmed` ones added from reviews |
| Crop | Detector prompt = the item's category name + its aliases. Pick the box with the highest `score × (1 − normalised distance to the image centre)`. SAM 2.1 (base-plus) with a box prompt gives the mask. **Fallback:** a SAM point prompt at the centre. If the mask area is < 2% or > 90% of the image, use the full-image crop and set `mask: "fallback"` |
| Stored in git | `items/<id>.yaml` gets an additive block `gallery: [{photo: 3f9c…, kind: closeup, crop: 8d1e…, added_at: …}]` and `enrolment: {status: ready\|incomplete, closeups: 7, in_place: 3}` |
| Not in git | Embedding vectors (derived and model-specific) go in `data/perception/embeddings.db` (per household after 013) and can be rebuilt with `lastseen-perception reembed` |

## Embedding (default `facebook/dinov2-base`, Apache-2.0)
1. Crop to the mask's bounding box, grown by 10%. Pixels outside the mask are set to the ImageNet mean RGB `(124, 116, 104)`.
2. Pad to a square with the same colour. Bicubic resize to 224 × 224. Apply ImageNet normalisation.
3. Forward pass. `pooling = "cls"` (default) takes `last_hidden_state[:, 0]`. `"cls+gem"` concatenates the CLS token with GeM (p = 3) over the patch tokens.
4. TTA: average the embeddings of the image and its horizontal flip.
5. L2-normalise. Dimension 768 (cls) or 1536 (cls+gem).
6. Each vector records `model`, `model_rev` (HF commit sha), `preprocess` (`crop-v1`) and `pooling`. **Vectors with a different tuple are never compared.**

## Matching (per detection crop *q*)
```
C(d)   = candidate items: not archived, enrolment ready, category ∈ subtree(category(d))   (config candidate_scope)
s_i    = max_{g ∈ G_i} ⟨q, g⟩        (config score: max | top3_mean | centroid)
s₁, i* = best score and item in C(d);   s₂ = second best (or −1 if |C(d)| = 1)
b_c    = 95th percentile of impostor scores for category c (from the negative bank; 0.30 until ≥ 50 negatives exist)
m      = s₁ − max(s₂, b_c)                                      # best-vs-second margin, background-aware
p      = σ(a_{i*}·s₁ + b_{i*}·m + c_{i*})                         # calibrated match probability (Platt)
```
| Outcome | Condition | Effect in 009 |
|---|---|---|
| `match` | `s₁ ≥ τ_{i*}` and `m ≥ δ_{i*}` | Proposed sighting of i* with `confidence = p` |
| `ambiguous` | `s₁ ≥ τ_{i*}`, `s₂ ≥ τ_{i₂}` and `s₁ − s₂ < δ_{i*}` | No sighting. A "which one?" review item listing both candidates |
| `near_miss` | `τ_{i*} − 0.10 ≤ s₁ < τ_{i*}` | No sighting. A review item (it catches recall misses) |
| `unknown` | otherwise | An observation of the category only |

## Calibration (`world/calibration.yaml`, committed)
Label sources:
- **genuine(i):** a crop that really is item i. Sources: confirmed reviews, `in_place` enrolment photos, and leave-one-out closeups, which have weight 0.5 because they share a background and session.
- **impostor(i):** a crop known *not* to be i. Sources: other items' galleries, rejected reviews for i (hard negatives, weight 2), and synthetic-home negatives of the same category.

The calibrator outputs, for each item, τᵢ, δᵢ and the Platt parameters `(aᵢ, bᵢ, cᵢ)`:
- **Per-item values** are used when `n_genuine ≥ 10` and `n_impostor ≥ 50`.
- **Otherwise**, shrink toward the category value (or the global value when the category has fewer than 2 ready items): `τᵢ = (nᵢ·τ̂ᵢ + k·τ_cat)/(nᵢ + k)` with k = 20.

**Which rule picks τ̂ᵢ is the learner's hand-written choice.** Record it in `method`. The candidates are:
- **(A)** Target a false-positive rate: `τ̂ᵢ = quantile_{1−α}(impostor scores)` with α = 0.01.
- **(B)** Maximise Youden's J (TPR − FPR).
- **(C)** A cost-weighted Bayes decision: accept when `p ≥ c_FP/(c_FP + c_FN)`.

```yaml
model: facebook/dinov2-base@<40-hex rev>
preprocess: crop-v1
pooling: cls
method: fpr-target          # learner's choice
alpha: 0.01
computed_at: '2026-10-11T03:00:00+01:00'
labels_through: '2026-10-10T22:00:00+01:00'
global: {tau: 0.62, delta: 0.05, platt: {a: 12.0, b: 5.0, c: -8.9}}
categories:
  chargers-cables: {tau: 0.66, delta: 0.06, b95: 0.41}
items:
  steve-madden-watch: {tau: 0.71, delta: 0.06, n_genuine: 24, n_impostor: 310, tpr: 0.88, fpr: 0.009, platt: {a: 14.2, b: 6.1, c: -10.3}, source: item}
  usb-c-charger-2:    {tau: 0.66, delta: 0.06, n_genuine: 4,  n_impostor: 60,  tpr: null, fpr: null, platt: null, source: category}
```
Commit message: `calibration: weekly — 7 items, τ changed for 2 (watch 0.69→0.71, keys 0.60→0.63)`.

## Review queue
- **What goes in:**
  - every `proposed` detector sighting from 009 whose `confidence < reid.auto_accept_p` (config, default `null`, meaning nothing is auto-accepted)
  - every `ambiguous` and `near_miss` outcome
- **Order:** ascending `|p − 0.5|` (most uncertain first, an active-learning order), then newest first.
- **Decisions:**

| Decision | Body | Effect |
|---|---|---|
| `confirm` | – | The sighting's status becomes `accepted` (a review event, 009 §sighting status). `last_seen` updates if it's the newest. Label genuine(i). The crop may join the gallery as `confirmed` (farthest-point sampling keeps ≤ 30) |
| `reject` | – | Status `rejected`. Label impostor(i) (a hard negative) |
| `reassign` | `{item}` | The original is rejected. A new accepted sighting for `item` (source `photo`). impostor(original), genuine(item) |
| `wrong_place` | `{location}` | The item is right and the location is corrected. Accepted at `location`. Genuine(i). Also logged as a placement error for 009's metrics |
| `pick` (ambiguous) | `{item}` | Same as reassign, with no original to reject |
| `skip` | – | Stays pending. Never labelled |

- **Where decisions are recorded:** every decision appends to `reviews/YYYY/MM/DD.jsonl` and makes **one commit**, e.g. `review: confirm Steve Madden watch @ Top shelf of the desk, Room 1`.
- **Labels are a projection** of `reviews/**` + `sessions/**`, and can always be rebuilt.

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| POST | `/api/items/{id}/gallery` | multipart `file`, `kind` (`closeup`\|`in_place`) | 202 `{"photo":"3f9c…","job":"job_…","enrolment":{"status":"incomplete","closeups":4,"in_place":0}}` | 404, 413, 415, 422 `quality_rejected`, 503 `privacy_filter_unavailable` |
| GET | `/api/items/{id}/gallery` | – | 200 `[{photo, crop, kind, mask, added_at, embedded: true}]` | 404 |
| DELETE | `/api/items/{id}/gallery/{sha}` | – | 204 (+commit) | 404 |
| GET | `/api/review?status=pending&limit=20` | – | 200 list (below) | |
| POST | `/api/review/{review_id}` | `{"decision":"confirm"}` or `{"decision":"reassign","item":"usb-c-charger-2"}` | 200 `{review, sighting, commit}` | 404, 409 `already_reviewed`, 422 |
| POST | `/api/calibration/run` | `{"dry_run": true}` | 200 the would-be `calibration.yaml` plus a diff vs current (a real run adds `commit`) | 409 `calibration_running` |
| GET | `/api/calibration` | – | 200 current calibration + staleness | |

Review item:
```json
{"review_id":"rv_20261003T081455_1c2d","kind":"proposed","created_at":"2026-10-03T08:14:55+01:00",
 "observation":"obs_20261003T081201_9e0a41bc","sighting":"s_20261003T081200_77aa",
 "photo":"ab12…","crop":"cd34…","bbox":[1412,880,1530,968],
 "proposed":{"item":"steve-madden-watch","location":"room-1-desk-top-shelf","p":0.58},
 "candidates":[{"item":"steve-madden-watch","s":0.74,"p":0.58},{"item":"casio-watch","s":0.69,"p":0.21}]}
```

## Config
```toml
[reid]
model = "facebook/dinov2-base"          # opt-in alternative: facebook/dinov3-vitb16-pretrain-lvd1689m (DINOv3 License, gated)
pooling = "cls"
score = "max"
candidate_scope = "category"            # category | category_parent | all
tta_hflip = true
batch_size = 16
device = "auto"                         # mps → cpu
min_closeups = 5
max_gallery = 30
near_miss_band = 0.10
auto_accept_p = "none"                   # "none" (default: nothing auto-accepted) or a probability; only used when calibration has ≥ 30 confirmations for the item
[reid.calibration]
method = "fpr-target"                   # set by the learner
alpha = 0.01
shrinkage_k = 20
min_genuine = 10
min_impostor = 50
schedule = "weekly"                      # Sunday 03:00 local
```

## Scenarios

### SC-008-01 Enrol an item
When  I upload 6 passing close-ups of the Steve Madden watch
Then  `enrolment.status` becomes `ready` with `closeups: 6`
And   `items/steve-madden-watch.yaml` lists 6 gallery entries, each with `photo` and `crop` shas, in one commit per upload
And   `embeddings.db` holds 6 vectors of dim 768 with the pinned `model_rev`

### SC-008-02 Rejected enrolment photos don't count
When  one of the uploads is too blurry (007 SC-007-08)
Then  it returns 422 and `closeups` doesn't increase

### SC-008-03 Not ready means not matched
Given the USB-C charger has 3 close-ups
Then  it isn't in any candidate set, so its detections come out `unknown`
And   its item page shows `Add 2 more close-ups to enable recognition`

### SC-008-04 Segmentation fallback
Given a close-up where SAM returns a mask covering 95% of the image
Then  the crop is the full image, with `mask: "fallback"`, and enrolment still counts it

### SC-008-05 Embeddings are reproducible
When  the same crop is embedded twice on MPS
Then  the cosine between the two runs is ≥ 0.9999
And   the MPS vs CPU cosine is ≥ 0.999 (otherwise the pipeline pins `reid.device = "cpu"`, and the test documents why)

### SC-008-06 A clear match
Given the watch has τ = 0.71, δ = 0.06, and s₁ = 0.83 against it, s₂ = 0.62 against another watch, b_c = 0.41
Then  m = 0.83 − 0.62 = 0.21, the outcome is `match` for `steve-madden-watch`, and `confidence` = σ(a·0.83 + b·0.21 + c)

### SC-008-07 Unknown stays unknown
Given a stranger's watch in a photo, with s₁ = 0.52 (τ = 0.71)
Then  the outcome is `unknown`, no sighting is emitted, and no review item is created (0.52 < 0.71 − 0.10)

### SC-008-08 Two similar chargers → ask, don't guess
Given two ready chargers with τ = 0.66 each, and s₁ = 0.78, s₂ = 0.76 (δ = 0.06)
Then  the outcome is `ambiguous`, no sighting is emitted, and one review item lists both candidates
When  I answer `{"decision":"pick","item":"usb-c-charger-2"}`
Then  one accepted sighting of `usb-c-charger-2` is committed, with a genuine label for it and an impostor label for the other charger

### SC-008-09 Categories fence the comparison
Given a detection with category `chargers-cables`
Then  no watch gallery vector is compared against it (asserted with a spy on the scorer)

### SC-008-10 Scarce data shrinks to the category
Given an item with 4 genuine and 60 impostor labels, and a category τ of 0.66
Then  its `source` is `category` and τ = (4·τ̂ + 20·0.66)/24

### SC-008-11 Calibration is deterministic and versioned
Given the same labels and seed
When  calibration runs twice
Then  `calibration.yaml` is byte-identical. A real run commits it, and a dry run returns a diff without committing

### SC-008-12 Confirm feeds everything
When  I confirm a proposed sighting of the watch at `room-1-desk-top-shelf`
Then  one commit appends the review line and updates `items/steve-madden-watch.yaml` `last_seen`
And   the label store has one more genuine label for the watch
And   the next calibration's `n_genuine` for the watch is one higher

### SC-008-13 Reject becomes a hard negative
When  I reject a proposed watch sighting
Then  the sighting's projected status is `rejected`, and `last_seen` is unchanged (or restored to the previous accepted sighting)
And   the crop's score is in the watch's impostor set with weight 2

### SC-008-14 The queue asks the most useful question first
Given pending reviews with p = 0.9, 0.52 and 0.3
Then  `/api/review` returns them in the order 0.52, 0.3, 0.9

### SC-008-15 A model change invalidates thresholds
Given `calibration.yaml` was computed with a different `model_rev` or `pooling`
Then  the worker reports `calibration_stale`, sends every would-be `match` to review instead of emitting it as accepted, and enqueues `reembed`
And   `/api/calibration` shows `stale: true` with the reason

### SC-008-16 Enrolment photos are private too
Then  every gallery photo went through 007 ingest (it has a photo record with `kind: "enrolment"`), and no unredacted gallery image exists

### SC-008-17 Gated or restrictive encoders are opt-in
Given `reid.model` is a DINOv3 checkpoint and `DINOv3-License` isn't in `licenses.allow` (009)
Then  the worker refuses to start with `model facebook/dinov3-… licence DINOv3-License not allowed`

### SC-008-18 The gallery stays diverse and bounded
Given 30 exemplars, and a newly confirmed crop whose nearest exemplar has cosine 0.99
Then  the gallery isn't changed. A crop whose nearest exemplar has cosine 0.70 replaces the most redundant `confirmed` exemplar. `closeup` exemplars are never evicted

## Non-goals
- Fine-tuning DINOv2 or the detector (the plan's Phase 6).
- Recognising items without enrolment (category-only observations are the fallback).
- Text or brand OCR on the item ("Steve Madden" printed on the dial).
- Cross-household galleries or sharing.

## Metrics
Eval set format: `evals/reid/<set>/manifest.jsonl`, one query per line:
`{"crop":"crops/000123.jpg","truth":"steve-madden-watch"|null,"category":"watches","source":"synthetic"|"real"}`.
Galleries come from `evals/reid/<set>/galleries/<item>/*.jpg`. Real sets live outside the repo.

| Metric | Formula | Target (synthetic) | Report |
|---|---|---|---|
| Rank-1 (closed set) | genuine queries with `argmax_{C} s_i = truth` ÷ genuine queries | ≥ 0.95 | per category |
| TPR@τᵢ | genuine queries of i with outcome `match` and item i ÷ genuine queries of i | ≥ 0.80 | per item |
| FPR@τᵢ | queries with truth ≠ i (incl. null) matched as i ÷ those queries | ≤ 0.01 | per item |
| Precision@τ | correct matches ÷ all matches | ≥ 0.95 | overall |
| AUROC | area under the ROC of genuine vs impostor `s₁` per item | report | per item |
| OSCR | area under the correct-classification-rate vs FPR curve (unknowns as negatives) | report | overall |
| ECE of p | Σ_b (n_b/N)·\|acc_b − conf_b\| over 10 equal-width bins | ≤ 0.05 | overall |
| Ambiguity rate | `ambiguous` outcomes ÷ genuine queries | ≤ 0.10 | per category |

`make eval-reid` writes `evals/reid.md` with these tables, genuine and impostor histograms per item, and a reliability diagram.

## Open questions
- [ ] Is CLS enough, or does `cls+gem` help small, texture-poor items (black chargers)? That's an ablation in the eval.
- [ ] Should `in_place` photos be weighted higher than closeups in the gallery score (they match the deployment distribution)?
- [ ] DINOv3 ablation: worth accepting its licence for a measurable gain?
