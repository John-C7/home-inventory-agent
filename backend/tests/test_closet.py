"""Spec 053: the digital closet."""
import hashlib
import io
import json
import os
import re
import time
from pathlib import Path

import numpy as np
import pytest
import yaml
from PIL import Image, ImageDraw, ImageFilter

from .conftest import git
from lastseen import closet, vision
from lastseen.backup import export_archive, restore_archive
from lastseen.errors import DomainError
from lastseen.photos import blob_files
from lastseen.service import World

SHIRT = [(36, 15), (15, 26), (8, 45), (23, 50), (27, 43), (27, 87), (73, 87), (73, 43), (77, 50), (92, 45), (85, 26), (64, 15)]
TROUSERS = [(31, 8), (69, 8), (77, 93), (57, 93), (50, 38), (43, 93), (23, 93)]


def shape(points=SHIRT, side=700, scale=0.75) -> Image.Image:
    k, off = side * scale / 100, side * (1 - scale) / 2
    m = Image.new("L", (side, side))
    ImageDraw.Draw(m).polygon([(x * k + off, y * k + off) for x, y in points], fill=255)
    return m


def scene(colour="#1f2d4d", points=SHIRT, side=700, busy=False, seed=1, shade=False) -> Image.Image:
    """An invented photo: a flat garment on a lit wall (or a chequered bedspread), with a soft shadow and grain."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:side, 0:side].astype(np.float32)
    if busy:
        pal = np.array([[180, 70, 70], [235, 225, 205], [70, 90, 130]], dtype=np.float32)
        base = pal[((x // 60).astype(int) + (y // 60).astype(int)) % 3]
    else:
        base = np.array([214, 206, 192], dtype=np.float32) + (y / side * 18)[..., None] - (x / side * 12)[..., None]
    img = Image.fromarray(np.clip(base + rng.normal(0, 3, (side, side, 1)), 0, 255).astype(np.uint8))
    m = shape(points, side)
    shadow = Image.new("L", m.size)
    shadow.paste(m, (8, 10))
    img.paste((30, 28, 24), (0, 0), shadow.filter(ImageFilter.GaussianBlur(9)).point(lambda v: int(v * 0.3)))
    cloth = np.full((side, side, 3), [int(colour[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32)
    if shade:
        cloth *= np.where(x < side * 0.42, 0.72, 1.0)[..., None]
    img.paste(Image.fromarray(np.clip(cloth + rng.normal(0, 4, (side, side, 1)), 0, 255).astype(np.uint8)), (0, 0), m)
    return img


def data(img: Image.Image, fmt="JPEG", **kw) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **kw)
    return buf.getvalue()


def blob(world, sha) -> Image.Image:
    return Image.open(next((world.blobs / sha[:2]).glob(f"{sha}.*")))


@pytest.mark.scenario("SC-053-01")
def test_a_plain_background_is_cut_away_without_a_model():
    photo, truth = scene(), np.asarray(shape().resize((256, 256))) > 127
    mask = closet.plain_mask(photo)
    got = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).resize((256, 256))) > 127
    assert (got & truth).sum() / (got | truth).sum() > 0.9
    pic = closet.cut(photo, mask)
    assert pic.size == (480, 480) and pic.mode == "RGBA"
    a = np.asarray(pic.getchannel("A"))
    assert a[0, 0] == a[-1, -1] == a[0, -1] == 0
    ys, xs = np.nonzero(a > 128)
    assert abs((xs.min() + xs.max()) / 2 - 240) < 4 and abs((ys.min() + ys.max()) / 2 - 240) < 4


@pytest.mark.scenario("SC-053-02")
def test_a_busy_background_is_not_guessed_at(world):
    assert closet.plain_mask(scene(busy=True)) is None
    r = world.digitise(data(scene(busy=True)))
    assert r["how"] == "none" and r["picture"] is None and r["photo"]
    assert r["suggestion"]["name"] == "" and r["suggestion"]["category"] == "clothing" and r["ai"] is False


@pytest.mark.scenario("SC-053-03")
def test_a_picture_already_cut_out_keeps_its_outline(world):
    img = Image.new("RGBA", (500, 500), (0, 0, 0, 0))
    img.paste((184, 51, 47, 255), (0, 0), shape(side=500))
    r = world.digitise(data(img, "PNG"))
    assert r["how"] == "own" and r["photo"] is None and r["suggestion"]["color"] == "red"
    a = np.asarray(blob(world, r["picture"]).getchannel("A")) > 127
    full = (np.asarray(shape(side=500)) > 127).sum() / 500 ** 2
    box = shape(side=500).getbbox()
    grown = (480 * 0.9 / max(box[2] - box[0], box[3] - box[1])) ** 2 * 500 ** 2 / 480 ** 2
    assert abs(a.mean() - full * grown) < 0.02


@pytest.mark.scenario("SC-053-04")
@pytest.mark.parametrize("word", ["navy", "red", "white", "black", "olive", "light blue"])
@pytest.mark.parametrize("shade", [False, True])
def test_the_main_colour_gets_a_plain_word(word, shade):
    photo = scene(closet.COLOURS[word], shade=shade and word not in ("white", "light blue"))
    assert closet.colour_of(closet.cut(photo, np.asarray(shape(), dtype=np.float32) / 255)) == word


@pytest.mark.scenario("SC-053-05")
def test_digitising_writes_nothing_to_the_world(empty_client):
    img = scene()
    exif = Image.Exif()
    exif[0x010F], exif[0x0110] = "SecretCam", "Model 9"
    exif.get_ifd(0x8825)[1] = "N"
    before = empty_client.get("/api/history?limit=1").json()
    r = empty_client.post("/api/closet/digitise", files={"file": ("polo.jpg", data(img, exif=exif), "image/jpeg")})
    assert r.status_code == 201
    assert empty_client.get("/api/history?limit=1").json() == before
    for sha, kind in ((r.json()["photo"], "image/jpeg"), (r.json()["picture"], "image/webp")):
        got = empty_client.get(f"/api/photos/{sha}")
        assert got.headers["content-type"] == kind and hashlib.sha256(got.content).hexdigest() == sha
        assert b"SecretCam" not in got.content and not Image.open(io.BytesIO(got.content)).getexif()
    assert empty_client.post("/api/closet/digitise", files={"file": ("x.jpg", b"not a picture", "image/jpeg")}).status_code == 415


def three(world):
    out = []
    for colour, points, name, cat in (("navy", SHIRT, "Navy polo", "tops"), ("red", SHIRT, "Red tee", "tops"), ("olive", TROUSERS, "Olive chinos", "bottoms")):
        d = world.digitise(data(scene(closet.COLOURS[colour], points)))
        out.append({"name": name, "category": cat, "color": d["suggestion"]["color"], "photo": d["photo"], "picture": d["picture"]})
    return out


@pytest.mark.scenario("SC-053-06")
def test_many_garments_are_one_commit_and_undo_takes_them_back(world):
    rows, head = three(world), world.repo.head()
    for bad in ({"name": " "}, {"category": "tools"}, {"picture": "0" * 64}):
        with pytest.raises(DomainError):
            world.add_garments({"items": [rows[0], rows[1] | bad]})
    assert world.repo.head() == head
    r = world.add_garments({"items": rows})
    assert git(world, "log", "-1", "--format=%s").strip() == "item: add 3 items"
    assert "- Olive chinos: added, not placed yet" in git(world, "log", "-1", "--format=%b")
    assert git(world, "rev-list", "--count", f"{head}..HEAD").strip() == "1"
    doc = yaml.safe_load((world.repo.root / "items/navy-polo.yaml").read_text())
    assert doc["photo"] == rows[0]["photo"] and doc["wardrobe"]["picture"] == rows[0]["picture"]
    assert not [p for p in git(world, "ls-files").splitlines() if p.endswith((".jpg", ".webp"))]      # never in git
    row = next(g for g in world.wardrobe()["garments"] if g["item"]["id"] == "navy-polo")
    assert row["item"]["picture"] == rows[0]["picture"] and row["tag"] == r["items"][0]["tag"]
    world.undo_commit(r["commit"])
    assert not {"navy-polo", "red-tee", "olive-chinos"} & {g["id"] for g in world.garments()}


def test_garments_can_be_put_somewhere(sample):
    where = next(l for l in sample.locations if sample.locations[l]["kind"] == "zone")
    r = sample.add_garments({"items": three(sample)[:2], "location": where})
    assert all(sample.store.item(i["id"])["last_seen"]["location"] == where for i in r["items"])
    assert len({sample.store.item(i["id"])["last_seen"]["sighting"] for i in r["items"]}) == 2


@pytest.mark.scenario("SC-053-07")
def test_a_garment_that_is_here_already_is_spotted(world):
    photo = scene(closet.COLOURS["navy"])
    first = world.digitise(data(photo))
    assert first["same"] is None
    world.add_garments({"items": [{"name": "Navy polo", "category": "tops", "color": "navy", "photo": first["photo"], "picture": first["picture"]}]})
    assert world.digitise(data(photo))["same"] | {"tag": ""} == {"id": "navy-polo", "name": "Navy polo", "tag": "", "why": "same photo"}
    again = world.digitise(data(photo.resize((520, 520)), quality=70))
    assert again["same"]["why"] == "same picture"
    cutout = blob(world, first["picture"])
    assert world.digitise(data(cutout, "PNG"))["same"]["id"] == "navy-polo"          # shared from a phone, already cut out
    assert world.digitise(data(scene(closet.COLOURS["red"])))["same"] is None
    assert world.digitise(data(scene(closet.COLOURS["navy"], TROUSERS)))["same"] is None


@pytest.mark.scenario("SC-053-08")
def test_a_tag_finds_its_garment(world, monkeypatch):
    ids = [world.create_item({"name": n, "category": "tops"})["id"] for n in ("Navy polo", "Red tee")]
    tag = closet.garment_tag(ids[0])
    assert re.fullmatch(r"[0-9a-f]{7}", tag) and tag == hashlib.sha256(b"navy-polo").hexdigest()[:7]
    world.update_item(ids[0], {"name": "Dark polo"})
    assert world.garment_by_tag(tag)["name"] == world.garment_by_tag("#" + tag[:4].upper())["name"] == "Dark polo"
    for bad, status in ((tag[:3], 422), ("zzzz", 404)):
        with pytest.raises(DomainError) as e:
            world.garment_by_tag(bad)
        assert e.value.status == status
    monkeypatch.setattr(closet, "garment_tag", lambda i: "abcd" + ("111" if i == ids[0] else "222"))
    with pytest.raises(DomainError) as e:
        world.garment_by_tag("abcd")
    assert e.value.status == 409 and len(e.value.extra["items"]) == 2


@pytest.mark.scenario("SC-053-09")
def test_backups_carry_the_pictures(world, tmp_path):
    rows = three(world)
    world.add_garments({"items": rows})
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before
    left_out = world.digitise(data(scene(closet.COLOURS["pink"])))
    two_days_ago = time.time() - 2 * 24 * 3600
    for p in blob_files(world.blobs):
        os.utime(p, (two_days_ago, two_days_ago))             # clean-up leaves newer ones (spec 056)
    orphans = {o["sha"] for o in world.prune_orphan_blobs()["orphans"]}
    assert orphans == {left_out["photo"], left_out["picture"]}
    m = export_archive(world.data_dir, tmp_path / "b.tar.gz")
    assert len(m["blobs"]) == 6
    restore_archive(tmp_path / "b.tar.gz", tmp_path / "back")
    for r in rows:
        for sha in (r["photo"], r["picture"]):
            path = next((tmp_path / "back/blobs" / sha[:2]).glob(f"{sha}.*"))
            assert hashlib.sha256(path.read_bytes()).hexdigest() == sha


@pytest.mark.scenario("SC-053-10")
def test_the_models_are_optional_and_checked(world, tmp_path, monkeypatch, empty_client):
    st = empty_client.get("/api/closet/status").json()
    assert st["ready"] is False and "make " in st["why"]
    good = b"a small model"
    files = (vision.ModelFile("m.onnx", "w", "https://example.invalid/m.onnx", hashlib.sha256(good).hexdigest(), len(good), "Apache-2.0"),)
    monkeypatch.setattr(vision, "FILES", files)
    monkeypatch.setattr(vision, "package_installed", lambda: True)
    v = vision.Vision(tmp_path / "models")
    with pytest.raises(vision.ModelError):
        v.download(fetch=lambda req, timeout: io.BytesIO(b"something else"))
    assert not v.ready and not list((tmp_path / "models").iterdir())

    def offline(req, timeout):
        raise OSError("no network")
    with pytest.raises(vision.ModelError, match="couldn't be downloaded"):
        v.download(fetch=offline)
    v.download(fetch=lambda req, timeout: io.BytesIO(good))
    assert v.ready and (tmp_path / "models/m.onnx").read_bytes() == good
    v.download(fetch=offline)                                                         # already here: nothing to fetch


def bank():
    return json.loads(vision.LABELS.read_text()), np.load(vision.VECTORS).astype(np.float32)


@pytest.mark.scenario("SC-053-11")
def test_the_labels_fit_the_vectors(world, monkeypatch):
    labels, vectors = bank()
    assert vectors.shape == (sum(len(labels[k]) for k in vision.KINDS), 768)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=0.01)
    assert all(world.is_garment(c) for _, c, _ in labels["types"])
    assert [c for c, _ in labels["colours"]] == list(closet.COLOURS)
    names = [t[0] for t in labels["types"]]
    polo, watch = vectors[names.index("Polo")], vectors[len(names) + len(labels["patterns"]) + 5]
    assert vision.describe(polo, labels, vectors)["type"] == "Polo" and vision.describe(polo, labels, vectors)["garment"]
    assert vision.describe(watch, labels, vectors)["garment"] is False

    # and in a photo, with stand-ins for the two networks: the outline is the true shape, the look is a polo's
    monkeypatch.setattr(vision.Vision, "ready", property(lambda self: True))
    monkeypatch.setattr(vision.Vision, "outline", lambda self, img: np.asarray(shape().resize((320, 320)), dtype=np.float32) / 255)
    monkeypatch.setattr(vision.Vision, "embed", lambda self, img: polo)
    r = world.digitise(data(scene(busy=True)))
    assert r["how"] == "ai" and r["ai"] and r["garment"]
    assert r["suggestion"]["category"] == "tops" and r["suggestion"]["name"].endswith("polo")


@pytest.mark.scenario("SC-053-14")
def test_colours_are_the_same_words_on_both_sides():
    ts = (Path(__file__).parents[2] / "web/src/lib/colours.ts").read_text()
    table = ts[ts.index("COLOURS: Record"):ts.index("};")]
    pairs = {(a or b): c for a, b, c in re.findall(r'(?:"([a-z ]+)"|(\w+)): "(#[0-9a-f]{6})"', table)}
    assert pairs == closet.COLOURS


def test_an_unknown_picture_is_refused_on_an_edit(world):
    iid = world.create_item({"name": "White tee"})["id"]
    with pytest.raises(DomainError):
        world.update_item(iid, {"wardrobe": {"picture": "f" * 64}})
    assert isinstance(world, World)
