# 043 plan: drag things on the plan, and see where they get lost

| Piece | Where |
|---|---|
| Every place on the plan says `things: [{id, name}]` | `backend/lastseen/plan.py` |
| Finds and misses per place, over a number of days | `backend/lastseen/lostmode.py` (`tally`, `lost_places`), `GET /api/plan/lost` |
| Eight invented searches in the sample home, so the layer has something to show | `backend/lastseen/seed.py` (`SEARCHES`) |
| Where a drop lands, the labels beside furniture, edge scrolling, counts and steps, pure + vitest | `web/src/lib/planMove.ts` |
| Move mode: labels, the held thing, the list that opens on a rest | `web/src/components/PlanSvg.tsx` |
| The no-drag dialog, the layer's controls, the layer in words | `web/src/components/PlanMove.tsx` |
| The two buttons, the drop, Undo | `web/src/pages/Map.tsx` |
| Playwright on desktop and phone, light and dark | `web/e2e/move.spec.ts` |

## Decisions
- **A drop writes an ordinary sighting.** No new verb: "where is it now?" already means this, and Undo already works.
- **Nothing on the page moves while a thing is held.** Its name and target sit over the plan instead of in the line above it:
  a line that grew or shrank would slide the plan under the finger, and the drop would land next door.
- **Over an open list only a dot follows the finger.** A label there would cover the row above the one you want.
- **Counts, not chances.** The layer says what happened, and the locator isn't touched ([HAND]).
- **Colour is never the only sign.** Each box carries its number, and the list below says the same in words.

## Deviations
- None.
