# ADR-0021: Materialised sightings for containers + optional inventory metadata on items

**Status:** accepted   **Date:** 2026-12-05

## Context
Users managing a home inventory store items inside boxes, toolboxes, bins, and travel pouches ("Passport inside Travel pouch", "AA batteries inside Hardware bin"), track consumable quantities and check-up intervals, and keep serial numbers and warranty dates. `lastseen` must support containers without breaking `rebuild() == snapshot()`, `UndoMixin` (append-only retractions), `locator.py` (`[HAND]`), or existing YAML files.

## Options
1. **Dynamic virtual parent locations only:** Replace `last_seen.location` with `container:<id>` and resolve recursively on read. Requires changing every query, `Store.items_last_seen_in`, `locator.py` (`[HAND]`), and `world_at()`.
2. **Container reference (`container: <item_id>`) + materialised sightings on container moves:** Each item stores optional `is_container: true` and `container: <container_item_id>` (omitted from YAML when `False`/`None`). Putting an item into a placed container or moving a container writes sightings for both the container and all non-loaned items inside it in **one git commit**.

## Decision
Option 2.
- Moving a container creates one commit with sightings for the container and every nested item inside it, so `Store.items_last_seen_in`, `PlaceView`, `world_at()`, `commit_log()`, and `UndoMixin.undo_commit()` work out of the box with zero changes to `locator.py`.
- Cycle checks walk `container` links up to depth 5 (`422` `cycle`), and archiving or unmarking a non-empty container is refused (`409` `container_not_empty`).
- Optional `inventory` (`quantity`, `min_quantity`, `unit`, `check_every_days`, `condition`) and optional `purchase` fields (`serial`, `warranty_until`, `retailer`) are omitted when empty so existing items keep identical YAML blobs.

## Consequences
- Moving a box of 10 items produces one commit with 10 sightings; undoing that commit retracts all 10 sightings and restores both the box and its contents.
- Any future probabilistic locator refinement (e.g. "contents follow container belief") stays documented as a `[HAND]` diff proposal for `locator.py`.

## Revisit when
A single household container routinely holds >200 items (`MAX_BULK` would need raising or batching).
