# 018: Checklists ("Leaving the house", "Travel") that pack into a place

**Repo:** lastseen   **Status:** done (iteration 2). Scenarios tagged *(manual)* were checked by hand   **Date:** 2026-10-01
**Depends on:** 002 (places), 003 (sightings), 005 (locator)

## Why
Most "where's my…" moments happen at the door. A checklist that knows where each thing is right now ("House keys: key bowl, 30 h ago") turns packing into a walk-through. Ticking records where things went, so tomorrow's answers stay truthful.

Recurring bills and memberships are **not** here. They're documents, and live in docpilot (specs 010 and 011, the commitments tracker).

## Model
- `lists.yaml` holds `{id, name, items (≤ 60), target (a place, never "home"), notes, created_at}`.
- A row is `at_target` when the item's last-seen place is the target or inside it.
- **Packing** takes the ticked rows, or (with `?all=1`, since spec 032) every row not at the target. It records **one bulk sighting** (003) at the target with source `placed`, and the commit message `packed: Travel (5 items) → Bag`.

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET/POST | `/api/lists` | `{name, items?, target?, notes?}` | 200 views / 201 (`list: add Leaving the house (3 items)`) | 404 place, 422 `too_vague` / validation |
| GET/PATCH/DELETE | `/api/lists/{id}` | | view `{…, rows:[{item, last_seen, at_target, likely[:3], importance}], target_view, ready, total}` / 200 / 204 | 404 |
| POST | `/api/lists/{id}/pack` | `{items}`, or `?all=1` (spec 032) | 201 `{count, commit, list}` | 409 `nothing_to_pack` / `no_target` |

## Scenarios

### SC-018-01 Creating a list is a commit
Then  one commit "list: add Leaving the house (3 items)". A target of "home" is 422 `too_vague`, and unknown items are rejected

### SC-018-02 Rows show where things are now
Then  the wallet (last seen in the bag) is at the target, the keys show their shelf, the AirPods (never placed) have no last_seen, and ready/total is 1/3

### SC-018-03 Packing is one bulk sighting
When  I pack
Then  2 items (not the wallet, already there) are placed in one commit "packed: Leaving the house (2 items) → Bag", ready becomes 3, and the keys' last seen is the bag
And   the API packs just the passport from Travel (201), and 404s an unknown list

### SC-018-04 Nothing to pack, and no target
Then  packing twice is 409 `nothing_to_pack`, and a list without a target is 409 `no_target`

### SC-018-05 Edit, delete and archived items
Then  archived items are hidden from rows, deleting removes the list, and rebuild equivalence holds

### SC-018-06 Lists page (manual)
Each list has a progress bar and rows showing where each thing is, including the locator's guess when it differs. You can tick rows and use "Pack 2 ticked" or "Pack all 3", add an item from the dropdown, and delete a list after confirming. It works at 375 px.

## Non-goals
- Scheduled lists ("every Monday"), and sharing lists between household members (013).
