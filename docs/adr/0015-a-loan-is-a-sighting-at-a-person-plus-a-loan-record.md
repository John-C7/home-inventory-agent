# ADR-0015: A loan is a sighting at a person plus a loan record

**Status:** accepted · **Date:** 2026-10-03

## Context
Spec 034 adds lending and borrowing: "I lent the drill to Sam", "I borrowed Priya's tent". lastseen answers "where is
it?" from sightings (spec 003), and every reader (the answer card, Find, History, time travel, the plan, lost mode) is
built on `last_seen`. A loan also has facts a sighting can't hold: who, which way, when it's due and where the thing
came from, so that **Got it back** knows where to put it. The world repo is append-only for logs (ADR-0002, ADR-0006),
and Undo retracts records (ADR-0013).

## Options
1. **A loan field on the item** (`lent_to: sam`, `due: …`). One file, but no history of past loans except by reading
   old blobs, the item file changes on every loan and return, and Undo (which works on log records) can't take it back.
2. **A loan record only**, with the answer card reading the loan. Every reader that uses `last_seen` would have to learn
   about loans, and the drill would still "be" on the garage shelf for Find, the plan and lost mode.
3. **A sighting at a person plus a loan record.** A person is a place of kind `person` under Home ("With Sam"). Lending
   is one commit: the sighting at the person, the item file, the record `{id: "l_…", item, person, direction, at, due,
   from}` in `loans/YYYY/MM/DD.jsonl` and, for a new name, the person in `locations.yaml`. Getting it back is a second
   commit: a sighting where it goes and a close record `{id: "lc_…", closes: <loan id>}`.

## Decision
Option 3. A borrowed thing gets `owner: <person>` in its item file and a loan record with direction `in`; giving it back
is a sighting at the owner plus the close record. Whether a loan is open is derived: it is open while no live close
record names it. `service.likely()` answers `with_person` (p = 1.0 at the person) while the last sighting is at a person
and no check there came after it, so no decay towards habits: `locator.py` (the owner's) is unchanged, and the diff
that would teach it the same is a proposal in the spec's plan.

## Consequences
- Every existing reader is right at once: Find says "With Sam", History has the move, time travel shows where it was.
- Undo is ordinary: undoing `lent:` retracts the sighting and the loan; undoing `returned:` retracts the close record,
  so the loan is open again. Undoing a loan that was returned since is refused (`undo_return_first`). Undoing `borrowed:`
  also puts the item's `owner` back to what its file said before.
- A person is a place, so sightings, events, routines and lists must refuse one (`use_loans`): only a loan puts a thing
  with someone. Pickers leave people out. Deleting a person who has something of yours is refused.
- A sighting doesn't close a loan by itself: **Got it back** does, so Today's list is what you said, not a guess.
- People are display names you type. Names with an email address, a phone number or a link are refused; nothing else
  about a person is stored.
- `SCHEMA_VERSION` 7: the `loans` table, and items gain `home` and `owner`. Older databases rebuild once.

## Revisit when
- Two people share a home (spec 013): "lent to Sam" needs to say who lent it.
- An assistant or the phone (026) lends things: the preview → apply rule (ADR-0010) already covers it, but a reminder
  sent from the phone would need contact details, which this ADR rules out.
