# 009: Detection pipeline (open-vocabulary detection → crops → re-ID → spot → proposed sightings)

**Repo:** lastseen   **Status:** draft   **Date:** 2026-09-30
**Depends on:** 001 (categories, aliases), 002 (locations), 003 (sightings API), 007 (sessions, photos, viewpoints, coverage), 008 (matching, review), 013 (the worker's machine identity)
**Used by:** 010 (the observations and the `processed` flag), 011 (L2/L3 placement plugs into the placement step)
**Research:** `docs/research-notes-perception.md` §1–4

## Why
Today every sighting is typed in by hand. Every photo in a capture session should produce **proposed sightings** automatically: "Steve Madden watch, Top shelf of the desk, Room 1, confidence 0.83, from this photo". They go through the existing sightings API (`source: "detector"`), so history, search and the locator work unchanged.
- **Small objects are the hard part.** A watch is about 0.3% of a room photo, so the pipeline uses sliced inference.
- **Placement** has to be mechanical and explainable: a detection lands in a spot because its mask overlaps that spot's region, drawn once on the viewpoint's reference photo.

## User stories
- As a householder, I want to close a capture session and, within a few minutes, see which items were found where, without typing anything.
- As a householder, I want every automatic sighting to show the photo, the box and the confidence, so I can trust or correct it.
- As the learner, I want a labelled evaluation set and a report, so I know the recall on small items before I trust negative evidence.
- As the maintainer of a public repo, I want the pipeline to refuse models whose licences aren't permissive unless I opt in.

## Pipeline (per photo; the job `process_photo`)
| Stage | Default | Output |
|---|---|---|
| 1. Load | `GET /api/photos/{sha}` (a redacted JPEG from 007) | RGB array |
| 2. Prompts | Built from the taxonomy + aliases (below) | `[(prompt, category)]` |
| 3. Detect | **OWLv2** `google/owlv2-base-patch16-ensemble`, template `"a photo of a {prompt}"`, box threshold 0.10. Wide photos with a long side ≥ 2000 px use **SAHI**: slices 960 × 960, overlap 0.2, plus a full-image pass, `GREEDYNMM`/`IOS`/0.5. Then class-aware NMS at IoU 0.5, cross-category NMS at IoU 0.7 (keep the max), at most 50 boxes | `[(bbox_xyxy, category, prompt, det_score)]` |
| 4. Segment | **SAM 2.1** `facebook/sam2.1-hiera-small`, box prompt, best of 3 multimask by predicted IoU | a mask per box (COCO RLE), and a crop blob (008 `crop-v1`) |
| 5. Re-ID | 008 matching | outcome, s₁, s₂, m, p, candidates |
| 6. Place | Surface hint, or zone masks (below). L2/L3 from 011 when enabled | `location` or null, plus the method |
| 7. Observe | One observation record per box (schema below) | staged in the session |
| 8. Emit | For each item with a `match` in the session: **one** proposed sighting, from its highest-p observation | `POST /api/sightings` |

After every `process_photo` job for a session is `done` or `dead`, the `finalize_session` job posts the per-photo processed flags. The backend then computes coverage (007) and makes the session's single commit.

### Prompt builder
- **Categories that get prompts:** those with at least one non-archived item (`detect.prompt_scope = "catalogued"`), or every category (`"all"`).
- **Prompts per category:**
  - `detector_prompts` (a new optional list field on the category in `categories.yaml`, e.g. `watches: [wristwatch, watch]`), or else the category name in lower case and singular.
  - Plus item `aliases` that contain one of the category's `keywords` (001). So `wristwatch` is kept and `my wrist thing` is dropped.
- **Normalisation:** lower-case and de-duplicate. At most `detect.max_prompts` (64). If a prompt maps to several categories, it keeps the deepest one.
- **Text embeddings** are cached per `(model_rev, prompt)`.

### Zone masks (per viewpoint, `world/viewpoints/<viewpoint-id>.masks.yaml`)
```yaml
viewpoint: vp-bedroom-door
reference_photo: 3f9c…e1          # a 007 photo sha (kind wide, no session)
image_size: [4032, 3024]
masks:
  - {location: bedroom-nightstand-top, kind: surface, polygon: [[0.612,0.551],[0.781,0.548],[0.803,0.702],[0.598,0.711]]}
  - {location: bedroom-nightstand,     kind: volume,  polygon: [[0.590,0.540],[0.810,0.540],[0.820,0.930],[0.585,0.935]]}
  - {location: bedroom-desk-top,       kind: surface, polygon: [[0.050,0.480],[0.380,0.470],[0.400,0.620],[0.040,0.640]]}
```
- Polygons use normalised `[x, y]` coordinates on the reference photo, at least 3 points, no self-intersection.
- Each `location` must be a zone or spot in the viewpoint's room.

### Placement algorithm
1. **Surface shot:**
   - with exactly one `spot_hint` → that location (`method: hint`)
   - with several hints → their deepest common ancestor if that's a zone, else null
2. **Wide shot with masks:**
   - Scale the polygons to the photo size. If 011 supplies a homography `H`, warp them first (`method: mask+homography`), else use them as they are (`method: mask`).
   - For each location z: `overlap_z = |M ∩ P_z| / |M|` over the detection mask M.
   - Among polygons with `overlap_z ≥ place.min_overlap` (0.3), pick the most specific (a spot beats a zone), then the highest overlap.
3. **Anchor fallback:** otherwise take the bottom-centre of M (the lowest mask row, and the median column in that row), since objects rest on surfaces. The most specific polygon containing that point wins (`method: anchor`).
4. **Otherwise:** `location: null` (`method: none`). The observation is kept, no sighting is emitted, and a `placement` review item is created if the outcome was `match`.

### Emission rules
- At most **one proposed sighting per item per session**: the observation with the highest `p`. Ties go to the more specific location, then the earlier photo.
- If an item has `match` outcomes with p ≥ 0.5 in **two different locations** in the same session, emit no sighting and create a `conflict` review item.
- `seen_at` = the photo's `captured_at`.
- `status: "proposed"`, unless `reid.auto_accept_p` applies (008).

### Sighting API extension (additive to 003; old clients are unaffected)
| New field on `POST /api/sightings` | Rule |
|---|---|
| `status` | `accepted` (default, the MVP behaviour) or `proposed`. Only `source: "detector"` may send `proposed` |
| `session` | If it's set and the session is `processing`, the sighting is **staged**: it's in the projection with `commit: null`, and it's written into the session's single commit at finalize |
| `observation` | The observation id. **Idempotency:** the header `Idempotency-Key: <observation id>` makes a retry return 200 with the same sighting |
| `evidence` | `{crop, bbox, det_score, reid: {s1, margin}}` |
- A `proposed` sighting **doesn't** update `last_seen`. It appears in `/api/items/{id}/sightings` with `status`.
- A review (008) appends a `review` line. The projection folds it into the sighting's effective status.
- The sighting JSONL record gains the same fields. Records without `status` are `accepted`, so SC-003-05 still holds.

Example:
```http
POST /api/sightings
Idempotency-Key: obs_20261003T081201_9e0a41bc
{"item":"steve-madden-watch","location":"room-1-desk-top-shelf","seen_at":"2026-10-03T08:12:01+01:00",
 "source":"detector","status":"proposed","confidence":0.83,"photo":"ab12…",
 "session":"ses_20261003T081200_ab12","observation":"obs_20261003T081201_9e0a41bc",
 "evidence":{"crop":"cd34…","bbox":[1412,880,1530,968],"det_score":0.31,"reid":{"s1":0.83,"margin":0.21}}}

HTTP/1.1 201
{"sighting":{"id":"s_20261003T081201_77aa","status":"proposed", "...": "..."},"commit":null,"blob":null,"staged":true}
```

## Observation record (JSON Schema). Extract to `specs/contracts/observation.schema.json`
The id is deterministic: `obs_<captured_at %Y%m%dT%H%M%S>_<first 8 hex of sha256(photo + pipeline + category + rounded bbox)>`. Re-running the same pipeline version gives the same ids.
```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://lastseen.local/contracts/observation.schema.json",
  "type": "object",
  "additionalProperties": false,
  "required": ["type","schema_version","id","session","photo","kind","category","prompt","bbox","det_score","reid","placement","pipeline"],
  "properties": {
    "type": {"const": "observation"},
    "schema_version": {"const": 1},
    "id": {"type": "string", "pattern": "^obs_[0-9]{8}T[0-9]{6}_[0-9a-f]{8}$"},
    "session": {"type": ["string","null"]},
    "photo": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    "kind": {"enum": ["wide","surface","frame"]},
    "viewpoint": {"type": ["string","null"]},
    "category": {"type": "string"},
    "prompt": {"type": "string"},
    "bbox": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4, "description": "x0,y0,x1,y1 in stored-photo pixels"},
    "rel_area": {"type": "number", "description": "bbox area / image area"},
    "det_score": {"type": "number", "minimum": 0, "maximum": 1},
    "sliced": {"type": "boolean"},
    "mask": {"type": ["object","null"], "properties": {"size": {"type":"array"}, "counts": {"type":"string"}}, "description": "COCO RLE"},
    "crop": {"type": ["string","null"], "pattern": "^[0-9a-f]{64}$"},
    "reid": {
      "type": "object", "additionalProperties": false,
      "required": ["outcome"],
      "properties": {
        "outcome": {"enum": ["match","ambiguous","near_miss","unknown","not_run"]},
        "item": {"type": ["string","null"]},
        "s1": {"type": ["number","null"]}, "s2": {"type": ["number","null"]},
        "margin": {"type": ["number","null"]}, "p": {"type": ["number","null"]},
        "candidates": {"type": "array", "maxItems": 5, "items": {"type":"object","properties":{"item":{"type":"string"},"s":{"type":"number"}}}},
        "calibration": {"type": ["string","null"], "description": "commit of calibration.yaml used"}
      }
    },
    "placement": {
      "type": "object", "additionalProperties": false,
      "required": ["method","location"],
      "properties": {
        "method": {"enum": ["hint","mask","mask+homography","anchor","vpr-l2","pose-l3","none"]},
        "location": {"type": ["string","null"]},
        "overlap": {"type": ["number","null"]},
        "point3d": {"type": ["array","null"], "items": {"type":"number"}, "minItems": 3, "maxItems": 3}
      }
    },
    "sighting": {"type": ["string","null"]},
    "pipeline": {"type": "string", "description": "e.g. det-1.0+owlv2-b16e@<rev>+sam2.1-s@<rev>+dinov2-b@<rev>"}
  }
}
```

## Job queue (SQLite, `data/perception/jobs.db`, WAL, `busy_timeout = 5000`)
```sql
CREATE TABLE job(
  id TEXT PRIMARY KEY,                -- job_<ts>_<hex>
  household TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('process_photo','finalize_session','enrol','reembed','calibrate','vpr_index','recon')),
  key TEXT NOT NULL,                  -- idempotency: e.g. <photo sha>:<pipeline>
  payload TEXT NOT NULL,              -- JSON
  status TEXT NOT NULL CHECK(status IN ('queued','running','done','failed','dead','cancelled')),
  priority INTEGER NOT NULL DEFAULT 100,
  attempts INTEGER NOT NULL DEFAULT 0,
  max_attempts INTEGER NOT NULL DEFAULT 3,
  run_after TEXT NOT NULL,
  lease_owner TEXT, lease_expires_at TEXT,
  last_error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE(kind, key));
CREATE INDEX job_ready ON job(status, run_after, priority, created_at);
```
- **Enqueue:** the backend inserts on session close with `INSERT … ON CONFLICT(kind, key) DO NOTHING`. The worker claims.
- **Claim:** in `BEGIN IMMEDIATE`, run `UPDATE job SET status='running', lease_owner=:w, lease_expires_at=:now+:lease, attempts=attempts+1, updated_at=:now WHERE id=(SELECT id FROM job WHERE status='queued' AND run_after<=:now ORDER BY priority, created_at LIMIT 1) RETURNING *`.
- **Lease:** 120 s. A heartbeat every 40 s extends it. A reaper re-queues `running` jobs whose lease has expired, or marks them `dead` when `attempts = max_attempts`.
- **Failure:**
  - A *retryable* error (MPS runtime error, OOM, backend 5xx) sets `run_after = now + 30 s · 2^(attempts−1)`. After an MPS error, the payload gets `"device":"cpu"`.
  - A *permanent* error (photo 404, decode error, schema violation) marks the job `dead` immediately.
- **Ordering:** `finalize_session` has `priority` 200 and runs only when no `process_photo` job of that session is `queued` or `running`.

## API (new)
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET | `/api/viewpoints/{id}/masks` | – | 200 masks yaml as JSON | 404 |
| PUT | `/api/viewpoints/{id}/masks` | `{"reference_photo":"3f9c…","masks":[{"location":"bedroom-nightstand-top","kind":"surface","polygon":[[0.61,0.55],…]}]}` | 200 (+`commit`: `viewpoint: masks for Bedroom door (3 places)`) | 422 `invalid_polygon`, `location_not_in_room`, `unknown_photo` |
| POST | `/api/sessions/{id}/observations` | `{"observations":[…]}` (worker, `service` role) | 202 `{"staged":n}` | 409 `session_not_processing`, 422 schema errors (with a JSON pointer) |
| POST | `/api/sessions/{id}/finalize` | `{"pipeline":"det-1.0+…","photos":{"ab12…":"done","ef56…":"failed"}}` | 200 `{"status":"processed"\|"partially_failed","commit":"…"}` | 409 |
| GET | `/api/sessions/{id}/observations` | – | 200 list | 404 |
| GET | `/api/photos/{sha}/observations` | – | 200 list (for box overlays) | 404 |
| GET | `/api/jobs?status=dead&limit=50` | – | 200 `[{id,kind,status,attempts,last_error,updated_at}]` | |
| POST | `/api/jobs/{id}/retry` | – | 200 (status → queued, attempts reset) | 404, 409 |

## Config (`perception.toml`)
```toml
[device]
prefer = "auto"                  # auto → mps if available else cpu
mps_fallback = true              # sets PYTORCH_ENABLE_MPS_FALLBACK=1 before importing torch
retry_on_cpu = true
[detect]
model = "google/owlv2-base-patch16-ensemble"   # alternatives: IDEA-Research/grounding-dino-tiny, iSEE-Laboratory/llmdet_tiny (fp32 on MPS)
template = "a photo of a {prompt}"
box_threshold = 0.10
per_category_threshold = {}      # e.g. {keys-access = 0.14}
nms_iou = 0.5
cross_category_iou = 0.7
max_boxes = 50
prompt_scope = "catalogued"
max_prompts = 64
use_item_aliases = true
[sahi]
enabled = true
kinds = ["wide"]
min_long_side = 2000
slice = 960
overlap = 0.2
full_image_pass = true
postprocess = "GREEDYNMM"
match_metric = "IOS"
match_threshold = 0.5
[segment]
model = "facebook/sam2.1-hiera-small"
[place]
min_overlap = 0.3
[queue]
db = "data/perception/jobs.db"
lease_s = 120
max_attempts = 3
workers = 1
[api]
base_url = "http://127.0.0.1:8000"
client_id = "lastseen-perception"   # 013 client credentials; token URL from gatehouse
[licenses]
allow = ["Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause"]
deny_packages = ["ultralytics", "insightface"]
```

### Model lock (`perception/models.lock.toml`, committed; weights are **never** committed)
```toml
[[model]]
id = "google/owlv2-base-patch16-ensemble"
revision = "<40-hex HF commit>"
license = "Apache-2.0"
source = "https://huggingface.co/google/owlv2-base-patch16-ensemble"
roles = ["detector"]
```
`make models` downloads exactly these revisions into `models/`. The worker refuses to start if a configured model isn't in the lock, or if its `license` isn't in `licenses.allow`.

## Scenarios

### SC-009-01 A session produces proposed sightings
Given the synthetic home, with the watch on `room-1-desk-top-shelf` and `vp-room1-door` masks drawn
When  I close a session with 3 wide photos and the worker drains the queue
Then  there's one proposed sighting of `steve-madden-watch` at `room-1-desk-top-shelf` with `source: "detector"`, `status: "proposed"`, 0 < `confidence` < 1, and the `photo` sha
And   `last_seen` is unchanged until it's reviewed
And   the session has exactly one commit, containing the session, photo, coverage and observation lines and the staged sighting

### SC-009-02 Prompts come from the taxonomy and aliases
Given category `watches` with `detector_prompts: [wristwatch, watch]`, and item aliases `wristwatch` and `my wrist thing`
Then  the prompt list for `watches` is exactly `["wristwatch","watch"]` (the alias `wristwatch` is de-duplicated, and `my wrist thing` has no category keyword)
And   categories with no items get no prompts when `prompt_scope = "catalogued"`

### SC-009-03 Sliced inference finds small objects
Given a 4032 × 3024 synthetic photo with a watch at 0.25% of the image area
When  it's processed with SAHI on, and again with SAHI off
Then  the watch is detected (IoU ≥ 0.5) with SAHI on
And   the observation has `sliced: true`, and there are no duplicate boxes for the watch (the GREEDYNMM merge)

### SC-009-04 Surface shots skip slicing and use the hint
Given a surface photo with `spot_hints: ["bedroom-nightstand-top"]`
Then  SAHI isn't run, and every placed observation has `placement.method: "hint"` and that location

### SC-009-05 Mask overlap places the box
Given a detection whose mask lies 70% inside `bedroom-nightstand-top` and 100% inside `bedroom-nightstand`
Then  `placement.location` = `bedroom-nightstand-top` (the more specific wins) with `overlap` 0.7

### SC-009-06 Anchor fallback
Given a mask 20% inside every polygon, whose bottom-centre point is inside `bedroom-desk-top`
Then  the location is `bedroom-desk-top` with `method: "anchor"`

### SC-009-07 Unplaceable matches ask for help
Given a `match` whose mask and anchor fall outside every polygon
Then  the observation has `location: null`, no sighting is emitted, and one `placement` review item exists

### SC-009-08 One sighting per item per session
Given the watch matched in 3 photos of one session at the same location, with p = 0.6, 0.8 and 0.7
Then  exactly one proposed sighting is emitted, from the p = 0.8 observation, and all 3 observations are recorded

### SC-009-09 Conflicting places → review, not a guess
Given the watch matched with p ≥ 0.5 at both `room-1-desk-top-shelf` and `bedroom-nightstand-top` in one session
Then  no sighting is emitted and one `conflict` review item lists both

### SC-009-10 Emission is idempotent
Given the worker crashes after POSTing a sighting but before marking the job done
When  the job is re-leased and runs again
Then  the same observation ids are produced, the `POST /api/sightings` retry returns 200 with the same sighting id, and there's still one sighting

### SC-009-11 A lease expiry recovers a stuck job
Given a `running` job whose lease expired 10 s ago with `attempts = 1`
When  the reaper runs
Then  it's `queued` again, and a second worker can claim it. Two concurrent claimers never both get the same job (a 200-iteration race test with 2 processes)

### SC-009-12 Failed photos are marked and don't count as evidence
Given one photo whose job hits a permanent decode error
Then  that job is `dead` immediately, finalize posts `"failed"` for that photo, the session is `partially_failed`, and that photo's coverage contributions have `processed: false` (007 SC-007-14)

### SC-009-13 MPS errors fall back to CPU
Given the detector raises a `RuntimeError` mentioning MPS on the first attempt
Then  the retry runs with `"device":"cpu"`, succeeds, and logs one WARNING with the op name

### SC-009-14 Licence guard
Given `detect.model` is set to a checkpoint whose lock entry says `AGPL-3.0` (or which is missing from the lock)
When  the worker starts
Then  it exits with code 3 and `model … licence AGPL-3.0 not in licenses.allow`
And   adding the licence to `licenses.allow` lets it start, with a WARNING on every start

### SC-009-15 No AGPL packages in the tree
Then  a CI check running `uv tree` in `perception/` fails if `ultralytics` or `insightface` appears at any depth

### SC-009-16 Zone mask validation
When  I PUT masks with a self-intersecting polygon, a point outside [0,1], or a location in another room
Then  the response is 422 with `invalid_polygon` or `location_not_in_room`, and a JSON pointer to the bad mask

### SC-009-17 Observations validate against the schema
Then  every observation the worker produces validates against `observation.schema.json`, and the backend rejects an invalid one with 422 plus a pointer

### SC-009-18 Photos never leave the machine
Given the worker is running
Then  it makes network connections only to `api.base_url`, the gatehouse token URL and (during `make models` only) huggingface.co. A socket-level test with `HF_HUB_OFFLINE=1` proves inference makes no external calls

### SC-009-19 Deterministic re-run
Given the same photo, pipeline version and models on CPU
When  it's processed twice
Then  the observations are identical, including ids, bboxes to 1e-3 px, masks and scores to 1e-6

### SC-009-20 Proposed doesn't move last seen; confirming does
Given the watch's `last_seen` is the nightstand, and a proposed detector sighting puts it on the desk
Then  search still answers the nightstand, with the proposal shown under "pending review"
When  it's confirmed (008)
Then  `last_seen` becomes the desk, and `/api/items/{id}/versions` shows a `moved` version with the review commit

## Non-goals
- Real-time or video detection (012 feeds frames only to reconstruction).
- Training or fine-tuning the detector (the plan's Phase 6).
- Tracking the same object across photos by pixel correspondence (placement is per photo; the per-session emission rule dedupes).
- Detecting uncatalogued categories for their own sake.
- Running more than one worker process.

## Constraints
- p95 ≤ 20 s per wide 12 MP photo with SAHI on an M4 (MPS). A 20-photo session drains in ≤ 5 min. Measured by `make bench-detect`.
- The worker's peak RSS is ≤ 6 GB with all models warm.
- Local-first: no inference call leaves the machine.

## Evaluation set format (`evals/detection/<set>/`)
```
manifest.json         {"name":"synthetic-v1","source":"synthetic","created":"2026-10-20","layout_commit":"<sha>","images":240,"exhaustive":true}
images/000017.jpg     (synthetic only in the repo; real sets live in ~/lastseen-private/evals/, never committed)
annotations.jsonl     one line per image:
{"image":"images/000017.jpg","width":4032,"height":3024,"kind":"wide","viewpoint":"vp-room1-door",
 "objects":[{"item":"steve-madden-watch","category":"watches","bbox":[1410,878,1532,970],"location":"room-1-desk-top-shelf","occluded":0.1},
            {"item":null,"category":"chargers-cables","bbox":[…],"location":"room-1-desk-top","occluded":0.0}],
 "ignore":[[0,0,300,200]]}
```
- `exhaustive: true` means every object of a catalogued category is labelled, so unmatched predictions really are false positives.
- `item: null` marks a category instance that isn't in the catalogue (a negative for re-ID).
- `ignore` boxes are excluded from both TP and FP.

## Metrics (`make eval-detect SET=…` → `evals/detection.md`)
- **Matching:** greedy by score, IoU ≥ 0.5, same category. Size buckets by `rel_area`: **tiny** < 0.1%, **small** 0.1–1%, **medium** 1–10%, **large** ≥ 10%.

| Metric | Formula | Target (synthetic) |
|---|---|---|
| Recall@op per category × size | TP ÷ GT at `box_threshold` | small ≥ 0.70, medium ≥ 0.90 |
| AP50 per category | area under the 101-point interpolated precision–recall curve | report |
| SAHI gain | recall(SAHI on) − recall(SAHI off), per size bucket | tiny/small > 0 |
| End-to-end sighting precision | emitted sightings with the correct item **and** the exact GT location ÷ emitted sightings | ≥ 0.90 |
| End-to-end sighting recall | (item, session) pairs present in GT with a correct sighting ÷ pairs present | ≥ 0.75 |
| Placement accuracy | correct-item observations with location = GT ÷ correct-item observations | ≥ 0.90 |
| Latency | p50 / p95 seconds per photo, by kind | see Constraints |

- The report also gives **per-item recall `r̂ᵢ`** with a Wilson 95% interval. 010 reads it as rᵢ.
- The AP implementation is checked against `pycocotools` (BSD-2) on a fixture.

## Open questions
- [ ] OWLv2 vs LLMDet-tiny vs Grounding DINO-tiny on the synthetic set. Is fp32 LLMDet on MPS fast enough? (This decides the default; see research notes §1.)
- [ ] Should `volume` masks (a whole drawer unit) accept detections when a surface mask doesn't?
- [ ] SAM 3 (SAM License) as a single-stage detector + segmenter: evaluate as an opt-in only.
