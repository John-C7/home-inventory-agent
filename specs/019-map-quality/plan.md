# 019 plan: map quality

| Piece | Where |
|---|---|
| Edge filter, per-photo `View`, straightening, backwards floor + splatted objects, voxel thinning, room clip | `backend/lastseen/mapping.py` (`depth_edges`, `project`, `straighten`, `topdown`, `thin`, `in_room`) |
| Build: views, straightened heading, the outside warning, the box in the build key | `backend/lastseen/scans.py` (`build_map`) |
| A room move carries its photo poses, then maps rebuild | `backend/lastseen/plan.py` (`save_plan`, `_refresh_maps`) |
| Ground truth for tests | `tests/synthetic_room.py` (`blurred`, `distance_to_scene`, `floor_visibility`) |
| UI | `components/House3D.tsx` (cut, focus, photo markers, lower slab), `components/PlanSvg.tsx` (opacity, scale bar, sizes), `pages/Map.tsx` |

## Decisions
- **Backwards for the floor, forwards for things.** The floor is a known plane (z = 0 by construction), so the exact inverse mapping is cheap and dense. Things on the floor have unknown heights, so they're splatted forwards, each point over the footprint of its pixel (range/f, stretched by 1/sin of the depression angle on horizontal tops).
- **The depth is still resized smoothly.** NEAREST resizing was tried first, to avoid inventing mixed depths. It made things worse: the network's output has pixel-level noise, which flipped the calibration (tilt −12.5° instead of 7.3°) and flagged 24% of pixels as edges. The smoothing resize plus the explicit edge filter gives 1.4% edges and the right tilt.
- **Straightening is derived, not saved.** It's re-computed on every build and reported per photo; git keeps what you placed.
- **`PIPELINE_VERSION` is 2**, so every cached depth file is recomputed once.
