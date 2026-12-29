# 060: Send it twice, save it once, and "what changed since?"

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-29
**Depends on:** 055 (the save gate), 059 (a key per device)
**Decisions:** ADR-0032. Change 6 of the [design note](../../diagrams/design-note.md#the-changes-in-order), the last one a phone app needs

## Why
A phone isn't always near the computer. It has to keep a change until it can send it, and sometimes the change arrives but the answer
gets lost. Sending it again logged it twice. And a phone that was away for a day could only fetch everything again.

## What you get
Nothing to see yet. A phone app can now:
- **give each change its own id** in `X-Lastseen-Op`. However often it's sent, it's saved once, and the later answers say
  `already_saved` with the first one's commit;
- **ask what changed since the commit it has,** `GET /api/changes?since=<commit>`, and get only that, undos and archived things included;
- **edit an old copy safely:** `PATCH /api/items/{id}` with `was`, what the edited fields held in that copy. If someone changed the same field since,
  nothing is saved, and the answer holds both versions;
- **say when it happened,** for every change it can keep for later. A field that lastseen doesn't know is refused, so a time can't be ignored;
- **rely on a published description,** [`docs/api/phone-v1.json`](../../docs/api/phone-v1.json), which a test keeps true.

Also: "keys and wallet not in the bag" is one change now, so one Undo takes all of it back. Before, Undo only took back the last thing.

## Scenarios

### SC-060-01 A change sent twice is saved once
Given a change with an id was saved
When  the same request arrives again
Then  nothing is saved, and the answer is 200 with `already_saved` and the commit it was saved in
And   this holds for everything a phone changes, and each of those is one commit

### SC-060-02 Nothing makes it forget
Given a change with an id
Then  copies sent at the same moment, or to two programs, are saved once
And   so is one sent again after SQLite was rebuilt, after the program died before it could answer, or after the history was squashed

### SC-060-03 The id belongs to one change
Then  a refused change, or one that changed nothing, doesn't use up its id, and an undone change isn't saved again by a retry
And   the same id with another change is 422 `op_reused`, so that change isn't lost without a word
And   ids don't show in history

### SC-060-04 What changed since
Given a phone with a copy of everything, made at some commit
When  things are moved, undone, added, archived and edited, and it asks what changed
Then  it gets those things as they are now and only the lists that changed, and its copy equals a fresh one
And   that's so while others save, from this program or another

### SC-060-05 When to start over
Given a commit lastseen doesn't know: never made here, or gone since a squash
Then  the answer is everything, with `full`
And   it never holds what a thing cost, its serial number or its receipt

### SC-060-06 Two people edit one thing
Given an edit made on an older copy
When  someone else changed the same field since
Then  it's 409 `changed_since` with both versions, and nothing is saved
But   edits to different fields are both kept, two edits waiting on one phone follow each other, and of two sightings the one that
      happened last is where the thing is, however late it arrives

### SC-060-07 The description is true
Then  `docs/api/phone-v1.json` is what the code does, and real answers fit it
