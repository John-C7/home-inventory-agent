"""Spec 066: shop-style pictures, by way of your own AI app. Every garment here is drawn, and so is what the "AI" makes of it."""
import io
import json
import random
import zipfile

import numpy as np
import pytest
from PIL import Image, ImageDraw

from .conftest import app_client, git
from .test_closet import SHIRT, TROUSERS, blob, data, scene, shape
from lastseen import closet, studio
from lastseen.api import create_app
from lastseen.backup import export_archive
from lastseen.errors import DomainError

WEAR = [("Navy polo", "navy", SHIRT, "tops"), ("White tee", "white", SHIRT, "tops"), ("Red tee", "red", SHIRT, "tops"),
        ("Olive chinos", "olive", TROUSERS, "bottoms"), ("Black jeans", "black", TROUSERS, "bottoms"), ("Navy trousers", "navy", TROUSERS, "bottoms")]


def add(world, rows=WEAR) -> list[str]:
    items = []
    for name, colour, points, category in rows:
        d = world.digitise(data(scene(closet.COLOURS[colour], points)))
        assert d["picture"]
        items.append({"name": name, "category": category, "color": colour, "photo": d["photo"], "picture": d["picture"]})
    return [i["id"] for i in world.add_garments({"items": items})["items"]]


def render(colour: str, points, background=(255, 255, 255), side=1024, scale=0.86, print_=None) -> Image.Image:
    """What an AI app gives back: smooth, centred, another size, on the plain colour that was asked for."""
    cloth = Image.new("RGB", (side, side), closet.COLOURS.get(colour, colour))
    if print_:
        ImageDraw.Draw(cloth).rectangle((int(side * .4), int(side * .4), int(side * .6), int(side * .6)), fill=print_)
    out = Image.new("RGB", (side, side), background)
    out.paste(cloth, (0, 0), shape(points, side, scale))
    return out


def asked(world, pack) -> dict[str, tuple]:
    """The background each thing was asked to come back on."""
    saved = json.loads((world.data_dir / "config/studio.json").read_text())["packs"]
    return {i["id"]: studio.BACKDROPS[i["background"]] for i in next(p for p in saved if p["id"] == pack["id"])["items"]}


@pytest.mark.scenario("SC-066-01")
def test_a_pack_is_clean_pictures_and_words_and_nothing_private(world, empty_client):
    ids = add(world, WEAR[:2])
    room = world.create_location({"name": "Secret cupboard", "kind": "room", "parent": "home"})["id"]
    world.update_item(ids[0], {"notes": "gift from Asha", "brand": "Privatebrand", "purchase": {"price": 4321, "currency": "INR"}})
    world.record_sighting({"item": ids[0], "location": room, "source": "placed"})
    head = world.repo.head()
    pack = world.studio_pack({"items": ids})
    assert world.repo.head() == head
    assert [f["name"] for f in pack["files"]] == [f"{n}-{i}-ls{closet.garment_tag(i)}.jpg" for n, i in enumerate(ids, 1)]
    for private in ("cupboard", "Asha", "Privatebrand", "4321"):
        assert private not in json.dumps(pack)
    assert "Navy polo" in pack["instructions"] and "2 separate square pictures" in pack["instructions"]
    name, raw = world.studio_file(pack["id"], 1)
    img = Image.open(io.BytesIO(raw))
    assert img.format == "JPEG" and img.size == (studio.SEND, studio.SEND) and not img.getexif()
    corner = np.asarray(img)[:40, :40].reshape(-1, 3).mean(axis=0)
    assert np.allclose(corner, asked(world, pack)[ids[0]], atol=2)                       # the wall is gone
    with zipfile.ZipFile(io.BytesIO(world.studio_zip(pack["id"]))) as z:
        assert z.namelist() == [f["name"] for f in pack["files"]] and z.read(name) == raw
    whole = world.studio_pack({"items": ids[:1], "whole": True})
    assert whole["items"][0]["whole"] and not pack["items"][0]["whole"]
    wall = np.asarray(Image.open(io.BytesIO(world.studio_file(whole["id"], 1)[1])))[:20, :20].reshape(-1, 3).mean(axis=0)
    assert np.abs(wall - [214, 206, 192]).max() < 12
    for bad in ([], [*ids, *(f"x{n}" for n in range(10))], ["nope"]):
        with pytest.raises(DomainError):
            world.studio_pack({"items": bad})
    bare = world.create_item({"name": "Grey scarf", "category": "clothing"})["id"]
    with pytest.raises(DomainError, match="no photo"):
        world.studio_pack({"items": [bare]})


@pytest.mark.scenario("SC-066-02")
def test_each_garment_gets_a_background_it_stands_out_from(world):
    ids = add(world, WEAR[:2])
    backs = asked(world, world.studio_pack({"items": ids}))
    assert backs[ids[0]] == (255, 255, 255) and backs[ids[1]] != (255, 255, 255)
    for i, (_, colour, points, _) in zip(ids, WEAR):
        assert closet.plain_mask(render(colour, points, backs[i])) is not None
    both = asked(world, world.studio_pack({"items": ids, "together": True}))
    assert both[ids[0]] == both[ids[1]] != (255, 255, 255)


@pytest.mark.scenario("SC-066-03")
def test_pictures_come_back_to_the_right_thing_whatever_they_are_called(world):
    ids = add(world)
    pack = world.studio_pack({"items": ids})
    backs, order = asked(world, pack), list(range(len(ids)))
    random.Random(4).shuffle(order)
    for n, at in enumerate(order):
        _, colour, points, _ = WEAR[at]
        [r] = world.studio_results(data(render(colour, points, backs[ids[at]]), "PNG"), f"Generated Image {n}.png", pack["id"])
        first, second = r["likely"][:2]
        assert r["hint"] is None and first["id"] == ids[at] and second["distance"] - first["distance"] > 0.1
        assert first["changes"] == []
        assert blob(world, r["picture"]).size == (480, 480) and blob(world, r["photo"]).size == (1024, 1024)
    tag = closet.garment_tag(ids[2])
    [r] = world.studio_results(data(render("red", SHIRT)), f"3-red-tee-ls{tag} (1).jpg", pack["id"])
    assert (r["hint"], r["how"]) == (ids[2], "name")
    assert studio.code_in("models4b1f0c9.jpg") is None and studio.code_in("x-ls4b1f0c9.webp") == "4b1f0c9"
    assert world.studio_results(data(render("red", SHIRT)), "x.jpg")[0]["likely"][0]["id"] == ids[2]           # and without naming the pack


@pytest.mark.scenario("SC-066-04")
def test_what_the_ai_changed_is_said():
    def seen(img):
        return studio.look(closet.cut(img, closet.plain_mask(img)))

    def said(mine, theirs):
        return [c["what"] for c in studio.changes(mine, theirs)]

    mine = seen(scene(closet.COLOURS["navy"], shade=True))
    assert said(mine, seen(render("navy", SHIRT))) == []
    assert said(mine, seen(render("teal", SHIRT))) == ["colour"]
    assert "navy to teal" in studio.changes(mine, seen(render("teal", SHIRT)))[0]["say"]
    assert said(mine, seen(render("navy", TROUSERS))) == ["shape"]
    printed = seen(render("navy", SHIRT, print_="#f4f4f2"))
    assert said(printed, mine) == ["print"] and said(mine, printed) == ["print"]
    assert said(printed, seen(render("navy", SHIRT, print_="#f4f4f2", scale=0.7))) == []


@pytest.mark.scenario("SC-066-05")
@pytest.mark.parametrize("count", [2, 4])
def test_a_sheet_comes_apart_in_order(world, count):
    ids = add(world, WEAR[:count])
    pack = world.studio_pack({"items": ids, "together": True})
    assert len(pack["files"]) == 1 and "Top right: White tee" in pack["instructions"]
    out = Image.open(io.BytesIO(world.studio_file(pack["id"], 1)[1]))
    assert out.size == (studio.SHEET, studio.SHEET)
    back = asked(world, pack)[ids[0]]
    sheet = Image.new("RGB", (1000, 1000), back)
    for n, (_, colour, points, _) in enumerate(WEAR[:count]):
        sheet.paste(render(colour, points, back, 500), ((n % 2) * 500, (n // 2) * 500))
    got = world.studio_results(data(sheet, "PNG"), "sheet.png", pack["id"])
    assert [r["hint"] for r in got] == ids and all(r["how"] == "place" for r in got)
    assert all(min(r["likely"], key=lambda l: l["distance"])["id"] == r["hint"] for r in got)
    with pytest.raises(DomainError):
        world.studio_pack({"items": [*ids, *add(world)][:5], "together": True})


@pytest.mark.scenario("SC-066-06")
def test_yes_keeps_the_new_ones_and_the_originals_in_one_commit(world, tmp_path):
    ids = add(world, WEAR[:2])
    pack = world.studio_pack({"items": ids})
    backs = asked(world, pack)
    rows, first = [], {i: closet.picture_of(world.store.item(i)) for i in ids}
    for i, (_, colour, points, _) in zip(ids, WEAR):
        [r] = world.studio_results(data(render(colour, points, backs[i])), "a.jpg", pack["id"])
        rows.append({"item": i, "photo": r["photo"], "picture": r["picture"]})
    head = world.repo.head()
    for bad in ([], [rows[0], rows[0]], [rows[0] | {"photo": "0" * 64}], [rows[0] | {"item": "nope"}]):
        with pytest.raises(DomainError):
            world.studio_accept({"rows": bad})
    assert world.repo.head() == head
    r = world.studio_accept({"rows": rows})
    assert git(world, "rev-list", "--count", f"{head}..HEAD").strip() == "1"
    assert git(world, "log", "-1", "--format=%s").strip() == "item: picture 2 things (improved)"
    d = world.item_detail(ids[0])
    assert d["cutout"] == rows[0]["picture"] and [(v["kind"], v["shown"]) for v in d["versions"]] == [
        ("photo", False), ("cutout", False), ("improved", True)]
    assert d["versions"][-1]["full"] == rows[0]["photo"]
    assert [t["improved"] for t in world.studio_home()["things"]] == [True, True]
    assert world.studio_home()["things"][0]["original"]["picture"] == first[world.studio_home()["things"][0]["id"]]
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before
    assert len(export_archive(world.data_dir, tmp_path / "b.tar.gz")["blobs"]) == 8       # photo, cut-out, new and its cut-out, twice
    # a second round is compared with the original again, not with the improved one
    world.studio_pack({"items": ids})
    assert json.loads((world.data_dir / "config/studio.json").read_text())["packs"][-1]["items"][0]["picture"] == first[ids[0]]
    assert r["before"] == [{"item": i, "show": first[i]} for i in ids]
    world.studio_show({"rows": r["before"]})
    assert {i: closet.picture_of(world.store.item(i)) for i in ids} == first
    assert len(world.item_detail(ids[0])["versions"]) == 3
    assert world.studio_show({"rows": r["before"]})["commit"] is None
    with pytest.raises(DomainError):
        world.studio_show({"rows": [{"item": ids[0], "show": rows[1]["picture"]}]})


def test_the_oldest_improved_picture_makes_room_for_a_ninth(world):
    [iid] = add(world, WEAR[:1])
    shas = []
    for n in range(10):
        [r] = [world.digitise(data(render("navy", SHIRT, scale=0.6 + n * 0.02)))]
        shas.append(r["photo"])
        world.studio_accept({"rows": [{"item": iid, "photo": r["photo"], "picture": r["picture"]}]})
    kept = [v["full"] for v in world.store.item(iid)["pictures"]]
    assert kept == shas[2:]


def test_a_photo_that_was_never_cut_out_shows_again_by_itself(world):
    photo = world.digitise(data(scene(busy=True)))["photo"]
    [iid] = [i["id"] for i in world.add_garments({"items": [{"name": "Navy polo", "category": "tops", "photo": photo}]})["items"]]
    pack = world.studio_pack({"items": [iid]})
    assert pack["items"][0]["whole"]
    [r] = world.studio_results(data(render("navy", SHIRT)), "a.jpg", pack["id"])
    assert r["likely"][0]["compared"] is False
    done = world.studio_accept({"rows": [{"item": iid, "photo": r["photo"], "picture": r["picture"]}]})
    world.studio_show({"rows": done["before"]})
    assert closet.picture_of(world.store.item(iid)) is None and world.store.item(iid)["photo"] == photo


@pytest.mark.scenario("SC-066-09")
def test_bad_uploads_are_refused_and_a_zip_is_read_in_memory(tmp_path):
    client = app_client(create_app(tmp_path / "d", web_dist=tmp_path / "no-dist"))

    def send(raw, name, pack=None):
        return client.post("/api/studio/results", params={"pack": pack} if pack else {}, files={"file": (name, raw)})

    def zipped(files):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for name, raw in files:
                z.writestr(name, raw)
        return out.getvalue()

    red = data(render("red", SHIRT))
    assert send(red, "a.jpg").json()["error"] == "nothing_sent"
    d = client.post("/api/closet/digitise", files={"file": ("a.jpg", data(scene(closet.COLOURS["red"])))}).json()
    iid = client.post("/api/closet/items", json={"items": [{"name": "Red tee", "category": "tops", "photo": d["photo"], "picture": d["picture"]}]}).json()["items"][0]["id"]
    pack = client.post("/api/studio/packs", json={"items": [iid]}).json()
    got = client.get(pack["files"][0]["url"])
    assert got.headers["content-type"] == "image/jpeg" and client.get(pack["zip"]).content[:2] == b"PK"
    assert client.get(pack["files"][0]["url"][:-1] + "2").status_code == 404 and client.get("/api/studio/packs/nope/zip").status_code == 404
    assert send(b"not a picture", "a.jpg", pack["id"]).status_code == 415
    assert send(zipped([("notes.txt", b"hello")]), "a.zip", pack["id"]).json()["error"] == "no_pictures"
    assert send(zipped([(f"{n}.png", b"x") for n in range(25)]), "a.zip", pack["id"]).json()["error"] == "too_many"
    assert send(b"PK\x03\x04broken", "a.zip", pack["id"]).status_code == 415
    before = {p for p in (tmp_path / "d").rglob("*") if p.is_file() and "blobs" not in p.parts}
    r = send(zipped([("../../evil.png", b"nope"), ("__MACOSX/._a.jpg", b"x"), ("in/red.jpg", red)]), "a.zip", pack["id"])
    assert r.status_code == 201 and [x["file"] for x in r.json()] == ["evil.png", "red.jpg"] and r.json()[0]["problem"]
    assert r.json()[1]["likely"][0]["id"] == iid
    assert {p for p in (tmp_path / "d").rglob("*") if p.is_file() and "blobs" not in p.parts} == before
    ok = client.post("/api/studio/accept", json={"rows": [{"item": iid, "photo": r.json()[1]["photo"], "picture": r.json()[1]["picture"]}]})
    assert ok.status_code == 201 and client.post("/api/studio/show", json={"rows": ok.json()["before"]}).status_code == 200


# ── what the review found ─────────────────────────────────────────────────────
def test_the_page_can_make_packs_and_find_them_again(tmp_path):
    client = app_client(create_app(tmp_path / "d", web_dist=tmp_path / "no-dist"))
    d = client.post("/api/closet/digitise", files={"file": ("a.jpg", data(scene(closet.COLOURS["red"])))}).json()
    iid = client.post("/api/closet/items", json={"items": [{"name": "Red tee", "category": "tops", "photo": d["photo"], "picture": d["picture"]}]}).json()["items"][0]["id"]
    r = client.post("/api/studio/packs", json={"items": [iid], "together": False, "whole": False, "run": "0123456789abcdef"})
    assert r.status_code == 201
    assert client.get("/api/studio/packs", params={"run": "0123456789abcdef"}).json()["packs"] == [r.json()]
    assert client.get("/api/studio/packs", params={"run": "ffff"}).json()["packs"] == []
    assert client.post("/api/studio/packs", json={"items": [iid] * 11}).status_code == 422


@pytest.mark.scenario("SC-066-01")
def test_the_room_stays_home_when_the_outline_cannot_be_found_again(world, monkeypatch):
    [iid] = add(world, WEAR[:1])
    pack = world.studio_pack({"items": [iid]})
    monkeypatch.setattr(type(world), "_outline", lambda self, flat: (None, "plain"))
    img = np.asarray(Image.open(io.BytesIO(world.studio_file(pack["id"], 1)[1])))
    assert pack["items"][0]["whole"] is False and np.allclose(img[:40, :40].reshape(-1, 3).mean(axis=0), (255, 255, 255), atol=2)


def test_a_photos_comment_stays_home(world):
    from lastseen.photos import store_photo
    raw = data(scene(busy=True), comment=b"SecretComment")
    assert b"SecretComment" in raw
    photo = store_photo(world.blobs, raw)["sha"]
    [iid] = [i["id"] for i in world.add_garments({"items": [{"name": "Navy polo", "category": "tops", "photo": photo}]})["items"]]
    assert b"SecretComment" not in world.studio_file(world.studio_pack({"items": [iid]})["id"], 1)[1]


@pytest.mark.scenario("SC-066-05")
def test_one_thing_by_itself_is_not_cut_in_quarters_and_an_empty_quarter_is_said(world):
    ids = add(world, WEAR[:4])
    pack = world.studio_pack({"items": ids, "together": True})
    [r] = world.studio_results(data(render("navy", SHIRT), "PNG"), "again.png", pack["id"])
    assert r["likely"][0]["id"] == ids[0] and r["hint"] is None
    back = asked(world, pack)[ids[0]]
    sheet = Image.new("RGB", (1000, 1000), back)
    for n in (0, 1, 3):
        sheet.paste(render(WEAR[n][1], WEAR[n][2], back, 500), ((n % 2) * 500, (n // 2) * 500))
    got = world.studio_results(data(sheet, "PNG"), "sheet.png", pack["id"])
    assert "Red tee didn't come back" in got[2]["problem"] and [g.get("hint") for g in got] == [ids[0], ids[1], None, ids[3]]


@pytest.mark.scenario("SC-066-06")
def test_your_own_photo_is_never_taken_for_a_new_one(world):
    [iid] = add(world, WEAR[:1])
    doc = world.store.item(iid)
    pack = world.studio_pack({"items": [iid]})
    [r] = world.studio_results(data(scene(closet.COLOURS["navy"])), "IMG_1.jpg", pack["id"])
    assert "your own photo of Navy polo" in r["problem"]
    with pytest.raises(DomainError, match="own photo"):
        world.studio_accept({"rows": [{"item": iid, "photo": doc["photo"], "picture": closet.picture_of(doc)}]})


def test_a_new_photo_starts_over(world):
    [iid] = add(world, WEAR[:1])
    new = world.digitise(data(render("navy", SHIRT)))
    world.studio_accept({"rows": [{"item": iid, "photo": new["photo"], "picture": new["picture"]}]})
    assert world.studio_home()["things"][0]["improved"]
    other = world.digitise(data(scene(closet.COLOURS["red"])))
    world.update_item(iid, {"photo": other["photo"], "picture": None, "wardrobe": {"picture": other["picture"]}})
    [t] = world.studio_home()["things"]
    assert not t["improved"] and t["original"]["photo"] == other["photo"] and t["original"]["picture"] == other["picture"]


def test_a_desk_things_first_cut_out_stays_the_original(world):
    d = world.digitise(data(scene(closet.COLOURS["red"], TROUSERS)), "desk")
    [iid] = [i["id"] for i in world.add_garments({"collection": "desk", "items": [{"name": "Red lamp", "photo": d["photo"], "picture": d["picture"]}]})["items"]]
    for scale in (0.8, 0.7):
        new = world.digitise(data(render("red", TROUSERS, scale=scale)))
        done = world.studio_accept({"rows": [{"item": iid, "photo": new["photo"], "picture": new["picture"]}]})
        assert world._original(world.store.item(iid)) == (d["photo"], d["picture"])
    world.studio_show({"rows": [{"item": iid, "show": d["picture"]}]})
    assert closet.picture_of(world.store.item(iid)) == d["picture"] and len(world.item_detail(iid)["versions"]) == 4 and done


@pytest.mark.scenario("SC-066-07")
def test_a_name_from_another_pack_is_not_matched_here(world):
    ids = add(world, WEAR[:2])
    pack = world.studio_pack({"items": ids[1:]})
    [r] = world.studio_results(data(render("navy", SHIRT)), f"1-navy-polo-ls{closet.garment_tag(ids[0])}.jpg", pack["id"])
    assert "This is Navy polo" in r["problem"]


@pytest.mark.scenario("SC-066-09")
def test_a_damaged_picture_does_not_stop_the_zip(world):
    [iid] = add(world, WEAR[:1])
    pack = world.studio_pack({"items": [iid]})
    good, out = data(render("navy", SHIRT)), io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("bad.jpg", bytes(range(256)) * 40)
        z.writestr("good.jpg", good)
    raw = bytearray(out.getvalue())
    raw[45:60] = b"\xff" * 15
    got = world.studio_results(bytes(raw), "a.zip", pack["id"])
    assert "damaged" in got[0]["problem"] and got[1]["likely"][0]["id"] == iid
    huge = io.BytesIO()
    Image.new("1", (12000, 12000)).save(huge, "PNG")
    with pytest.raises(DomainError) as e:
        world.studio_results(huge.getvalue(), "huge.png", pack["id"])
    assert e.value.status == 413


@pytest.mark.parametrize("text", ["[]", '{"packs": {}}', '{"packs": [1, {"id": "x"}, {"id": "y", "made_at": "soon", "items": [1]}]}', "nonsense"])
def test_an_odd_settings_file_is_not_the_end(world, text):
    ids = add(world, WEAR[:1])
    (world.data_dir / "config").mkdir(exist_ok=True)
    (world.data_dir / "config/studio.json").write_text(text)
    with pytest.raises(DomainError):
        world.studio_results(data(render("red", SHIRT)), "a.jpg")
    assert world.studio_file(world.studio_pack({"items": ids})["id"], 1)


@pytest.mark.scenario("SC-066-05")
@pytest.mark.parametrize("filled", [(0, 1, 2, 3), (0, 1, 2), (0, 3), (0, 2), (1,)])
def test_a_sheet_of_look_alikes_is_still_a_sheet(world, filled):
    ids = add(world, [(f"Black jeans {n}", "black", TROUSERS, "bottoms") for n in range(4)])
    pack = world.studio_pack({"items": ids, "together": True})
    sheet = Image.new("RGB", (1000, 1000), (255, 255, 255))
    for n in filled:
        sheet.paste(render("black", TROUSERS, side=500), ((n % 2) * 500, (n // 2) * 500))
    got = world.studio_results(data(sheet, "PNG"), "sheet.png", pack["id"])
    assert [n for n, g in enumerate(got) if g.get("hint") == ids[n]] == list(filled) and len(got) == 4


def test_what_went_out_is_not_taken_for_what_came_back(world):
    ids = add(world, WEAR[:2])
    for together in (False, True):
        pack = world.studio_pack({"items": ids, "together": together})
        name, raw = world.studio_file(pack["id"], 1)
        saved = (world.data_dir / "config/studio.json").read_text()
        assert "went out" in world.studio_results(raw, name, pack["id"])[0]["problem"]
        assert world.studio_file(pack["id"], 1)[1] == raw and (world.data_dir / "config/studio.json").read_text() == saved
