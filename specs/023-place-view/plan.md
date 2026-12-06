# 023 plan: place view

| Piece | Where |
|---|---|
| The view, spot order, photo outlines, room photos, top-down | `backend/lastseen/placeview.py` (`PlaceViewMixin`) |
| `places_any` filter (a place and everything inside it) | `store.py` `commits`, `history.py` |
| Projection of a box into a photo | `mapping.project_box` (uses the per-photo `camera` from 022) |
| UI | `components/PlaceView.tsx`, `pages/PlacePage.tsx`, the drawer in `pages/Map.tsx`, a raycast pick in `House3D.tsx`, links in `AnswerCard` and `Places` |

## Decisions
- **The outline ignores occlusion.** A box behind the sofa is still outlined. The photo's depth could hide occluded parts, but a plain outline is easier to read and rarely wrong at furniture scale.
- **Actions reuse sightings and checks.** "Not here" is a check (005), so the locator moves its guess. Nothing new is stored.
