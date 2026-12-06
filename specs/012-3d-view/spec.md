# 012: 3D view: reconstruction, Gaussian splats in the browser, spot boxes, RoomPlan import

**Repo:** lastseen   **Status:** draft   **Date:** 2026-09-30
**Depends on:** 002 (locations), 006 (web app), 007 (ingest of frames), 009 (jobs), 011 (spot box format, localisation features), 013 (auth for splat files)
**Research:** `docs/research-notes-perception.md` §8–10

## Why
"Top shelf of the desk, Room 1" is a good answer. Seeing that shelf glow in a 3D model of the room, next to the photo that proves it, is a better one. It's also how the L3 spot boxes (011) get drawn: you place boxes on furniture you can see in 3D.
- **The reconstruction pipeline has to run on an M4 without CUDA.** COLMAP sparse SfM runs on CPU, and splat training uses Metal (Brush).
- **RoomPlan** gives LiDAR iPhone owners an automatic floor plan and furniture boxes, as an alternative to reconstruction.
- 002 says geometry belongs here. This spec also adds the optional floor-plan polygons and a 2D heat-map view, used when no 3D model exists.

## User stories
- As a householder, I want to film a slow walk around a room, run one command, and get a 3D model I can orbit in the browser.
- As a householder, I want to draw boxes around furniture in 3D once, so later answers light up the right box.
- As an iPhone-with-LiDAR owner, I want to import a RoomPlan scan and get rooms, zones and boxes proposed automatically.
- As the maintainer of a public repo, I want the demo splat to come from the synthetic home, and every tool in the chain to be permissively licensed or an external CLI.

## Reconstruction pipeline (per room; job `recon`)
| Step | Default | Notes |
|---|---|---|
| 1. Frames | `lastseen-perception recon capture --room bedroom --video ~/walk.mov`. Runs `ffmpeg -i <video> -vf fps=2 -f image2pipe -c:v mjpeg -` and streams each frame **in memory** into 007 ingest (`kind: frame`, session `kind: recon`) | The video file is never copied or stored by lastseen. ffmpeg is an external CLI the user installs (its licence depends on the build; it's never bundled) |
| 2. Select | Keep frames with 007 verdict pass/warn and sharpness ≥ 80. Drop a frame if its DINOv2 cosine to the last kept frame is > 0.97. At most 300 frames per room | |
| 3. Features | DISK (≤ 4096 keypoints) + LightGlue. Pairs = sequential (±5) ∪ MegaLoc top-20 retrieval | The same features as 011, so localisation can reuse them |
| 4. SfM | Write the keypoints and matches into a COLMAP database. Mapper: `global` (COLMAP 4.2's `global_mapper`, the former GLOMAP), with `incremental` as the fallback. One shared `SIMPLE_RADIAL` camera | CPU. No dense MVS (it needs CUDA) |
| 5. Scale + gravity | An **ArUco** marker (`DICT_4X4_50`, id 0, 150 mm side, lying flat on the floor) is detected with `cv2.aruco`. Triangulate its corners, then compute `scale = 0.150 / mean side`, with up = the marker normal. Apply the Sim3 so the frame is metric and z-up, with the origin at the marker | Fallback: `POST /api/recon/{id}/scale` with two points and a known distance. With neither, `scale_source: none` and L3 is disabled |
| 6. Train | **Brush** (Apache-2.0, Metal via WebGPU) on the undistorted redacted frames + sparse model. Default 30k steps. Every 8th frame is held out for evaluation | Alternatives: `msplat` (Apache-2.0), `opensplat` (**AGPL-3.0**, external binary only; see SC-012-13) |
| 7. Compress | `splat-transform model.ply model.sog` (MIT, pinned npm version), with an optional opacity filter `-V opacity,gt,0.05` | Target ≤ 30 MB per room |
| 8. Publish | Write the manifest, and register the recon in `world/recons.yaml` (a small metadata commit). Binaries stay in `data/recon/` (per household), never in git | |

Artefact layout (per household):
```
data/recon/<room>/<recon-id>/
  manifest.json   sparse/{cameras,images,points3D}.bin   features.h5   db_descriptors.npy
  splat/model.ply   splat/model.sog   frames -> ../../../blobs (by sha, never copies)
```

`manifest.json`:
```json
{"id":"recon-bedroom-2026-11-02","room":"bedroom","created_at":"2026-11-02T18:40:00+00:00",
 "session":"ses_20261102T181500_9f0e","frames":{"input":412,"selected":236,"registered":229},
 "sfm":{"mapper":"global","colmap":"4.2.0","mean_reproj_px":0.71,"points3d":48213},
 "scale":{"source":"aruco","m_per_unit":0.0932,"marker_side_err_mm":1.8},"gravity":true,
 "trainer":{"name":"brush","version":"<pinned>","license":"Apache-2.0","steps":30000},
 "splat":{"gaussians":1184220,"ply_bytes":279000000,"sog_bytes":21400000},
 "eval":{"holdout_frames":29,"psnr":26.4,"ssim":0.87},
 "status":"ready"}
```
`world/recons.yaml`: `- {id, room, created_at, active: true, scale_source, frames_registered, trainer}`. At most one recon per room is active.

## Browser viewer (`#/3d/<room>`)
- **three.js + Spark** (MIT): `new SplatMesh({ url })`, loading `api/recon/<id>/splat.sog` (relative URL, so it works behind the 013 gateway).
- **Spot boxes** from `/api/spaces/{room}` (011 format), drawn as edge lines plus a translucent fill.
- **Edit mode:**
  - Draw, move, resize and rotate (yaw only) boxes with three.js `TransformControls` (MIT, three.js addons).
  - Snap a box's bottom to the floor (z = 0), or to the top of the box under it.
  - Assign a location from the 002 tree.
  - Save with `PUT /api/spaces/{room}`.
- **Answer mode** (`#/3d/<room>?item=<id>`):
  - The top-1 location's box glows with its label and p. Other listed places are shown dimmed with their p.
  - The evidence photo appears as a billboard at its camera pose when L3 has one, or else as a side panel.
  - The search order is shown as numbered badges.
- **Fallbacks:**
  - No active recon, but spaces exist → show the boxes alone on a floor grid.
  - Nothing 3D at all → the 2D floor plan (below).
- **Performance:** ≥ 50 fps median on an M4 in Chrome and Safari at 1.2M Gaussians. ≥ 30 fps on a recent iPhone at ≤ 500k (the SOG is filtered for mobile via `?lod=mobile`).

### 2D floor plan (fallback, and RoomPlan's natural output)
> **Built in iteration 2 as spec 014**, with axis-aligned boxes (`geometry: {x, y, w, d, h, z}`) instead of polygons, and a three.js dollhouse. Spec 015 adds a lightweight photo → point-map path. This spec's reconstruction replaces 015's manual placement and single-view depth when it lands. Polygons stay here as the RoomPlan follow-up.

- An additive optional field on locations (002): `polygon: [[x, y], …]` in metres, in the room's floor frame. It's for `room` and `zone` kinds.
- `#/plan` renders an SVG of the rooms and zones, and colours each zone by the queried item's summed p. The same answer data as the heat map in the plan.

## RoomPlan import (alternative to reconstruction)
- **Input:** a JSON encoding of `CapturedRoom` (iOS 16+) or `CapturedStructure` (iOS 17+). The user produces it with any RoomPlan-based exporter; **building the iOS app is a non-goal**.
- **USDZ** exports can be attached for display only.
- **Parsing:**
  - Walls, doors, windows, openings, objects and (iOS 17+) floors. Each has `category`, `confidence`, `dimensions` (simd_float3, metres) and `transform` (simd_float4x4).
  - The exact JSON shape of the simd types **must be pinned from a real exported fixture** before writing the parser (see the research notes, "could not verify"). Unknown shapes → 422 `unsupported_roomplan_encoding`.
- **Frame conversion:** ARKit y-up to lastseen z-up, `(x, y, z) → (x, −z, y)`.
- **Proposal:**

| RoomPlan | Proposed lastseen place |
|---|---|
| each room (or the single room) | `room` "Room 1", "Room 2"…, with a floor polygon from `floors[].polygonCorners` (iOS 17+) or the convex hull of the wall bases |
| object `storage`, `table`, `bed`, `sofa`, `chair`, `television`, `refrigerator`, `sink`, `stove`, `oven`, `dishwasher`, `washerDryer`, `toilet`, `bathtub`, `fireplace`, `stairs` | `zone` named "<Category> <n>" (e.g. "Storage 1"), with a volume box = the object's oriented box |
| `table`, `storage`, `bed` (surfaces that items sit on) | an additional `spot` "Top", with a surface slab box (height 0.12 m) on the object's top face |
| objects with `confidence: low` | proposed but unticked |

- **Registration with a splat recon** (optional): ≥ 3 point pairs clicked in both frames (for example, box corners and marker corners) → a Umeyama similarity. Report the RMS error, and reject it if it's > 5 cm.

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| POST | `/api/recon` | `{"room":"bedroom","session":"ses_…","trainer":"brush"}` | 202 `{"id":"recon-…","job":"job_…","status":"queued"}` | 404, 409 `recon_running`, 422 `too_few_frames` (< 40) |
| GET | `/api/recon?room=bedroom` | – | 200 list of manifests (summary) | |
| GET | `/api/recon/{id}` | – | 200 `manifest.json` | 404 |
| GET | `/api/recon/{id}/splat.sog` (and `.ply`) | – | 200/206 with `Accept-Ranges: bytes`, `Cache-Control: private, max-age=3600`, `ETag` | 404 |
| POST | `/api/recon/{id}/activate` | – | 200 (+commit) | 409 `not_ready` |
| POST | `/api/recon/{id}/scale` | `{"a":[0.1,0.2,0.0],"b":[1.3,0.2,0.0],"distance_m":1.2}` | 200 new manifest (+commit) | 422 |
| DELETE | `/api/recon/{id}` | – | 204 (files removed, commit) | 409 `active` |
| POST | `/api/import/roomplan?dry_run=true` | multipart `file` (JSON) | 200 `{"proposal":"rp_…","rooms":[…],"zones":[…],"spots":[…],"boxes":[…],"warnings":[…]}` | 413, 422 `unsupported_roomplan_encoding` |
| POST | `/api/import/roomplan/{proposal}/apply` | `{"accept":["z1","z3","s1"],"room_names":{"r1":"Bedroom"}}` | 201 `{created:{rooms:1,zones:4,spots:2},commit}`: **one commit** | 404, 409 `name_conflict` |
| POST | `/api/spaces/{room}/align` | `{"pairs":[{"src":[…],"dst":[…]},…]}` | 200 `{"sim3":{…},"rms_m":0.021}` | 422 `rms_too_high` |

## Config (`perception.toml`)
```toml
[recon]
fps = 2
max_frames = 300
min_sharpness = 80
dedupe_cos = 0.97
features = "disk"
max_keypoints = 4096
mapper = "global"                 # "global" | "incremental"
marker = {dict = "DICT_4X4_50", id = 0, side_m = 0.150}
trainer = "brush"                 # "brush" | "msplat" | "opensplat" (AGPL external CLI; needs licenses.allow_external)
steps = 30000
holdout_every = 8
compress = "sog"
opacity_filter = 0.05
keep_frames = true
[licenses]
allow_external = []               # e.g. ["AGPL-3.0:opensplat"]: external binaries only, never bundled
```

## Scenarios

### SC-012-01 End-to-end recon of the synthetic bedroom
Given the synthetic home's rendered bedroom walkthrough (240 frames, ArUco marker on the floor)
When  I run `recon capture` and POST `/api/recon`
Then  the job finishes `ready` with ≥ 90% of the selected frames registered and a mean reprojection error ≤ 1.0 px
And   `scale.source` = `aruco`, and a known 1.00 m GT distance measures 1.00 ± 0.02 m in the recon frame
And   the holdout PSNR is reported in the manifest

### SC-012-02 Frames are redacted before they exist on disk
Given a video with a person walking through
Then  every stored frame went through 007 ingest (it has a photo record with `kind: "frame"` and `redaction_applied` set where needed), and no unredacted frame or copy of the video is written under the data dir or temp dir

### SC-012-03 Blurry and duplicate frames are dropped
Given 20 motion-blurred frames and 30 near-duplicates in the input
Then  none of them is in the selected set, and the manifest counts show the drops

### SC-012-04 No marker → scale by hand, or no L3
Given a walkthrough without a marker
Then  the recon is `ready` with `scale.source: "none"`, and 011 L3 refuses it with reason `recon_unscaled`
When  I POST `/scale` with two points 1.2 m apart
Then  `scale.source` = `manual`, and L3 accepts the recon

### SC-012-05 Splat served privately with range support
When  I GET `/api/recon/{id}/splat.sog` with `Range: bytes=0-1023`
Then  the response is 206 with 1024 bytes, `Cache-Control: private`, and it needs `home:read` (013)
And   a member of another household gets 404

### SC-012-06 Viewer shows boxes and the answer
Given the active bedroom recon, the spaces for the nightstand top and desk top, and the watch most likely on the nightstand top (p 0.46)
When  I open `#/3d/bedroom?item=steve-madden-watch`
Then  the nightstand-top box is highlighted with "Steve Madden watch · 46%", the other listed places are dimmed with their p, and the search-order badges read 1, 2, 3 (a Playwright test checks the scene graph state that the page exposes on `window.__lastseen3d`)

### SC-012-07 Box editing round-trips
When  I draw a box in edit mode, assign `bedroom-desk-top`, snap it to the desk box's top, and save
Then  `world/spaces/bedroom.yaml` has that box with `kind: surface`, in one commit, and reloading shows it in the same place (± 1 mm)

### SC-012-08 Fallbacks
Given a room with spaces but no recon
Then  `#/3d/<room>` shows the boxes on a floor grid
Given a home with no spaces and no recon, but zone polygons
Then  `#/plan` shows the 2D heat map for the queried item

### SC-012-09 RoomPlan dry run proposes places
Given the fixture `roomplan-bedroom.json` (a real single-room export, with synthetic-home-like furniture: 1 bed, 1 storage, 1 table, 1 chair)
When  I POST it with `dry_run=true`
Then  the proposal has 1 room and 4 zones ("Bed 1", "Storage 1", "Table 1", "Chair 1"), 3 "Top" spots (bed, storage, table), and oriented boxes in z-up metres
And   nothing is committed

### SC-012-10 Apply is one commit
When  I apply the proposal, accepting everything and naming the room "Bedroom"
Then  one commit adds the room, 4 zones and 3 spots to `locations.yaml`, and the boxes to `spaces/bedroom.yaml`
And   a name that already exists returns 409 `name_conflict`, and nothing is written

### SC-012-11 Unknown RoomPlan encodings are rejected
Given a JSON file whose `transform` isn't in the pinned encoding
Then  the response is 422 `unsupported_roomplan_encoding`, with the path of the first bad field

### SC-012-12 Frame registration between RoomPlan and the splat
Given 4 correct point pairs, and separately 4 pairs with one 30 cm outlier
Then  the first gives `rms_m` ≤ 0.02, and the second returns 422 `rms_too_high`

### SC-012-13 AGPL trainer only as an external binary
Given `trainer = "opensplat"` and `allow_external` empty
Then  POST `/api/recon` returns 422 `trainer_license_not_allowed` (AGPL-3.0)
Given `allow_external = ["AGPL-3.0:opensplat"]` and `opensplat` on PATH
Then  it runs as a subprocess, the manifest records `license: AGPL-3.0` and `external: true`, and no OpenSplat source or binary is in the repo or the Python dependency tree

### SC-012-14 Splat files never reach git
Then  a pre-commit / CI check fails if any `*.ply`, `*.sog`, `*.spz`, `*.splat` or `*.ksplat` file outside `synthetic-home/` is tracked, in either the code repo or the world repo

### SC-012-15 Viewer performance budget
Given the synthetic bedroom SOG (≈ 1.2M Gaussians)
Then  the viewer's median frame time in headless Chrome on an M4 is ≤ 20 ms over a 10 s orbit (reported in `evals/viewer.md`; warn, don't fail, in CI)

### SC-012-16 Only one active recon per room
When  I activate a second recon for the bedroom
Then  the first becomes inactive in the same commit, and 011 uses the new one for later photos (old observations keep their recorded `frame`)

## Non-goals
- Dense MVS meshes, and NeRFs.
- Cloud GPU training by default. It's allowed only as a documented opt-in, and only ever with redacted frames.
- Building the iOS RoomPlan capture app.
- Editing or cleaning the splat itself (use SuperSplat, MIT, externally).
- Merging rooms into one multi-room splat.
- Feed-forward reconstruction (VGGT, MASt3R, MapAnything). They're licence-gated experiments only.

## Metrics (`make eval-recon` → `evals/recon.md`)
| Metric | Formula | Target (synthetic) |
|---|---|---|
| Registration rate | registered ÷ selected frames | ≥ 0.90 |
| Mean reprojection error | from COLMAP | ≤ 1.0 px |
| Scale error | \|measured − GT\| ÷ GT on 3 known distances | ≤ 2% |
| Holdout PSNR / SSIM | on every 8th frame, rendered by the trainer | report (PSNR ≥ 24 dB) |
| Size | SOG bytes | ≤ 30 MB |
| Wall time on M4 | frames → ready | report (≤ 45 min per room) |
| Box accuracy | 3D IoU of user- or import-proposed boxes vs GT furniture boxes | ≥ 0.6 (import) |
| Viewer frame time | median ms | ≤ 20 ms (M4) |

## Open questions
- [ ] Brush's exact CLI flags and export format: pin them after `brush --help` (the research couldn't verify them).
- [ ] Is 2 fps too dense for a slow walk? Tune it against the registration rate.
- [ ] ADR: splats vs point cloud vs mesh for the answer view (visual quality, file size, browser performance, how easy the box overlays are).
- [ ] Should spot boxes be auto-proposed from the splat (a plane fit on the furniture tops)? Stretch goal.
