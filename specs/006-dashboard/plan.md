# 006: Plan

## Components (`web/src`)
- `App.tsx`: hash router, context (refresh counter, toasts, places, categories, dialogs), `/` shortcut.
- `pages/`: `Find`, `Items`, `Places`, `Categories`, `Organise`, `History`, `ItemPage`.
- `components/`: `AnswerCard` (claim-tag card), `Dialogs` (log sighting, checked not there, add item), `DiffView`, `ui` (dialog, place picker, likely bars, inline add).
- `styles.css`: tokens for light and dark, plus layouts. Plex Sans + Plex Mono via @fontsource (offline).
- Backend read models: `/api/summary`, `/api/organise`.

## Risks
- No frontend tests yet. UI scenarios are tagged (manual).
- `window.prompt` for renaming places is a stopgap.
