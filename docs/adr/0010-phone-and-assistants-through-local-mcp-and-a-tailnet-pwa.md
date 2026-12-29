# ADR-0010: Phone and assistants use the same local API: MCP over stdio, a PWA over the tailnet

**Status:** accepted (MCP + HTTP Agent Bridge built in spec 052; tailnet PWA remains phase 7) · **Date:** 2026-10-01 (updated 2026-12-05)   (the preview of every phone write: changed by ADR-0032; the native app: added by ADR-0033)

## Context
The owner wants to control lastseen from their phone and from Claude or Gemini, while it keeps running locally. Facts as of 1 Oct 2026 (sources in spec 026):
- Claude Desktop, Claude Code and Gemini CLI run local stdio MCP servers.
- Phone assistant apps only reach remote MCP servers on the public internet. The exception is Claude Code Remote Control, which drives a session on the Mac.
- `tailscale serve` gives HTTPS reachable only by your own devices.

## Options
1. **Expose a public endpoint** (Funnel + OAuth) so any assistant app can connect. This publishes the home's inventory and needs a real auth server.
2. **Keep everything local:**
   - **Assistants:** one stdio MCP server wraps the existing HTTP API. Writes are previewed, then applied with a token, and nothing destructive is exposed.
   - **Phone:** a PWA over the tailnet, with paired device tokens.
   - **Phone assistant:** Claude Code Remote Control.

## Decision (proposed)
Option 2. Assistants and the phone use the same API and the same quick parser as the dashboard, so there's one set of rules. Every write they make is a normal commit with a `Via:` trailer, so you can always see and filter what an assistant did.

## Consequences
- No assistant can change anything without a visible preview step. Annotations are hints, and the token is the actual guard.
- Gemini and Claude mobile apps can't use lastseen directly yet; CLI and desktop clients can.
- When gatehouse (013) lands, device tokens become OAuth tokens, and a remote MCP endpoint could be reconsidered behind it.

## Revisit when
- 013 is built.
- Mobile assistant apps support private-network or on-device MCP.
- The MCP spec changes the transport again.
