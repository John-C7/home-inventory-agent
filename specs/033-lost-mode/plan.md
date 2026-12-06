# 033 plan: lost mode

| Piece | Where |
|---|---|
| `LostModeMixin`: `lost_view`, `lost_stop`, `lost_end`, `search_cost_suggestions`; pure helpers `session_start`, `observed_costs`, `cost_suggestions`, `stops_words` | `backend/lastseen/lostmode.py` |
| `record_check(…, session=)`: the check record keeps the session (validated) | `backend/lastseen/service.py` |
| `searches` log: `LOG_DIRS`, `SAFE_PATH`, `WORLD_PATHS`; verbs `found` → move, `searched` → check (and their undos) | `backend/lastseen/worldrepo.py` |
| `searches` table, `add_search`, `searches()`, `search_for_session()`, `LOG_TABLES`, `snapshot()`; schema 6 | `backend/lastseen/store.py` |
| `organise()` gains `search_cost_suggestions` | `backend/lastseen/service.py` |
| `checked_not_at` on the plan's item (for the map's numbered stops) | `backend/lastseen/plan.py` |
| Undo: a body line for a search record, "Undone: the search for Passport" | `backend/lastseen/undo.py` |
| Diary: "You found Passport in your bag after 3 stops", "You looked for Passport in 4 places and stopped for now"; the search record in a commit's detail and as a retraction | `backend/lastseen/history.py` |
| Quick log: the search intent (`SEARCH_LEAD`), `navigate` | `backend/lastseen/quick.py` |
| `GET /api/lost/{item}`, `POST …/stop`, `POST …/end` (`StopIn`, `EndIn`) | `backend/lastseen/api.py` |
| Pure web helpers with vitest: next stop, timer words, toast words, search-time words, hint words | `web/src/lib/lost.ts` |
| The page: card, strip, timer, mini plan, places like it, somewhere else, another place, give up, found/stopped states | `web/src/pages/LostMode.tsx`, route in `web/src/App.tsx` |
| Numbered pins (`searchOrder`, `current`) | `web/src/components/PlanSvg.tsx` |
| Entry points: **Help me find it** (answer card, the thing's page), palette row, quick log `navigate`, the map's Where's… | `AnswerCard.tsx`, `ItemActions.tsx`, `lib/palette.ts`, `CommandPalette.tsx`, `QuickLog.tsx`, `pages/Map.tsx` |
| Organise: **Search times** | `web/src/pages/Organise.tsx` |
| Types | `web/src/types.ts` |
| Styles | `web/src/styles/pages.css` (lost mode block), `components.css` untouched |
| ADR | `docs/adr/0014-search-sessions-live-in-the-address-until-they-end.md` |

## Decisions
- **A search in progress isn't stored.** Its checks are ordinary checks with a `session` key, so the locator re-ranks with
  no new maths and an abandoned search leaves nothing half-written. The record is written once, when you find it or give
  up (ADR-0014).
- **The session's start is in its id** (`qs_20261002T081500_3fa2c1`), so the client sends only the session, and a reload
  continues the same search. The id must be in the past (5 minutes of clock slack, as everywhere).
- **A place ruled out in the last day counts as ruled out.** A "not there" from the answer card a minute before you open
  lost mode puts that place at the end too (030's `RULED_OUT_MS`), so lost mode never sends you back to it.
- **What a place took to search is the time from the previous stop (or the start) to its "not here".** That's the walk
  plus the look, which is what `search_cost_s` stands for. A find isn't a full search, so it doesn't count; neither do
  gaps over an hour (you stopped looking for a while). The suggestion is the mean, rounded to 5 s.
- **Suggestions compare with the effective search time** (inherited from the furniture when the spot has none), and
  **Update** writes the spot's own `search_cost_s`; its Undo writes back what the spot had (`null`: inherit again).
- **Hints keep their checks.** A trip destination you ruled out stays in `elsewhere_hints` with `checked_at`, so the
  screen can say "you ruled it out" instead of hiding where it went.
- **One thing at a time.** "lost my keys and wallet" looks for the first one.

## Deviations
Against the iteration-5 plan (plan-draft, slice 033):
- **No `started_at` in the request bodies.** The session id carries its start, so a client can't send a start that
  disagrees with it. A body that still sends `started_at` is accepted (the field is ignored).
- **Session ids are `qs_…`, record ids `q_…`.** The plan named the record `q_…` and left the session's form open; two
  prefixes keep a session id from ever being mistaken for a record that a retraction names.
- **The `searches` table also has `session`** (indexed), so "is this search finished?" is one query under the lock. That
  check also makes a double tap on **Found it here** or **Give up** write once (409 `search_ended`), and a second
  **Not here** on the same place is 409 `already_checked`.
- **Ruled-out-in-the-last-day places go last too**, not only this session's (see Decisions).
- **Hints are shown when nothing is left to try**, as well as at p(Somewhere else) ≥ 0.3, and they carry `checked_at`.
  The scenario's charger has the office in its order, so p(Somewhere else) only reaches 0.3 once the office is ruled out
  too; the hint stays, marked as ruled out.
- **A hint chip makes that place the one to look at**, instead of opening the log dialog: then **Found it here** and
  **Not here** on it are part of the search (the find closes it, the check is in its stops). Another place can be picked
  the same way ("Look somewhere else").
- **`similar` ("Places like it")** is new: the audit's "Search similar spots" follow-up. When every place in the order is
  ruled out, the card moves on to where your other things of that category are, instead of a dead end.
- **`/end` with no stops writes nothing** (200, `commit: null`): an empty search isn't worth a commit.
- **`stops`, `ended`, `status` and `started_at` are in the view**, so the strip, the finished states and the timer
  survive a reload.
- **The thing's page keeps Checked — not there** next to **Help me find it**; the answer card swaps it for **Help me find it**
  (one way to rule places out per card).
- **The map's Where's… is the existing `ItemPicker`** (a combobox over `/api/search`), not a new one, with a × to clear it.
- **`GET /api/plan?item=` gains `checked_not_at`** (read only), so the map's chips and pins leave out places ruled out in the
  last day, as the answer card does (`lib/lost.ts` `mapOrder`).
- **The order goes on past the locator's list**: after its places come the other places the thing was seen at, newest first
  (`why: "before"`). The locator leaves out places under 1% (`MIN_P`, the owner's), so a passport seen in a drawer an hour
  ago had a one-place list, and one **Not here** was a dead end although it was in the bag yesterday.
- **Places like it fall back to the room**: the umbrella is the only thing in "Other", so its places like it are the other
  places in the Hall (spots, not the furniture they're on). "Other" is never used as a kind of thing.
- **`Store.checks_for` is ordered by `rowid`**: two taps in the same second keep their order in a search's stops (no schema
  change).
- **The command palette's row test (SC-027-03) changed with the behaviour**: a "Help me find …" row now follows the things
  that match.
- **Hints in practice come from "nothing is left to try"**: with the sample's recall (0.85), ruling out every place the
  charger has been brings Somewhere else only to about 20%, so the 0.3 rule (kept, as planned) rarely fires there; the
  umbrella ("Other", lower recall) passes 0.5 after one check but has no trips to suggest.
- **New scenarios** beyond the plan: SC-033-10 (undo a find), -11 (refusals), -12 (diary), -13 (places like it), -14 (the
  page's words, vitest), and two manual ones (-15 the map, -16 Organise).

### QA walk (3 Oct, the sample home at 1280 and 375 px, light and dark)
- The lead line said "Last seen 20 h ago at In your bag" for a thing in a virtual place; it uses `placeWords` now ("in your bag", "at the key bowl of the entry table, Hall").
- "Places like it" said "Where your other other are." for an uncategorised thing (category Other), and claimed the places were where its kind of thing is when they were only near where it was last seen. The line now follows the reasons `_similar_places` gives: its kind (never "Other"), near where it was last seen, or both.
- The numbered pins sit on the furniture's top-right corner (where the counts go) instead of the middle of its top edge, which covered the name of a thin box ("Wardrobe 88%", "Entry table").

## Verification fixes (independent check after the build)
- `Store.snapshot()` compares the whole search record (stops and times, which the learnt search costs read) and each
  check's `session`, not only ids, so SC-033-08 proves a rebuild keeps them.
- SC-033-10 also undoes a search you gave up ("Undone: the search for Passport. It's open again."); that path had no test.
- Lost mode for a thing lastseen has never seen said "You've looked everywhere lastseen knows" before any look; it now
  says "lastseen has nowhere to suggest yet" and asks you to pick a place.
- The plan's numbered pins let taps through to the place under them (`.plan-pins { pointer-events: none }`), so tapping a
  pin on the plan picks that place, as tapping the furniture does.
- Not 033's, found by the full run after midnight: three SC-029-04/-06 tests in `test_fast_logging.py` relied on the
  sample's House keys sighting at 07:50 today, which the seed skips before 07:50, so "keys" matched Car key fob. They
  now log a House keys sighting a minute ago first (test-only; the seed is unchanged).

## Locator proposal (T8, [HAND], not applied)
`locator.py` is the owner's. A "not here" in lost mode comes after lastseen asked you to search that one place, so it is
likely a more careful look than a passing **Checked — not there**. Today every check costs a place the same
`search_recall` (0.85 in the sample), and after every place the charger has been is ruled out, Somewhere else is still only
about 20%. A per-check recall would let a guided search push it past the 30% where "Somewhere else?" opens:

```diff
 @dataclass(frozen=True)
 class Observation:
     location: str
     at: datetime
+    recall: float | None = None          # a check's own recall (a lost-mode look), else the category's
@@ def likely(
     for c in checks:
         if c.at <= last.at:
             continue
+        r = search_recall if c.recall is None else c.recall
         for z in places:
             if c.location in ancestors(z):
-                belief[z] *= 1 - search_recall
+                belief[z] *= 1 - r
```
The service would pass `recall=min(0.97, search_recall + 0.1)` for checks with a `session`. Nothing else changes.
