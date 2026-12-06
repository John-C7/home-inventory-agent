# 021 plan: events

| Piece | Where |
|---|---|
| Events, routines, the way back, photo drafts, suggestions | `backend/lastseen/events.py` (`EventsMixin`) |
| One commit for the event file + sightings + item files | `service.py` `_write_sightings(…, event=, extra=)` |
| `events` table, `routines` list | `store.py` |
| Typed events | `quick.py` (`_quick_event`, `_match_routine`) |
| Sample: Gym and Tennis club places, tennis gear, 3 routines, 5 past runs with ways back | `seed.py` |
| UI | `pages/Events.tsx`, routine row on `pages/Today.tsx`, `components/QuickLog.tsx` |

## Decisions
See ADR-0007. In short:
- **Events reuse sightings** rather than replacing them, so the locator, search, history and item versions work unchanged.
- **The way back keys on `last_seen.event`**, not on location equality. An item moved and then moved back by hand isn't "still there from the event".
