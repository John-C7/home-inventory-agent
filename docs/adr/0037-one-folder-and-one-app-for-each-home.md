# ADR-0037: On a server, each home is its own folder and its own app

**Status:** accepted   **Date:** 2026-12-31   **Spec:** 065

## Context
A hosted lastseen has to keep homes apart that don't trust each other. The backend was written for one home: a git repository, a SQLite file
and a folder of photos, held by one `World`. Photos of a home are among the most private things there are, so one forgotten `WHERE home = ?`
is not a mistake we can afford.

## Decision
The core doesn't change. A server holds many `World`s, one folder each, and one FastAPI app for each. `hosted.Front` stands in front: it finds
the account (cookie) or the phone (key), and hands the request to that home's app. Homes are opened when they're asked for, and the one that
was idle longest is closed when there are too many.

Accounts are kept beside the homes, by invitation only, with scrypt and server-side sessions. Local use loads none of it.

## Consequences
- No query can cross homes, and every feature built for a computer works on a server without being written twice.
- Moving a home in or out is the backup file that exists already. "Local" stays a real way out.
- A home takes about 2 MB of memory and half a second to open. Dozens are fine on a small machine, thousands aren't.
- One process on one machine with a disk that stays. Serverless hosts don't fit. To grow, put homes on more machines, by home.
- The server can read every home. Encrypting them there would need the key at each request.

## Considered
- **One database with a home column**: the usual way, and the way to grow further. It would rewrite every query and give up git as the source
  of truth (ADR-0001).
- **A process or container for each home**: the strongest wall, but about 100 MB each.
- **gatehouse as the only way to sign in (013)**: a better home for accounts later. It isn't running yet, and this shouldn't wait for it.
- **A hosted service for accounts**: one more company that knows who has which home.
