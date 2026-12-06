"""Spec 051: Containers, stock quantities, serial/warranty metadata, and proactive reminders."""
from datetime import timedelta

import pytest

from lastseen.util import iso, now

from .conftest import build_room

sc = pytest.mark.scenario


@sc("SC-051-01")
def test_container_packs_items_at_container_location(empty_client):
    room = empty_client.post("/api/locations", json={"name": "Bedroom", "kind": "room"}).json()["id"]
    desk = empty_client.post("/api/locations", json={"name": "Desk", "kind": "zone", "parent": room}).json()["id"]

    pouch = empty_client.post("/api/items", json={
        "name": "Travel pouch", "is_container": True, "location": desk,
    }).json()["id"]
    passport = empty_client.post("/api/items", json={"name": "Passport"}).json()["id"]
    adapter = empty_client.post("/api/items", json={"name": "Travel adapter"}).json()["id"]

    res = empty_client.post(f"/api/containers/{pouch}/items", json={
        "action": "put", "items": [passport, adapter],
    })
    assert res.status_code == 200
    assert res.json()["commit"]

    p_detail = empty_client.get(f"/api/items/{passport}").json()
    assert p_detail["container"] == pouch
    assert p_detail["container_item"]["name"] == "Travel pouch"
    assert p_detail["location"]["id"] == desk

    box_detail = empty_client.get(f"/api/items/{pouch}").json()
    assert box_detail["contents_count"] == 2
    assert {c["id"] for c in box_detail["contents"]} == {passport, adapter}

    search_res = empty_client.get("/api/search?q=passport").json()
    assert "inside Travel pouch" in search_res["results"][0]["answer"]


@sc("SC-051-02")
def test_moving_container_moves_nested_contents_and_undo_restores_both(empty_client):
    room = empty_client.post("/api/locations", json={"name": "Garage", "kind": "room"}).json()["id"]
    shelf_a = empty_client.post("/api/locations", json={"name": "Shelf A", "kind": "zone", "parent": room}).json()["id"]
    bag = empty_client.post("/api/locations", json={"name": "Car trunk", "kind": "virtual"}).json()["id"]

    outer = empty_client.post("/api/items", json={"name": "Tool chest", "is_container": True, "location": shelf_a}).json()["id"]
    inner = empty_client.post("/api/items", json={"name": "Bit case", "is_container": True, "container": outer}).json()["id"]
    driver = empty_client.post("/api/items", json={"name": "Torx driver", "container": inner}).json()["id"]

    # Initially all 3 are on Shelf A
    assert empty_client.get(f"/api/items/{driver}").json()["location"]["id"] == shelf_a

    move = empty_client.post("/api/sightings", json={"item": outer, "location": bag})
    assert move.status_code == 201
    sha = move.json()["commit"]
    assert move.json()["moved_contents"] == 2

    assert empty_client.get(f"/api/items/{outer}").json()["location"]["id"] == bag
    assert empty_client.get(f"/api/items/{inner}").json()["location"]["id"] == bag
    assert empty_client.get(f"/api/items/{driver}").json()["location"]["id"] == bag

    # Undo the move commit -> restores container and nested contents
    undo = empty_client.post(f"/api/commits/{sha}/undo")
    assert undo.status_code == 201
    assert empty_client.get(f"/api/items/{outer}").json()["location"]["id"] == shelf_a
    assert empty_client.get(f"/api/items/{inner}").json()["location"]["id"] == shelf_a
    assert empty_client.get(f"/api/items/{driver}").json()["location"]["id"] == shelf_a


@sc("SC-051-03")
def test_container_cycle_and_non_empty_guards(empty_client):
    room = empty_client.post("/api/locations", json={"name": "Study", "kind": "room"}).json()["id"]
    desk = empty_client.post("/api/locations", json={"name": "Desk", "kind": "zone", "parent": room}).json()["id"]

    a = empty_client.post("/api/items", json={"name": "Box A", "is_container": True, "location": desk}).json()["id"]
    b = empty_client.post("/api/items", json={"name": "Box B", "is_container": True, "container": a}).json()["id"]
    plain = empty_client.post("/api/items", json={"name": "Pen", "location": desk}).json()["id"]

    # Plain item cannot be target container
    r_plain = empty_client.patch(f"/api/items/{b}", json={"container": plain})
    assert r_plain.status_code == 422

    # Self-containment refused
    r_self = empty_client.patch(f"/api/items/{a}", json={"container": a})
    assert r_self.status_code == 422

    # Direct/indirect cycle A inside B refused
    r_cycle = empty_client.patch(f"/api/items/{a}", json={"container": b})
    assert r_cycle.status_code == 422

    # Non-empty container cannot be archived or unmarked as container
    r_arch = empty_client.delete(f"/api/items/{a}")
    assert r_arch.status_code == 409
    r_unmark = empty_client.patch(f"/api/items/{a}", json={"is_container": False})
    assert r_unmark.status_code == 409

    # After taking B out, A can be unmarked/archived
    empty_client.post(f"/api/containers/{a}/items", json={"action": "remove", "items": [b], "to": desk})
    assert empty_client.patch(f"/api/items/{a}", json={"is_container": False}).status_code == 200


@sc("SC-051-04")
def test_stock_quantity_and_adjustments_persist_across_rebuild(world):
    ids = build_room(world)
    aa = world.create_item({
        "name": "AA Batteries",
        "location": ids["shelf"],
        "inventory": {"quantity": 4, "min_quantity": 2, "unit": "cells", "condition": "new"},
    })["id"]

    res = world.adjust_stock(aa, {"delta": -2})
    assert res["inventory"]["quantity"] == 2
    assert res["commit"]

    snap = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == snap
    assert world.store.item(aa)["inventory"]["quantity"] == 2


@sc("SC-051-05")
def test_serial_warranty_and_retailer_without_polluting_plain_items(world):
    ids = build_room(world)
    laptop = world.create_item({
        "name": "Laptop",
        "location": ids["shelf"],
        "purchase": {"price": 1200, "currency": "USD", "date": "2026-01-10",
                     "serial": "SN-42-XYZ", "warranty_until": "2027-01-15", "retailer": "Acme"},
    })["id"]
    plain = world.create_item({
        "name": "Mug",
        "location": ids["shelf"],
        "purchase": {"price": 12, "currency": "EUR"},
    })["id"]

    assert world.store.item(laptop)["purchase"]["serial"] == "SN-42-XYZ"
    assert world.store.item(laptop)["purchase"]["warranty_until"] == "2027-01-15"
    assert world.store.item(laptop)["purchase"]["retailer"] == "Acme"
    assert world.store.item(plain)["purchase"] == {"price": 12.0, "currency": "EUR", "date": None}
    assert world.search("SN-42-XYZ")["results"][0]["item"]["id"] == laptop


@sc("SC-051-06")
def test_reminders_surface_loans_stock_checkups_out_of_place_and_warranties(world):
    ids = build_room(world)
    t_now = now()
    old_time = t_now - timedelta(days=40)

    # 1. Overdue loan
    drill = world.create_item({"name": "Cordless drill", "location": ids["shelf"]}, when=old_time)["id"]
    due_yesterday = (t_now.astimezone().date() - timedelta(days=1)).isoformat()
    world.lend({"item": drill, "person": "Sam", "due": due_yesterday}, when=old_time)

    # 2. Low stock
    bulbs = world.create_item({
        "name": "LED Bulbs",
        "location": ids["shelf"],
        "inventory": {"quantity": 1, "min_quantity": 2, "unit": "bulbs"},
    })["id"]

    # 3. Check-up due
    ext = world.create_item({
        "name": "Fire extinguisher",
        "location": ids["shelf"],
        "inventory": {"check_every_days": 30},
    }, when=old_time)["id"]

    # 4. Out of place (> 1h away from home)
    keys = world.create_item({"name": "Spare keys", "home": ids["shelf"], "location": ids["bag"]},
                             when=t_now - timedelta(hours=3))["id"]

    # 5. Expiring warranty (10 days from today)
    soon = (t_now.astimezone().date() + timedelta(days=10)).isoformat()
    cam = world.create_item({
        "name": "Camera",
        "location": ids["shelf"],
        "purchase": {"warranty_until": soon},
    })["id"]

    rem = world.reminders(at=t_now)
    kinds = {r["kind"]: r for r in rem["items"]}
    assert set(kinds) >= {"overdue_loan", "low_stock", "checkup_due", "out_of_place", "warranty_expiring"}
    assert kinds["overdue_loan"]["item_id"] == drill
    assert kinds["low_stock"]["item_id"] == bulbs
    assert kinds["checkup_due"]["item_id"] == ext
    assert kinds["out_of_place"]["item_id"] == keys
    assert kinds["warranty_expiring"]["item_id"] == cam


@sc("SC-051-07")
def test_rebuild_equals_snapshot_with_containers_and_inventory_metadata(world):
    ids = build_room(world)
    box = world.create_item({"name": "Storage bin", "is_container": True, "location": ids["shelf"]})["id"]
    item = world.create_item({
        "name": "Multimeter",
        "container": box,
        "inventory": {"quantity": 1, "min_quantity": 1, "unit": "unit", "check_every_days": 90, "condition": "good"},
        "purchase": {"serial": "MM-900", "warranty_until": "2028-05-01"},
    })["id"]
    world.record_sighting({"item": box, "location": ids["bag"]})
    assert world.store.item(item)["last_seen"]["location"] == ids["bag"]

    snap = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == snap
