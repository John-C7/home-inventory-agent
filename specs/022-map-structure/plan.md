# 022 plan: map structure

| Piece | Where |
|---|---|
| Wall lines, straightening, merging, `near_walls`, `snap`, `depth_preview`, `camera`, `project_box` | `backend/lastseen/mapping.py` |
| Build: walls, per-photo snap + camera + preview, furniture without wall points; `snap_shot`, `shot_preview` | `backend/lastseen/scans.py` |
| HEIC via `sips` | `backend/lastseen/photos.py` (`is_heif`, `heif_to_jpeg`, `normalise_upload`) |
| UI | `PlanSvg` (`photoStyle`, walls, the `seen-tint` filter), `House3D` (wall lines), `Map.tsx` Photos tab (depth pair, snap) |

## Decisions
- **The snap is a proposal, never automatic.** The drawn room might be the wrong one, and the photo might be right. Showing "79 cm too far right, ±27 cm left over" lets you judge.
- **Straightened walls are for drawing; raw walls are for removing points.** In the test photo, straightening moved a wall's line up to 10 cm away from its points, and a strip of that wall came back as "furniture".
- **`sips` rather than pillow-heif.** pillow-heif's wheels bundle libheif and x265 (LGPL/GPL). `sips` ships with macOS, which is where this runs.
