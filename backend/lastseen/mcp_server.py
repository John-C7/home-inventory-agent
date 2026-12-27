"""Local stdio MCP server for lastseen / home-inventory-agent (spec 052, ADR-0010).

Run via `uv run lastseen mcp` or `lastseen-mcp`. Speaks JSON-RPC 2.0 over newline-delimited stdio,
never writes logs to stdout, and exposes read-only inventory tools plus two-step preview->apply writes.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from . import agent_tools
from .errors import DomainError
from .service import World
from .worldrepo import WorldBusyError, WorldWriteError

SERVER_INFO = {"name": "lastseen-inventory", "version": "0.2.0"}
PROTOCOL_VERSION = "2025-03-26"

RESOURCES = [
    {
        "uri": "inventory://briefing",
        "name": "Home inventory briefing",
        "description": "Live summary, reminders, hot items, and storage/cache health.",
        "mimeType": "application/json",
    },
    {
        "uri": "inventory://reminders",
        "name": "Inventory reminders and check-ups",
        "description": "Prioritised overdue loans, low stock, check-ups due, out-of-place items, and expiring warranties.",
        "mimeType": "application/json",
    },
    {
        "uri": "inventory://context.md",
        "name": "LASTSEEN.md assistant snapshot",
        "description": "Compact Markdown snapshot of items, places, and learned weekly habits.",
        "mimeType": "text/markdown",
    },
    {
        "uri": "inventory://index.md",
        "name": "Compact inventory index",
        "description": "Compact Markdown summary with counts, rooms, reminders count, and hot items.",
        "mimeType": "text/markdown",
    },
    {
        "uri": "inventory://lists",
        "name": "Packing lists and routines",
        "description": "All packing lists and routines as JSON.",
        "mimeType": "application/json",
    },
]

RESOURCE_TEMPLATES = [
    {
        "uriTemplate": "inventory://items/{id}",
        "name": "Item detail",
        "description": "Full item detail JSON (location, container, contents, stock, loan, likely places).",
        "mimeType": "application/json",
    },
    {
        "uriTemplate": "inventory://places/{id}",
        "name": "Place contents & moves",
        "description": "Place view JSON with contents, sub-places, and recent moves.",
        "mimeType": "application/json",
    },
]

PROMPTS = [
    {
        "name": "daily-inventory-checkup",
        "description": "Review due check-ups, low-stock consumables, overdue loans, and items out of place.",
        "arguments": [],
    },
    {
        "name": "help-reorganise",
        "description": "Propose a step-by-step tidy plan for out-of-place, uncategorised, and duplicate items.",
        "arguments": [],
    },
    {
        "name": "locate-item",
        "description": "Locate a misplaced item and rank where to check first.",
        "arguments": [{"name": "item", "description": "Item name or description", "required": True}],
    },
]


def _ok(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _err(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def handle_request(world: World, req: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 message. Returns None for notifications."""
    if not isinstance(req, dict):
        return _err(None, -32600, "Invalid Request: expected JSON object.")

    req_id = req.get("id")
    if req_id is not None and (isinstance(req_id, bool) or not isinstance(req_id, (str, int, float))):
        return _err(None, -32600, "Invalid Request: id must be a string, number, or null.")

    method = req.get("method")
    if not isinstance(method, str) or not method:
        return _err(req_id, -32600, "Invalid Request: missing method.") if req_id is not None else None

    raw_params = req.get("params")
    if raw_params is not None and not isinstance(raw_params, dict):
        return _err(req_id, -32602, "Invalid params: expected object.")
    params = raw_params or {}

    if method == "notifications/initialized" or method.startswith("notifications/"):
        return None

    if method == "initialize":
        client_ver = params.get("protocolVersion") or PROTOCOL_VERSION
        return _ok(req_id, {
            "protocolVersion": client_ver,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
                "prompts": {"listChanged": False},
            },
            "serverInfo": SERVER_INFO,
        })

    if method == "ping":
        return _ok(req_id, {})

    if method == "tools/list":
        return _ok(req_id, {"tools": agent_tools.AGENT_TOOLS})

    if method == "tools/call":
        name = params.get("name")
        raw_args = params.get("arguments")
        if not isinstance(name, str):
            return _err(req_id, -32602, "Tool name must be a string.")
        if raw_args is not None and not isinstance(raw_args, dict):
            return _err(req_id, -32602, "Tool arguments must be an object.")
        arguments = raw_args or {}
        try:
            world.sync_if_stale()
            res = agent_tools.execute_tool(world, name, arguments, via_prefix="mcp")
            return _ok(req_id, {
                "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}],
                "structuredContent": res,
                "isError": False,
            })
        except DomainError as exc:
            err_body = {"error": exc.code, "detail": exc.detail, **exc.extra}
            return _ok(req_id, {
                "content": [{"type": "text", "text": json.dumps(err_body, ensure_ascii=False)}],
                "structuredContent": err_body,
                "isError": True,
            })
        except (ValueError, TypeError, KeyError, WorldWriteError) as exc:
            err_body = {"error": "busy" if isinstance(exc, WorldBusyError) else type(exc).__name__, "detail": str(exc)}
            return _ok(req_id, {
                "content": [{"type": "text", "text": json.dumps(err_body, ensure_ascii=False)}],
                "structuredContent": err_body,
                "isError": True,
            })

    if method == "resources/list":
        return _ok(req_id, {"resources": RESOURCES})

    if method == "resources/templates/list":
        return _ok(req_id, {"resourceTemplates": RESOURCE_TEMPLATES})

    if method == "resources/read":
        uri = params.get("uri")
        if not isinstance(uri, str):
            return _err(req_id, -32602, "Resource uri must be a string.")
        try:
            world.sync_if_stale()
            res = agent_tools.read_resource(world, uri)
            return _ok(req_id, {"contents": [res]})
        except DomainError as exc:
            return _err(req_id, -32002, exc.detail)
        except (ValueError, TypeError, KeyError, WorldWriteError) as exc:
            return _err(req_id, -32602, str(exc))

    if method == "prompts/list":
        return _ok(req_id, {"prompts": PROMPTS})

    if method == "prompts/get":
        name = params.get("name")
        if not isinstance(name, str):
            return _err(req_id, -32602, "Prompt name must be a string.")
        raw_args = params.get("arguments")
        if raw_args is not None and not isinstance(raw_args, dict):
            return _err(req_id, -32602, "Prompt arguments must be an object.")
        arguments = raw_args or {}
        if name == "daily-inventory-checkup":
            text = (
                "Call `get_reminders_and_checkups` and `get_hot_items_and_health`, then give a concise "
                "prioritised checklist of items to check on, restock, or return home."
            )
        elif name == "help-reorganise":
            text = (
                "Call `get_organisation_plan`, group tasks by room/home, and ask before calling "
                "`preview_inventory_action` -> `apply_inventory_action`."
            )
        elif name == "locate-item":
            target = arguments.get("item") or "the item"
            text = f"Call `locate_item` with query='{target}' and give up to 3 places to look in order."
        else:
            return _err(req_id, -32602, f"Unknown prompt '{name}'.")
        return _ok(req_id, {
            "description": next(p["description"] for p in PROMPTS if p["name"] == name),
            "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
        })

    if req_id is None:
        return None
    return _err(req_id, -32601, f"Method not found: {method}")


def serve_stdio(data_dir: Path | None = None) -> None:
    """Run the newline-delimited JSON-RPC stdio loop until EOF."""
    resolved = Path(data_dir or os.environ.get("LASTSEEN_DATA") or Path(__file__).resolve().parents[2] / "data")
    world = World(resolved)
    try:
        for raw in sys.stdin:
            line = raw.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError as exc:
                sys.stdout.write(json.dumps(_err(None, -32700, f"Parse error: {exc}")) + "\n")
                sys.stdout.flush()
                continue
            if not isinstance(msg, dict):
                sys.stdout.write(json.dumps(_err(None, -32600, "Invalid Request: expected JSON object.")) + "\n")
                sys.stdout.flush()
                continue
            try:
                reply = handle_request(world, msg)
            except (DomainError, ValueError, TypeError, KeyError, WorldWriteError) as exc:
                req_id = msg.get("id")
                if req_id is not None and not isinstance(req_id, bool) and isinstance(req_id, (str, int, float)):
                    reply = _err(req_id, -32603, str(exc))
                else:
                    reply = _err(None, -32603, str(exc))
            if reply is not None:
                sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    finally:
        world.store.close()


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser(prog="lastseen-mcp", description="Local stdio MCP server for lastseen inventory")
    parser.add_argument("--data", type=Path, help="data directory (default: <repo>/data or $LASTSEEN_DATA)")
    args = parser.parse_args(argv)
    serve_stdio(args.data)


if __name__ == "__main__":
    main()
