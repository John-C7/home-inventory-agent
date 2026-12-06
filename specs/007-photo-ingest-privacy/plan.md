# 007 plan: photo ingest and privacy

## Components
| Area | Change |
|---|---|
| `perception/` (new uv workspace member `lastseen-perception`, Python 3.12) | `lastseen_perception/ingest/`: `decode.py` (orientation, sRGB, EXIF time), `redact.py` (YuNet + RT-DETRv2, fill/pixelate), `quality.py`, `encode.py`. Pure functions: `ingest(bytes, ctx) -> IngestResult`. No I/O except loading models |
| Root `pyproject.toml` | Becomes a uv workspace with members `backend` and `perception`. The backend gets the optional dependency `lastseen[ingest]` = `lastseen-perception[ingest]` (opencv-python-headless, torch, transformers). **No `ultralytics` and no `insightface`** |
| `backend/lastseen/photos.py` (MVP) | The upload path calls `ingest()` before `BlobStore.put()`. The MVP's EXIF strip is replaced by it |
| `backend/lastseen/sessions.py` (new) | The session state machine, idle sweeper, JSONL writer, coverage (L1), and commit on the terminal state |
| `backend/lastseen/viewpoints.py` (new) | CRUD on `world/viewpoints.yaml` |
| Projection DB (SQLite) | New tables `session`, `photo`, `coverage` (rebuilt from `sessions/**.jsonl`, keeping SC-003-05 true) |
| `web/` | Capture page `#/capture`: start session → pick a viewpoint (remember the last) → shoot wide + surface → per-photo pass/warn/reject feedback → close. The PWA produces JPEG via `canvas.toBlob('image/jpeg', 0.92)` |
| `models/` (gitignored) | YuNet ONNX and the RT-DETRv2 snapshot, fetched by `make models` with pinned revisions (see 009 `models.lock.toml`) |

## Why ingest runs in-process (not queued)
Redaction has to finish **before** the first byte is persisted. Putting it on the job queue would mean storing the unredacted image in the queue. So the backend runs the small ingest models synchronously in the upload request. The heavy models (detector, SAM, DINOv2) live in the 009 worker. ADR-to-write: "synchronous redaction in the request path".

## Upload handling details
- Keep multipart parts in memory up to 20 MB. Starlette's `UploadFile` spools to disk above `MultiPartParser.spool_max_size` (1 MB by default in current Starlette). Raise it to the upload limit, or read the raw stream yourself. **Check the attribute name against the installed Starlette version**, and prove it with SC-007-06's temp-dir watch test.
- JPEG marker check for SC-007-01: walk the segments (`FFD8`, then `FFxx` + length), and assert that only `DQT`, `SOF0`/`SOF2`, `DHT`, `SOS`, `EOI`, `DRI` and `APP0` (JFIF) are present.
- Determinism: redaction on CPU with fixed thresholds, so the same input gives the same output bytes and sha. Pin the Pillow and OpenCV versions in the lock file.

## Redaction implementation notes
- **YuNet:** `cv2.FaceDetectorYN.create(model_path, "", (w, h), score_threshold, nms_threshold=0.3, top_k=5000)`. Call `setInputSize` per image. It returns `[x, y, w, h, 10 landmarks, score]`.
- **RT-DETRv2:** `RTDetrImageProcessor` + `RTDetrV2ForObjectDetection`, then `post_process_object_detection(outputs, threshold, target_sizes)`. Keep `label == model.config.label2id["person"]`.
- **Union of regions:** keep a boolean mask at full resolution, and apply `fill` or `pixelate` once over the mask.
- **Occlusion:** needs the zone masks from 009. Until 009 lands, `occlusion` is `{}`.

## Coverage computation (L1)
- Runs when the session reaches its terminal state, after 009 has set `processed` per photo.
- It uses the formulas in spec.md. Spot values override zone values; zone values are copied down to every spot under the zone.
- It writes the one `coverage` line.
- Consumed by 010.

## Test data (all synthetic or generated)
- `perception/tests/fixtures/` holds JPEGs generated in the tests:
  - with GPS EXIF (via `piexif`, MIT), rotated with Orientation 6, blurred with a Gaussian kernel, darkened, and so on.
  - **Never real photos.**
- Faces and people: rendered humans from the synthetic home (Blender, CC0 assets such as MakeHuman CC0 exports), or public-domain test images whose licence is checked. Record each image's source and licence in `evals/privacy/SOURCES.md`.

## Risks
- **RT-DETRv2 on MPS is unverified.** Use CPU (`privacy.device = "cpu"`).
- **Small, distant faces:** YuNet at 1920 px may miss faces under 20 px. The person detector covers those (it redacts the whole body).
- **A warn-heavy session** (evening, dim light) reduces coverage. That's expected, and it's shown in the capture UI.
