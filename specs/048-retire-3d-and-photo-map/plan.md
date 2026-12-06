# 048 plan: retire the 3D view and the photo map

| Piece | Where |
|---|---|
| Deleted: `depth.py`, `mapping.py`, `scans.py`; `tests/test_mapping.py`, `test_map_quality.py`, `test_map_structure.py`, `synthetic_room.py`; `web/src/components/House3D.tsx`; three.js | |
| `plan.py`: no shots or map info on rooms, no pose carrying, no map refresh; `save_plan` answers `changed`, `commit`, `warnings` | `backend/lastseen/plan.py` |
| `placeview.py`: no photos or top-down | `backend/lastseen/placeview.py` |
| `service.py`: `rebuild()` ignores `scans/`, `_mutate_list` writes only the list, `location_uses` without photos | `backend/lastseen/service.py` |
| `store.py`: no `scans` table, schema 8 | `backend/lastseen/store.py` |
| `api.py` / `cli.py`: no `/api/map/*`, no `models` | |
| `backup.py`: still includes photos named by older `scans/` files | |
| Map page: the plan only; `PlanSvg` without `place` mode, photo layers or cameras; place view without photos; types and styles | `web/src/pages/Map.tsx`, `components/PlanSvg.tsx`, `components/PlaceView.tsx`, `types.ts`, `styles/pages.css` |
| `scripts/check-scenarios.sh` skips headings tagged `(retired)`, and specs whose status is retired | |
| Tests | `backend/tests/test_retired_photo_map.py` |
| ADR | `docs/adr/0018-retire-the-3d-view-and-the-photo-map.md` |

## Deviations
- `numpy` stays: `search.py` uses it.
