# ADR-0014: A lost-mode search lives in its checks until it ends

**Status:** accepted · **Date:** 2026-10-02

## Context
Lost mode (spec 033) walks you through a search: look here, not here, look there, found it. lastseen should
remember how a search went, so it can learn how long a place takes to search and say later "you found the passport
in the bag after 3 stops". But a search is a few minutes of tapping, and many are abandoned half way: you find the
thing yourself, or the phone locks. The world repo is the source of truth (ADR-0002), its logs are append-only and
every write is one commit (ADR-0006), so whatever a search stores has to survive a rebuild and an undo (ADR-0013).

## Options
1. **A session file, rewritten on every stop** (`searches/<id>.yaml`). Every tap rewrites a file, a stop and its
   check are two facts in two places, and an abandoned search leaves a file that says "in progress" for ever.
2. **A "search started" record, then one record per stop** in a new log. Nothing is lost, but a stop is then both a
   check and a stop record, an abandoned search still leaves a start behind, and undoing a stop means retracting two
   records that must agree.
3. **Nothing while it runs, one record when it ends.** Each **Not here** is the ordinary check record with a `session`
   key, so the locator re-ranks with no new maths and Undo works as for any check. **Found it here** and **Give up**
   write one record to `searches/YYYY/MM/DD.jsonl` with the stops in order (the live checks of the session, then the
   find). The session id is `qs_<start>_<hex>`, so it carries its own start and needs no record of its own.

## Decision
Option 3. A search in progress exists only in the address bar (`#/lost/passport?s=qs_…`) and in its checks. The record
is written in the same commit as the find (with the sighting and the item file) or as one `searched:` commit when you
give up. A search with no stops writes nothing.

## Consequences
- An abandoned search leaves only its checks, which is exactly what you learnt: those places were ruled out. It isn't
  counted when search times are learnt.
- Undoing the find retracts the sighting and the record together (ADR-0013), and the search is open again: the page
  carries on from its checks.
- A stop's time is its check's `checked_at`, so the time a place took to search is the gap between two checks of one
  session (or the start and the first). Organise suggests a new `search_cost_s` after 3 searches; nothing changes by
  itself.
- `SCHEMA_VERSION` 6: the `searches` table. Older databases rebuild once.
- The session id comes from the server or the client clock. A start more than 5 minutes in the future is refused, like
  every other time.

## Revisit when
- Searches happen on two devices at once for the same thing (the phone, 026): two sessions could rule out the same
  place twice. A shared "current search" per thing would need a stored session.
- The locator (the owner's, spec 010) wants a stronger penalty for a check made during a guided search than for a
  passing "not there": the `session` key is already on the check.
