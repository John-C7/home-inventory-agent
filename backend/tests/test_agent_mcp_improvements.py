"""Targeted tests for feat/agent-mcp improvements across agent_tools, mcp_server, context, and quick."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import timedelta

import pytest

from lastseen import agent_tools
from lastseen.context import parse_journal, render_markdown
from lastseen.errors import DomainError
from lastseen.mcp_server import handle_request
from lastseen.service import World
from lastseen.util import now
from lastseen.worldrepo import split_message

from .conftest import build_room, git


# ── Task 1: agent_tools.py ────────────────────────────────────────────────────

def test_apply_undoable_flag_accurate_per_action_type(world):
    ids = build_room(world)
    aa = world.create_item({
        "name": "AA Batteries",
        "location": ids["shelf"],
        "inventory": {"quantity": 4, "min_quantity": 2, "unit": "cells"},
    })["id"]

    # set_stock is a catalogue edit -> undoable is False
    p_stock = agent_tools.execute_tool(world, "preview_inventory_action", {
        "action": "set_stock", "item": aa, "quantity": 6,
    })
    a_stock = agent_tools.execute_tool(world, "apply_inventory_action", {
        "token": p_stock["token"], "client_name": "test-agent",
    })
    assert a_stock["commit"]
    assert a_stock["undoable"] is False

    # set_checkup_days is a catalogue edit -> undoable is False
    p_chk = agent_tools.execute_tool(world, "preview_inventory_action", {
        "action": "set_checkup_days", "item": aa, "quantity": 30,
    })
    a_chk = agent_tools.execute_tool(world, "apply_inventory_action", {
        "token": p_chk["token"], "client_name": "test-agent",
    })
    assert a_chk["commit"]
    assert a_chk["undoable"] is False

    # confirm_still_there is a sighting (move) -> undoable is True
    p_move = agent_tools.execute_tool(world, "preview_inventory_action", {
        "action": "confirm_still_there", "item": aa, "location": ids["bag"],
    })
    a_move = agent_tools.execute_tool(world, "apply_inventory_action", {
        "token": p_move["token"], "client_name": "test-agent",
    })
    assert a_move["commit"]
    assert a_move["undoable"] is True

    # undo_commit creates an undo commit -> undoable is False
    p_undo = agent_tools.execute_tool(world, "preview_inventory_action", {
        "action": "undo_commit", "commit": a_move["commit"],
    })
    a_undo = agent_tools.execute_tool(world, "apply_inventory_action", {
        "token": p_undo["token"], "client_name": "test-agent",
    })
    assert a_undo["commit"]
    assert a_undo["undoable"] is False
    assert world.store.item(aa)["last_seen"]["location"] == ids["shelf"]


def test_resolve_item_strict_rejects_ambiguous_hits_and_allows_exact_alias(world):
    ids = build_room(world)
    world.create_item({"name": "Phone charger", "location": ids["shelf"]})
    world.create_item({"name": "Laptop charger", "location": ids["ntop"], "aliases": ["main brick"]})

    # Non-strict mode still picks top hit
    non_strict = agent_tools._resolve_item(world, "charger", strict=False)
    assert non_strict["id"] in {"phone-charger", "laptop-charger"}

    # Strict mode raises ambiguous_item with candidates
    with pytest.raises(DomainError) as exc_info:
        agent_tools.execute_tool(world, "preview_inventory_action", {
            "action": "confirm_still_there", "item": "charger", "location": ids["bag"],
        })
    assert exc_info.value.status == 422
    assert exc_info.value.code == "ambiguous_item"
    candidates = exc_info.value.extra.get("candidates")
    assert candidates and len(candidates) >= 2
    assert {c["id"] for c in candidates} >= {"phone-charger", "laptop-charger"}

    # Exact alias match (case-insensitive) succeeds even in strict mode
    exact_alias = agent_tools.execute_tool(world, "preview_inventory_action", {
        "action": "confirm_still_there", "item": "MAIN BRICK", "location": ids["bag"],
    })
    assert exact_alias["plan"]["item"] == "laptop-charger"


def test_stale_preview_rejected_when_head_changes(world):
    ids = build_room(world)
    keys = world.create_item({"name": "House keys", "location": ids["shelf"]})["id"]
    head_before = world.repo.fast_head()

    prev = agent_tools.execute_tool(world, "preview_inventory_action", {
        "action": "confirm_still_there", "item": keys, "location": ids["bag"],
    })
    assert prev["base_head"] == head_before

    # Unrelated write advances HEAD
    world.create_item({"name": "Notebook", "location": ids["ntop"]})
    assert world.repo.fast_head() != head_before

    with pytest.raises(DomainError) as exc_info:
        agent_tools.execute_tool(world, "apply_inventory_action", {
            "token": prev["token"], "client_name": "stale-test",
        })
    assert exc_info.value.status == 409
    assert exc_info.value.code == "stale_preview"
    # Item was NOT moved
    assert world.store.item(keys)["last_seen"]["location"] == ids["shelf"]


def test_new_agent_write_actions_loan_return_miss_undo_journal(world):
    ids = build_room(world)
    drill = world.create_item({"name": "Cordless drill", "home": ids["shelf"], "location": ids["shelf"]})["id"]
    tomorrow = (now().astimezone().date() + timedelta(days=1)).isoformat()

    # 1. record_loan
    p_loan = agent_tools.execute_tool(world, "preview_inventory_action", {
        "action": "record_loan", "item": drill, "person": "Sam", "due": tomorrow, "direction": "out",
    })
    a_loan = agent_tools.execute_tool(world, "apply_inventory_action", {
        "token": p_loan["token"], "client_name": "claude",
    })
    assert a_loan["applied"] is True and a_loan["undoable"] is True
    assert world.store.open_loans_by_item()[drill]["due"] == tomorrow
    _, _, trailers = split_message(git(world, "show", "-s", "--format=%B", a_loan["commit"]))
    assert trailers["Via"].startswith("mcp claude ")

    # 2. return_loan
    p_ret = agent_tools.execute_tool(world, "preview_inventory_action", {
        "action": "return_loan", "item": drill, "location": ids["ntop"],
    })
    a_ret = agent_tools.execute_tool(world, "apply_inventory_action", {
        "token": p_ret["token"], "client_name": "claude",
    })
    assert a_ret["applied"] is True and a_ret["undoable"] is True
    assert drill not in world.store.open_loans_by_item()
    assert world.store.item(drill)["last_seen"]["location"] == ids["ntop"]

    # 3. log_search_miss
    p_miss = agent_tools.execute_tool(world, "preview_inventory_action", {
        "action": "log_search_miss", "item": drill, "location": ids["bag"],
    })
    a_miss = agent_tools.execute_tool(world, "apply_inventory_action", {
        "token": p_miss["token"], "client_name": "claude",
    })
    assert a_miss["applied"] is True and a_miss["undoable"] is True
    assert world.store.checks_for(drill)[-1]["location"] == ids["bag"]

    # 4. import_journal (use current minute+1 so its timestamp is newer than return_loan)
    t = (now() + timedelta(minutes=1)).replace(second=0)
    jtext = f"## Journal\n- {t:%Y-%m-%d %H:%M} · put cordless drill in the bag\n"
    p_j = agent_tools.execute_tool(world, "preview_inventory_action", {
        "action": "import_journal", "journal_text": jtext,
    })
    a_j = agent_tools.execute_tool(world, "apply_inventory_action", {
        "token": p_j["token"], "client_name": "claude",
    })
    assert a_j["applied"] is True and a_j["undoable"] is True
    assert a_j["result"]["count"] == 1
    assert world.store.item(drill)["last_seen"]["location"] == ids["bag"]

    # Snapshot invariant holds after all writes
    snap = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == snap


def test_suggest_from_calendar_tool_is_readonly(world):
    ids = build_room(world)
    office = world.create_location({"name": "Office", "kind": "virtual"})["id"]
    keys = world.create_item({"name": "Keys", "location": ids["shelf"]})["id"]
    world.create_list({"name": "Gym Bag", "items": [keys], "target": ids["bag"]})
    world.create_routine({"name": "Office Day", "items": [{"item": keys}], "place": office})
    head_before = world.repo.head()

    ics = (
        "BEGIN:VCALENDAR\r\n"
        "BEGIN:VEVENT\r\n"
        "SUMMARY:Morning Gym Workout\r\n"
        "DTSTART:20261005T070000Z\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    res = agent_tools.execute_tool(world, "suggest_from_calendar", {"ics_text": ics})
    assert res["auto_applied"] is False
    assert res["events_scanned"] == 1
    assert len(res["suggestions"]) == 1
    assert res["suggestions"][0]["matched_lists"][0]["name"] == "Gym Bag"
    assert world.repo.head() == head_before

    # Also accepts event dicts directly
    res2 = agent_tools.execute_tool(world, "suggest_from_calendar", {
        "events": [{"summary": "Office standup", "start": "2026-10-06T09:00:00Z"}],
    })
    assert res2["suggestions"][0]["matched_routines"][0]["name"] == "Office Day"
    assert world.repo.head() == head_before


# ── Task 2: mcp_server.py hardening & resource templates ──────────────────────

def test_mcp_malformed_requests_return_jsonrpc_errors_without_crashing(world):
    build_room(world)
    assert handle_request(world, ["not", "a", "dict"])["error"]["code"] == -32600
    assert handle_request(world, "hello")["error"]["code"] == -32600
    assert handle_request(world, {"jsonrpc": "2.0", "id": 1, "method": 123})["error"]["code"] == -32600
    assert handle_request(world, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": "bad"})["error"]["code"] == -32602
    assert handle_request(world, {
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "locate_item", "arguments": ["not-a-dict"]},
    })["error"]["code"] == -32602

    # ValueError inside tool call is caught and returned as isError=True (not uncaught crash)
    bad_limit = handle_request(world, {
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "search_inventory", "arguments": {"limit": "not-an-int"}},
    })
    assert bad_limit["result"]["isError"] is True
    assert bad_limit["result"]["structuredContent"]["error"] == "ValueError"


def test_mcp_resources_and_templates(world):
    ids = build_room(world)
    pouch = world.create_item({"name": "Travel pouch", "is_container": True, "location": ids["shelf"]})["id"]
    passport = world.create_item({"name": "Travel Passport", "container": pouch})["id"]
    world.create_list({"name": "Trip", "items": [passport], "target": ids["bag"]})
    head_before = world.repo.head()

    init = handle_request(world, {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init["result"]["capabilities"]["resources"]["listChanged"] is False

    res_list = handle_request(world, {"jsonrpc": "2.0", "id": 2, "method": "resources/list"})["result"]["resources"]
    uris = {r["uri"] for r in res_list}
    assert {"inventory://index.md", "inventory://lists"} <= uris

    tpl_list = handle_request(world, {"jsonrpc": "2.0", "id": 3, "method": "resources/templates/list"})["result"]["resourceTemplates"]
    tpl_uris = {t["uriTemplate"] for t in tpl_list}
    assert tpl_uris == {"inventory://items/{id}", "inventory://places/{id}"}

    idx_md = handle_request(world, {"jsonrpc": "2.0", "id": 4, "method": "resources/read",
                                    "params": {"uri": "inventory://index.md"}})["result"]["contents"][0]
    assert idx_md["mimeType"] == "text/markdown"
    assert "## Rooms" in idx_md["text"]
    assert "Reminders:" in idx_md["text"]

    lists_res = handle_request(world, {"jsonrpc": "2.0", "id": 5, "method": "resources/read",
                                       "params": {"uri": "inventory://lists"}})["result"]["contents"][0]
    lists_data = json.loads(lists_res["text"])
    assert lists_data["lists"][0]["name"] == "Trip"
    assert "routines" in lists_data

    # URL-decoded item and place template reads
    item_res = handle_request(world, {"jsonrpc": "2.0", "id": 6, "method": "resources/read",
                                      "params": {"uri": f"inventory://items/{passport}"}})["result"]["contents"][0]
    assert json.loads(item_res["text"])["name"] == "Travel Passport"

    place_res = handle_request(world, {"jsonrpc": "2.0", "id": 7, "method": "resources/read",
                                       "params": {"uri": f"inventory://places/{ids['shelf']}"}})["result"]["contents"][0]
    assert json.loads(place_res["text"])["id"] == ids["shelf"]

    # Missing template item returns JSON-RPC -32002
    missing = handle_request(world, {"jsonrpc": "2.0", "id": 8, "method": "resources/read",
                                     "params": {"uri": "inventory://items/does-not-exist"}})
    assert missing["error"]["code"] == -32002

    # All reads left git HEAD unchanged
    assert world.repo.head() == head_before


def test_mcp_stdio_survives_non_object_json_line(tmp_path):
    data = tmp_path / "data"
    w = World(data)
    build_room(w)
    w.store.close()

    env = {**os.environ, "LASTSEEN_DATA": str(data)}
    proc = subprocess.Popen(
        [sys.executable, "-m", "lastseen.cli", "--data", str(data), "mcp"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", env=env,
    )
    try:
        proc.stdin.write("[1, 2, 3]\n")
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 9, "method": "ping"}) + "\n")
        proc.stdin.flush()
        first = json.loads(proc.stdout.readline())
        second = json.loads(proc.stdout.readline())
        assert first["error"]["code"] == -32600
        assert second["id"] == 9 and second["result"] == {}
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)


# ── Task 3: context.py parity & ADR-0009 privacy ──────────────────────────────

def test_context_pack_and_markdown_parity_and_privacy(world):
    # Empty world stays clean (no empty Reminders / Lists & Routines sections)
    empty_md = render_markdown(world.context_pack())
    assert "## Reminders" not in empty_md
    assert "## Lists & Routines" not in empty_md

    ids = build_room(world)
    pouch = world.create_item({"name": "Travel pouch", "is_container": True, "location": ids["shelf"]})["id"]
    passport = world.create_item({
        "name": "Passport",
        "container": pouch,
        "inventory": {"check_every_days": 90},
        "purchase": {"price": 150, "currency": "USD", "retailer": "SecretShop", "warranty_until": "2030-05-01"},
    })["id"]
    world.create_item({
        "name": "AA Batteries",
        "location": ids["shelf"],
        "inventory": {"quantity": 1, "min_quantity": 4, "unit": "cells"},
    })
    world.create_list({"name": "Travel kit", "items": [passport], "target": ids["bag"]})
    world.create_routine({"name": "Airport Run", "items": [{"item": passport}], "place": ids["bag"]})

    pack = world.context_pack()
    md = render_markdown(pack)

    # Privacy (ADR-0009): no price, retailer, geometry, photo, or token anywhere
    serialized = json.dumps(pack)
    for forbidden in ("price", "SecretShop", "retailer", "geometry", '"photo"', "blob"):
        assert forbidden not in serialized, f"leaked {forbidden}"
        assert forbidden not in md, f"leaked {forbidden} in markdown"

    # Parity fields on things
    assert "in Travel pouch" in md
    assert "container (1 item)" in md
    assert "stock: 1/4 cells" in md
    assert "check every 90d" in md
    assert "warranty until 2030-05-01" in md

    # Compact new sections appear when non-empty
    assert "## Reminders" in md
    assert "## Lists & Routines" in md
    assert "Travel kit" in md
    assert "Airport Run" in md

    # Still does not emit accidental journal lines
    assert parse_journal(md) == []


# ── Task 4: quick.py GIVE_BACK & container target support ─────────────────────

def test_quick_put_and_pack_into_container_item(world):
    ids = build_room(world)
    pouch = world.create_item({
        "name": "Travel pouch", "is_container": True, "location": ids["shelf"],
        "aliases": ["passport wallet"],
    })["id"]
    passport = world.create_item({"name": "Passport", "location": ids["ntop"]})["id"]

    # Preview put into container by exact name
    prev = world.quick_parse("put passport in travel pouch")
    assert prev["ready"] is True
    assert prev["intent"] == "seen"
    assert prev["place"] is None
    assert prev["container"]["id"] == pouch
    assert prev["summary"] == "Passport → inside Travel pouch"

    # Apply packs passport using world.container_items semantics
    applied = world.quick("put passport in travel pouch", apply=True)
    assert applied["applied"] is True and applied["commit"]
    assert world.store.item(passport)["container"] == pouch
    assert world.store.item(passport)["last_seen"]["location"] == ids["shelf"]

    # Pack verb + alias match also works
    adapter = world.create_item({"name": "Travel adapter", "location": ids["ntop"]})["id"]
    pack_res = world.quick("pack travel adapter in passport wallet", apply=True)
    assert pack_res["applied"] is True
    assert world.store.item(adapter)["container"] == pouch

    # Self-containment is rejected at preview time
    cycle_prev = world.quick_parse("put travel pouch in travel pouch")
    assert cycle_prev["ready"] is False
    assert cycle_prev["problems"]

    # Snapshot invariant holds
    snap = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == snap


def test_quick_give_back_both_word_orders(world):
    ids = build_room(world)
    tent = world.create_item({"name": "Camping tent", "location": ids["shelf"]})["id"]
    world.lend({"item": tent, "person": "Priya", "direction": "in"})

    p1 = world.quick_parse("gave back the camping tent to priya")
    p2 = world.quick_parse("gave the camping tent back to priya")
    p3 = world.quick_parse("returned the camping tent to priya")
    for p in (p1, p2, p3):
        assert p["intent"] == "loan_return"
        assert p["ready"] is True
        assert p["item_ids"] == [tent]
