# ADR-0022: Undoing a batch of places

**Status:** accepted   **Date:** 2026-12-26   **Spec:** 041

## Context
ADR-0013 takes back everyday changes by appending a retraction next to each log record. Places aren't in a log:
`locations.yaml` is one document, rewritten whole. Until now a plan change was undone by editing it back, which is fine
for one renamed shelf and not for a template that made a room, four pieces of furniture and eleven spots in one press.

## Options
1. **`git revert`.** Conflicts with any later edit to the same file, and CLAUDE.md rules it out.
2. **Mark places as archived.** Every read of places would have to skip them, for the sake of a mistake made a minute ago.
3. **A new commit that writes `locations.yaml` without the places that commit made.** Nothing is rewritten: the old
   commit and its places stay in history, and the undo names it with `Undoes:`.

## Decision
Option 3, for commits whose subject starts with `place: add`. What was made comes from comparing `locations.yaml` at the
commit and its parent, not from the message. It is refused (409 `location_in_use`) while a thing, a home, a routine, a
list, a loan or a newer place inside needs one of them: the same rule as deleting a place. A room box the commit saved
along the way is taken back only if nobody changed it and nothing drawn is left in the room. The one-day limit and
"an undo can't be undone" are ADR-0013's.

## Consequences
- Append-only at the level that matters: history only grows, and `rebuild()` needs nothing new.
- A place added by hand on the Places page can be undone from History too.
- Other plan changes (`plan:`, `place: move`, `place: rename`) are still undone by editing them back.

## Revisit when
Places get their own log, or the editor needs server-side undo for a saved layout.
