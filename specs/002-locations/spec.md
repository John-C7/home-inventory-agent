# 002: Location hierarchy (home → room → zone → spot)

**Repo:** lastseen   **Status:** done (iteration 1)   **Date:** 2026-09-30

## Why
"Where" answers are semantic: *Top shelf of the desk, Room 1*, not coordinates. A strict four-level hierarchy keeps answers readable, lets a zone check cover its spots (005), and maps directly onto a future floor plan or 3D view (012). Virtual places (bag, car, office) catch items the cameras never see. Without them, the locator would force every item into a visible place and be confidently wrong.

## Data model (`world/locations.yaml`, a list)
| Field | Type | Rules |
|---|---|---|
| `id` | slug | from the parent id + name (e.g. `room-1-desk-top-shelf`), immutable after creation |
| `name` | string | 1–60 chars |
| `kind` | `home` \| `room` \| `zone` \| `spot` \| `virtual` | |
| `parent` | slug \| null | `home` has none. `room`→`home`, `zone`→`room`, `spot`→`zone`, `virtual`→`home` |
| `phrase` | string \| null | optional override for the spoken form (e.g. `In your bag`) |
| `search_cost_s` | int \| null | seconds to check this place. Inherited. Default 20 |
| `notes` | string | optional |

Exactly one `home` exists (`id` = `home`). It's created on first start with the name "Home".

### Phrase rules (the answer's wording)
| Location | Phrase |
|---|---|
| spot "Top shelf" in zone "Desk" in room "Room 1" | `Top shelf of the desk, Room 1` |
| zone "Nightstand" in room "Bedroom" | `Nightstand, Bedroom` |
| room "Kitchen" | `Kitchen` |
| virtual "Bag" with `phrase` "In your bag" | `In your bag` |
| virtual "Office" without `phrase` | `Office (away)` |

The zone name is lower-cased after "of the" unless it contains an upper-case letter after its first character (so "TV unit" stays "TV unit"). `path` is always `["Home","Room 1","Desk","Top shelf"]`.

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET | `/api/locations` | – | 200 tree `[{id,name,kind,phrase,path,search_cost_s,effective_search_cost_s,item_count,children}]`. `item_count` = items whose last-seen location is this node or below | |
| POST | `/api/locations` | `{name, kind, parent, phrase?, search_cost_s?, notes?}` | 201 (+`commit`) | 422 `invalid_parent` |
| PATCH | `/api/locations/{id}` | `name`, `phrase`, `search_cost_s`, `notes` | 200 (+`commit`) | 404 |
| DELETE | `/api/locations/{id}` | – | 204 | 409 `{"error":"location_in_use","items":n,"children":m}` |

## Scenarios

### SC-002-01 Build a room down to a spot
When  I create room "Room 1", zone "Desk" under it, and spot "Top shelf" under the zone
Then  the spot's id is `room-1-desk-top-shelf`
And   its phrase is `Top shelf of the desk, Room 1` and its path is `["Home","Room 1","Desk","Top shelf"]`

### SC-002-02 The kind hierarchy is enforced
When  I create a spot whose parent is a room, or a zone whose parent is a spot
Then  the response is 422 with `error` = `invalid_parent`

### SC-002-03 Renaming keeps the id and updates answers
Given the watch was last seen at `room-1-desk-top-shelf`
When  I rename "Room 1" to "Study"
Then  the id is unchanged and the watch's answer phrase becomes `Top shelf of the desk, Study`
And   `world/locations.yaml` is committed with message `place: rename Room 1 → Study`

### SC-002-04 Places in use can't be deleted
Given an item whose last-seen location is under "Desk"
When  I DELETE the Desk zone
Then  the response is 409 with `error` = `location_in_use`

### SC-002-05 Tree counts include descendants
Given 2 items last seen on spots under "Desk" and 1 on the "Nightstand" zone, both in "Room 1"
When  I GET `/api/locations`
Then  "Desk" shows 2, "Room 1" shows 3, and Home shows the total

### SC-002-06 Virtual places read naturally
Given a virtual location "Bag" with phrase "In your bag"
Then  an item last seen there is answered as `In your bag`

### SC-002-07 Search cost is inherited
Given zone "Wardrobe" has `search_cost_s` 60 and its spot "Top shelf" sets none
Then  the spot's `effective_search_cost_s` is 60

## Non-goals
- Geometry (polygons, floor plan coordinates): spec 012 adds optional geometry to zones.
- Moving a subtree to a new parent (later iteration).
