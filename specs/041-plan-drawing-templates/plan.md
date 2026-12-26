# 041 plan: draw your home, and start from templates

| Piece | Where |
|---|---|
| `add_places(label, rows)`: boxes checked, names numbered, a suggested parent room's box saved, one commit | `backend/lastseen/plan.py` (`PlanMixin`); rows checked by `service._place_rows`, shared with `create_places` |
| `POST /api/plan/places` | `api.py` (`PlanPlacesIn`) |
| Undo of `place: add`: what was made is the difference between `locations.yaml` at the commit and its parent; refused while in use | `undo.py` (`is_place_add`, `_undo_places`), ADR-0022; `"undo place"` in `KIND_BY_VERB` |
| Diary: "You added Study desk with 3 spots to the plan", "You undid: added …" | `history.py` (`describe`) |
| Snapping, rubber band, which room, free wall, pure + vitest | `web/src/lib/planDraw.ts` |
| Furniture, rooms and homes, and the rows they become, pure + vitest | `web/src/lib/planTemplates.ts` |
| Draw mode: a third `mode` of the plan, a band with a size badge and snap lines | `web/src/components/PlanSvg.tsx` |
| Name dialog, template picker | `web/src/components/PlanAdd.tsx` |
| Add to plan bar | `web/src/pages/Map.tsx` |
| Playwright on desktop and phone, screenshots in light and dark; CI | `web/e2e/plan.spec.ts`, `web/e2e/helpers.ts`, `web/playwright.config.ts`, `.github/workflows/ci.yml` |

## Decisions
- **Drawing saves straight away; Edit layout still collects changes.** A new place needs an id before anything can be put
  in it, and one press of Undo takes it back, so there's nothing to gain from a draft.
- **A room snaps only to rooms you drew.** A suggested (dashed) room is laid out below the drawn ones, so it moves as soon
  as you draw another. Furniture snaps to any room's walls: the room's box is saved with it (B-19).
- **A second desk is "Desk 2".** Get started reuses a place of the same name because it can be run twice; drawing can't be.
- **Templates are plain data in the browser.** The server takes any batch of boxes, so a new template needs no backend
  change, and the same checks apply to a drawing and a template.
- **Homes are offered only on an empty plan.** Beside rooms you already have they'd be five things to delete.

## Deviations
- The older draft (PROMPTS.md §15) also polishes "From photos"; 048 retired the photo map, so that part is gone.
