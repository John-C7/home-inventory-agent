# Data model: built today

The main fields only. Everything here lives in the world repo and is copied to SQLite, except photos (files in `data/blobs`).

```mermaid
erDiagram
  CATEGORY ||--o{ CATEGORY : "contains"
  CATEGORY ||--o{ ITEM : "groups"
  PLACE ||--o{ PLACE : "contains"
  PLACE |o--o{ ITEM : "is home of"
  ITEM |o--o{ ITEM : "holds (a box)"
  ITEM ||--o{ SIGHTING : "seen in"
  PLACE ||--o{ SIGHTING : "at"
  ITEM ||--o{ CHECK : "not found in"
  PLACE ||--o{ CHECK : "at"
  ITEM ||--o{ USE : "used or worn"
  ITEM ||--o{ WASH : "washed"
  ITEM ||--o{ LOAN : "lent or borrowed"
  ITEM ||--o{ SEARCH : "looked for"
  EVENT }o--o{ ITEM : "moves"
  ROUTINE |o--o{ EVENT : "starts"
  COMMIT ||--o{ SIGHTING : "adds"
  COMMIT |o--o| COMMIT : "undoes"
  PHOTO |o--o{ ITEM : "shows"

  ITEM {
    string id
    string name
    string category
    string container "the box it is in"
    string home "where it lives"
    json last_seen "copy of the newest sighting"
    json purchase "price, serial, warranty, receipt"
    json wardrobe "size, seasons; cut-out picture"
    bool archived
  }
  PLACE {
    string id
    string kind "home, room, zone, spot, virtual, person"
    string parent
    json geometry "its box on the plan"
  }
  SIGHTING {
    string id
    string item
    string location
    time seen_at "when it happened"
    time recorded_at "when it was typed"
    string source
  }
  CHECK {
    string item
    string location
    time checked_at
    string session "a lost-mode search"
  }
  LOAN {
    string person
    string direction
    date due
    string closes "the loan this ends"
  }
  EVENT {
    string title
    time at
    json moves "item to place"
    string returns "the trip it ends"
  }
  COMMIT {
    string sha
    string kind
    string undoes
    string via "which assistant asked"
    string by_actor "who in the home"
  }
  PHOTO {
    string sha256 "also its file name"
  }
```

| Kept as | What | Why |
|---|---|---|
| One YAML file per thing | `items/<id>.yaml` | A thing's git log is its history |
| One YAML file per list | categories, places, outfits, lists, routines | Small, and read whole |
| Append-only logs, one file per day | sightings, checks, uses, laundry, events, searches, loans | Nothing is deleted: an undo adds a line that takes another back |
| Append-only, never undone | `ops`: the ids phones gave their changes | A change sent twice is saved once |
| SQLite only | the commit index | Built from the commit messages and changed files |

`last_seen` is stored twice on purpose: in the log as a fact, and in the item's file so its history reads well.
