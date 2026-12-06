"""Spec 001: item catalogue and category taxonomy."""
import pytest

from lastseen.service import DomainError

from .conftest import git

sc = pytest.mark.scenario


@sc("SC-001-01")
def test_create_item_with_explicit_category(world):
    item = world.create_item({"name": "Steve Madden watch", "brand": "Steve Madden", "category": "watches"})
    assert item["id"] == "steve-madden-watch"
    assert item["category_source"] == "manual"
    assert (world.repo.root / "items/steve-madden-watch.yaml").exists()
    assert git(world, "log", "-1", "--format=%s").strip() == "item: add Steve Madden watch"
    assert item["commit"] == git(world, "rev-parse", "HEAD").strip()


@sc("SC-001-02")
@pytest.mark.parametrize("name, expected", [
    ("Steve Madden watch", "watches"),
    ("Anker 65W USB-C charger", "chargers-cables"),
    ("Apple Watch Series 9", "wearables"),
])
def test_category_suggestion(world, name, expected):
    best = world.suggest_category(name)[0]
    assert best["category"] == expected
    if expected == "watches":
        assert best["path"] == ["Accessories", "Watches"]


@sc("SC-001-03")
def test_missing_category_uses_suggestion_or_other(world):
    item = world.create_item({"name": "Sony WH-1000XM5 headphones"})
    assert (item["category"], item["category_source"]) == ("audio", "suggested")
    other = world.create_item({"name": "Umbrella"})
    assert other["category"] == "other"


@sc("SC-001-04")
def test_duplicate_names_get_distinct_ids(world):
    world.create_item({"name": "USB-C charger"})
    second = world.create_item({"name": "USB-C charger"})
    assert second["id"] == "usb-c-charger-2"
    dupes = world.organise()["duplicates"]
    assert {dupes[0]["a"]["id"], dupes[0]["b"]["id"]} == {"usb-c-charger", "usb-c-charger-2"}


@sc("SC-001-05")
def test_category_tree_counts_include_descendants(world):
    for name in ("Watch A", "Watch B"):
        world.create_item({"name": name, "category": "watches"})
    world.create_item({"name": "Glasses", "category": "eyewear"})
    tree = {c["id"]: c for c in world.category_tree()}
    accessories = tree["accessories"]
    assert accessories["item_count"] == 3
    assert {c["id"]: c["item_count"] for c in accessories["children"]}["watches"] == 2


@sc("SC-001-06")
def test_non_empty_category_cannot_be_deleted(world):
    world.create_item({"name": "Watch", "category": "watches"})
    with pytest.raises(DomainError) as err:
        world.delete_category("watches")
    assert (err.value.status, err.value.code) == (409, "category_not_empty")
    assert err.value.extra["items"] == 1


@sc("SC-001-07")
def test_behaviour_is_inherited(world):
    child = world.create_category({"name": "Spare keys", "parent": "keys-access"})
    node = next(c for c in world.category_tree() if c["id"] == "keys-access")["children"][0]
    assert node["id"] == child["id"]
    assert node["effective"]["stickiness_hours"] == 12
    assert world.effective("other")["stickiness_hours"] == 48  # root default


@sc("SC-001-08")
def test_archive_keeps_history(world):
    world.create_item({"name": "Old phone", "category": "computing"})
    world.update_item("old-phone", {"notes": "cracked screen"})
    world.archive_item("old-phone")
    assert all(i["id"] != "old-phone" for i in world.list_items())
    assert world.search("old phone")["results"] == []
    assert [v["change"] for v in world.versions("old-phone")] == ["edited", "edited", "created"]


@sc("SC-001-09")
@pytest.mark.parametrize("body, code", [
    ({"name": "   "}, "validation_error"),
    ({"name": "Thing", "category": "nope"}, "unknown_category"),
])
def test_validation(world, body, code):
    with pytest.raises(DomainError) as err:
        world.create_item(body)
    assert (err.value.status, err.value.code) == (422, code)


def test_category_cycle_and_depth_rules(world):
    a = world.create_category({"name": "Level two", "parent": "accessories"})
    b = world.create_category({"name": "Level three", "parent": a["id"]})
    with pytest.raises(DomainError) as err:
        world.create_category({"name": "Level four", "parent": b["id"]})
    assert err.value.code == "too_deep"
    with pytest.raises(DomainError) as err:
        world.update_category("accessories", {"parent": a["id"]})
    assert err.value.code == "cycle"
