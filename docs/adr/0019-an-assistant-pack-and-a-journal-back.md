# ADR-0019: An assistant pack out, a journal back in

**Status:** accepted · **Date:** 2026-10-03 · **Related:** ADR-0010 (assistants preview, apply, never destroy), 0012, 0013

## Context
The owner wants to ask the AI chat on their phone (a Pixel, the Claude app) "where's my water bottle?", with the answer
drawing on lastseen's history and habits, without lastseen running or reachable. Phase 7 (spec 026) plans a tailnet PWA and
an MCP server, which need the laptop on and a network path. A chat app can always read a file you give it, but it usually
can't write files on the phone, and it can't call lastseen.

## Options
1. **Wait for 026** (MCP, PWA). Live and exact, but only while the laptop is on and reachable.
2. **A JSON dump** of the projection. Complete, but large, keyed for machines, with no instructions, so each assistant
   guesses how to read it, and updates have nowhere to go.
3. **A pack: one Markdown file with instructions, the state, the learnt habits and a journal** in a fixed sentence form,
   plus the same as JSON for agents. Updates come back as journal lines that lastseen previews and imports.

## Decision
Option 3, alongside 026 later (an MCP server can serve the same pack live).
- The habits come from a pure module (`patterns.py`), each with its evidence ("12 of 12"), never on fewer than two cases.
- The journal uses the quick log's sentences, so there is one parser and a person can type the same lines. "X not in PLACE"
  joins it as a check (never a sighting: the old parser would have put the keys *in* the bag).
- Each imported line is its own commit at its own time with a `Via: journal <hash>` trailer (the hash of its minute and
  words). The commit index stores `via`, so a second import of the same lines is a no-op, History can say "from your
  assistant", and each change has its own Undo (ADR-0013). Lines are previewed first and checked again on import.

## Consequences
- The file leaves the machine on purpose. It holds names, places, times and habits; never photos, prices, coordinates,
  geometry or tokens (ADR-0009). People's names can be initials or left out, notes left out.
- A stale pack can be wrong. The instructions say to prefer the journal, then "now" with its age and certainty, then habits,
  and to say when unsure. The Assistant page tells you to refresh it weekly.
- A journal line with a wrong time is imported at that time (only future times are refused); each one can be undone.
- `commits.via` and the dropped `scans` table share schema 8.

## Revisit when
026's MCP server exists (serve the pack live, take journal lines as tool calls with the same preview), or chat apps on
phones can write files back.
