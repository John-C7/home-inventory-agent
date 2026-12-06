# ADR-0013: Append-only retraction of sightings, checks, events and washes

**Status:** accepted · **Date:** 2026-10-01

## Context
Until iteration 5 only a use could be taken back: `DELETE /api/uses/{id}` appends
`{"id": "x_…", "retracts": "u_…"}` to the use's day file (spec 016). Every other everyday write (a sighting,
a pack, a check, an event or routine run, a wear, a wash) was final, so one mis-tap left a wrong place in the
locator's history for good (spec 028). The world repo exists to make history reversible, but undo has to keep
two rules: the logs are append-only (ADR-0002, ADR-0006), and the projection must rebuild from git alone.

## Options
1. **`git revert` the commit.** Exact, but it removes lines from the JSONL logs, so "append-only" stops being
   true, and a revert of an old commit conflicts as soon as a later commit touched the same day file or item file.
2. **Write the opposite fact** (a new sighting at the old place). It looks like an undo, but the mistaken sighting
   still counts for the locator, "Before" and the routine and laundry counts, and its time is wrong.
3. **Append a retraction record per record the commit added**, `{"id": "x_…", "retracts": "<id>", "item": …,
   "recorded_at": …}`, in the same day file as the original, rewrite each affected item file with the `last_seen`
   it has without the retracted sightings, and commit it all as one `undo <verb>: …` commit with an `Undoes: <sha>`
   trailer. Reads skip retracted ids.

## Decision
Option 3, the use pattern generalised to sightings, checks, uses, washes and events. One undo is one commit,
and nothing ever leaves the logs. A retraction lives next to the record it retracts, so `git log -p` of a day
file shows the mistake and its retraction together. The projection keeps a `retractions` table (rebuilt from
every record with a `retracts` key) and every read of sightings, checks, washes and events excludes retracted
ids. Undo is allowed for 24 hours, only for those kinds, once, never for an undo, and for an event only after
its way back (if any) is undone. Catalogue and plan changes are undone by editing them back.

## Consequences
- The item file after an undo equals what it would have been without the mistake, so answers, "Before" and the
  locator agree with the files in git.
- `SCHEMA_VERSION` 4: the `retractions` table and a `commits.undoes` column. Older databases rebuild once.
- An undone event no longer counts as a routine run, a way back, or for "you usually do this now".
- History shows an undone change struck through, with a link to the undo; `git log --grep "Undoes: <sha>"`
  finds the undo of a commit.
- An undo can't be undone; you make the change again instead. That keeps "undone by" a single commit.

## Revisit when
- Catalogue edits need server-side undo (write the previous file back as an `undo item:` commit).
- Assistants or the phone (026) get undo: it is a write, so it goes through preview → apply (ADR-0010).
- Retractions become common enough that skipping them in SQL shows up in timings (add a `live` flag per row).

## Since then (iteration 5)
- **Lost mode (033, ADR-0014):** a `found:` or `searched:` commit adds a `searches/` record; undoing it retracts that
  record with the sighting or checks, so the learnt search times forget it too.
- **Loans (034, ADR-0015):** a loan's close record (`lc_…`, `closes: <loan id>`) is retracted like any other record,
  which reopens the loan. Undoing a loan that has been returned since is refused until the return is undone
  (`undo_return_first`).
- **Adds (029, 035):** an `item: add` commit, of one thing or a bulk batch, can be undone for a day: the undo archives
  what it created, retracts its sightings and takes back the names and tags it merged into existing things
  (`UndoMixin._undo_add`). Other catalogue edits still aren't undone on the server (028 T9).
- `worldrepo.LOG_DIRS` lists every log an undo reads and `rebuild()` replays; a new log dir must be added there.
