"""Spec 017: wardrobe, outfits, laundry and outfit suggestions."""
from datetime import date, timedelta

import pytest
import yaml

from .conftest import git
from lastseen.errors import DomainError
from lastseen.util import now
from lastseen.wardrobe import laundry_state, season_of


def garment(world, name, category=None, **extra):
    return world.create_item({"name": name, **({"category": category} if category else {}), **extra})["id"]


@pytest.mark.scenario("SC-017-01")
@pytest.mark.parametrize("name,expected", [
    ("White tee", "tops"), ("Grey hoodie", "tops"), ("Black t-shirt", "tops"), ("Blue jeans", "bottoms"),
    ("Rain jacket", "outerwear"), ("White sneakers", "footwear"), ("Wool beanie", "hats-scarves"),
])
def test_clothes_land_in_clothing_subcategories(world, name, expected):
    item = world.create_item({"name": name})
    assert item["category"] == expected and item["garment"] is True
    assert item["category_path"][0] == "Clothing"


@pytest.mark.scenario("SC-017-02")
def test_wardrobe_and_purchase_fields(world):
    iid = garment(world, "Blue jeans", "bottoms",
                  wardrobe={"size": "32/32", "seasons": ["Winter", "autumn"], "occasions": ["Casual"]},
                  purchase={"price": "89.5", "currency": "eur", "date": "2026-03-14"})
    doc = yaml.safe_load((world.repo.root / f"items/{iid}.yaml").read_text())
    assert doc["wardrobe"] == {"size": "32/32", "material": "", "seasons": ["autumn", "winter"],
                               "occasions": ["casual"]}
    assert doc["purchase"] == {"price": 89.5, "currency": "EUR", "date": "2026-03-14"}
    plain = world.create_item({"name": "Umbrella"})["id"]
    text = (world.repo.root / f"items/{plain}.yaml").read_text()
    assert "wardrobe" not in text and "purchase" not in text             # empty blocks stay out of the file
    for bad in ({"seasons": ["monsoon"]},):
        with pytest.raises(DomainError):
            world.update_item(iid, {"wardrobe": bad})
    for bad in ({"price": "lots"}, {"price": 5, "currency": "EURO"}, {"price": 5, "date": "14/03/2026"}):
        with pytest.raises(DomainError):
            world.update_item(iid, {"purchase": bad})


@pytest.mark.scenario("SC-017-03")
def test_outfits_are_commits(world):
    shirt, chinos, boots = (garment(world, n) for n in ("Oxford shirt", "Black chinos", "Brown boots"))
    out = world.create_outfit({"name": "Office blue", "items": [shirt, chinos, boots], "occasion": "work"})
    assert out["id"] == "office-blue" and out["wears"] == 0
    assert git(world, "log", "-1", "--format=%s").strip() == "outfit: add Office blue (3 items)"
    assert world.repo.read_yaml("outfits.yaml")[0]["items"] == [shirt, chinos, boots]
    with pytest.raises(DomainError):
        world.create_outfit({"name": "Nothing", "items": []})
    with pytest.raises(DomainError):
        world.create_outfit({"name": "Ghost", "items": ["no-such-item"]})
    with pytest.raises(DomainError):
        world.create_outfit({"name": "", "items": [shirt]})
    world.archive_outfit("office-blue")
    assert world.list_outfits() == []
    assert world.repo.read_yaml("outfits.yaml")[0]["archived"] is True


@pytest.mark.scenario("SC-017-04")
def test_wearing_an_outfit_logs_every_piece_in_one_commit(world):
    ids = [garment(world, n) for n in ("Oxford shirt", "Black chinos", "Brown boots")]
    world.create_outfit({"name": "Office blue", "items": ids})
    before = int(git(world, "rev-list", "--count", "HEAD"))
    res = world.wear_outfit("office-blue", {})
    assert res["count"] == 3 and int(git(world, "rev-list", "--count", "HEAD")) == before + 1
    assert git(world, "log", "-1", "--format=%s").strip() == "wore: Office blue (3 items)"
    today = world.today()
    assert {u["item"]["id"] for u in today["used"]} == set(ids)
    assert all(u["uses"][0]["source"] == "outfit" and u["uses"][0]["outfit"] == "office-blue" for u in today["used"])
    assert world.outfit_view("office-blue")["wears"] == 1


@pytest.mark.scenario("SC-017-05")
def test_laundry_states(world):
    tee = garment(world, "White tee")                     # tops: wash after 1 wear
    jeans = garment(world, "Blue jeans")                  # bottoms: after 4
    shoes = garment(world, "White sneakers")              # footwear: never
    t = now()
    world.wear_items({"items": [tee, jeans, shoes], "worn_at": (t - timedelta(days=2)).isoformat()})
    rows = {r["item"]["id"]: r["laundry"] for r in world.wardrobe()["garments"]}
    assert rows[tee]["state"] == "needs_wash" and rows[tee]["limit"] == 1
    assert rows[jeans] == {"state": "worn", "wears_since_wash": 1, "limit": 4, "last_washed": None}
    assert rows[shoes]["state"] == "n/a"
    world.record_washes({"items": [tee], "washed_at": (t - timedelta(days=1)).isoformat()})
    rows = {r["item"]["id"]: r["laundry"] for r in world.wardrobe()["garments"]}
    assert rows[tee]["state"] == "clean" and rows[tee]["wears_since_wash"] == 0
    assert git(world, "log", "-1", "--format=%s").strip() == "washed: White tee"
    assert laundry_state(4, 4) == "needs_wash" and laundry_state(3, 4) == "worn" and laundry_state(0, 0) == "n/a"


@pytest.mark.scenario("SC-017-06")
def test_wardrobe_read_model(sample):
    wd = sample.wardrobe("30d")
    assert wd["totals"]["garments"] == 15
    assert 0 < wd["totals"]["rotation"] <= 1
    assert wd["totals"]["value"] == {"EUR": 1089.0}                      # per currency, never converted
    boots = next(r for r in wd["garments"] if r["item"]["id"] == "brown-boots")
    assert boots["cost_per_wear"] == round(160 / boots["wears_total"], 2)
    assert wd["most_worn"][0]["wears_period"] >= wd["most_worn"][-1]["wears_period"]
    assert sum(c["garments"] for c in wd["by_category"]) == 15
    assert wd["season"] == season_of(now().date())


@pytest.mark.scenario("SC-017-07")
def test_not_worn_lists_forgotten_clothes(sample):
    names = [r["item"]["name"] for r in sample.wardrobe()["not_worn"]]
    assert "Wool beanie" in names and "Linen shirt" in names
    assert "Black t-shirt" not in names


@pytest.mark.scenario("SC-017-08")
def test_category_behaviour_is_editable_and_inherited(world):
    world.update_category("clothing", {"wash_after_wears": 2})
    assert world.effective("tops")["wash_after_wears"] == 1              # the nearest ancestor wins
    world.update_category("tops", {"wash_after_wears": None})
    assert world.effective("tops")["wash_after_wears"] == 2
    assert world.effective("tops")["slot"] == "top"
    for bad in ({"wash_after_wears": -1}, {"wash_after_wears": 2.5}, {"slot": "hat"}):
        with pytest.raises(DomainError):
            world.update_category("tops", bad)


@pytest.mark.scenario("SC-017-09")
def test_suggestions_are_clean_in_season_and_complete(world):
    autumn = date(2026, 10, 15)
    top1 = garment(world, "White tee")
    top2 = garment(world, "Linen shirt", "tops", wardrobe={"seasons": ["summer"]})
    top3 = garment(world, "Grey hoodie")
    jeans = garment(world, "Blue jeans")
    joggers = garment(world, "Grey joggers", wardrobe={"occasions": ["sport"]})
    blazer = garment(world, "Navy blazer", wardrobe={"occasions": ["work"]})
    shoes = garment(world, "White sneakers")
    world.wear_items({"items": [top3], "worn_at": (now() - timedelta(days=1)).isoformat()})   # hoodie needs a wash
    res = world.suggest_outfits(day=autumn.isoformat())
    assert res["season"] == "autumn"
    picked = [[i["id"] for i in s["items"]] for s in res["suggestions"]]
    flat = {i for s in picked for i in s}
    assert top2 not in flat and top3 not in flat                           # out of season, needs a wash
    for s in res["suggestions"]:
        slots = [world.effective(world.store.item(i)["category"])["slot"] for i in [x["id"] for x in s["items"]]]
        assert "top" in slots and "bottom" in slots
        ids = [x["id"] for x in s["items"]]
        assert not (joggers in ids and blazer in ids)                        # sport and work don't mix
    assert picked[0][:2] == [top1, jeans] and shoes in picked[0]
    assert world.suggest_outfits(day=autumn.isoformat()) == res             # deterministic


@pytest.mark.scenario("SC-017-09")
def test_saved_clean_outfits_come_first(sample):
    res = sample.suggest_outfits()
    kinds = [s["kind"] for s in res["suggestions"]]
    assert kinds == sorted(kinds, key=lambda k: k != "saved")


@pytest.mark.scenario("SC-017-10")
def test_rebuild_keeps_outfits_and_laundry(sample):
    before = sample.store.snapshot()
    assert before["laundry"] and before["outfits"]
    sample.rebuild()
    assert sample.store.snapshot() == before


@pytest.mark.scenario("SC-017-04")
def test_wardrobe_api(client):
    assert client.get("/api/wardrobe?period=week").status_code == 200
    res = client.post("/api/outfits/gym/wear", json={})
    assert res.status_code == 201 and res.json()["count"] == 3
    assert client.post("/api/outfits/no-such/wear", json={}).status_code == 404
    assert client.post("/api/laundry", json={"items": ["black-t-shirt"]}).status_code == 201
    assert client.get("/api/wardrobe/suggest?occasion=work").json()["occasion"] == "work"
