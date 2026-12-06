# 015 plan: photo map

## Components
| Piece | Where |
|---|---|
| Geometry: intrinsics, rays, vectorised RANSAC, Manhattan shift search, camera→plan rotation, lift, top-down, furniture blobs, IoU, point packing | `backend/lastseen/mapping.py` (pure numpy, no I/O) |
| Depth model protocol, ONNX runner, pinned download with checksum, status | `backend/lastseen/depth.py` |
| Scans (versioned), build (derived), caches, room map read model | `backend/lastseen/scans.py` (`ScanMixin` on `World`) |
| API routes | `api.py` `/api/map/*` |
| UI | `pages/Map.tsx` (From photos tab), `components/PlanSvg.tsx` (`mode="place"`), `components/House3D.tsx` (points) |
| Test scene | `backend/tests/synthetic_room.py`: ray-cast floor, wall and table; independent camera axes; `FakeDepth` |

## The build, step by step
1. For each placed photo, load or compute the depth prediction at 320 px. The cache key is `sha256(photo, model, pipeline)[:16]`.
2. Calibrate every photo. Collect the shifts of those with `shift_source: manhattan`.
3. Re-calibrate the "assumed" ones with the room's median shift, when there is one.
4. Lift, cap at 60k points per photo, concatenate, and cap at 250k per room with a fixed-seed sample.
5. Write `points.bin`, `topdown.png` and `map.json` (the summary, including a build key over photos, poses and model).
6. Match furniture blobs to drawn zones by IoU.

## Why the Manhattan search
Depth Anything's relative output is affine-invariant *inverse* depth. With depth = 1/(D/m + b), a plane n·X = −d has an inverse depth that's linear in the pixel ray. Adding a shift keeps it linear, so every candidate b turns planes into planes. Angles between planes aren't preserved, though. Indoor scenes are dominated by floor, walls and furniture faces at right angles, so the b with the smallest right-angle error is the right one. On the synthetic scene the error curve is a clean V with its minimum at the true shift. The test uses an independently built camera rotation, so a sign error in `camera_to_plan` can't cancel out.

## Performance
- On an M4, CPU only: depth takes ~0.3 s for a 518 × 686 input, and calibration ~0.15 s (33 coarse + 11 fine shifts × 3 vectorised RANSAC fits of 256 hypotheses over 6k points).
- A rebuild with cached depth takes ~0.2 s per photo.
