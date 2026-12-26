"""Spec 052: Local stdio MCP server, HTTP agent API, two-step preview->apply, and Via attribution."""
import json
from datetime import timedelta

import pytest

from lastseen.api import create_app
from lastseen.mcp_server import handle_request
from lastseen.util import now
from lastseen.worldrepo import split_message

from .conftest import build_room, git

sc = pytest.mark.scenario


@sc("SC-052-01")
def test_mcp_initialize_lists_tools_resources_and_prompts(world):
    build_room(world)
    init = handle_request(world, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
    assert init["result"]["serverInfo"]["name"] == "lastseen-inventory"
    assert handle_request(world, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    tools = handle_request(world, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    by_name = {t["name"]: t for t in tools}
    assert {"locate_item", "search_inventory", "inspect_place_or_container",
            "get_reminders_and_checkups", "get_organisation_plan", "get_hot_items_and_health",
            "preview_inventory_action", "apply_inventory_action"} <= set(by_name)
    assert by_name["locate_item"]["annotations"]["readOnlyHint"] is True
    assert by_name["apply_inventory_action"]["annotations"]["readOnlyHint"] is False

    resources = handle_request(world, {"jsonrpc": "2.0", "id": 3, "method": "resources/list"})["result"]["resources"]
    assert {r["uri"] for r in resources} == {
        "inventory://briefing",
        "inventory://reminders",
        "inventory://context.md",
        "inventory://index.md",
        "inventory://lists",
    }
    read_res = handle_request(world, {"jsonrpc": "2.0", "id": 4, "method": "resources/read",
                                      "params": {"uri": "inventory://briefing"}})
    assert "summary" in json.loads(read_res["result"]["contents"][0]["text"])

    prompts = handle_request(world, {"jsonrpc": "2.0", "id": 5, "method": "prompts/list"})["result"]["prompts"]
    assert len(prompts) == 3
    p_get = handle_request(world, {"jsonrpc": "2.0", "id": 6, "method": "prompts/get",
                                   "params": {"name": "locate-item", "arguments": {"item": "Passport"}}})
    assert "Passport" in p_get["result"]["messages"][0]["content"]["text"]


@sc("SC-052-02")
def test_mcp_readonly_tools_leave_head_unchanged(world):
    ids = build_room(world)
    pouch = world.create_item({"name": "Travel pouch", "is_container": True, "location": ids["shelf"]})["id"]
    world.create_item({"name": "Passport", "container": pouch})
    world.create_item({"name": "Batteries", "location": ids["ntop"], "inventory": {"quantity": 1, "min_quantity": 2}})
    head_before = world.repo.head()

    for tool, args in [
        ("locate_item", {"query": "passport"}),
        ("search_inventory", {"filter": "low_stock"}),
        ("inspect_place_or_container", {"target": pouch}),
        ("inspect_place_or_container", {"target": ids["desk"]}),
        ("get_reminders_and_checkups", {}),
        ("get_organisation_plan", {}),
        ("get_hot_items_and_health", {"limit": 5}),
    ]:
        reply = handle_request(world, {"jsonrpc": "2.0", "id": 10, "method": "tools/call",
                                       "params": {"name": tool, "arguments": args}})
        assert reply["result"]["isError"] is False
        assert world.repo.head() == head_before


@sc("SC-052-03")
def test_mcp_two_step_preview_apply_and_token_guards(world):
    ids = build_room(world)
    keys = world.create_item({"name": "House keys", "location": ids["shelf"]})["id"]
    head_before = world.repo.head()

    # Step 1: preview does not mutate HEAD
    prev = handle_request(world, {
        "jsonrpc": "2.0", "id": 20, "method": "tools/call",
        "params": {"name": "preview_inventory_action",
                   "arguments": {"action": "quick", "sentence": "put house keys in the bag"}},
    })["result"]
    assert prev["isError"] is False
    token = prev["structuredContent"]["token"]
    assert world.repo.head() == head_before

    # Step 2: apply creates one attributed commit
    applied = handle_request(world, {
        "jsonrpc": "2.0", "id": 21, "method": "tools/call",
        "params": {"name": "apply_inventory_action",
                   "arguments": {"token": token, "client_name": "claude-desktop"}},
    })["result"]
    assert applied["isError"] is False
    sha = applied["structuredContent"]["commit"]
    assert sha and sha != head_before
    assert world.store.item(keys)["last_seen"]["location"] == ids["bag"]
    _, _, trailers = split_message(git(world, "show", "-s", "--format=%B", sha))
    assert trailers["Via"].startswith("mcp claude-desktop ")

    # Reusing the same token fails
    reused = handle_request(world, {
        "jsonrpc": "2.0", "id": 22, "method": "tools/call",
        "params": {"name": "apply_inventory_action", "arguments": {"token": token}},
    })["result"]
    assert reused["isError"] is True
    assert reused["structuredContent"]["error"] == "invalid_token"

    # Expired token fails
    prev2 = handle_request(world, {
        "jsonrpc": "2.0", "id": 23, "method": "tools/call",
        "params": {"name": "preview_inventory_action",
                   "arguments": {"action": "confirm_still_there", "item": keys}},
    })["result"]["structuredContent"]["token"]
    world._agent_previews[prev2]["expires_at"] = now() - timedelta(minutes=1)
    expired = handle_request(world, {
        "jsonrpc": "2.0", "id": 24, "method": "tools/call",
        "params": {"name": "apply_inventory_action", "arguments": {"token": prev2}},
    })["result"]
    assert expired["isError"] is True
    assert expired["structuredContent"]["error"] == "expired_token"


@sc("SC-052-04")
def test_no_destructive_tools_exposed(empty_client):
    res = empty_client.get("/api/agent/tools")
    assert res.status_code == 200
    tools = res.json()["tools"]
    names = {t["name"] for t in tools}
    assert all(t["annotations"]["destructiveHint"] is False for t in tools)
    assert not any(bad in n for n in names for bad in ("delete", "archive", "reset", "leave_sample", "seed"))


@sc("SC-052-05")
def test_http_agent_briefing_and_write_header_guard(empty_client, tmp_path):
    room = empty_client.post("/api/locations", json={"name": "Office", "kind": "room"}).json()["id"]
    desk = empty_client.post("/api/locations", json={"name": "Desk", "kind": "zone", "parent": room}).json()["id"]
    empty_client.post("/api/items", json={"name": "USB-C Hub", "location": desk})

    brief = empty_client.get("/api/agent/briefing")
    assert brief.status_code == 200
    assert brief.json()["summary"]["items"] == 1

    # Write header X-Lastseen: 1 is required by LocalOnly middleware
    from fastapi.testclient import TestClient
    raw_client = TestClient(create_app(empty_client.app.state.world.data_dir, web_dist=tmp_path / "no-dist"), base_url="http://127.0.0.1")
    no_hdr = raw_client.post("/api/agent/call", json={"tool": "get_reminders_and_checkups", "arguments": {}})
    assert no_hdr.status_code == 403

    ok_read = empty_client.post("/api/agent/call", json={"tool": "locate_item", "arguments": {"query": "usb-c"}})
    assert ok_read.status_code == 200
    assert ok_read.json()["matches"][0]["name"] == "USB-C Hub"


@sc("SC-052-06")
def test_history_filters_by_mcp_and_agent_via(empty_client):
    room = empty_client.post("/api/locations", json={"name": "Hall", "kind": "room"}).json()["id"]
    bowl = empty_client.post("/api/locations", json={"name": "Key bowl", "kind": "zone", "parent": room}).json()["id"]
    bag = empty_client.post("/api/locations", json={"name": "Bag", "kind": "virtual"}).json()["id"]
    keys = empty_client.post("/api/items", json={"name": "Keys", "location": bowl}).json()["id"]

    # Commit via HTTP agent bridge (Via: agent ...)
    p1 = empty_client.post("/api/agent/call", json={
        "tool": "preview_inventory_action",
        "arguments": {"action": "quick", "sentence": "put keys in the bag"},
    }).json()["token"]
    a1 = empty_client.post("/api/agent/call", json={
        "tool": "apply_inventory_action",
        "arguments": {"token": p1},
        "client": "home-inventory-agent",
    })
    assert a1.status_code == 200
    assert a1.json()["via"].startswith("agent home-inventory-agent ")

    # Commit via MCP server (Via: mcp ...)
    w = empty_client.app.state.world
    p2 = handle_request(w, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "preview_inventory_action",
                   "arguments": {"action": "confirm_still_there", "item": keys, "location": bag}},
    })["result"]["structuredContent"]["token"]
    handle_request(w, {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "apply_inventory_action", "arguments": {"token": p2, "client_name": "gemini-cli"}},
    })

    agent_commits = empty_client.get("/api/commits?via=agent").json()["commits"]
    mcp_commits = empty_client.get("/api/commits?via=mcp").json()["commits"]
    assert len(agent_commits) == 1 and agent_commits[0]["via"].startswith("agent ")
    assert len(mcp_commits) == 1 and mcp_commits[0]["via"].startswith("mcp ")
    assert empty_client.get("/api/commits?via=robot").status_code == 422
