# 015: Photos → a 3D point map and a 2D bird's-eye view of each room

**Repo:** lastseen   **Status:** retired by spec 048 (built in iteration 2; the code and its tests were removed)   **Date:** 2026-10-01
**Depends on:** 003 (photos, EXIF stripping), 014 (the plan is the frame photos are placed in)
**Precedes:** 011 and 012, the accurate multi-view path (SfM, poses, Gaussian splats). This spec is the lightweight one-photo-at-a-time path you can use today on a laptop.

## Why
You want to give lastseen photos of your rooms and get a map back. The full reconstruction pipeline (012) needs a video walk, COLMAP and splat training. This spec gets a useful rough map from a handful of ordinary phone photos:
- a coloured **3D point cloud** of each room, shown in the 014 dollhouse;
- a **bird's-eye image** of each room, shown under the 2D plan;
- **proposals**: "the photos saw about 3.8 × 1.7 m of floor" (fit the room), and "a 0.6 × 0.9 m thing, 2 m tall" (create a zone, or move the matching one).

## How one photo becomes points
Everything is in `backend/lastseen/mapping.py` (pure numpy). It's monocular, so expect ±10–20 cm.
1. **Depth:** **Depth Anything V2 Small** from the onnx-community export, run with onnxruntime on the CPU in about 0.3 s. It's Apache-2.0; Base, Large and Giant are CC BY-NC and never used. The output is *relative inverse depth* D, known only up to a scale and a shift: true 1/z ≈ a·D + b.
2. **Shift, from right angles:** try shifts b over a grid. For each, lift the pixels, fit the floor with RANSAC (normal within 50° of the camera's up), then fit the next two biggest planes.
   - The right shift makes those planes perpendicular or parallel to the floor, which is the Manhattan assumption.
   - Why not "the flattest floor"? An affine map of inverse depth sends planes to planes, so every shift gives a flat floor, and planarity can't choose.
   - If the best right-angle error is over 6°, as in a cluttered photo with no clear walls, use the median shift of this room's well-calibrated photos (or 1.5), and mark the photo `shift_source: assumed`.
3. **Scale:** from the phone height you give (default 1.4 m). The camera sits that far above the fitted floor.
4. **Pose:** you drop the photo on the plan (position) and drag the way you faced (heading). The floor normal gives pitch and roll.
   - Focal length comes from EXIF `FocalLengthIn35mmFilm`, read before the photo is stripped, else a 69.4° horizontal field of view (a phone's 26 mm lens).
5. **Lift:** every pixel of a 320 px working image becomes a coloured point in the home frame. Points beyond 8 m, under the floor or above 2.6 m are dropped, and at most 60k are kept per photo.

## What's versioned and what's derived
| | Where | In git? |
|---|---|---|
| Which photos belong to a room, and each photo's pose `{x, y, heading_deg, height_m, hfov_deg?}` and `f35` | `world/scans/<room>.yaml` | **yes**, one commit per change |
| The photos (EXIF-free JPEG, content-addressed) | `data/blobs/` | no (003) |
| The depth prediction per photo (float16), keyed by photo + model + pipeline version | `data/maps/<room>/depth/*.npz` | no |
| Fused points (`uint32 n, float32 xyz×n, uint8 rgb×n`), `topdown.png` (2 cm cells, highest point below 2 m, transparent where unseen), `map.json` | `data/maps/<room>/` | no, rebuildable |

- Moving a photo re-lifts it, but never re-runs the network.
- `map.json` stores a build key: a hash of the photos, poses, focal lengths, model and pipeline. The room is `stale` when that key no longer matches.

### Furniture proposals
- **Cells:** occupied 5 cm cells between 12 cm and 2.1 m, with at least 4 points each, grouped into 8-connected blobs of at least 0.06 m².
- **Walls are dropped:** strips under 20 cm deep and over 1 m long, and anything over 2 m long that reaches 1.9 m.
- **Box:** the blob's footprint, and the 95th percentile of its points' height.
- **Matching:** IoU ≥ 0.25 with an existing zone gives `matches`.

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET | `/api/map/status` | – | `{available, name, kind, license, path, downloaded, runtime, install}` | |
| GET | `/api/map/rooms/{room}` | – | `{room, name, shots, built, stale, has_points, has_topdown, depth}` | 404, 422 `not_a_room` |
| POST | `/api/map/rooms/{room}/shots` | multipart `files` (1–40 per room) | 201 `{added, duplicates, commit, scan}`: one commit `scan: add 3 photos of Room 1` | 413, 415, 422 `too_many_photos` |
| PATCH | `/api/map/shots/{id}` | `{x, y, heading_deg, height_m?, hfov_deg?}` | 200 `{shot, commit}` (`scan: place photo 2 of Room 1`) | 404, 422 `pose_outside_room` / `validation_error` |
| DELETE | `/api/map/shots/{id}` | – | 200 `{commit}` | 404 |
| POST | `/api/map/rooms/{room}/build` | – | 200 room map with `built` | 409 `depth_model_missing` (detail: `make depth`) |
| GET | `/api/map/rooms/{room}/points.bin`, `/topdown.png` | – | 200, `Cache-Control: private, no-cache` | 404 `not_built` |

Applying a proposal uses the existing endpoints: `PUT /api/plan` (014), plus `POST /api/locations` for a new zone.

## Model provenance
- **Model:** `onnx-community/depth-anything-v2-small`, `onnx/model.onnx`, pinned to revision `4472b736…`.
- **Checksum:** the SHA-256 `afb6a5c2…` (99,060,839 bytes) is checked after download. The partial file is deleted on a mismatch.
- **Download:** `make depth` = `uv sync --extra depth && lastseen models pull`. It uses the OS trust store (truststore), so it works behind TLS-inspecting proxies.

## Scenarios

### SC-015-01 Photos join a room scan in one commit
When  I upload 3 photos, one of them twice
Then  2 are added and 1 is reported as a duplicate, in one commit "scan: add 2 photos of Study"
And   scans/<room>.yaml lists them with `pose: null`, and no photo enters git
And   uploading to a virtual place is 422 `not_a_room`

### SC-015-02 Focal length is read before EXIF is stripped
Given a JPEG with FocalLengthIn35mmFilm = 26 and a camera Make
Then  the shot records `f35: 26`, and the stored photo has no EXIF at all

### SC-015-03 Placing a photo is a validated commit
When  I PATCH x = 2, y = 3, heading −90°
Then  the pose is saved as heading 270° and height 1.4 m, in one commit "scan: place photo 1 of Study"
And   standing outside the drawn room, a height of 4 m, a missing heading, or a 170° field of view are rejected

### SC-015-04 Build without a model says how to install it
Given no depth model
When  I POST build
Then  409 `depth_model_missing`, with "make depth" in the detail, and /api/map/status says `available: false`

### SC-015-05 A synthetic room lands in the right place
Given a ray-cast synthetic room: a camera at (2, 3) facing up the page, pitched 25° down, 1.4 m high, over a 0.75 m table and a back wall
And   the scene's exact disparity (a/z + b) standing in for the model
When  I place the photo and build
Then  pitch is within 1° and roll within 1°, the side floor is within 3 cm of z = 0, and the table top's median height is within 5 cm of 0.75 m
And   the single furniture proposal has IoU > 0.8 with the table, and `matches` the Desk zone drawn there

### SC-015-06 Right angles recover the depth shift
Then  the calibrated shift is within 0.03 of the true shift, with a right-angle error under 2°, and scale × distance = the given phone height
And   camera_to_plan matches an independently built camera rotation to 0.02

### SC-015-07 Walls are not furniture
Then  the back wall's points sit within 3 cm of it, and it yields no furniture proposal

### SC-015-08 Depth runs once per photo
When  I build twice, then move the photo and build again
Then  the model ran once in total. The room was `stale` after the move and fresh after the rebuild

### SC-015-09 A photo without floor is skipped, not fatal
Given a second photo whose depth is noise
Then  it gets `status: no_floor`, the first photo is still used, and the map has points

### SC-015-10 Derived files stay out of git and are served privately
When  I upload, place and build through the API
Then  points.bin parses (4 + 15n bytes) with `Cache-Control: private`, topdown.png is image/png
And   `git ls-files` includes scans/room-1.yaml, but nothing from maps/ and no .npz

### SC-015-11 The top-down image matches the room
Then  a 4 × 4 m room gives a 200 × 200 image, the table top's cell is opaque and red, and an unseen corner is transparent

### SC-015-12 Deleting a photo
When  I delete a placed photo and rebuild
Then  one commit "scan: remove photo 1 of Study" removes it, and its cached depth file is deleted

### SC-015-13 Rebuild keeps scans
Then  `World.rebuild()` reproduces the snapshot, scans included

### SC-015-14 The model is pinned and verified
Then  the licence is Apache-2.0, the URL pins a revision, and a download with the wrong bytes raises "Checksum mismatch" and leaves no file
And   status without a model says to run `make depth`

### SC-015-15 From photos, in the browser (manual)
Pick a room, then "Add photos". Select a photo, click where you stood, and drag towards where you faced. Save the position, then "Build map".
- The photo shows its points and tilt, and whether walls were found.
- The bird's-eye image appears under the plan, and the points appear in 3D.
- "Fit the room to it" and "New zone here" each make one commit.

### SC-015-16 A real photo (manual)
Not in CI: it needs the model and a real photo. A public-domain photo of an empty room (Wikimedia Commons, CC0) builds in about 0.7 s with the real model:
- right-angle error 0.15°, walls found;
- tilt 7.3°, floor RMSE 0.7 cm;
- the bay-window walls recognisable in 3D.

A cluttered photo with no clear walls falls back to an assumed shift and shows the warning.

## Non-goals
- Aligning photos to each other automatically: placement is manual here, and automatic poses are 011/012.
- Dense meshes or Gaussian splats (012), and metric scale without a known phone height.
- Detecting *which object* is where. That's 009 (detection) and 008 (re-identification). This spec only finds furniture-sized blobs.

## Open questions
- Offer the metric Depth Anything V2 Small (Hypersim indoor) once there's a trustworthy ONNX export? The pipeline already supports `kind: "metric"`; it needs an export step with PyTorch.
- Should photos from 007's daily ingest also feed the room map automatically?
