"""Spec 067: the real product behind a thing."""
import json
import time
from pathlib import Path

import pytest

from .conftest import app_client
from .test_studio import WEAR, add
from lastseen import closet, products
from lastseen.api import create_app
from lastseen.errors import DomainError

SAMBA = "https://www.adidas.co.uk/samba-og-shoes/B75806.html"
CASES = json.loads((Path(__file__).parent / "fixtures" / "links.json").read_text(encoding="utf-8"))


def tag(iid: str) -> str:
    return "ls" + closet.garment_tag(iid)


def line(iid: str, **more) -> str:
    return json.dumps({"id": tag(iid), "match": "same", "title": "Samba OG", "brand": "Adidas", "model": "Samba OG", "code": "B75806", "url": SAMBA} | more)


@pytest.fixture
def shoes(world) -> str:
    return world.create_item({"name": "White sneakers", "category": "footwear", "color": "white"})["id"]


@pytest.mark.scenario("SC-067-01")
def test_product_details_stay_with_a_thing(world):
    made = world.create_item({"name": "White sneakers", "category": "footwear", "brand": "Adidas",
                              "product": {"code": " B75806 ", "links": [{"url": SAMBA + "?utm_source=x", "title": "Samba  OG"}, {"url": "shop.example.com/like", "similar": True}]}})
    assert made["product"] == {"code": "B75806", "links": [{"url": SAMBA, "title": "Samba OG"}, {"url": "https://shop.example.com/like", "similar": True}]}
    rows = world.add_garments({"items": [{"name": "Navy polo", "category": "tops", "brand": "Uniqlo", "model": "AIRism", "product": {"code": "455360"}}]})["items"]
    polo = world.item_detail(rows[0]["id"])
    assert (polo["brand"], polo["model"], polo["product"]) == ("Uniqlo", "AIRism", {"code": "455360"})
    snap = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == snap
    world.update_item(made["id"], {"product": {"code": "B75806", "links": []}})
    assert world.item_detail(made["id"])["product"] == {"code": "B75806"}
    world.update_item(made["id"], {"product": None})
    assert world.item_detail(made["id"])["product"] is None
    assert "product" not in (world.repo.root / "items" / f"{made['id']}.yaml").read_text()       # a file without one looks as it always did


@pytest.mark.scenario("SC-067-02")
def test_only_ordinary_addresses_are_kept(world, shoes):
    assert [(a, products.clean_url(a)) for a, _ in CASES] == [tuple(c) for c in CASES]
    assert products.clean_url("https://shop.example.com/" + "a" * 900) is None
    assert products.clean_url(SAMBA) == products.clean_url(products.clean_url(SAMBA + "?gclid=1#x"))
    twice = world.update_item(shoes, {"product": {"links": [{"url": SAMBA}, {"url": SAMBA + "?fbclid=2"}]}})
    assert len(twice["product"]["links"]) == 1
    with pytest.raises(DomainError, match="web address"):
        world.update_item(shoes, {"product": {"links": [{"url": "javascript:alert(1)"}]}})
    with pytest.raises(DomainError, match="up to 6"):
        world.update_item(shoes, {"product": {"links": [{"url": f"https://shop.example.com/{n}"} for n in range(7)]}})


@pytest.mark.scenario("SC-067-03")
def test_a_code_finds_its_thing(world, shoes):
    world.update_item(shoes, {"product": {"code": "4066746633801"}})
    assert world.search("4066746633801")["results"][0]["item"]["id"] == shoes


@pytest.mark.scenario("SC-067-04")
@pytest.mark.parametrize("app", ["photos", "claude"])
def test_a_pack_names_the_product_only_when_asked(world, app):
    ids = add(world, WEAR[:2])
    world.update_item(ids[0], {"brand": "Lacoste", "model": "L1212", "notes": "gift from Asha", "wardrobe": {"material": "piqué cotton", "picture": world.item_detail(ids[0])["cutout"]},
                               "purchase": {"price": 4321, "currency": "INR", "serial": "SN-77", "retailer": "Myntra"},
                               "product": {"code": "L1212-166", "links": [{"url": "https://shop.example.com/like", "similar": True}, {"url": "https://www.lacoste.com/L1212"}]}})
    world.record_sighting({"item": ids[0], "location": world.create_location({"name": "Secret cupboard", "kind": "room", "parent": "home"})["id"], "source": "placed"})
    said = ("Lacoste L1212", "piqué cotton", "L1212-166", "https://www.lacoste.com/L1212")
    never = ("Asha", "4321", "SN-77", "Myntra", "cupboard", "/like")
    plain, told = (world.studio_pack({"items": ids, "app": app, **more}) for more in ({}, {"details": True}))
    assert not plain["details"] and not any(w in json.dumps(plain, ensure_ascii=False) for w in said + never)
    assert told["details"] and all(w in told["instructions"] for w in said) and not any(w in told["instructions"] for w in never)
    assert "my photo is right" in told["instructions"]
    without = world.studio_pack({"items": ids[1:], "app": app, "details": True})
    assert "which product it is" not in without["instructions"]                    # nothing is known about that one
    assert [t["about"] for t in sorted(world.studio_home()["things"], key=lambda t: ids.index(t["id"]))] == [True, False]
    if app == "photos":
        assert "Lacoste L1212" in world.studio_pack({"items": ids, "together": True, "details": True})["instructions"]


@pytest.mark.scenario("SC-067-05")
def test_the_search_words(world, shoes):
    world.update_item(shoes, {"brand": "Adidas", "notes": "gift from Asha", "purchase": {"price": 4321, "currency": "INR"}})
    plain = world.product_words({"items": [shoes]})["words"]
    assert tag(shoes) in plain and '"none"' in plain and "White sneakers" in plain and "Adidas" not in plain
    told = world.product_words({"items": [shoes], "details": True})["words"]
    assert "Adidas" in told and "Asha" not in told and "4321" not in told
    # What it says about the photos is so.
    assert "There is no photo" in plain and "Start with the photo" not in plain
    a, b = add(world, WEAR[:2])
    assert "Its photo is in this chat" in world.product_words({"items": [a]})["words"]
    assert "in this order." in world.product_words({"items": [a, b]})["words"] and "top left" in world.product_words({"items": [a, b], "sheet": True})["words"]
    assert "in this order: Navy polo." in world.product_words({"items": [shoes, a]})["words"]
    with pytest.raises(DomainError):
        world.product_words({"items": []})


@pytest.mark.scenario("SC-067-06")
def test_an_answer_is_read_whatever_surrounds_it(world, shoes):
    umbrella = world.create_item({"name": "Blue umbrella"})["id"]
    both = [shoes, umbrella]
    a, b = line(shoes), line(umbrella, match="similar", title="Mini {fold}", brand="Knirps", model="", code="", url="[page](https://knirps.example.com/mini)")
    want = None
    for text in (f"{a}\n{b}", f"[{a},\n{b}]", f"Here you go!\n```json\n{a}\n{b}\n```\nThe logo {{on the side}} made me sure.",
                 f'{{"results": [{a}, {b}]}}', f"{a}\n{b}".replace('"', "“")):
        got = world.product_read({"items": both, "text": text})
        assert [f["item"] for f in got["found"]] == both and not got["refused"] and not got["missing"]
        want = want or got
        assert got == want
    first, second = want["found"]
    assert not first["similar"] and first["link"] == {"url": SAMBA, "title": "Samba OG"} and (first["brand"], first["code"]) == ("Adidas", "B75806")
    assert second["similar"] and second["link"]["url"] == "https://knirps.example.com/mini" and second["brand"] is None      # another product's brand isn't this one's
    odd = "\n".join([a, a, line(umbrella, match="none", url=""), line("somebody-elses"), line(shoes, url="http://192.168.0.1/admin"), line(shoes, url="javascript:alert(1)"),
                     '{"id": "ls0000000", "match": "same", "url": "https://…"}', '{"id": 7}', '{"id": {"a": 1}, "url": ["x"]}'])
    got = world.product_read({"items": both, "text": odd})
    assert len(got["found"]) == 1 and got["missing"] == ["Blue umbrella"] and got["refused"] == 5
    hidden = world.product_read({"items": both, "text": line(shoes, title="\ud83dSam\u202eba\u0000 OG", brand="A\u200bB")})["found"][0]
    assert hidden["link"]["title"] == "Sam ba OG" and hidden["brand"] == "A B" and json.dumps(hidden).encode()
    began = time.monotonic()
    for hostile in ('{"a":' * 1900 + "[" + "1," * 95_000, ('{"a":[' + "1," * 900) * 100, "{" * 190_000):
        with pytest.raises(DomainError):
            world.product_read({"items": both, "text": hostile})
    assert time.monotonic() - began < 8
    for nothing in ("", "I couldn't find anything.", "{" * 100_000, '{"a":' * 30_000):
        with pytest.raises(DomainError) as e:
            world.product_read({"items": both, "text": nothing})
        assert e.value.code == "no_finds"


@pytest.mark.scenario("SC-067-07")
def test_keeping_finds_fills_only_what_is_empty(world, shoes, empty_client):
    umbrella = world.create_item({"name": "Blue umbrella", "brand": "My own"})["id"]
    world.update_item(shoes, {"product": {"links": [{"url": "https://shop.example.com/like", "similar": True}]}})
    was = {i: {k: world.item_detail(i)[k] for k in ("brand", "model", "product")} for i in (shoes, umbrella)}
    rows = [{"item": i, "url": SAMBA, "title": "Samba OG", "brand": "Adidas", "model": "Samba OG", "code": "B75806"} for i in (shoes, umbrella)]
    head = world.repo.head()
    kept = world.product_accept({"rows": rows})
    assert world.repo.git("rev-list", "--count", f"{head}..HEAD").strip() == "1" and kept["commit"] == world.repo.head()
    mine = world.item_detail(shoes)
    assert (mine["brand"], mine["model"], mine["product"]["code"]) == ("Adidas", "Samba OG", "B75806")
    assert [l["url"] for l in mine["product"]["links"]] == [SAMBA, "https://shop.example.com/like"] and products.link_of(mine) == SAMBA
    assert world.item_detail(umbrella)["brand"] == "My own"
    for b in kept["before"]:
        world.update_item(b.pop("item"), b)
    assert {i: {k: world.item_detail(i)[k] for k in ("brand", "model", "product")} for i in was} == was
    with pytest.raises(DomainError, match="Blue umbrella: .*web address"):
        world.product_accept({"rows": [rows[0], rows[1] | {"url": "ftp://x"}]})
    assert world.item_detail(shoes)["product"] == was[shoes]["product"]                      # all or nothing


@pytest.mark.scenario("SC-067-11")
def test_running_low_links_to_the_shop(world):
    beans = world.create_item({"name": "Coffee beans", "inventory": {"quantity": 0, "min_quantity": 1},
                               "product": {"links": [{"url": "https://shop.example.com/other", "similar": True}, {"url": "https://shop.example.com/beans"}]}})["id"]
    soap = world.create_item({"name": "Soap", "inventory": {"quantity": 0, "min_quantity": 1}})["id"]
    low = {r["item_id"]: r["link"] for r in world.reminders()["items"] if r["kind"] == "low_stock"}
    assert low == {beans: "https://shop.example.com/beans", soap: None}


def test_the_calls(tmp_path):
    client = app_client(create_app(tmp_path))
    iid = client.post("/api/items", json={"name": "White sneakers", "product": {"code": "B75806"}}).json()["id"]
    words = client.post("/api/products/words", json={"items": [iid]}).json()["words"]
    assert tag(iid) in words
    found = client.post("/api/products/read", json={"items": [iid], "text": line(iid)}).json()["found"]
    r = client.post("/api/products/accept", json={"rows": [{"item": iid, "brand": found[0]["brand"], **found[0]["link"]}]})
    assert r.status_code == 201 and client.get(f"/api/items/{iid}").json()["product"]["links"][0]["url"] == SAMBA
    r = client.patch(f"/api/items/{iid}", json={"product": {"links": [{"url": "http://localhost/x"}]}})
    assert (r.status_code, r.json()["error"]) == (422, "bad_link")
    change = client.get("/api/changes").json()
    assert change["shape"] == 3 and change["items"][0]["product"]["code"] == "B75806"
