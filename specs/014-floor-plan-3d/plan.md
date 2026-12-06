# 014 plan: floor plan and 3D

## Components
| Piece | Where | Notes |
|---|---|---|
| Geometry parsing + validation | `backend/lastseen/plan.py` (`parse_geometry`, `inside`, `PlanMixin._validate_plan`) | Pure. Validation runs on the whole location set after applying the request |
| Proposed layout | `plan.py` (`layout_zones`, room row layout inside `PlanMixin.plan`) | Deterministic: same world gives the same proposal |
| Read model | `PlanMixin.plan(item)` | Heat = `World.likely()` summed over `ancestors()`; pins from the items' `last_seen`; the room `map` flags come from 015's files |
| Write | `PlanMixin.save_plan(places)` → `World._write_locations` | One transaction. Key order in YAML is unchanged; `geometry` is appended |
| API | `api.py` `GET/PUT /api/plan` | `PlanIn = {places: dict[str, dict \| None]}` |
| 2D | `web/src/components/PlanSvg.tsx` | viewBox in metres; pointer capture for drag; `getScreenCTM().inverse()` for metres |
| 3D | `web/src/components/House3D.tsx` | three.js, OrbitControls, CSS2DRenderer. Plan (x, y, z) → three (x, z, y). Lazy-loaded from `pages/Map.tsx` |

## Why boxes in `locations.yaml` (not a separate `plan.yaml`)
A place's geometry changes when its furniture moves, which is rare, and renaming never touches it. Keeping it on the location record means one file describes a place, `delete_location` needs no cleanup, and the rebuild path needs no change. The cost: a layout edit rewrites `locations.yaml`, but it's one commit either way.

## Coordinates
The home frame (x right, y down, z up) is left-handed. That's fine for boxes, but the 3D code converts to three.js's right-handed y-up frame at the edge: `(x, y, z) → (x, z, y)`. 015's camera maths does its rotations in the same right-handed helper frame and converts back only at the end.
