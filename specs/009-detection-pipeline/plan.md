# 009 plan: detection pipeline

## Process layout
```
backend (FastAPI :8000) ──enqueue──► data/perception/jobs.db ◄──claim── lastseen-perception worker (1 process)
      ▲  staged observations / sightings / finalize (HTTP, 013 token)                 │
      └───────────────────────────────────────────────────────────────────────────────┘
worker loads models lazily, keeps them warm: OWLv2 · SAM 2.1 · DINOv2 (· MegaLoc/LightGlue when 011 is on)
```
- The worker reads photos **only through the API** (`GET /api/photos/{sha}`), never from the blob directory. That keeps 013's household boundary in one place.
- The backend only INSERTs into `jobs.db`. The worker owns every other transition.

## Modules (`perception/lastseen_perception/`)
| Module | Responsibility |
|---|---|
| `device.py` | Pick MPS or CPU, set `PYTORCH_ENABLE_MPS_FALLBACK` before `import torch`, and detect MPS errors for retry |
| `models/lock.py` | Parse `models.lock.toml`, the licence guard, `make models` downloader (`huggingface_hub.snapshot_download(repo_id, revision=…)`) |
| `detect/base.py` | `class Detector(Protocol): def detect(img, prompts) -> list[Box]` |
| `detect/owlv2.py` | `Owlv2Processor` + `Owlv2ForObjectDetection`, `post_process_grounded_object_detection(outputs, threshold, target_sizes, text_labels)`. Text caching is an optimisation to try, not a requirement. OWLv2 embeds text and image separately, so check whether the installed transformers lets you compute the text query embeddings once per prompt set and reuse them across slices. If it doesn't, pass all prompts with each slice and measure the cost |
| `detect/gdino.py` | Grounding DINO / LLMDet via `AutoModelForZeroShotObjectDetection`, fp32 on MPS. Prompts are `". ".join(p) + "."`, chunked to stay under the text-token limit |
| `detect/sahi_adapter.py` | A `sahi.models.base.DetectionModel` subclass wrapping any `Detector` (SAHI's built-in HF path only recognises Grounding DINO). Then `get_sliced_prediction(image, model, slice_height=960, slice_width=960, overlap_height_ratio=0.2, overlap_width_ratio=0.2, perform_standard_pred=True, postprocess_type="GREEDYNMM", postprocess_match_metric="IOS", postprocess_match_threshold=0.5)` |
| `prompts.py` | The prompt builder from `GET /api/categories` + `GET /api/items` |
| `segment/` | Shared with 008 |
| `place.py` | Polygon scaling, homography warp hook (011), overlap via rasterised masks (`cv2.fillPoly` at mask resolution), the anchor point |
| `pipeline.py` | `process_photo(job) -> list[Observation]` and the emission selection per session |
| `queue.py` | Claim, heartbeat, reaper, backoff, error classes |
| `client.py` | httpx client with a 013 token cache and `Idempotency-Key` |
| `evals/detect.py` | Matching, size buckets, AP, end-to-end metrics, the Markdown report |

## Backend changes
- Sighting fields `status`, `session`, `observation`, `evidence`. A staging table `staged_sighting`. An idempotency table `idem(key, response_json)`.
- `reviews/**.jsonl` fold for effective status (together with 008).
- Session `processing` state, and `finalize` → coverage (007) → one commit.
- Viewpoint masks CRUD, with validation using shapely (BSD-3) `Polygon.is_valid`.
- `jobs.db` enqueue on close, and read-only job listing and retry.
- Web:
  - A session page with box overlays on each photo, coloured by outcome.
  - A **zone-mask editor**: an SVG polygon tool over the reference photo, with normalised coordinates and snapping.
  - A dead-job list with a retry button.

## Pipeline version string
`det-<pipeline semver>+<detector short>@<rev7>+<segmenter short>@<rev7>+<embedder short>@<rev7>`. Any change to it produces new observation ids. Old sessions keep theirs; re-processing is an explicit `lastseen-perception reprocess --session …`.

## Synthetic home dependency
- The public evaluation needs `synthetic-home/` (Blender renders, CC0 assets). It's a separate spec per the plan's P0. Until it exists, the scenarios use a **procedural fixture**: CC0 object cut-outs pasted onto CC0 room backgrounds at known boxes, with generated masks.
- That's enough for SC-009-01…09 on CPU in CI.

## Risks
- **OWLv2 scores are low and category-dependent.** Per-category thresholds are calibrated from the eval (report the PR curve, pick the operating point that meets recall).
- **SAHI + OWLv2 cost:** 12 MP at 960 slices with 0.2 overlap is about 20 slices plus the full pass. With cached text embeddings OWLv2-base on MPS should fit the budget. If not, drop to slice 1280, or run SAHI only on regions covered by masks (a crop to the union of polygons: an easy, big win).
- **SQLite with two processes:** use WAL, a short transaction per claim, and `busy_timeout`. The race test (SC-009-11) guards it.
- **MPS numerical drift:** determinism is only promised on CPU (SC-009-19).
