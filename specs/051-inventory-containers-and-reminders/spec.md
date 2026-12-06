# 051: Home inventory containers, stock, warranties, and check-up reminders

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-05
**Depends on:** 001 (catalogue), 003 (sightings & git history), 028 (undo), 034 (homes & loans)
**Decisions:** ADR-0021

## Why
Home inventory requires knowing not just which room or shelf something is on, but which box, pouch, or bin holds it, how many spares remain, when its warranty expires, and when critical or seasonal gear is due for a check-up or reorganisation.

## What you get
- **Containers (`is_container`, `container`):** Mark any item (toolbox, storage bin, travel pouch) as a container, put items inside it (`POST /api/containers/{id}/items` or `PATCH /api/items/{id}`), and move the container to move all its contents in one atomic git commit (undoable as one commit). Cycle guards and non-empty archive guards prevent invalid states.
- **Stock & condition (`inventory`):** Track `quantity`, `min_quantity`, `unit`, `condition`, and `check_every_days` on any item, with quick `+`/`-` adjustments via `POST /api/items/{id}/stock`.
- **Serials & warranties (`purchase`):** Optional `serial`, `warranty_until`, and `retailer` fields on items, omitted from YAML when unset.
- **Proactive reminders (`GET /api/reminders`):** Prioritised queue combining overdue loans, low-stock consumables, check-ups due (`check_every_days` or stale critical items), out-of-place items away from their home, and expiring warranties (next 30 days).

## Scenarios

### SC-051-01 Creating a container and packing items into it places them at the container's location
Given a container item placed in a room/spot
When  items are packed into it via `POST /api/containers/{id}/items`
Then  one `packed into:` commit is written, each item carries `container` pointing to the container, and its `last_seen` matches the container's location

### SC-051-02 Moving a container moves its nested contents in one undoable commit
Given a container holding nested items (including nested sub-containers)
When  the container is moved to a new location
Then  one commit writes sightings for the container and all nested contents at the new location
And   undoing that commit restores both the container and its contents to their prior locations

### SC-051-03 Container cycle guards and non-empty guards reject invalid mutations
Given containers A and B where B is inside A
When  putting A inside B, putting A inside itself, or archiving non-empty A is attempted
Then  cycle attempts fail with 422 and non-empty archive/unmark attempts fail with 409

### SC-051-04 Stock quantity and adjustments persist through git and rebuild
Given an item with `inventory: {quantity: 4, min_quantity: 2, unit: "pcs"}`
When  `POST /api/items/{id}/stock` adjusts `delta: -2`
Then  a catalogue commit updates `quantity` to 2 and `rebuild()` preserves it

### SC-051-05 Serial, warranty, and retailer metadata round-trip without altering plain items
Given one item with `purchase: {serial: "SN-42", warranty_until: "2027-01-15", retailer: "Acme"}` and another without
Then  the first preserves those fields while the second's YAML omits them

### SC-051-06 Reminders surface overdue loans, low stock, check-ups due, out-of-place items, and expiring warranties
Given items triggering each reminder category
When  `GET /api/reminders` is requested
Then  all matching reminders appear sorted by urgency with actionable kinds and counts

### SC-051-07 Rebuild equals snapshot with containers, inventory stock, and warranty metadata
Given a world containing nested containers, stock counts, check-up intervals, and warranties
When  `rebuild()` runs
Then  `Store.snapshot()` before and after `rebuild()` are identical
