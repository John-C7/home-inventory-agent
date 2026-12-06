# 012 plan: 3D view

## Components
| Area | Change |
|---|---|
| `perception/lastseen_perception/recon/` | `capture.py` (ffmpeg pipe → ingest API), `select.py`, `sfm.py` (DISK/LightGlue → COLMAP DB via pycolmap; mapper), `marker.py` (cv2.aruco, triangulation, Sim3), `train.py` (a trainer adapter per `brush` / `msplat` / `opensplat` subprocess; stdout progress → job heartbeat), `compress.py` (a pinned `npx @playcanvas/splat-transform@<ver>`), `manifest.py` |
| `perception/.../roomplan.py` | Parser (pinned encoding), frame conversion, category → place mapping, proposal builder, Umeyama alignment |
| Backend | `/api/recon*` (file serving with Range and ETag), `/api/import/roomplan*`, `/api/spaces/*/align`, `world/recons.yaml`, the optional `polygon` on locations, and session kind `recon` (no detection and no coverage for these sessions) |
| `web/` | `#/3d/<room>` (three.js + `@sparkjsdev/spark`, pinned; `TransformControls`), `#/plan` (SVG heat map), a RoomPlan import wizard (upload → tick proposals → name rooms → apply) |
| `synthetic-home/` | Adds the walkthrough camera path, the ArUco texture on the floor, and GT furniture boxes. Commits a small demo SOG (≤ 10 MB) under `synthetic-home/demo/` |

## Trainer adapter contract
```python
class Trainer(Protocol):
    name: str; license: str; external: bool
    def version(self) -> str: ...
    def train(self, dataset_dir: Path, out_dir: Path, steps: int, holdout_every: int, on_progress: Callable[[float], None]) -> Path  # returns .ply
```
- **Brush:** confirm the flags with `brush --help` on the pinned release, and write them here. Until then, treat the flag names in the research notes as unverified.
- **OpenSplat:** `opensplat <dataset> -n <steps> -o <out.ply>` (verified flags). It's a subprocess only, and `licenses.allow_external` must contain `AGPL-3.0:opensplat`.
- Every adapter has to write COLMAP-format input: undistorted images named by blob sha, and `sparse/0`.

## Web viewer notes
- The Spark quick-start pins `three@0.180.0`. Pin the same three.js as Spark's peer dependency.
- Load the SOG with a relative URL. The 013 BFF cookie authorises it, and there's no token in JS.
- Expose `window.__lastseen3d = {boxes:[{location, highlighted, p, badge}], fps}` in dev and test builds only, for Playwright assertions (SC-012-06, 15).

## RoomPlan category list
Map the object categories that `CapturedRoom.Object.Category` documents (storage, refrigerator, stove, bed, sink, washerDryer, toilet, bathtub, oven, dishwasher, table, sofa, chair, fireplace, television, stairs). Unknown future categories → a zone "Object n", unticked.

## Risks
- **Splat training time on an M4 is unmeasured.** Start with 7k steps for iteration, and 30k for the final run.
- **ffmpeg licensing:** it's the user's install, invoked as a CLI. Document it; never bundle it.
- **Large files through the gateway:** range requests and a 30 MB SOG. Check the gateway timeouts.
- **RoomPlan JSON encoding uncertainty:** the fixture comes first (the parser task is blocked until a real export exists). This matters because the public repo can't contain a real home scan. Build the fixture from a scan of an empty or staged room, or hand-write one in the pinned encoding, and state which.
