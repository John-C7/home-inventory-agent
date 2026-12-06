# 011: Place recognition (L2) and camera pose + depth → 3D point → spot (L3)

**Repo:** lastseen   **Status:** draft   **Date:** 2026-09-30
**Depends on:** 007 (viewpoints, photo record), 009 (the placement hook, observations, jobs), 012 (reconstruction + metric scale, for L3 only)
**Research:** `docs/research-notes-perception.md` §6–8

## Why
At **L1** the capture UI asks "which viewpoint?", and placement uses masks drawn on one reference photo. That breaks in two ways:
- **Forgetting:** the user skips choosing a viewpoint, or picks the wrong one.
- **Drift:** they stand half a metre to the left, so the drawn masks no longer line up.

**L2** recognises the viewpoint automatically from the image (**visual place recognition**) and warps the masks onto the new photo with a feature-matched homography. **L3** goes further: it registers the photo to the room's 3D reconstruction (a 6-DoF pose), lifts each detection to a **3D point** using aligned monocular depth, and assigns it to the spot whose **3D box** contains it. Coverage becomes geometric: which spot boxes were actually in view and unoccluded.

The zone model never depends on L3. L3 is only a better way to fill `placement.location` and `coverage.v`.

## User stories
- As a householder, I want to just take photos and have lastseen work out where I was standing.
- As a householder, I want correct placement even when my photo is framed a little differently from the reference.
- As the learner, I want a pose pipeline built from permissively licensed parts (no SuperPoint), with pose error measured against held-out frames.

## L2: viewpoint recognition
| Step | Default |
|---|---|
| References | ≥ 3 reference photos per viewpoint (morning, evening, lamp on). Stored in `viewpoints.yaml` `reference_photos` |
| Descriptor | **MegaLoc** (MIT, 8448-d, L2-normalised). Baseline and fallback: DINOv2-B/14 GeM (p = 3) over the patch tokens, 768-d. Input: short side 322, multiple of 14 |
| Index | Brute-force cosine over all reference descriptors (≤ 200 vectors). Cached in `data/perception/vpr.db`, rebuilt by the `vpr_index` job when references change |
| Decision | `s(v) = max` similarity over v's references. v₁ is the best, v₂ the second-best *other* viewpoint. Accept v₁ if `s(v₁) ≥ τ_vpr` (0.55) and `s(v₁) − s(v₂) ≥ δ_vpr` (0.05). Otherwise the photo is `unresolved`, and the session page asks the user to pick one of the top 3 |
| Disagreement | If the user chose viewpoint u, but VPR accepts v₁ ≠ u with margin ≥ 0.15, keep u and add the warning `viewpoint_mismatch` (shown in the UI) |
| Mask transfer | **DISK + LightGlue** (Apache-2.0) matches between the photo and the masks' reference photo (≤ 2048 keypoints, long side 1600). Then `cv2.findHomography(…, cv2.USAC_MAGSAC, 4.0)` |
| Homography check | **Accept H** if inliers ≥ 50, inlier ratio ≥ 0.25, the determinant of H's top-left 2 × 2 is in [0.5, 2.0], and the image corners map to a convex quad. **Otherwise** use the unwarped masks and multiply that photo's coverage `c` by `l2.unaligned_penalty` (0.7) |
| Output | Photo placement `method: "mask+homography"`. Coverage `method: "vpr-l2"` |

A homography is exact only for planar scenes or pure rotation. That's acceptable for "same viewpoint ± 0.5 m", and it's the reason L3 exists.

## L3: pose, depth, 3D placement
**Inputs, from 012:**
- A COLMAP sparse model of the room in a **metric, gravity-aligned** world frame (the scale comes from an ArUco marker, 012).
- The per-image DISK features and 3D point ids of that model.
- **Spot boxes**, in the format below.

| Step | Default |
|---|---|
| Intrinsics | 011 extends the photo record (schema v2) with `intrinsics: {model: "SIMPLE_RADIAL", f_px, cx, cy, k: 0}`, derived **at ingest** from EXIF `FocalLengthIn35mmFilm` before stripping: `f_px = f35/36 · max(w, h)`. Without it, L3 is skipped and L2 is used |
| Retrieval | The top 10 database images of the room's model, by MegaLoc similarity |
| 2D–3D | LightGlue matches (query DISK ↔ each database image). Keep database keypoints that have a 3D point id |
| Pose | `pycolmap` absolute pose (P3P + LO-RANSAC, then refinement), max error 8 px. **Accept** if inliers ≥ 80 and inlier ratio ≥ 0.2. Output: `cam_from_world` (R, t) |
| Depth | **Depth Anything V2 Small** (Apache-2.0), relative disparity D(u). Align to metric using the inlier 3D points projected into the query (camera-frame depths d_k at pixels u_k): a robust fit (Huber, 3 IRLS iterations) of `1/d_k ≈ a·D(u_k) + b` with a > 0. Needs ≥ 30 points and a median relative residual ≤ 0.15. Otherwise depth fails, and so does L3 for that photo |
| Metric alternative | `l3.depth = "moge2"`: MoGe-2 ViT-S (MIT), metric output, still scale-checked against the SfM points |
| Lift | Mask M → erode 3 px → u = the median pixel of M (for `surface` spots, the bottom-centre as in 009). d = the median aligned depth over the eroded M. `X_cam = d·K⁻¹[u, 1]ᵀ`, `X_world = Rᵀ(X_cam − t)` |
| Assign | Ray-interval vote: sample 11 depths uniformly in `[d(1−σ), d(1+σ)]` (σ = 0.10). Each sample votes for the most specific box containing it. The box with the most votes wins (ties go to the smaller volume). With no votes, take the nearest box within 0.25 m of X, else `null`. `placement.method: "pose-l3"`, `point3d: X_world` |
| Coverage | For each location box B in the room: sample points `P_B` (a 5 × 5 grid on the top face for `surface` spots; the corners + centre for `volume`). `vis(B)` = the fraction of samples that project inside the image with positive depth **and** pass the depth test `d_sample ≤ d_map(u)·(1 + 0.1)`. Then `c(p, B) = vis(B)`, which replaces the declared `covers`. Coverage `method: "pose-l3"` |

### Spot boxes (`world/spaces/<room-id>.yaml`)
```yaml
room: bedroom
frame: recon-bedroom-2026-11-02         # 012 reconstruction id; metric, z up
boxes:
  - {location: bedroom-nightstand,     kind: volume,  center: [1.92, 0.40, 0.30], size: [0.45, 0.40, 0.60], yaw_deg: 90}
  - {location: bedroom-nightstand-top, kind: surface, center: [1.92, 0.40, 0.66], size: [0.45, 0.40, 0.12], yaw_deg: 90}
```
- `center` and `size` are in metres. `yaw_deg` is about +z.
- A surface box is a slab just above the surface. Boxes may nest. "Most specific" means the location deepest in 002's hierarchy, then the smallest volume.

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| POST | `/api/viewpoints/{id}/references` | `{"photo":"<sha>"}` | 201 (+commit), enqueues `vpr_index` | 404, 422 `not_wide` |
| DELETE | `/api/viewpoints/{id}/references/{sha}` | – | 204 (+commit) | 404 |
| POST | `/api/sessions/{id}/photos` | as 007, with `viewpoint=auto` allowed | 201 photo record with `viewpoint: null` and `localisation: "pending"` | as 007 |
| GET | `/api/photos/{sha}/localisation` | – | 200 below | 404 |
| PUT | `/api/photos/{sha}/viewpoint` | `{"viewpoint":"vp-bedroom-door"}` (resolves `unresolved`) | 200 (reprocesses the photo) | 404, 422 |
| GET/PUT | `/api/spaces/{room}` | the boxes yaml as JSON | 200 (+commit) | 422 `unknown_location`, `invalid_box` |

```json
{"photo":"ab12…","l2":{"status":"accepted","viewpoint":"vp-bedroom-door","score":0.71,"margin":0.18,
  "candidates":[{"viewpoint":"vp-bedroom-door","score":0.71},{"viewpoint":"vp-hall","score":0.53}],
  "homography":{"ok":true,"inliers":412,"ratio":0.46}},
 "l3":{"status":"accepted","recon":"recon-bedroom-2026-11-02","inliers":233,"ratio":0.31,
  "cam_from_world":{"qvec":[0.98,0.01,-0.19,0.02],"tvec":[-0.41,0.12,2.10]},
  "depth":{"model":"da2-small","a":0.83,"b":0.02,"points":187,"median_rel_residual":0.06}}}
```

## Config (`perception.toml`)
```toml
[localise]
level = "l2"                      # "l1" | "l2" | "l3" (l3 falls back to l2, then to l1)
[localise.l2]
descriptor = "megaloc"            # "megaloc" | "dinov2-gem"
tau = 0.55
delta = 0.05
mismatch_margin = 0.15
features = "disk"                 # "disk" | "sift" | "aliked" (CPU only: deform_conv2d has no MPS kernel) — superpoint needs licenses.allow
max_keypoints = 2048
min_inliers = 50
min_inlier_ratio = 0.25
unaligned_penalty = 0.7
[localise.l3]
retrieval_k = 10
min_inliers = 80
min_inlier_ratio = 0.2
depth = "da2-small"               # "da2-small" | "moge2"
min_depth_points = 30
max_depth_residual = 0.15
sigma = 0.10
nearest_box_m = 0.25
```

## Scenarios

### SC-011-01 Viewpoint recognised automatically
Given 6 viewpoints with 3 references each in the synthetic home
When  a photo taken 0.3 m and 10° away from `vp-bedroom-door` is uploaded with `viewpoint=auto`
Then  its localisation is `accepted` as `vp-bedroom-door` with margin ≥ 0.05, and its observations use that viewpoint's masks

### SC-011-02 Low confidence asks the user
Given a photo whose best two viewpoints score 0.61 and 0.59
Then  it's `unresolved`, the session page offers the top 3, and `PUT /api/photos/{sha}/viewpoint` reprocesses it

### SC-011-03 Mismatch warning
Given the user chose `vp-hall`, but VPR says `vp-kitchen` with margin 0.3
Then  `vp-hall` is kept and the photo carries the warning `viewpoint_mismatch`

### SC-011-04 Masks follow the camera
Given a photo shifted 0.3 m from the reference, with GT masks rendered for that pose
When  the masks are warped with the accepted homography
Then  the mean mask IoU vs GT is ≥ 0.75 (unwarped: reported for comparison)

### SC-011-05 A failed homography lowers coverage, not correctness
Given a photo with 20 inliers
Then  the unwarped masks are used, `homography.ok` is false, and that photo's coverage contributions have c × 0.7

### SC-011-06 Pose from a permissive pipeline
Given the synthetic bedroom reconstruction and a held-out rendered photo with known pose
Then  L3 is accepted with rotation error ≤ 2° and translation error ≤ 5 cm
And   no SuperPoint or SuperGlue code or weights are imported or downloaded (the model dir and imported modules are checked)

### SC-011-07 Depth is aligned to metric scale
Given the accepted pose and ≥ 30 inlier points
Then  the aligned depth's AbsRel against the GT depth over the mask pixels is ≤ 0.10

### SC-011-08 3D point lands in the right spot
Given the watch on `bedroom-nightstand-top` in that photo
Then  `placement.method` = `pose-l3`, `location` = `bedroom-nightstand-top`, and `point3d` is within 5 cm of the GT centre

### SC-011-09 Nested boxes prefer the specific one
Given the point is inside both `bedroom-nightstand` (volume) and `bedroom-nightstand-top` (surface)
Then  the location is `bedroom-nightstand-top`

### SC-011-10 Geometric coverage sees occlusion
Given a chair fully blocking the view of `bedroom-desk-top` from the camera
Then  `vis(bedroom-desk-top)` ≤ 0.1, even though the desk is inside the image frame

### SC-011-11 Graceful fallback chain
Given `level = "l3"` and a photo with no intrinsics, or with pose inliers < 80
Then  L2 is used (and, if L2 is unresolved, L1). The fallback reason is recorded in the localisation

### SC-011-12 Licence-gated alternatives
Given `features = "superpoint"` or `l3.depth` set to a CC BY-NC checkpoint, without the licence in `licenses.allow`
Then  the worker refuses to start, naming the model and its licence

### SC-011-13 Reference changes rebuild the index
When  I add a reference photo to a viewpoint
Then  exactly one `vpr_index` job runs, and the next localisation uses the new descriptor

### SC-011-14 Box validation
When  I PUT a box whose location is in another room, or with a non-positive size
Then  the response is 422 `unknown_location` or `invalid_box`

## Non-goals
- Localising video or real-time AR.
- Feed-forward reconstruction (VGGT, MASt3R, MapAnything) as the default. They're listed in the research notes as opt-in, licence-gated experiments only (MASt3R is CC BY-NC-SA; VGGT-1B is CC BY-NC).
- Estimating intrinsics without EXIF (autocalibration).
- Multi-room localisation across doorways (one model per room).

## Metrics (`make eval-localise` → `evals/localise.md`)
| Metric | Formula | Target |
|---|---|---|
| Viewpoint Recall@1 | photos whose accepted-or-top viewpoint = GT ÷ photos | ≥ 0.95 (the plan's P5) |
| Coverage of decisions | accepted ÷ photos (the rest are unresolved) | ≥ 0.90 |
| Precision of accepted | correct accepted ÷ accepted | ≥ 0.99 |
| Mask transfer IoU | mean IoU of warped vs GT masks | ≥ 0.75 |
| Pose recall | share with (rotation error ≤ 5°, translation error ≤ 10 cm); rotation error `= arccos((tr(R_gtᵀR) − 1)/2)` | ≥ 0.80 |
| Depth AbsRel | `mean(|d − d_gt| / d_gt)` over valid pixels after alignment | ≤ 0.10 |
| Placement accuracy by level | correct-location ÷ correct-item observations, for L1, L2 and L3 on the same photos | L3 ≥ L2 ≥ L1 |
| Coverage calibration | a logistic fit of "item detected" on v over the hide-and-seek placements: slope > 0, and the reliability of v | report |

GT comes from the synthetic home (poses, depth, masks). Real photos give only Recall@1 (the user labels the viewpoint) and placement accuracy (from reviews).

## Open questions
- [ ] Is MegaLoc worth its 8448-d cost over DINOv2 GeM for 6–10 viewpoints? (A measured ablation.)
- [ ] Should intrinsics come from a one-off per-phone calibration (a checkerboard) instead of EXIF?
- [ ] Should `vis(B)` weight the top-face samples by their projected area?
