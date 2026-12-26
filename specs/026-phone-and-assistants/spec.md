# 026: Control lastseen from your phone and from an AI assistant (still local)

**Repo:** lastseen   **Status:** planned (phase 7; part B is built in 054)   **Date:** 2026-10-01
**Depends on:** 016 (quick log), 021 (events), 023 (place view); later 013 (gatehouse login)
**Decisions:** ADR-0010 (proposed)

## Why
You want to say "where's my passport?" or "I'm off to the gym" to Claude or Gemini, and to tap "Back home" on your phone at the door, while everything still runs on your Mac.

## What's possible (checked 1 Oct 2026)
- **Local MCP servers (stdio):**
  - **Claude Desktop:** `~/Library/Application Support/Claude/claude_desktop_config.json` → `mcpServers`.
  - **Claude Code:** `claude mcp add lastseen -- …`.
  - **Gemini CLI:** `~/.gemini/settings.json` → `mcpServers`, or `gemini mcp add`.
  - Sources: https://modelcontextprotocol.io/docs/develop/connect-local-servers · https://code.claude.com/docs/en/mcp · https://geminicli.com/docs/tools/mcp-server/
- **Phone apps can't reach a local MCP server:**
  - The Claude mobile app uses **remote** connectors only, which must be reachable from the public internet. https://support.claude.com/en/articles/11175166
  - The Gemini app's MCP "custom apps" (June 2026) are limited to Gemini Spark, the US and personal accounts.
- **What does reach your Mac from the phone:** **Claude Code Remote Control** drives a session running on your Mac, with its local MCP servers, from the iOS/Android app. It needs a paid plan and the Mac must be on. https://code.claude.com/docs/en/remote-control
- **MCP spec:** the current version is **2026-07-28**, a breaking change (no `initialize` handshake, no sessions). Check the Python SDK supports it before starting. Tool annotations `readOnlyHint` / `destructiveHint` / `idempotentHint` are unchanged, and clients must treat them as untrusted.
- **Phone browser:**
  - **Network:** `tailscale serve` gives HTTPS on a `*.ts.net` name that only your own devices can reach; `tailscale funnel` would make it public, which isn't wanted.
  - **PWA:** sharing a photo into a web app works on Android Chrome only (not iOS). `<input capture>` works on both. Background Sync works on Android only, so on iOS sync when the app comes back to the foreground.

## Design
### A. `lastseen-mcp`: one local MCP server for every assistant
A stdio server (`uv run lastseen-mcp`) that calls the local HTTP API on 127.0.0.1, sending `X-Lastseen: 1` on every write (spec 040, ADR-0012). Its tools:

| Tool | Hint | Does |
|---|---|---|
| `find(query)` | read-only | Search (004): one-line answers with the likely place |
| `where_is(item)` | read-only | Last seen, likely now, best order to check |
| `whats_in(place)` | read-only | The place view (023): items by spot |
| `today()` / `history(query)` | read-only | Uses, events and recent commits (020) |
| `preview(text)` | read-only | The quick parser (016/021): "off to the gym", "keys in the key bowl"; returns a summary and a `token` |
| `apply(token)` | not destructive | Applies exactly what was previewed: one commit |
| `bring_back(event?)` | not destructive | The way back (021) |

- **Writes are two-step** (preview, then apply), so the assistant has to show you what it will record. A token is only valid for the previewed text and expires after 10 minutes.
- **Never exposed:** archive, delete, plan edits or seeding.
- **Every commit made through MCP** carries a trailer, `Via: mcp:<client name>`, so History can filter "changes made by an assistant" (020 adds `via` to the index).
- **Setup snippets** for Claude Desktop, Claude Code and Gemini CLI go in the README.

### B. The phone: a PWA over your tailnet
- **The server stays on 127.0.0.1.** `tailscale serve https / http://127.0.0.1:8000` publishes it to your own devices only. Add the tailnet name to `LASTSEEN_ALLOWED_HOSTS` (040 refuses any other `Host`). A LAN bind behind a flag is the fallback, for those who don't use Tailscale.
- **Pairing:**
  - A request not from loopback must carry a device token.
  - Settings › Devices shows a QR code holding a one-time pairing code. The phone exchanges it for a token, which is stored hashed in `data/config/devices.yaml` (gitignored).
  - Tokens can be revoked.
  - Later, 013's gatehouse login replaces this.
- **A mobile-first `#/go` page:**
  - Routine buttons, "Back home", the quick log with dictation, "Where's…?" search, and Today's taps.
  - Camera capture for event photos (021) and room photos (015).
  - Installable (manifest, icons, an offline shell).
  - Actions taken offline queue in IndexedDB and sync when the app is opened again.
  - Android only: a share target ("Share photo → lastseen").

### C. Assistants on the phone
- **Use Claude Code Remote Control from the phone**, with `lastseen-mcp` configured in Claude Code on the Mac. Nothing becomes public.
- **Rejected for now:** a public remote MCP endpoint (Funnel + OAuth) for the Claude or Gemini mobile apps. It would publish your home's inventory to the internet. Revisit after 013, with gatehouse as the OAuth server.

## Scenarios (to write first, red)
- SC-026-01 MCP tools list with the right annotations; read tools never write (the HEAD commit is unchanged after calling each).
- SC-026-02 `preview("off to the gym")` returns a summary and a token; `apply` makes exactly one event commit with a `Via: mcp:test` trailer; a reused or expired token is refused.
- SC-026-03 No destructive tool exists (archive, delete, plan, seed).
- SC-026-04 A non-loopback request without a device token is 401. Pairing gives a token that works and can be revoked; tokens are stored hashed.
- SC-026-05 History filters by `via`.
- SC-026-06 `#/go` at 375 px, installable, with the offline queue replayed once (manual, then Playwright).
- SC-026-07 Claude Desktop, Claude Code and Gemini CLI each list and call the tools (manual; record the config used).

## Non-goals
- Native phone apps.
- Running models on the phone.
- Making lastseen reachable from the public internet.
