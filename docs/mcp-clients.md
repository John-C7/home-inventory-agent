# Connecting Personal AI Agents via MCP (`lastseen-mcp`)

`lastseen` exposes a local stdio Model Context Protocol (MCP) server (`lastseen mcp` / `lastseen-mcp`) and an HTTP Agent Bridge (`/api/agent/*`). All writes require a two-step `preview_inventory_action` → `apply_inventory_action` confirmation and are recorded as undoable git commits with a `Via: mcp ...` trailer.

## 1. Claude Desktop (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "lastseen": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/lastseen/backend", "lastseen", "mcp"],
      "env": {
        "LASTSEEN_DATA": "/path/to/lastseen/data"
      }
    }
  }
}
```

## 2. Cursor (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "lastseen": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/lastseen/backend", "lastseen", "mcp"],
      "env": {
        "LASTSEEN_DATA": "/path/to/lastseen/data"
      }
    }
  }
}
```

## 3. Gemini CLI (`~/.gemini/settings.json`)

```json
{
  "mcpServers": {
    "lastseen": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/lastseen/backend", "lastseen", "mcp"],
      "env": {
        "LASTSEEN_DATA": "/path/to/lastseen/data"
      }
    }
  }
}
```

## 4. Tailnet / Remote HTTP Agent Bridge

For remote access over Tailscale (`spec 026`):

1. Start `lastseen` with `LASTSEEN_ALLOWED_HOSTS="*.ts.net"` and a bearer token `LASTSEEN_API_TOKEN="<secret>"`. Every request that isn't from this computer needs it (or a paired phone's key, spec 054).
2. Expose it privately on your tailnet: `tailscale serve --bg http://127.0.0.1:8000`.
3. Call `/api/agent/briefing`, `/api/agent/tools`, or `/api/agent/call` with `Authorization: Bearer <secret>`.
4. Send `X-Lastseen-Actor: <name>` (or let `tailscale serve` send `Tailscale-User-Name`) to record `By: <name>` git commit trailers (`spec 013`).
