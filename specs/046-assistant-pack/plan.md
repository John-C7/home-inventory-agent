# 046 plan: the assistant pack

| Piece | Where |
|---|---|
| Patterns, pure: `History`, `coverage`, `activities`, `week`, `item_patterns`, `rules`, `analyse` | `backend/lastseen/patterns.py` (new) |
| `ContextMixin`: `patterns_view`, `context_pack`, `journal_preview`, `journal_apply`; pure `parse_journal`, `entry_ref`, `render_markdown`, `INSTRUCTIONS`, `PROJECT_PROMPT` | `backend/lastseen/context.py` (new) |
| `Store.live_sightings()`, `Store.commits_via()`; `commits.via` column, `SCHEMA_VERSION` 8 | `backend/lastseen/store.py` |
| `Transaction.via`, `WorldRepo.via()` (thread-local), the `Via:` trailer, `SAFE_VIA`, `describe()` reads it | `backend/lastseen/worldrepo.py` |
| Quick log: "X not in PLACE" → intent `check` (`NOT_THERE`, `_quick_not_there`, `not_there_words`) | `backend/lastseen/quick.py` |
| `GET /api/patterns`, `GET /api/context`, `GET /api/context/setup`, `POST /api/context/journal/preview` and `/apply` | `backend/lastseen/api.py` |
| `lastseen context [--json] [--out] [--days] [--people] [--no-notes]`, `lastseen journal FILE [--apply]` | `backend/lastseen/cli.py` |
| Tests | `backend/tests/test_context_pack.py` |
| Pure web helpers (+ vitest) | `web/src/lib/assistant.ts`, `assistant.test.ts` |
| Assistant page; nav, palette, `chat` icon, styles; quick log's "Not there" | `web/src/pages/Assistant.tsx`, `components/Shell/nav.ts`, `lib/palette.ts`, `components/ui/Icon.tsx`, `styles/pages.css`, `components/QuickLog.tsx` |
| ADR | `docs/adr/0019-an-assistant-pack-and-a-journal-back.md` |

## Decisions
- **Markdown for the chat, JSON for agents.** Chat apps read Markdown best and it costs fewer tokens (no keys, no quotes); the
  JSON is the same pack for Claude Code, scripts or a future MCP server (026). The Markdown leaves out `patterns.rules`, which
  repeat each thing's own line.
- **The journal speaks the quick log's language,** so there is one parser, already tested, and a person can type the same
  lines in the dashboard. A line becomes a commit through `World.quick(text, apply=True, when=at)`.
- **One commit per line, not one for all.** Each change keeps its own time and its own Undo, and an outing and its way back
  stay two events. The import stops at the first line that fails and says which; the lines before it stay (each undoable).
- **Idempotent by a hash in the trailer**, not a new log: `Via: journal <sha1(minute|folded words)[:12]>`. The commit index
  keeps `via`, so "already in" is one indexed query.

## Deviations
- None from the spec. Not done here: an MCP server reading the pack (026), pushing the file to a phone automatically.
