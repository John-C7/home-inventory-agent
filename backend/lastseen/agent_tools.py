"""Shared AI agent tool registry & preview->apply executor (spec 052, ADR-0010).

Used by both the local stdio MCP server (`mcp_server.py`) and the HTTP agent API (`/api/agent/*`).
Every write goes through preview -> expiring single-use token -> apply inside `world.repo.via(...)`.
Destructive actions (delete, archive, reset) are never exposed.
"""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import timedelta
from typing import Any

from . import context as context_module
from .errors import DomainError
from .util import iso, now

PREVIEW_TTL_SECONDS = 600
MAX_PREVIEWS = 100

AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "name": "locate_item",
        "description": (
            "Locate an inventory item by name, alias, serial, brand, or category. Returns current location, "
            "container if inside one, ranked likely places, best search order, and learned habits."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Item name, alias, serial number, or question (e.g. 'passport', 'drill')"},
            },
            "required": ["query"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "search_inventory",
        "description": (
            "List and filter home inventory items by query, category, location, or operational filter "
            "(containers, low_stock, out_of_place, stale, pinned)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional text filter"},
                "category": {"type": "string", "description": "Optional category id"},
                "location": {"type": "string", "description": "Optional place id or name"},
                "filter": {
                    "type": "string",
                    "enum": ["all", "containers", "low_stock", "out_of_place", "stale", "pinned"],
                    "default": "all",
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25},
            },
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "inspect_place_or_container",
        "description": "Inspect everything inside a room/zone/spot/bag OR inside a container item, plus recent moves.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Place id/name (e.g. 'desk', 'bag') or container item id/name"},
            },
            "required": ["target"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "get_reminders_and_checkups",
        "description": (
            "Get proactive home inventory reminders: overdue loans, low-stock consumables, items due for "
            "periodic check-up, items out of place, and expiring warranties."
        ),
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "get_organisation_plan",
        "description": (
            "Get actionable reorganisation tasks: items away from their home ('Lives at'), never-placed items, "
            "uncategorised items with suggested categories, near-duplicates, and stale items."
        ),
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "get_hot_items_and_health",
        "description": "Get most commonly used/queried hot items with current state plus git storage & cache health metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 12}},
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "preview_inventory_action",
        "description": (
            "Step 1 of writing: validate and preview a home inventory change WITHOUT committing to git. "
            "Returns a single-use expiring token to confirm via apply_inventory_action."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["quick", "put_back_all", "confirm_still_there", "put_in_container", "set_stock", "set_checkup_days"],
                    "default": "quick",
                },
                "sentence": {"type": "string", "description": "Natural sentence for action='quick', e.g. 'put passport in travel pouch' or 'keys in the key bowl'"},
                "item": {"type": "string", "description": "Item id or name"},
                "location": {"type": "string", "description": "Place id or name (optional)"},
                "container": {"type": "string", "description": "Target container item id or name"},
                "quantity": {"type": "integer", "description": "Stock quantity or check-up interval in days"},
            },
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False},
    },
    {
        "name": "apply_inventory_action",
        "description": (
            "Step 2 of writing: commit a previously previewed inventory change to git using its single-use token. "
            "Records an undoable commit attributed with Via: mcp/agent."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string", "description": "Preview token returned by preview_inventory_action"},
                "client_name": {"type": "string", "description": "Agent client identifier (e.g. 'claude', 'antigravity', 'home-inventory-agent')"},
            },
            "required": ["token"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False},
    },
]

TOOL_NAMES = {t["name"] for t in AGENT_TOOLS}


def _resolve_item(world, ref: str) -> dict:
    ref = (ref or "").strip()
    if not ref:
        raise DomainError(422, "validation_error", "Provide an item name or id.")
    direct = world.store.item(ref)
    if direct and not direct.get("archived"):
        return direct
    res = world.search(ref, limit=5)
    hits = res.get("results") or []
    if not hits:
        raise DomainError(404, "not_found", f"No inventory item matching '{ref}'.")
    best_id = hits[0]["item"]["id"]
    doc = world.store.item(best_id)
    if not doc:
        raise DomainError(404, "not_found", f"No inventory item matching '{ref}'.")
    return doc


def _resolve_place(world, ref: str) -> dict:
    ref = (ref or "").strip()
    if not ref:
        raise DomainError(422, "validation_error", "Provide a place name or id.")
    if ref in world.locations:
        return world.locations[ref]
    m = world.match_place(ref)
    if m and m["id"] in world.locations:
        return world.locations[m["id"]]
    raise DomainError(404, "not_found", f"No place matching '{ref}'.")


def _preview_store(world) -> dict[str, dict]:
    store = getattr(world, "_agent_previews", None)
    if store is None:
        store = {}
        world._agent_previews = store
    t = now()
    expired = [k for k, v in store.items() if v["expires_at"] <= t]
    for k in expired:
        store.pop(k, None)
    while len(store) >= MAX_PREVIEWS:
        oldest = min(store, key=lambda k: store[k]["expires_at"])
        store.pop(oldest, None)
    return store


def agent_briefing(world) -> dict[str, Any]:
    """Compact live snapshot for any personal AI agent."""
    rem = world.reminders()
    org = world.organise()
    return {
        "head": world.repo.fast_head(),
        "generated_at": iso(now()),
        "summary": world.summary(),
        "reminders": rem,
        "organise_counts": {
            "out_of_place": len(org["out_of_place"]),
            "never_placed": len(org["never_placed"]),
            "stale": len(org["stale"]),
            "uncategorised": len(org["uncategorised"]),
            "duplicates": len(org["duplicates"]),
        },
        "hot_items": [
            {
                "id": h["id"],
                "name": h["name"],
                "location": h["location"]["phrase"] if h.get("location") else None,
                "container": h["container_item"]["name"] if h.get("container_item") else None,
                "hot_score": h["hot_score"],
                "reasons": h["reasons"],
            }
            for h in world.hot_items(8)
        ],
        "storage": world.storage_stats(),
        "tools": [t["name"] for t in AGENT_TOOLS],
    }


def _locate_item(world, args: dict[str, Any]) -> dict[str, Any]:
    q = str(args.get("query") or "").strip()
    if not q:
        raise DomainError(422, "validation_error", "query is required.")
    res = world.search(q, limit=5)
    out = []
    for r in res.get("results") or []:
        detail = world.item_detail(r["item"]["id"])
        out.append({
            "id": detail["id"],
            "name": detail["name"],
            "answer": r["answer"],
            "status": detail["status"],
            "location": detail["location"],
            "container_item": detail.get("container_item"),
            "home_place": detail.get("home_place"),
            "away_from_home": detail.get("away_from_home"),
            "inventory": detail.get("inventory"),
            "purchase": detail.get("purchase"),
            "likely": detail["likely"][:5],
            "search_order": [
                {"id": lid, "phrase": world.phrase(lid)} for lid in detail.get("search_order", [])[:5]
            ],
            "checked_not_at": detail.get("checked_not_at", []),
            "loan": detail.get("loan"),
        })
    return {
        "query": q,
        "place": res.get("place"),
        "matches": out,
        "suggestions": res.get("suggestions", []),
    }


def _search_inventory(world, args: dict[str, Any]) -> dict[str, Any]:
    q = str(args.get("query") or "").strip().lower()
    cat = args.get("category") or None
    loc_ref = args.get("location") or None
    loc_id = _resolve_place(world, loc_ref)["id"] if loc_ref else None
    flt = args.get("filter") or "all"
    limit = max(1, min(int(args.get("limit") or 25), 100))

    items = world.list_items(category=cat, location=loc_id)
    if q:
        matched_ids = {r["item"]["id"] for r in world.search(q, limit=100).get("results", [])}
        items = [
            i for i in items
            if i["id"] in matched_ids or q in i["name"].lower() or q in (i.get("notes") or "").lower()
        ]
    if flt == "containers":
        items = [i for i in items if i.get("is_container")]
    elif flt == "low_stock":
        items = [
            i for i in items
            if (i.get("inventory") or {}).get("quantity") is not None
            and (i.get("inventory") or {}).get("min_quantity") is not None
            and i["inventory"]["quantity"] <= i["inventory"]["min_quantity"]
        ]
    elif flt == "out_of_place":
        items = [i for i in items if i.get("away_from_home")]
    elif flt == "stale":
        stale_ids = {i["id"] for i in world.organise()["stale"]}
        items = [i for i in items if i["id"] in stale_ids]
    elif flt == "pinned":
        items = [i for i in items if i.get("pinned")]

    return {
        "total": len(items),
        "items": [
            {
                "id": i["id"],
                "name": i["name"],
                "category": " › ".join(i.get("category_path") or []),
                "location": i["location"]["phrase"] if i.get("location") else None,
                "home": i["home_place"]["phrase"] if i.get("home_place") else None,
                "is_container": bool(i.get("is_container")),
                "container": i.get("container_item"),
                "contents_count": i.get("contents_count", 0),
                "inventory": i.get("inventory"),
                "away_from_home": i.get("away_from_home", False),
                "loan": i.get("loan"),
            }
            for i in items[:limit]
        ],
    }


def _inspect_target(world, args: dict[str, Any]) -> dict[str, Any]:
    target = str(args.get("target") or "").strip()
    if not target:
        raise DomainError(422, "validation_error", "target is required.")
    # Check container item first if exact match or marked container
    direct_item = world.store.item(target)
    if direct_item and not direct_item.get("archived") and direct_item.get("is_container"):
        detail = world.item_detail(direct_item["id"])
        return {
            "kind": "container",
            "container": {"id": detail["id"], "name": detail["name"], "location": detail["location"]},
            "contents": detail["contents"],
        }
    # Try place match
    try:
        loc = _resolve_place(world, target)
        pv = world.place_view(loc["id"])
        return {"kind": "place", **pv}
    except DomainError:
        pass
    # Fallback: search for a container item by name
    item_doc = _resolve_item(world, target)
    detail = world.item_detail(item_doc["id"])
    return {
        "kind": "container" if detail.get("is_container") else "item",
        "item": detail,
        "contents": detail.get("contents", []),
    }


def _preview_action(world, args: dict[str, Any]) -> dict[str, Any]:
    action = args.get("action") or "quick"
    plan: dict[str, Any]
    summary: str

    if action == "quick":
        sentence = str(args.get("sentence") or "").strip()
        if not sentence:
            raise DomainError(422, "validation_error", "sentence is required when action='quick'.")
        q = world.quick(sentence, apply=False)
        if not q.get("ready"):
            raise DomainError(422, "preview_not_ready", "; ".join(q.get("problems") or ["Could not parse sentence."]),
                              preview=q)
        summary = q["summary"]
        plan = {"action": "quick", "sentence": sentence, "preview": q}

    elif action == "put_back_all":
        oop = world.organise()["out_of_place"]
        if not oop:
            raise DomainError(409, "nothing_to_put_back", "Everything with a home is already in place.")
        names = [x["name"] for x in oop[:5]]
        extra = f" and {len(oop) - 5} more" if len(oop) > 5 else ""
        summary = f"Put {len(oop)} out-of-place item(s) back home: {', '.join(names)}{extra}"
        plan = {"action": "put_back_all", "items": [x["id"] for x in oop]}

    elif action == "confirm_still_there":
        item_doc = _resolve_item(world, str(args.get("item") or ""))
        loc = (
            _resolve_place(world, str(args["location"]))["id"]
            if args.get("location")
            else (item_doc.get("last_seen") or {}).get("location")
        )
        if not loc or loc not in world.locations:
            raise DomainError(422, "validation_error", f"Say where {item_doc['name']} is.")
        summary = f"Confirm {item_doc['name']} is at {world.phrase(loc)}"
        plan = {"action": "confirm_still_there", "item": item_doc["id"], "location": loc}

    elif action == "put_in_container":
        item_doc = _resolve_item(world, str(args.get("item") or ""))
        box_doc = _resolve_item(world, str(args.get("container") or ""))
        world._container_value(box_doc["id"], item_doc["id"])
        summary = f"Put {item_doc['name']} inside {box_doc['name']}"
        plan = {"action": "put_in_container", "item": item_doc["id"], "container": box_doc["id"]}

    elif action == "set_stock":
        item_doc = _resolve_item(world, str(args.get("item") or ""))
        qty = args.get("quantity")
        if isinstance(qty, bool) or not isinstance(qty, int) or not 0 <= qty <= 100_000:
            raise DomainError(422, "validation_error", "quantity must be an integer 0..100000.")
        summary = f"Set stock of {item_doc['name']} to {qty}"
        plan = {"action": "set_stock", "item": item_doc["id"], "quantity": qty}

    elif action == "set_checkup_days":
        item_doc = _resolve_item(world, str(args.get("item") or ""))
        days = args.get("quantity")
        if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 3650:
            raise DomainError(422, "validation_error", "quantity (days) must be 1..3650.")
        summary = f"Set check-up reminder for {item_doc['name']} every {days} days"
        plan = {"action": "set_checkup_days", "item": item_doc["id"], "days": days}

    else:
        raise DomainError(422, "validation_error", f"Unknown preview action '{action}'.")

    token = f"agp_{secrets.token_hex(12)}"
    t = now()
    _preview_store(world)[token] = {
        "plan": plan,
        "summary": summary,
        "expires_at": t + timedelta(seconds=PREVIEW_TTL_SECONDS),
    }
    return {
        "token": token,
        "summary": summary,
        "expires_in_s": PREVIEW_TTL_SECONDS,
        "plan": plan,
    }


def _apply_action(world, args: dict[str, Any], via_prefix: str = "mcp") -> dict[str, Any]:
    token = str(args.get("token") or "").strip()
    if not token:
        raise DomainError(422, "validation_error", "token is required.")
    store = getattr(world, "_agent_previews", None) or {}
    entry = store.pop(token, None)
    if not entry:
        raise DomainError(404, "invalid_token", "Preview token not found or already used. Preview again.")
    if entry["expires_at"] <= now():
        raise DomainError(410, "expired_token", "Preview token expired. Preview again.")

    client_raw = str(args.get("client_name") or "assistant").lower()
    client_slug = re.sub(r"[^a-z0-9_-]+", "-", client_raw).strip("-")[:24] or "assistant"
    prefix = via_prefix if via_prefix in ("mcp", "agent") else "agent"
    digest = hashlib.sha1(token.encode("utf-8")).hexdigest()[:8]
    via_val = f"{prefix} {client_slug} {digest}"

    plan = entry["plan"]
    act = plan["action"]
    with world.repo.via(via_val):
        if act == "quick":
            res = world.quick(plan["sentence"], apply=True)
            commit = res.get("commit")
        elif act == "put_back_all":
            res = world.put_back({"items": plan["items"]})
            commit = res.get("commit")
        elif act == "confirm_still_there":
            res = world.record_sighting({"item": plan["item"], "location": plan["location"], "source": "manual"})
            commit = res.get("commit")
        elif act == "put_in_container":
            res = world.container_items(plan["container"], {"action": "put", "items": [plan["item"]]})
            commit = res.get("commit")
        elif act == "set_stock":
            res = world.adjust_stock(plan["item"], {"quantity": plan["quantity"]})
            commit = res.get("commit")
        elif act == "set_checkup_days":
            item_doc = world._item(plan["item"])
            inv = dict(item_doc.get("inventory") or {})
            inv["check_every_days"] = plan["days"]
            res = world.update_item(plan["item"], {"inventory": inv})
            commit = res.get("commit")
        else:
            raise DomainError(422, "validation_error", f"Unsupported plan action '{act}'.")

    return {
        "applied": True,
        "summary": entry["summary"],
        "commit": commit,
        "via": via_val,
        "undoable": True,
        "result": res,
    }


def execute_tool(world, name: str, arguments: dict[str, Any] | None = None, *, via_prefix: str = "mcp") -> dict[str, Any]:
    """Execute one named agent tool against `world`."""
    args = dict(arguments or {})
    if name not in TOOL_NAMES:
        raise DomainError(404, "unknown_tool", f"Tool '{name}' does not exist or is not exposed to agents.")
    if name == "locate_item":
        return _locate_item(world, args)
    if name == "search_inventory":
        return _search_inventory(world, args)
    if name == "inspect_place_or_container":
        return _inspect_target(world, args)
    if name == "get_reminders_and_checkups":
        return world.reminders()
    if name == "get_organisation_plan":
        org = world.organise()
        return {
            "out_of_place": [{"id": i["id"], "name": i["name"], "home": i.get("home_place"), "location": i.get("location")}
                             for i in org["out_of_place"]],
            "never_placed": [{"id": i["id"], "name": i["name"]} for i in org["never_placed"]],
            "stale": [{"id": i["id"], "name": i["name"], "location": i.get("location")} for i in org["stale"]],
            "uncategorised": [{"id": u["item"]["id"], "name": u["item"]["name"], "suggestions": u["suggestions"]}
                              for u in org["uncategorised"]],
            "duplicates": [{"a": d["a"]["name"], "b": d["b"]["name"], "similarity": d["similarity"]}
                           for d in org["duplicates"]],
        }
    if name == "get_hot_items_and_health":
        limit = int(args.get("limit") or 12)
        return {"hot_items": world.hot_items(limit), "storage": world.storage_stats()}
    if name == "preview_inventory_action":
        return _preview_action(world, args)
    if name == "apply_inventory_action":
        return _apply_action(world, args, via_prefix=via_prefix)
    raise DomainError(404, "unknown_tool", f"Unknown tool '{name}'.")


def read_resource(world, uri: str) -> dict[str, Any]:
    if uri == "inventory://briefing":
        import json
        return {"uri": uri, "mimeType": "application/json", "text": json.dumps(agent_briefing(world), indent=2)}
    if uri == "inventory://reminders":
        import json
        return {"uri": uri, "mimeType": "application/json", "text": json.dumps(world.reminders(), indent=2)}
    if uri == "inventory://context.md":
        pack = world.context_pack()
        return {"uri": uri, "mimeType": "text/markdown", "text": context_module.render_markdown(pack)}
    raise DomainError(404, "not_found", f"No MCP resource at '{uri}'.")
