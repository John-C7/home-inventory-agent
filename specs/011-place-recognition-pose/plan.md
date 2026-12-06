# 011 plan: place recognition and pose

## Modules (`perception/lastseen_perception/localise/`)
| Module | Responsibility |
|---|---|
| `vpr.py` | A `GlobalDescriptor` protocol. `MegaLoc` via `torch.hub.load("gmberton/MegaLoc", "get_trained_model")`, with the hub repo pinned to a commit and weights from HF `gberton/MegaLoc` at a pinned revision (both in `models.lock.toml`). `DinoGeM` via transformers |
| `index.py` | `vpr.db` (reference descriptors per model tuple), cosine search |
| `features.py` | DISK + LightGlue (`from lightglue import LightGlue, DISK` or `kornia.feature`). MPS: pruning is off by design; run fp32 |
| `homography.py` | Match → MAGSAC → validity checks → warp the polygons (`cv2.perspectiveTransform` on normalised → pixel coordinates) |
| `pose.py` | Retrieval → 2D–3D via database keypoint → point3D ids from the pycolmap `Reconstruction` → absolute pose → refinement. **Check the exact pycolmap 4.2 function names** (`pycolmap.estimate_and_refine_absolute_pose` in 3.x) against the installed version, and pin them |
| `depth.py` | DA V2 Small via `AutoModelForDepthEstimation`, `depth-anything/Depth-Anything-V2-Small-hf`. Robust affine fit in disparity space. The MoGe-2 adapter is optional |
| `lift.py` | Mask → pixel + depth → world point. Ray-interval vote over the boxes |
| `coverage3d.py` | Box sampling, projection, depth test → vis(B) |

## Pipeline integration
`process_photo` gains a `localise` stage **before** `detect`:
- **L2:** resolves the viewpoint and H. The 009 placement hook receives the warped polygons.
- **L3:** loads `recon/<room>/<id>/` (012 output: `sparse/`, `features.h5`, `db_descriptors.npy`), and places each observation after re-ID.
- **Coverage:** `finalize_session` sends per-photo `c(p, B)` values when L3 succeeded. The backend coverage code (007) accepts **supplied** `c` values in place of the declared `covers` for those photos, and sets `method` to the highest level used.

The photo record v2 (`intrinsics`) is a 007 change. Add it in 007's ingest code, behind a schema bump with a migration that reads v1 records as `intrinsics: null`.

## Why not hloc directly
- hloc is Apache-2.0, but its defaults are SuperPoint/SuperGlue (Magic Leap non-commercial), and it hard-codes `cuda` or `cpu`.
- We reuse the *design* (retrieval → matching → PnP) with about 300 lines over LightGlue and pycolmap, using permissive features only.
- ADR: "hloc-style localisation without SuperPoint".

## Test data
- The synthetic home renders: RGB, GT depth (EXR → npy), GT camera poses, GT masks per location, and a rendered "video" path for the reconstruction (012).
- CI runs a tiny version: one room, 40 frames, 10 query photos. CPU only, under 10 minutes.

## Risks
- **Textureless rooms** (white walls) give few DISK matches. Surface shots and furniture help. SIFT is a fallback option. ArUco markers can double as texture.
- **DA V2 relative output** is affine-invariant disparity. Fitting in depth space instead is a common bug, so a unit test uses a synthetic plane.
- **Lighting changes** between the reconstruction video (day) and evening photos hurt matching. Evening reference frames help.
