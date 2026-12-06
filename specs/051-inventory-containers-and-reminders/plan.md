# Plan 051: Inventory containers, stock, warranties, and reminders

## Decisions
- **ADR-0021:** Containers use `is_container` and `container` keys on `items/<id>.yaml` (in `OPTIONAL_ITEM_KEYS`) plus materialised sightings in `_write_sightings()` so `Store`, `UndoMixin`, `PlaceView`, and `world_at()` work uniformly without touching `locator.py`.
- **`locator.py` `[HAND]` proposal (not applied):** In a future owner rewrite of `locator.py`, items with a `container` could blend their container's belief distribution when `container` sightings are newer than the item's own direct sighting. Currently, materialised sightings keep `last_seen` and `locator.py` aligned automatically.

## Deviations
None.
