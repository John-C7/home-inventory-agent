# ADR-0036: A home can begin on the phone, as an outbox without a computer

**Status:** accepted   **Date:** 2026-12-31   **Spec:** 064

## Context
The phone app should work with no computer and no internet, and a computer or a hosted server may join later. The rules for places,
sightings and history live in the Python backend. A second backend in TypeScript would have to follow it forever.

## Decision
A home on the phone is the copy that 061 already has, empty, with everything you did in the outbox on top. Nothing new decides anything:
`withMine` shows it, and pairing sends it like any change that waited. The first sync then replaces the empty copy.

The copy and the outbox are kept as small rows in SQLite, and one transaction writes the difference between two states.

## Consequences
- One path for "offline for an hour" and "no computer at all", so it's the path that's tested most.
- What needs the backend's rules (likely places, outfits, routines) isn't there without a computer.
- The outbox grows until a computer joins. Of a thing's moves, the last twenty are kept.
- A home that's only on the phone has no history in git and no backup. The app says so.

## Considered
- **SQLite tables like the backend's, with sync by table**: merges need rules of their own, and clashes would be settled in two places.
- **A local-first database (CRDT)**: solves merging, but the world repo in git stays the source of truth (ADR-0001), so it would be a third.
