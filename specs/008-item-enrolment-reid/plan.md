# 008 plan: enrolment and re-ID

## Components
| Area | Change |
|---|---|
| `perception/lastseen_perception/reid/` | `embed.py` (a DINOv2 wrapper with preprocessing `crop-v1`, pooling and TTA), `gallery.py` (vector store over SQLite: float32 BLOBs, brute-force cosine search; galleries are ≤ 30 × items, so no ANN index is needed), `match.py` (candidate set, s₁/s₂/m, outcome), `calibrate.py` (label dataset builder + a **pluggable** `ThresholdRule` interface: the learner writes the rule) |
| `perception/lastseen_perception/segment/` | SAM 2.1 wrapper (`Sam2Model`/`Sam2Processor`), box and point prompts, mask → crop. Shared with 009 |
| Worker jobs (009 queue) | `enrol` (photo → crop → embed), `reembed` (all vectors for a new model tuple), `calibrate` (weekly) |
| Backend | `/api/items/{id}/gallery*`, `/api/review*`, `/api/calibration*`. Gallery block in the item YAML. `reviews/**.jsonl` writer. Projection tables `review`, `label` |
| `web/` | Item page "Enrol" panel (the camera, a count, a readiness bar). `#/review` swipe queue (confirm → right, reject → left, "which one?" buttons for ambiguous) |

## Data flow
```
gallery upload ─► 007 ingest ─► blob ─► job enrol ─► detect(category+aliases) ─► SAM box ─► crop blob ─► DINOv2 ─► embeddings.db
detection crop (009) ─► DINOv2 ─► match(C(d)) ─► outcome ─► proposed sighting / review item
review decision ─► reviews/*.jsonl commit ─► label projection ─► weekly calibrate ─► calibration.yaml commit
```

## Storage
`embeddings.db` (per household):
```sql
CREATE TABLE embedding(
  id INTEGER PRIMARY KEY, item TEXT, role TEXT CHECK(role IN ('gallery','query')),
  kind TEXT, photo TEXT, crop TEXT NOT NULL, model TEXT, model_rev TEXT, preprocess TEXT, pooling TEXT,
  dim INTEGER, vec BLOB NOT NULL, created_at TEXT,
  UNIQUE(crop, model, model_rev, preprocess, pooling));
CREATE TABLE label(
  id INTEGER PRIMARY KEY, crop TEXT, item TEXT, polarity INTEGER CHECK(polarity IN (1,-1)),
  weight REAL, source TEXT, review_id TEXT, created_at TEXT);
```
`label` is rebuilt from `reviews/**.jsonl`, the enrolment records and the synthetic negatives. `embedding` is rebuilt by `reembed`.

## Calibration interface (the learner fills in the rule)
```python
class ThresholdRule(Protocol):
    name: str
    def fit(self, genuine: np.ndarray, gw: np.ndarray, impostor: np.ndarray, iw: np.ndarray) -> float: ...
# calibrate.py handles: dataset building, shrinkage, Platt fitting (sklearn LogisticRegression, BSD-3), yaml writing.
```
Platt features `[s₁, m]`, fitted per item when data suffices, else per category or globally. Use `class_weight` from the label weights.

## Evaluation harness
- `make eval-reid SET=synthetic` → `evals/reid.md` plus PNGs (score histograms, reliability diagram). Plots use matplotlib (PSF/BSD-style licence).
- The synthetic set comes from the synthetic home: every checklist item is rendered from 20 angles and lighting setups. Negatives are other CC0 assets of the same categories.

## Risks
- **Leave-one-out closeups inflate genuine scores** (same background). That's why they have weight 0.5, and why the real TPR is measured only on in-place and confirmed crops.
- **SAM 2 on MPS is "preliminary".** The crop quality check (mask area bounds) and CPU parity test (SC-008-05) guard against it.
- **Label leakage:** a crop in the gallery must never also be a query in the eval. The eval builder asserts that the sets are disjoint.
