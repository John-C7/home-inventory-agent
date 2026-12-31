"""Spec 062: the wardrobe, the shoe rack and the desk, and several versions of one picture."""
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from lastseen import catalog, vision
from lastseen.backup import export_archive, referenced_blobs, restore_archive
from lastseen.closet import garment_tag
from lastseen.errors import DomainError

from .conftest import app_client, git
from .test_closet import TROUSERS, bank, data, scene

sc = pytest.mark.scenario


def ids(world, cid):
    return {r["item"]["id"] for r in world.collection(cid)["things"]}


def pic(world, colour="#b8332f", points=TROUSERS) -> dict:
    return world.digitise(data(scene(colour, points)), "desk")


@sc("SC-062-01")
def test_every_thing_is_in_one_collection_at_most(sample):
    assert ids(sample, "shoes") == {"white-sneakers", "brown-boots", "running-shoes"}
    assert "white-tee" in ids(sample, "wardrobe") and not ids(sample, "wardrobe") & ids(sample, "shoes")
    assert {"usb-c-charger", "airpods-pro", "power-bank"} <= ids(sample, "desk")
    assert not {"wallet", "passport"} & ids(sample, "desk")
    front = sample.collections()["collections"]
    assert [c["id"] for c in front] == ["wardrobe", "shoes", "desk"]
    assert [c["count"] for c in front] == [len(ids(sample, c)) for c in ("wardrobe", "shoes", "desk")]
    assert all(len(c["items"]) <= 8 for c in front)
    shoe = next(r for r in sample.collection("shoes")["things"] if r["item"]["id"] == "running-shoes")
    assert shoe["wears_total"] and shoe["tag"] == garment_tag("running-shoes") and shoe["item"]["location"]
    # the wardrobe page still counts shoes: an outfit needs them
    assert ids(sample, "wardrobe") | ids(sample, "shoes") == {g["item"]["id"] for g in sample.wardrobe()["garments"]}
    with pytest.raises(DomainError) as e:
        sample.collection("attic")
    assert e.value.status == 404


@sc("SC-062-02")
def test_you_can_put_a_thing_on_the_desk_or_keep_it_off(sample):
    mug = sample.create_item({"name": "Coffee mug", "category": "kitchen", "collection": "desk"})
    assert mug["in_collection"] == "desk" and "coffee-mug" in ids(sample, "desk")
    off = sample.update_item("power-bank", {"collection": "none"})
    assert off["in_collection"] is None and off["tag"] is None
    assert "collection: none" in (sample.repo.root / "items/power-bank.yaml").read_text()
    assert sample.update_item("power-bank", {"collection": None})["in_collection"] == "desk"
    assert "collection" not in (sample.repo.root / "items/power-bank.yaml").read_text()
    assert sample.update_item("white-tee", {"collection": "desk"})["in_collection"] == "wardrobe"      # clothes stay clothes
    with pytest.raises(DomainError):
        sample.update_item("wallet", {"collection": "attic"})


@sc("SC-062-03")
def test_a_phone_can_work_out_the_same_collections(sample):
    """The rule in mobile/src/core/collections.ts, checked on data here and on the code there."""
    ts = (Path(__file__).parents[2] / "mobile/src/core/collections.ts").read_text(encoding="utf-8")
    table = json.loads(ts[ts.index("/* rule */") + 10:ts.index("/* end */")])
    assert table == {c.id: list(c.roots) for c in catalog.COLLECTIONS}
    assert list(table) == [c.id for c in catalog.COLLECTIONS]                       # the order matters: shoes first
    sample.create_item({"name": "Coffee mug", "category": "kitchen", "collection": "desk"})
    copy = sample.changes_since()
    up = {c["id"]: c["parent"] for c in copy["categories"]}
    for item in copy["items"]:
        chain, c = [], item["category"]
        while c:
            chain.append(c)
            c = up.get(c)
        assert catalog.collection_for(chain, item["collection"]) == sample.collection_of(sample.store.item(item["id"]))


@sc("SC-062-04")
def test_desk_things_are_added_in_one_commit_with_their_pictures(world):
    a, b = pic(world), pic(world, "#1f7a78")
    assert a["picture"] and a["suggestion"] == {"name": "", "category": "other", "color": "red", "tags": [], "sure": False} and a["garment"]
    rows = [{"name": "Red keyboard", "color": "red", "photo": a["photo"], "picture": a["picture"]},
            {"name": "Desk lamp", "category": "other", "picture": b["picture"]}, {"name": "Shirt box"}]
    head = world.repo.head()
    for bad in ({"items": [{"name": "Tee", "category": "tops"}]}, {"items": [{"name": ""}]}):
        with pytest.raises(DomainError):
            world.add_garments(bad | {"collection": "desk"})
    with pytest.raises(DomainError):
        world.add_garments({"items": [{"name": "Mouse", "category": "computing"}], "collection": "shoes"})
    r = world.add_garments({"items": rows, "collection": "desk"})
    assert git(world, "rev-list", "--count", f"{head}..HEAD").strip() == "1" and r["added"] == 3
    keyboard, lamp = (yaml.safe_load((world.repo.root / f"items/{i}.yaml").read_text()) for i in ("red-keyboard", "desk-lamp"))
    assert keyboard["category"] == "computing" and keyboard["category_source"] == "suggested" and "collection" not in keyboard
    assert keyboard["picture"] == a["picture"] and "wardrobe" not in keyboard
    assert lamp["collection"] == "desk"
    assert world.store.item("shirt-box")["category"] == "other"                     # never filed under clothes by its name
    assert ids(world, "desk") == {"red-keyboard", "desk-lamp", "shirt-box"}
    assert world.digitise(data(scene("#b8332f", TROUSERS)), "desk")["same"]["id"] == "red-keyboard"
    assert world.digitise(data(scene("#b8332f", TROUSERS)), "wardrobe")["same"] is None
    assert world.garment_by_tag(garment_tag("red-keyboard"))["id"] == "red-keyboard"
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before
    world.undo_commit(r["commit"])
    assert not ids(world, "desk")


@sc("SC-062-05")
def test_the_shoe_rack_only_gets_footwear_suggested(world, monkeypatch):
    labels, vectors = bank()
    names = [t[0] for t in labels["types"]]
    look = vectors[names.index("Polo")] * 0.9 + vectors[names.index("Boots")] * 0.5
    monkeypatch.setattr(vision.Vision, "ready", property(lambda self: True))
    monkeypatch.setattr(vision.Vision, "outline", lambda self, img: np.ones((320, 320), dtype=np.float32) * np.pad(np.ones((200, 200)), 60))
    monkeypatch.setattr(vision.Vision, "embed", lambda self, img: look / np.linalg.norm(look))
    photo = data(scene("#6e4a2f"))
    assert world.digitise(photo)["suggestion"]["category"] == "tops"
    assert world.digitise(photo, "shoes")["suggestion"]["category"] == "footwear"
    assert world.digitise(photo, "desk")["suggestion"]["name"] == ""
    monkeypatch.undo()
    assert world.digitise(photo, "shoes")["suggestion"]["category"] == "footwear"


@sc("SC-062-06")
def test_a_picture_has_versions_and_one_is_shown(client, tmp_path):
    world = client.app.state.world
    d, better = world.digitise(data(scene("#1f2d4d"))), world.digitise(data(scene("#3563a8")))["picture"]
    world.update_item("navy-polo", {"photo": d["photo"], "wardrobe": {"picture": d["picture"]}})

    def shown(answer):
        return [v["sha"] for v in answer["versions"] if v["shown"]]
    first = client.get("/api/items/navy-polo").json()
    assert [v["kind"] for v in first["versions"]] == ["photo", "cutout"] and shown(first) == [d["picture"]]
    r = client.post("/api/items/navy-polo/pictures", json={"sha": better, "kind": "improved"})
    assert r.status_code == 201 and [v["kind"] for v in r.json()["versions"]] == ["photo", "cutout", "improved"]
    assert shown(r.json()) == [better] and r.json()["cutout"] == better
    lite = next(i for i in world.collection("wardrobe")["things"] if i["item"]["id"] == "navy-polo")["item"]
    assert lite["picture"] == better                                                 # everywhere, not only on its page
    assert next(i for i in world.changes_since()["items"] if i["id"] == "navy-polo")["picture"] == better
    back = client.post(f"/api/items/navy-polo/pictures/{d['picture']}/show").json()
    assert shown(back) == [d["picture"]] and len(back["versions"]) == 3
    assert shown(client.post(f"/api/items/navy-polo/pictures/{d['photo']}/show").json()) == [d["photo"]]
    assert client.post(f"/api/items/navy-polo/pictures/{'0' * 64}/show").status_code == 404
    assert client.post("/api/items/navy-polo/pictures", json={"sha": "0" * 64, "kind": "improved"}).status_code == 422
    assert client.post("/api/items/navy-polo/pictures", json={"sha": better, "kind": "painting"}).status_code == 422
    # every version is in a backup, and none is swept up as an orphan
    assert {better, d["photo"], d["picture"]} <= referenced_blobs(world.repo.root)
    export_archive(world.data_dir, tmp_path / "b.tar.gz")
    restore_archive(tmp_path / "b.tar.gz", tmp_path / "back")
    assert next((tmp_path / "back/blobs" / better[:2]).glob(f"{better}.*"))
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before
    gone = client.delete(f"/api/items/navy-polo/pictures/{better}").json()
    assert [v["kind"] for v in gone["versions"]] == ["photo", "cutout"]
    assert client.delete(f"/api/items/navy-polo/pictures/{d['photo']}").status_code == 404


@sc("SC-062-06")
def test_versions_of_a_desk_thing_and_a_new_photo(world):
    a, b, c = (pic(world, x) for x in ("#b8332f", "#1f7a78", "#3563a8"))
    world.add_garments({"items": [{"name": "Lamp", "category": "other", "photo": a["photo"], "picture": a["picture"]}], "collection": "desk"})
    r = world.add_version("lamp", {"sha": b["picture"], "kind": "improved"})
    assert [(v["kind"], v["shown"]) for v in r["versions"]] == [("photo", False), ("cutout", False), ("improved", True)]
    r = world.remove_version("lamp", b["picture"])
    assert r["cutout"] == a["picture"]                                               # back to the one before
    world.add_version("lamp", {"sha": b["picture"], "kind": "improved", "show": False})
    assert world.item_detail("lamp")["cutout"] == a["picture"]
    # a garment photographed again shows the new cut-out, not the version chosen of the old one
    world.create_item({"name": "Red tee", "category": "tops", "photo": a["photo"], "wardrobe": {"picture": a["picture"]}})
    world.add_version("red-tee", {"sha": b["picture"], "kind": "improved"})
    r = world.update_item("red-tee", {"photo": c["photo"], "wardrobe": {"picture": c["picture"]}})
    assert r["cutout"] == c["picture"] and any(v["sha"] == b["picture"] for v in r["versions"])
    assert world.update_item("red-tee", {"wardrobe": {"picture": c["picture"], "size": "M"}})["cutout"] == c["picture"]


def test_at_most_eight_versions(world, monkeypatch):
    monkeypatch.setattr(catalog, "MAX_VERSIONS", 1)
    a, b = pic(world)["picture"], pic(world, "#1f7a78")["picture"]
    world.create_item({"name": "Lamp"})
    world.add_version("lamp", {"sha": a, "kind": "cutout"})
    world.add_version("lamp", {"sha": a, "kind": "improved"})                        # the same picture again replaces itself
    with pytest.raises(DomainError) as e:
        world.add_version("lamp", {"sha": b, "kind": "improved"})
    assert e.value.status == 409


def test_the_catalog_over_http(client):
    assert [c["id"] for c in client.get("/api/collections").json()["collections"]] == ["wardrobe", "shoes", "desk"]
    assert client.get("/api/collections/shoes").json()["one"] == "pair"
    assert client.get("/api/collections/attic").status_code == 404
    r = client.post("/api/closet/items", json={"items": [{"name": "Webcam"}], "collection": "desk"})
    assert r.status_code == 201 and r.json()["items"][0]["id"] == "webcam"
    assert client.post("/api/closet/items", json={"items": [{"name": "Webcam"}], "collection": "attic"}).status_code == 422
    assert app_client and client.post("/api/closet/digitise?collection=attic", files={"file": ("a.jpg", data(scene()), "image/jpeg")}).status_code == 404


@sc("SC-062-06")
def test_nothing_is_lost_by_choosing_the_photo(world):
    a, b, c = (pic(world, x) for x in ("#b8332f", "#1f7a78", "#3563a8"))
    world.add_garments({"items": [{"name": "Lamp", "category": "other", "photo": a["photo"], "picture": a["picture"]}], "collection": "desk"})
    assert world.show_version("lamp", a["photo"])["cutout"] == a["photo"]
    assert a["picture"] in referenced_blobs(world.repo.root)
    assert world.show_version("lamp", a["picture"])["cutout"] == a["picture"]
    with pytest.raises(DomainError):
        world.remove_version("lamp", a["picture"])                                   # the first cut-out isn't one you added
    world.add_version("lamp", {"sha": b["picture"], "kind": "improved"})
    assert world.digitise(data(scene("#b8332f", TROUSERS)), "desk")["same"]["why"] == "same photo"
    assert world.digitise(data(scene("#b8332f", TROUSERS).resize((520, 520))), "desk")["same"]["why"] == "same picture"     # though another one is shown
    r = world.update_item("lamp", {"photo": c["photo"]})                             # a new photo without a cut-out is seen at once
    assert r["cutout"] is None and [v["sha"] for v in r["versions"] if v["shown"]] == [c["photo"]]
    assert {a["picture"], b["picture"]} <= {v["sha"] for v in r["versions"]}
    back = world.update_item("lamp", {"photo": a["photo"], "picture": b["picture"]})    # Undo on the thing's page
    assert [v["sha"] for v in back["versions"]] == [a["photo"], a["picture"], b["picture"]] and back["cutout"] == b["picture"]
    world.update_item("lamp", {"picture": c["picture"]})                              # patched to another picture: none forgotten
    assert a["picture"] in referenced_blobs(world.repo.root)


@sc("SC-062-06")
def test_another_picture_of_the_same_photo_keeps_the_first(world):
    a, b = (pic(world, x) for x in ("#b8332f", "#1f7a78"))
    world.add_garments({"items": [{"name": "Lamp", "category": "other", "photo": a["photo"], "picture": a["picture"]}], "collection": "desk"})
    world.update_item("lamp", {"picture": b["picture"]})
    assert a["picture"] in referenced_blobs(world.repo.root)
    with pytest.raises(DomainError):
        world.remove_version("lamp", a["picture"])


@sc("SC-062-06")
def test_a_new_photo_of_clothes_is_seen_even_when_only_the_photo_was_sent(world):
    a, b = (pic(world, x) for x in ("#b8332f", "#1f7a78"))
    world.add_garments({"items": [{"name": "Red tee", "category": "clothing", "photo": a["photo"], "picture": a["picture"]}]})
    r = world.update_item("red-tee", {"photo": b["photo"]})
    assert [v["sha"] for v in r["versions"] if v["shown"]] == [b["photo"]]
    assert world.show_version("red-tee", a["picture"])["cutout"] == a["picture"]


@sc("SC-062-02")
def test_many_go_off_the_desk_in_one_commit_and_come_back(sample):
    sample.create_item({"name": "Coffee mug", "category": "kitchen", "collection": "desk"})
    head, before = sample.repo.head(), ids(sample, "desk")
    r = sample.set_collections({"coffee-mug": "none", "power-bank": "none"})
    assert r["was"] == {"coffee-mug": "desk", "power-bank": None} and ids(sample, "desk") == before - {"coffee-mug", "power-bank"}
    assert git(sample, "rev-list", "--count", f"{head}..HEAD").strip() == "1"
    sample.set_collections(r["was"])
    assert ids(sample, "desk") == before
    assert sample.set_collections(r["was"])["commit"] is None


def test_a_phone_may_choose_a_picture_but_not_forget_one(client):
    from fastapi.testclient import TestClient
    world = client.app.state.world
    d, better = world.digitise(data(scene("#1f2d4d"))), world.digitise(data(scene("#3563a8")))["picture"]
    world.update_item("navy-polo", {"photo": d["photo"], "wardrobe": {"picture": d["picture"]}})
    told = next(i for i in world.changes_since()["items"] if i["id"] == "navy-polo")["picture"]
    r = client.patch("/api/items/navy-polo", json={"picture": better, "was": {"picture": told}})
    assert r.status_code == 200, r.text                                              # `was` is what the phone was told
    world.add_version("navy-polo", {"sha": better, "kind": "improved"})
    code = client.post("/api/devices/code").json()["code"]
    phone = TestClient(client.app, base_url="http://testserver", headers={"X-Lastseen": "1"})
    key = phone.post("/api/devices/pair", json={"code": code, "name": "Pixel", "app": True}).json()["key"]
    phone.headers["Authorization"] = f"Bearer {key}"
    assert phone.post(f"/api/items/navy-polo/pictures/{d['picture']}/show").status_code == 200
    assert phone.delete(f"/api/items/navy-polo/pictures/{better}").json()["error"] == "computer_only"


@sc("SC-063-01")
def test_an_answer_brings_what_it_takes_to_draw_the_thing(client):
    item = client.get("/api/search?q=navy polo").json()["results"][0]["item"]
    assert {"picture", "photo", "color", "category", "garment", "name"} <= set(item) and item["color"] == "navy"
