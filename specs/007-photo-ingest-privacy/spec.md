# 007: Photo ingest and privacy (EXIF, face/person redaction, quality gate, capture sessions, coverage)

**Repo:** lastseen   **Status:** draft   **Date:** 2026-09-30
**Depends on:** 002 (locations), 003 (photos, world repo), 013 (scopes, when enabled)
**Used by:** 008 (enrolment photos), 009 (detection), 010 (coverage → negative evidence), 011 (viewpoints), 012 (video frames)
**Research:** `docs/research-notes-perception.md` §12

## Why
The MVP (SC-003-07) strips EXIF and stores a content-addressed JPEG. That's not enough once the camera is pointed at rooms twice a day:
- People appear in the photos. The plan's non-goal says **people are blurred at ingest and never stored**.
- Blurry or dark photos silently produce "not seen", which is false negative evidence for the locator.
- Photos arrive one by one, but the locator reasons about **sessions**: "this morning I photographed the bedroom and the watch wasn't on the nightstand".

This spec turns an upload into a **privacy-safe, quality-checked photo inside a capture session**, and records **coverage**: which spots each session looked at, and how well.

## Glossary (shared by 007–013)
| Term | Meaning |
|---|---|
| **Location / spot** | The MVP hierarchy (002): home → room → zone → spot, plus virtual places. "Spot" always means **a place where an item can be** (e.g. `room-1-desk-top-shelf`), never a camera position |
| **Viewpoint** | A fixed place **where the camera stands** (the plan's "capture spot"), e.g. `vp-bedroom-door`. It has reference photos and declared coverage of locations. The name is different on purpose, to avoid clashing with *spot* |
| **Capture session** | A batch of photos taken in one walk-through (typically 2–3 minutes, 6–20 photos). It's the unit of negative evidence and of one world-repo commit |
| **Photo kind** | `wide` (a room photo from a viewpoint), `surface` (a close-up of named spots), `enrolment` (008), `frame` (a video frame, 012) |
| **Coverage** | For a session, per location *z*: visibility `v_z ∈ [0,1]`, meaning how well *z* was seen |
| **Redaction** | Irreversibly removing faces and people from pixels before any byte is persisted |

## User stories
- As a householder, I want people and faces removed from every photo **before** it's saved, so a family member walking past is never recorded.
- As a householder, I want to be told to retake a blurry or dark photo straight away, so bad photos don't quietly make lastseen think the watch isn't there.
- As a householder, I want my morning walk-through grouped as one session, so the history reads "session 08:12: 9 photos, bedroom and desk".
- As the locator (010), I want per-session coverage per location, so "photographed but not detected" can lower the belief by the right amount.

## Ingest pipeline (per uploaded image, all in memory)
| Step | Rule |
|---|---|
| 1. Accept | `image/jpeg` or `image/png`, ≤ 20 MB (as the MVP). Anything else → 415. HEIC → 415 `heic_unsupported` (open question) |
| 2. Decode | Pillow. Apply the EXIF orientation (`ImageOps.exif_transpose`). Convert to 8-bit sRGB RGB (convert via the ICC profile if one is present) |
| 3. Read, then drop metadata | Read `DateTimeOriginal` + `OffsetTimeOriginal` into `captured_at`. **Everything else is discarded unread**: GPS, make and model, serial numbers, XMP, IPTC, maker notes, thumbnails, PNG text chunks |
| 4. Resize | If the long side > `ingest.max_long_side` (4032), downscale with Lanczos |
| 5. Detect people | Faces: **YuNet** (MIT) at long side 1920, score ≥ `privacy.face_threshold` (0.5). People: **RT-DETRv2 r18vd** (Apache-2.0) at 640, class `person`, score ≥ `privacy.person_threshold` (0.35). Both thresholds favour recall |
| 6. Redact | Face boxes grow 25% on each side, person boxes 10%. Method `fill` (default: solid `#808080`) or `pixelate` (block ≥ max(16 px, box width / 8)). **Gaussian blur isn't offered**, because it can be partly reversed |
| 7. Occlusion | If the photo has a viewpoint with zone masks (009), compute per location *z* `o_z = area(redacted ∩ mask_z) / area(mask_z)`. Keep values ≥ 0.05. **Then throw the redaction boxes away** |
| 8. Quality gate | On the *redacted* image (see below) |
| 9. Encode | JPEG quality 90, 4:2:0, no EXIF, ICC, XMP or comment segments. `sha = sha256(bytes)` of **these** bytes. Store at `blobs/<sha[:2]>/<sha>.jpg` (per household after 013) |
| 10. Record | Photo record (schema below) goes into the session |

**Fail closed:** if a redaction model can't be loaded or throws, the upload returns 503 `privacy_filter_unavailable` and **nothing is stored**. `privacy.mode = "off"` exists for synthetic-home CI only. It's refused at startup unless `LASTSEEN_SYNTHETIC_ONLY=1` is set.

**What's never stored:** the original bytes, the original's hash, face or person boxes, face or person counts, and any crop of a person. The photo record keeps only the boolean `redaction_applied`.

### Quality gate
Computed on a grayscale copy resized to a long side of 1024 (INTER_AREA). Luma is Rec.601.

| Metric | Formula | warn | reject |
|---|---|---|---|
| Sharpness `L` | `var(Laplacian(gray, ksize=3))` | `L < 100` | `L < 40` |
| Mean luma `μ` | `mean(Y)` on 0–255 | `μ < 60` or `μ > 200` | `μ < 35` or `μ > 225` |
| Shadow clipping `f_lo` | `frac(Y ≤ 5)` | `> 0.40` | `> 0.60` |
| Highlight clipping `f_hi` | `frac(Y ≥ 250)` | `> 0.25` | `> 0.40` |
| Resolution | long side of the original | `< 1024` | `< 640` |

- The verdict is the worst over all metrics: `pass`, `warn` or `reject`.
- A `reject` isn't stored. It returns 422 `quality_rejected` with the metrics and a human reason ("too blurry: hold still and retake").
- A `warn` is stored with its reasons.
- The quality factor used by coverage is `q = 1.0` (pass) or `ingest.warn_quality_factor` (0.6, warn).
- These thresholds are **starting values**. T-007-09 recalibrates them from labelled photos.

## Capture session model
States: `open → closed → processing → processed | partially_failed`. Without perception (009 disabled), `closed` goes straight to `processed`.

- **One open session per household.** Opening a second returns 409 `session_open` with the open session's id.
- **Auto-close:** a session auto-closes after `session.idle_close_min` (30) minutes with no upload.
- **Commit timing:** a session is committed to the world repo **once, when it reaches a terminal state**:
  - File: `sessions/YYYY/MM/<session-id>.jsonl` (keys sorted, one record per line: `session`, then each `photo`, then `coverage`, and 009 appends `observation` lines before the commit).
  - Message: `session 2026-10-03 08:12 — 9 photos (1 warn), 4 viewpoints, 11 spots covered`.
- `captured_at` precedence: EXIF (when within `[session.started_at − 12 h, now + 5 min]`), then the client-supplied `captured_at`, then server receive time. `captured_at_source` records which one was used.

### Viewpoints (`world/viewpoints.yaml`)
```yaml
- id: vp-bedroom-door
  name: Bedroom door
  room: bedroom
  covers:                      # declared visibility per location (zone or spot), 0–1
    bedroom-nightstand: 0.8    # a zone value applies to every spot under it…
    bedroom-nightstand-top: 0.9  # …unless the spot overrides it
    bedroom-desk: 0.6
  reference_photos: []         # shas, set in 009/011
```

## Data formats

### Photo record (JSON Schema, draft 2020-12). Extract to `specs/contracts/photo.schema.json`
```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://lastseen.local/contracts/photo.schema.json",
  "type": "object",
  "required": ["type","schema_version","photo","session","kind","captured_at","captured_at_source","received_at","width","height","quality","redaction_applied","pipeline"],
  "additionalProperties": false,
  "properties": {
    "type": {"const": "photo"},
    "schema_version": {"const": 1},
    "photo": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    "session": {"type": ["string","null"], "pattern": "^ses_[0-9]{8}T[0-9]{6}_[0-9a-f]{4}$"},
    "kind": {"enum": ["wide","surface","enrolment","frame"]},
    "viewpoint": {"type": ["string","null"]},
    "spot_hints": {"type": "array", "items": {"type": "string"}, "description": "location ids for surface shots"},
    "captured_at": {"type": "string", "format": "date-time"},
    "captured_at_source": {"enum": ["exif","client","server"]},
    "received_at": {"type": "string", "format": "date-time"},
    "width": {"type": "integer", "minimum": 1},
    "height": {"type": "integer", "minimum": 1},
    "quality": {
      "type": "object", "additionalProperties": false,
      "required": ["verdict","sharpness","mean_luma","clip_low","clip_high","reasons"],
      "properties": {
        "verdict": {"enum": ["pass","warn"]},
        "sharpness": {"type": "number"}, "mean_luma": {"type": "number"},
        "clip_low": {"type": "number"}, "clip_high": {"type": "number"},
        "reasons": {"type": "array", "items": {"enum": ["blurry","dark","bright","clipped_shadows","clipped_highlights","low_resolution"]}}
      }
    },
    "redaction_applied": {"type": "boolean"},
    "occlusion": {"type": "object", "additionalProperties": {"type": "number", "minimum": 0.05, "maximum": 1}},
    "pipeline": {"type": "string", "description": "e.g. ingest-1.0+yunet-2023mar+rtdetrv2-r18vd"}
  }
}
```

### Coverage record (JSON Schema). Extract to `specs/contracts/coverage.schema.json`
Coverage of location *z* by photo *p*:
```
c(p,z) = max( covers[viewpoint(p)][z]   (spot value overrides its zone's; 0 if absent),
              ingest.surface_shot_coverage (0.95) if z ∈ spot_hints(p) else 0 )
e(p,z) = c(p,z) · q_p · (1 − o_p(z)) · π_p      π_p = 1 if the detector processed p successfully (009), else 0
v_z    = 1 − Π_p (1 − e(p,z))                    (noisy-OR over the session's photos)
```
`π_p = 0` for an unprocessed photo is deliberate: **a photo nobody analysed isn't evidence that something is absent.**

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://lastseen.local/contracts/coverage.schema.json",
  "type": "object",
  "required": ["type","schema_version","session","computed_at","method","locations"],
  "additionalProperties": false,
  "properties": {
    "type": {"const": "coverage"},
    "schema_version": {"const": 1},
    "session": {"type": "string"},
    "computed_at": {"type": "string", "format": "date-time"},
    "method": {"enum": ["declared-l1","vpr-l2","pose-l3"]},
    "locations": {
      "type": "array",
      "items": {
        "type": "object", "additionalProperties": false,
        "required": ["location","v","contributions"],
        "properties": {
          "location": {"type": "string"},
          "v": {"type": "number", "minimum": 0, "maximum": 1},
          "contributions": {"type": "array", "items": {
            "type": "object", "additionalProperties": false,
            "required": ["photo","kind","c","q","o","processed"],
            "properties": {
              "photo": {"type": "string"}, "kind": {"enum": ["wide","surface"]},
              "c": {"type": "number"}, "q": {"type": "number"}, "o": {"type": "number"},
              "processed": {"type": "boolean"}
            }}}
        }
      }
    }
  }
}
```
Locations with `v = 0` are left out. The session header line lists all locations, so "not covered" is simply "absent from coverage".

## API
All endpoints need `home:write` except the GETs (`home:read`), following 013.

| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| POST | `/api/sessions` | `{"kind":"routine"}` (`routine`\|`hide-and-seek`\|`recon`, where `recon` sessions (012) skip detection and coverage) | 201 `{"id":"ses_20261003T081200_ab12","status":"open","started_at":"…"}` | 409 `session_open` |
| POST | `/api/sessions/{id}/photos` | multipart: `file`, `kind`, `viewpoint?`, `spots?` (comma-separated), `captured_at?` | 201 photo record | 404, 409 `session_not_open`, 413, 415, 422 `quality_rejected`, 422 `unknown_viewpoint`, 503 `privacy_filter_unavailable` |
| POST | `/api/sessions/{id}/close` | – | 200 `{"id":…,"status":"processing"\|"processed","photos":9}` | 404, 409 `session_empty` |
| GET | `/api/sessions?limit=20` | – | 200 list `{id,status,started_at,closed_at,photos,warnings}` | |
| GET | `/api/sessions/{id}` | – | 200 `{session, photos:[…], coverage:{…}\|null, commit\|null}` | 404 |
| POST | `/api/photos` (MVP) | multipart `file` | now runs the same ingest with `session: null`. Response keeps the MVP shape and adds `redaction_applied` and `quality` | as above |
| GET/POST/PATCH/DELETE | `/api/viewpoints[/{id}]` | `{name, room, covers}` | 200/201 (+`commit`) | 422 `unknown_location` |

Example of a rejected upload:
```json
HTTP/1.1 422
{"error":"quality_rejected","detail":"Too blurry: hold still and retake.",
 "quality":{"verdict":"reject","sharpness":22.4,"mean_luma":118.0,"clip_low":0.01,"clip_high":0.0,"reasons":["blurry"]}}
```

## Config (`lastseen.toml`)
```toml
[ingest]
max_long_side = 4032
jpeg_quality = 90
warn_quality_factor = 0.6
surface_shot_coverage = 0.95
[ingest.quality]
sharpness_warn = 100.0
sharpness_reject = 40.0
luma_warn = [60, 200]
luma_reject = [35, 225]
clip_low_warn = 0.40
clip_low_reject = 0.60
clip_high_warn = 0.25
clip_high_reject = 0.40
[privacy]
mode = "required"             # "required" | "off" (only with LASTSEEN_SYNTHETIC_ONLY=1)
redact = ["face", "person"]
method = "fill"               # "fill" | "pixelate"
face_model = "yunet-2023mar"
person_model = "PekingU/rtdetr_v2_r18vd"
face_threshold = 0.5
person_threshold = 0.35
device = "cpu"                # the redaction models are small; CPU is deterministic
[session]
idle_close_min = 30
```

## Scenarios

### SC-007-01 GPS and camera metadata never reach disk
Given a JPEG with GPS, Make/Model, a body serial number, an XMP packet and an embedded thumbnail
When  I upload it to an open session
Then  the stored file has no APP1/APP13/COM segments (checked by parsing the JPEG markers, not only with Pillow)
And   the photo record's `captured_at` equals the EXIF `DateTimeOriginal` with its offset, and `captured_at_source` = `exif`

### SC-007-02 The hash is of the redacted bytes
When  I upload a photo containing a face
Then  `photo` = sha256 (hex) of the stored file
And   sha256 of the **original** upload appears nowhere: not in the blob store, the projection DB, world files or logs

### SC-007-03 Faces are irreversibly removed
Given a synthetic scene with 3 faces at 1 m, 2 m and 4 m
When  it's ingested with `method = "fill"`
Then  YuNet on the stored image finds no face with score ≥ 0.3
And   every pixel inside each ground-truth face box (grown by 25%) is `#808080` ± 2

### SC-007-04 People are removed, not counted
Given a photo with a person standing next to the desk
Then  the person's box region is redacted
And   the photo record has `redaction_applied: true` and no count, box or crop of the person, in any stored artefact

### SC-007-05 Privacy filter down means nothing is stored
Given the person model file is missing or its inference throws
When  I upload a photo
Then  the response is 503 `privacy_filter_unavailable`
And   the blob store, projection DB and world repo are byte-for-byte unchanged

### SC-007-06 Unredacted bytes never touch the filesystem
Given a watch on `tempfile.gettempdir()` and the data dir
When  a 15 MB photo is uploaded and ingested
Then  no file containing the original bytes is created at any point (multipart parts are held in memory up to the 20 MB limit)

### SC-007-07 Privacy off is CI-only
Given `privacy.mode = "off"` without `LASTSEEN_SYNTHETIC_ONLY=1`
When  the server starts
Then  it exits with code 2 and `privacy.mode=off requires LASTSEEN_SYNTHETIC_ONLY=1`

### SC-007-08 A blurry photo is rejected with a reason
Given a photo with Laplacian variance 22
When  I upload it
Then  the response is 422 `quality_rejected` with `reasons` = `["blurry"]`
And   nothing is stored, and the session's photo count is unchanged

### SC-007-09 A dim photo is stored with a warning and counts less
Given a photo with mean luma 52 that is otherwise fine
Then  it's stored with `verdict: "warn"` and `reasons: ["dark"]`
And   its coverage contributions use `q = 0.6`

### SC-007-10 One open session at a time
Given an open session
When  I POST `/api/sessions` again
Then  the response is 409 `session_open` with the open session's id

### SC-007-11 Idle sessions close themselves
Given an open session whose last upload was 31 minutes ago
When  any request arrives, or the background sweeper runs
Then  the session is `closed` and processing starts

### SC-007-12 One commit per session, at the end
Given a session with 9 photos (1 warn) from 4 viewpoints, with perception disabled
When  I close it
Then  exactly one commit adds `sessions/2026/10/ses_….jsonl` with 1 session line, 9 photo lines and 1 coverage line, in that order
And   the message is `session 2026-10-03 08:12 — 9 photos (1 warn), 4 viewpoints, 11 spots covered`
And   every line validates against its JSON Schema

### SC-007-13 Coverage is noisy-OR over photos
Given `vp-bedroom-door` covers `bedroom-nightstand` at 0.8, and two passing, processed photos from that viewpoint
Then  `v(bedroom-nightstand-top)` = 1 − (1 − 0.8)² = 0.96 (± 1e-9)
And   with a surface shot hinting `bedroom-nightstand-top` added, v = 1 − 0.2² · 0.05 = 0.998

### SC-007-14 Unanalysed photos give no negative evidence
Given perception is disabled, or a photo's detection job failed
Then  that photo's contributions have `processed: false`, and v for locations seen only in that photo is 0

### SC-007-15 A redacted region lowers coverage of what it hides
Given a person redaction covering 60% of the `bedroom-desk-top` mask in a photo with c = 0.6
Then  that photo's contribution to `bedroom-desk-top` uses `o = 0.6`, so e = 0.6 · 1 · 0.4 = 0.24
And   the redaction box itself isn't stored

### SC-007-16 EXIF time outside the session window is ignored
Given a session started at 08:10 and a photo whose EXIF says 2019-01-01
Then  `captured_at` is the client-provided time (or the server time), and `captured_at_source` ≠ `exif`

### SC-007-17 Orientation is applied before stripping
Given a portrait photo stored landscape with EXIF Orientation = 6
Then  the stored JPEG is portrait (width < height) and has no Orientation tag

### SC-007-18 Licences of ingest models are permissive
Then  the model lock (009 `models.lock.toml`) lists `yunet-2023mar` as MIT and `PekingU/rtdetr_v2_r18vd` as Apache-2.0
And   the ingest code imports no package from the licence deny-list (`ultralytics`, `insightface`)

## Non-goals
- Identifying, counting or tracking people. The plan forbids it, and this spec keeps even counts out.
- Redacting other sensitive content (screens, documents, photos on walls). Listed as an open question.
- Video upload (012 samples frames and sends each through this pipeline).
- Cloud storage, S3 or KMS.
- On-device (phone-side) redaction.

## Constraints
- p95 ingest time ≤ 2.5 s per 12 MP photo on an M4 (CPU redaction), measured by `make bench-ingest`.
- Redaction recall on the synthetic privacy set: faces ≥ 0.99 at ≥ 40 px face height, people ≥ 0.98. **This is a release gate** (see Metrics).
- The unredacted image exists only in process memory, and is freed as soon as the request ends.

## Metrics
| Metric | Formula | Target | Eval set |
|---|---|---|---|
| Face redaction recall | faces whose GT box is ≥ 90% covered by the redacted area ÷ GT faces (height ≥ 40 px) | ≥ 0.99 | `evals/privacy/synthetic` (rendered humans, no real people) |
| Person redaction recall | persons whose GT box is ≥ 80% covered ÷ GT persons | ≥ 0.98 | same |
| Over-redaction | redacted area without a GT person ÷ image area | ≤ 0.02 mean | same, plus person-free home scenes |
| Quality gate accuracy | balanced accuracy of reject vs human "retake?" labels | ≥ 0.85 | 50 labelled private photos (never committed) |

## Open questions
- [ ] HEIC from iPhones: add `pillow-heif` (the wheels bundle libheif, which is LGPL; check the linking terms), or rely on the PWA producing JPEG via canvas? This spec relies on the PWA.
- [ ] Should screens and documents visible in a photo (e.g. a laptop with email open) also be redacted? That needs a text/screen detector.
- [ ] Is the person-box `fill` too aggressive when someone holds an item (the item is lost)? We accept the loss: privacy beats recall.
