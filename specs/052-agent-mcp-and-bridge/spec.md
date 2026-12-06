# 052: Personal AI Agent Bridge — Local MCP Server & HTTP Agent API

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-05
**Depends on:** 016 (quick log), 020 (commit index), 046 (assistant pack), 050 (hot cache), 051 (containers & reminders)
**Decisions:** ADR-0010

## Why
The end goal is connecting any personal AI agent (Antigravity, Claude Desktop/Code, Gemini CLI, Cursor, or custom agent loops like `John-C7/home-inventory-agent`) to your home inventory so it can answer "where is my...", surface check-up and reorganisation reminders, inspect places/containers, and log verified updates safely through git.

## What you get
- **Local stdio MCP server (`lastseen mcp` / `lastseen-mcp`):** Speaks JSON-RPC 2.0 over stdio (usable standalone against `data/` or proxied to `LASTSEEN_API_URL`), exposing read-only inventory tools, preview→apply write tools, MCP resources (`inventory://briefing`, `inventory://reminders`, `inventory://context.md`), and workflow prompts (`daily-inventory-checkup`, `help-reorganise`, `locate-item`).
- **HTTP Agent API (`GET /api/agent/tools`, `GET /api/agent/briefing`, `POST /api/agent/call`):** Enables Python/LangChain/OpenAI/custom personal agents over localhost (with `X-Lastseen: 1` for writes).
- **Two-step preview → apply writes with `Via:` attribution:** Every agent mutation requires `preview_inventory_action` (returning an expiring single-use token and human summary) followed by `apply_inventory_action`, recorded with `Via: mcp <client> <hash>` or `Via: agent <client> <hash>`.
- **No destructive tools:** Delete, archive, reset, and sample-removal operations are never exposed to agents.

## Scenarios

### SC-052-01 MCP server initializes and lists inventory tools, resources, and prompts
Given the stdio MCP server
When  `initialize`, `tools/list`, `resources/list`, and `prompts/list` are called
Then  all inventory tools appear with accurate `readOnlyHint`/`destructiveHint` annotations and resources/prompts resolve

### SC-052-02 Read-only agent tools never mutate HEAD
Given a seeded or populated world
When  every read-only tool (`locate_item`, `search_inventory`, `inspect_place_or_container`, `get_reminders_and_checkups`, `get_organisation_plan`, `get_hot_items_and_health`) is called
Then  they return accurate inventory data and `HEAD` remains identical

### SC-052-03 Two-step preview and apply logs one attributed commit and rejects reused tokens
Given an item and a place
When  an agent calls `preview_inventory_action` and then `apply_inventory_action`
Then  one commit is created carrying a `Via: mcp ...` (or `Via: agent ...`) trailer
And   re-applying the same token or using an expired token is refused

### SC-052-04 No destructive tools are exposed to AI agents
When  `tools/list` or `GET /api/agent/tools` is inspected
Then  no tool can delete places/categories, archive items, reset data, or mutate raw git history

### SC-052-05 HTTP agent briefing and tool-call endpoints work and enforce write header
When  `GET /api/agent/briefing`, `GET /api/agent/tools`, and `POST /api/agent/call` are called
Then  briefing and read tools return current reminders, hot items, and locations, and writes require `X-Lastseen: 1`

### SC-052-06 History filters commits by mcp and agent Via trailers
Given commits created via `Via: mcp ...` and `Via: agent ...`
When  `GET /api/commits?via=mcp` or `GET /api/commits?via=agent` is queried
Then  only matching agent commits are returned while invalid `via` filters remain 422
