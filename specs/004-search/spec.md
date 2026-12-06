# 004: Search ("steve madden watch" → where it is)

**Repo:** lastseen   **Status:** done (iteration 1)   **Date:** 2026-09-30

## Why
When something's missing you type what comes to mind: a brand, a nickname, a typo, a whole sentence. Search has to turn that into **one clear answer**: where the item is, when it was last seen, which version recorded it, and where it was before.

## Behaviour

### Query normalisation
1. Lower-case, strip accents (NFKD), replace punctuation with spaces.
2. Remove stop words: `where is my the a an did i leave put find lost have has at in on of it` (spec 030 adds
   `are was were do does`).
3. Tokens shorter than 2 characters are dropped unless they're digits.
4. If nothing is left, fall back to the raw tokens.

### Scoring (per item, households have < 5,000 items, so score every item in memory)
Each item is indexed as weighted token fields:

| Field | Weight |
|---|---|
| name | 3.0 |
| brand | 2.5 |
| aliases | 2.5 |
| model | 2.0 |
| category name + ancestor names (spec 030: 2.0, field `category`) | 1.5 |
| category keywords (spec 030: their own field, `keywords`) | 1.5 |
| tags | 1.5 |
| color | 1.0 |
| last-seen location names (spot, zone, room) | 0.8 |
| notes | 0.5 |

For each query token *q*, the match with field token *t* is:
- exact → 1.0
- *t* starts with *q* (and `len(q) ≥ 3`) → 0.9
- fuzzy: `rapidfuzz.fuzz.ratio(q, t) ≥ 80` → `ratio/100 × 0.85`
- otherwise → 0

`token_score(q) = max over fields (weight × match)`.
`score = Σ token_score / (3.0 × number of query tokens)`, clamped to [0, 1].
`coverage = matched tokens / query tokens`. An item is a result only if `coverage ≥ 0.5` and `score ≥ 0.25`.

Ties are broken by more recent `last_seen.at`, then name. At most 20 results.

**Since spec 030:** results under 0.6 × the top score are dropped, at most 8 by default, only the top result
has `previous`, and a place question ("things in the bag") answers with a `place` card first (SC-030-01, -02, -13).

### Result shape
```json
{
  "query": "Steve madden watch",
  "tokens": ["steve", "madden", "watch"],
  "results": [{
    "item": {"id":"steve-madden-watch","name":"Steve Madden watch","brand":"Steve Madden","category":"watches","category_path":["Accessories","Watches"]},
    "score": 0.97,
    "matched": ["name","brand","category"],
    "status": "seen",
    "location": {"id":"room-1-desk-top-shelf","phrase":"Top shelf of the desk, Room 1","path":["Home","Room 1","Desk","Top shelf"]},
    "last_seen": {"at":"2026-10-01T21:40:00+01:00","source":"manual","confidence":1.0},
    "version": {"commit":"<40 hex>","short":"a1b2c3d","blob":"<40 hex>"},
    "previous": [{"phrase":"Cabinet, Bathroom","from":"…","to":"…","commit":"…"}],
    "likely": [{"location":"room-1-desk-top-shelf","phrase":"…","p":0.81}],
    "answer": "Location: Top shelf of the desk, Room 1 · Last seen: Thu 1 Oct 2026, 21:40 · Version a1b2c3d"
  }],
  "suggestions": []
}
```
- `status` is `seen` or `never_seen`. For `never_seen` the answer is `Not seen yet: log where it is to start tracking it.`
- `version` is the latest version of `items/<id>.yaml` (003).
- `previous` and `likely` come from 003 and 005.
- If there are no results, `suggestions` holds up to 3 item names with the best `token_set_ratio` against the raw query.

## API
| Method | Path | Success |
|---|---|---|
| GET | `/api/search?q=<text>&limit=20` | 200 result shape above. Empty `q` → 200 with no results |

## Scenarios

### SC-004-01 Brand + kind finds the item and answers in one line
Given the sample home, where the Steve Madden watch was last seen on the top shelf of the desk in Room 1
When  I GET `/api/search?q=Steve madden watch`
Then  the first result is `steve-madden-watch`
And   its `answer` starts with `Location: Top shelf of the desk, Room 1 · Last seen: `
And   `version.commit` is the latest commit touching `items/steve-madden-watch.yaml`

### SC-004-02 Typos still work
When  I search `steve maddn wach`
Then  the first result is still the Steve Madden watch

### SC-004-03 Sentences work
When  I search `where is my passport`
Then  the first result is the passport

### SC-004-04 A category finds everything in it
When  I search `chargers`
Then  every result is in `chargers-cables` (or a subcategory), and they're ordered by score, then most recently seen

### SC-004-05 A place finds what's there
When  I search `desk`
Then  the answer has a place card for the Desk listing the things last seen under it (since spec 030, SC-030-01;
      before, the results were every thing under the Desk, matched by `"location"`)

### SC-004-06 No match suggests close names
When  I search `zzzz qqqq`
Then  `results` is empty and the response is 200

### SC-004-07 Previous places and likely-now are included
Given the watch was seen at the nightstand and the bathroom cabinet before the desk
Then  its result's `previous` lists the bathroom cabinet first, then the nightstand
And   `likely` probabilities sum to 1 (±0.001)

### SC-004-08 Aliases match
Given the watch has alias `wristwatch`
When  I search `my wristwatch`
Then  the watch is the first result with `"aliases"` in `matched`

### SC-004-09 Fast enough without an index
Given 2,000 generated items
When  I search a 3-word query
Then  scoring completes in under 150 ms on a laptop

## Non-goals
- Semantic or embedding search ("the shiny thing I wear") is a later iteration: sentence embeddings over the same fields, mixed in with RRF.
- Searching photo content (spec 009).
