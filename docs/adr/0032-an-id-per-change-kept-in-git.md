# ADR-0032: A change carries its own id, kept in git, and a phone asks what changed since a commit

**Status:** accepted   **Date:** 2026-12-29   **Spec:** 060

## Context
A phone app has to work while the computer sleeps. Two things were missing: sending a change again without saving it twice, and catching up
without fetching everything. ADR-0010 also had the phone preview every write, which can't work offline.

## Options
- **Where the ids live.** Only in SQLite: simple, but a rebuild forgets them, and SQLite can be a step behind after a crash. In the commit message:
  no new files, but squashing the history loses them. In a log in the world repo: one more line per change, and it survives both.
- **How a phone catches up.** A time ("since 18:02"): clocks differ, and backdated changes slip through. A counter: one more thing to keep right. The
  commit: git already orders every change.
- **When two edits clash.** Last one wins: simple, and quietly loses one. Merging text: too clever for a name or a note. Ask.
- **How to see a clash.** By the commit the copy came from: exact, but a phone's second edit clashes with its own first one, and after a squash nothing
  can be told. By what the field held in the copy: needs nothing but the edit itself.

## Decision
- **`ops/YYYY/MM/DD.jsonl`,** written in the same commit as the change, so neither can exist without the other. SQLite holds a copy to look ids up.
  Each line also names the things the change was about (since 061), so a new thing's id survives a squash.
- **The check is in the save gate,** after it has caught up with git. There's no other place where "was it saved?" has one answer.
- **An id stands for one commit** and one request. The log keeps a short hash of the request, and another request with the same id is refused.
- **`GET /api/changes?since=<commit>`** gives things and lists as they are now, not the steps in between. An unknown commit gives everything.
- **A field that both sides changed isn't saved** until you choose. An edit carries what each field `was`. Sightings never clash.
- **The phone may save a tap without a preview** (this changes ADR-0010): a known thing and a known place leave nothing to misunderstand, and there's
  Undo. A typed sentence is still previewed.
- **The phone's part of the API is published and only grows.** Something a phone relies on is never removed or renamed in version 1.

## Consequences
- One more line in the world repo per change made on a phone, about 110 bytes, kept for good.
- After a squash, each phone fetches everything once.
- A new route for the phone joins `phone_api.CALLS`, and saves one commit.

## Revisit when
Homes grow so large that fetching everything once is slow, or phones have to talk to each other without the computer.
