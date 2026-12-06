# 001: Item catalogue and category taxonomy

**Repo:** lastseen   **Status:** done (iteration 1)   **Date:** 2026-09-30

## Why
Before anything can be found, it has to be *named and filed*. People describe things in several ways: by brand ("Steve Madden"), by kind ("watch"), by nickname ("my wrist thing"). The catalogue stores each tracked item with enough structure (brand, model, category, aliases, tags) that search and the locator can use it. The taxonomy gives items behaviour through categories: keys move often, passports rarely.

## User stories
- As a householder, I want to add the things I lose (watch, charger, keys) to a checklist with brand, model and a photo, so I can search for them in my own words later.
- As a householder, I want lastseen to suggest a category as I type a name, so filing takes no thought.
- As an organiser, I want categories in a tree (Accessories › Watches) with counts, so I can see what I own at a glance.

## Data model

### Category (`world/categories.yaml`, a list)
| Field | Type | Rules |
|---|---|---|
| `id` | slug | unique, `[a-z0-9-]+`, immutable |
| `name` | string | 1–60 chars |
| `parent` | slug \| null | must exist. No cycles. Max depth 3 |
| `icon` | string | one generic word (e.g. `watch`, `plug`), optional |
| `keywords` | string[] | lower-case words/phrases used by the category suggester |
| `stickiness_hours` | number \| null | how long an item typically stays put. Inherited from the nearest ancestor that sets it. Root default 48 |
| `search_recall` | number 0–1 \| null | chance a quick look at the right place finds it. Inherited. Default 0.85 |

The seeded default taxonomy covers: Electronics (Chargers & cables, Audio, Computing, Wearables), Accessories (Watches, Jewellery, Eyewear, Wallets & cards, Bags), Keys & access, Documents, Clothing, Personal care, Tools, Stationery, Kitchen & bottles, Sports, Other.

### Item (`world/items/<id>.yaml`)
| Field | Type | Rules |
|---|---|---|
| `id` | slug | from `name`. On collision add `-2`, `-3`… Immutable |
| `name` | string | 1–80 chars, required |
| `brand`, `model`, `color`, `notes` | string | optional |
| `category` | slug | must exist |
| `category_source` | `manual` \| `suggested` | how the category was chosen |
| `tags`, `aliases` | string[] | lower-cased, trimmed, de-duplicated |
| `importance` | `critical` \| `normal` | critical items are highlighted when stale |
| `photo` | sha256 \| null | cover photo blob (see 003) |
| `created_at` | ISO-8601 with offset | set by the server |
| `archived` | bool | archived items are hidden from lists and search |
| `last_seen` | object \| null | maintained by 003, never set by clients |

## API
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET | `/api/categories` | – | 200 tree `[{id,name,icon,keywords,stickiness_hours,search_recall,effective:{stickiness_hours,search_recall},item_count,children:[…]}]`. `item_count` includes descendants | |
| POST | `/api/categories` | `{name, parent?, icon?, keywords?, stickiness_hours?, search_recall?}` | 201 category (+`commit`) | 422 `invalid_parent`, `too_deep` |
| PATCH | `/api/categories/{id}` | any mutable field | 200 | 404, 422 `cycle` |
| DELETE | `/api/categories/{id}` | – | 204 | 409 `{"error":"category_not_empty","items":n,"children":m}` |
| POST | `/api/categories/suggest` | `{name, brand?, tags?}` | 200 `[{category, path, score, reason}]` top 3 | |
| GET | `/api/items` | query `category` (includes descendants), `location` (includes descendants), `stale_days`, `include_archived` | 200 list | |
| POST | `/api/items` | `{name, brand?, model?, category?, tags?, aliases?, color?, notes?, importance?}` | 201 item (+`commit`) | 422 |
| GET | `/api/items/{id}` | – | 200 item detail (003/005 fields) | 404 |
| PATCH | `/api/items/{id}` | mutable fields | 200 (+`commit`) | 404, 422 |
| DELETE | `/api/items/{id}` | – | 200 archived item (+`commit`) | 404 |

Error body shape (all specs): `{"error": "<code>", "detail": "<human sentence>", ...extra}`.

## Scenarios

### SC-001-01 Create an item with an explicit category
Given the default taxonomy
When  I POST `/api/items` `{"name":"Steve Madden watch","brand":"Steve Madden","category":"watches"}`
Then  the response is 201 with `id` = `steve-madden-watch` and `category_source` = `manual`
And   `world/items/steve-madden-watch.yaml` exists and is committed with message `item: add Steve Madden watch`

### SC-001-02 Category suggestion from the name
When  I POST `/api/categories/suggest` `{"name":"Steve Madden watch"}`
Then  the first suggestion is `watches` with path `Accessories › Watches`
And   for `{"name":"Anker 65W USB-C charger"}` the first suggestion is `chargers-cables`
And   for `{"name":"Apple Watch Series 9"}` the first suggestion is `wearables` (the longer keyword `apple watch` beats `watch`)

### SC-001-03 Creating without a category applies the suggestion
When  I POST an item with no `category` and name "Sony WH-1000XM5 headphones"
Then  its category is `audio` and `category_source` = `suggested`
And   if no suggestion scores ≥ 0.5 the category is `other`

### SC-001-04 Duplicate names get distinct ids
Given an item `usb-c-charger` exists
When  I create another item named "USB-C charger"
Then  its id is `usb-c-charger-2`
And   both appear under "possible duplicates" in the organise view (006)

### SC-001-05 Category tree with inclusive counts
Given 2 items in `watches` and 1 in `eyewear`
When  I GET `/api/categories`
Then  the `accessories` node has `item_count` 3 and `watches` has 2

### SC-001-06 A non-empty category can't be deleted
Given `watches` contains items
When  I DELETE `/api/categories/watches`
Then  the response is 409 with `error` = `category_not_empty`

### SC-001-07 Behaviour is inherited through the tree
Given `keys-access` sets `stickiness_hours` 12 and has a subcategory without its own value
When  I GET the categories
Then  the subcategory's `effective.stickiness_hours` is 12

### SC-001-08 Archiving keeps history
Given an item with several versions
When  I DELETE it
Then  it no longer appears in `/api/items` or `/api/search`
And   its versions are still returned by `/api/items/{id}/versions` (003)

### SC-001-09 Validation
When  I POST an item with an empty name, or with `category` = `nope`
Then  the response is 422 with `error` = `validation_error` or `unknown_category`

## Non-goals
- Multi-household or multi-user ownership (spec 013).
- Merging duplicate items, and CSV import (later iteration).
- ML-based category suggestion. Iteration 1 uses keyword scoring. Embeddings are a later option.
