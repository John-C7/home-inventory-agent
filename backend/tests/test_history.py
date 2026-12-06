"""Spec 003: sightings, the git world repo, and the rebuildable projection."""
import io
from datetime import timedelta

import pytest
from PIL import Image

from lastseen.photos import blob_path
from lastseen.service import World
from lastseen.util import now
from lastseen.worldrepo import WorldWriteError

from .conftest import build_room, git

sc = pytest.mark.scenario


def commits(world) -> int:
    return int(git(world, "rev-list", "--count", "HEAD").strip())


@pytest.fixture
def watch_world(world):
    ids = build_room(world)
    world.create_item({"name": "Steve Madden watch", "brand": "Steve Madden", "category": "watches"})
    return world, ids


@sc("SC-003-01")
def test_a_sighting_is_one_commit(watch_world):
    world, ids = watch_world
    before = commits(world)
    out = world.record_sighting({"item": "steve-madden-watch", "location": ids["shelf"]})
    assert commits(world) == before + 1
    files = git(world, "show", "--name-only", "--format=", "HEAD").split()
    day = now().strftime("%Y/%m/%d")
    assert sorted(files) == sorted([f"sightings/{day}.jsonl", "items/steve-madden-watch.yaml"])
    assert out["commit"] == git(world, "rev-parse", "HEAD").strip()
    assert out["blob"] == git(world, "rev-parse", "HEAD:items/steve-madden-watch.yaml").strip()
    assert git(world, "log", "-1", "--format=%s").strip() == \
        "seen: Steve Madden watch @ Room 1 / Desk / Top shelf"


@sc("SC-003-02")
def test_versions_show_where_the_item_was(watch_world):
    world, ids = watch_world
    t = now()
    for hours, loc in [(30, "ntop"), (20, "ntop"), (2, "shelf")]:
        world.record_sighting({"item": "steve-madden-watch", "location": ids[loc],
                               "seen_at": (t - timedelta(hours=hours)).isoformat()})
    versions = world.versions("steve-madden-watch")
    assert [v["change"] for v in versions] == ["moved", "seen_again", "moved", "created"]
    assert all(len(v["commit"]) == 40 and len(v["blob"]) == 40 for v in versions)
    assert [v["phrase"] for v in versions] == [
        "Top shelf of the desk, Room 1", "Top of the nightstand, Room 1",
        "Top of the nightstand, Room 1", None]


@sc("SC-003-03")
def test_backdated_sighting_does_not_regress_last_seen(watch_world):
    world, ids = watch_world
    world.record_sighting({"item": "steve-madden-watch", "location": ids["shelf"]})
    old = now() - timedelta(days=2)
    world.record_sighting({"item": "steve-madden-watch", "location": ids["bag"], "seen_at": old.isoformat()})
    files = git(world, "show", "--name-only", "--format=", "HEAD").split()
    assert files == [f"sightings/{old.strftime('%Y/%m/%d')}.jsonl"]
    assert world.item_detail("steve-madden-watch")["last_seen"]["location"] == ids["shelf"]
    assert len(world.sightings("steve-madden-watch")) == 2


@sc("SC-003-04")
def test_diff_for_a_version(watch_world):
    world, ids = watch_world
    world.record_sighting({"item": "steve-madden-watch", "location": ids["ntop"],
                           "seen_at": (now() - timedelta(hours=5)).isoformat()})
    moved = world.record_sighting({"item": "steve-madden-watch", "location": ids["shelf"]})
    diff = world.diff(moved["commit"], "items/steve-madden-watch.yaml")["diff"]
    assert "-  location: room-1-nightstand-top" in diff
    assert "+  location: room-1-desk-top-shelf" in diff


@sc("SC-003-05")
def test_projection_rebuilds_from_git_exactly(sample):
    before = sample.store.snapshot()
    data_dir = sample.data_dir
    sample.store.conn.close()
    (data_dir / "lastseen.db").unlink()
    rebuilt = World(data_dir)
    assert rebuilt.store.snapshot() == before
    assert all(commit for _, commit in before["sightings"])


@sc("SC-003-06")
def test_bulk_move_is_one_commit(watch_world):
    world, ids = watch_world
    world.create_item({"name": "Wallet", "category": "wallets-cards"})
    world.create_item({"name": "Keys", "category": "keys-access"})
    before = commits(world)
    out = world.record_bulk({"items": ["steve-madden-watch", "wallet", "keys"], "location": ids["bag"]})
    assert (out["count"], commits(world)) == (3, before + 1)
    files = git(world, "show", "--name-only", "--format=", "HEAD").split()
    assert sum(f.startswith("items/") for f in files) == 3
    assert sum(f.startswith("sightings/") for f in files) == 1
    assert git(world, "log", "-1", "--format=%s").strip() == "moved 3 items → Bag"


def _jpeg_with_exif() -> bytes:
    img = Image.new("RGB", (64, 48), (200, 120, 40))
    exif = Image.Exif()
    exif[0x010F] = "ExampleCam"                       # Make
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2] = "N", (51.0, 30.0, 0.0)           # GPSLatitudeRef, GPSLatitude
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


@sc("SC-003-07")
def test_photos_are_exif_free_and_content_addressed(client):
    raw = _jpeg_with_exif()
    assert b"ExampleCam" in raw
    first = client.post("/api/photos", files={"file": ("a.jpg", raw, "image/jpeg")})
    assert first.status_code == 201
    sha = first.json()["sha"]
    stored = blob_path(client.app.state.world.blobs, sha).read_bytes()
    assert b"ExampleCam" not in stored and b"Exif" not in stored
    assert not Image.open(io.BytesIO(stored)).getexif()
    again = client.post("/api/photos", files={"file": ("b.jpg", raw, "image/jpeg")})
    assert again.json()["sha"] == sha
    text = client.post("/api/photos", files={"file": ("x.txt", b"hello", "text/plain")})
    assert (text.status_code, text.json()["error"]) == (415, "unsupported_photo")
    big = client.post("/api/photos", files={"file": ("big.jpg", b"\0" * (20 * 1024 * 1024 + 1))})
    assert (big.status_code, big.json()["error"]) == (413, "photo_too_large")


@sc("SC-003-08")
def test_checks_are_versioned(watch_world):
    world, ids = watch_world
    world.create_item({"name": "AirPods Pro", "category": "audio"})
    out = world.record_check({"item": "airpods-pro", "location": ids["bag"]})
    assert out["commit"] == git(world, "rev-parse", "HEAD").strip()
    assert git(world, "log", "-1", "--format=%s").strip() == "checked: AirPods Pro not at Bag"
    assert git(world, "show", "--name-only", "--format=", "HEAD").split()[0].startswith("checks/")


@sc("SC-003-09")
def test_git_first_projection_second(watch_world):
    world, ids = watch_world
    before = world.store.snapshot()
    lock = world.repo.root / ".git" / "index.lock"
    lock.write_text("")
    try:
        with pytest.raises(WorldWriteError):
            world.record_sighting({"item": "steve-madden-watch", "location": ids["shelf"]})
    finally:
        lock.unlink()
    assert world.store.snapshot() == before
    assert git(world, "status", "--porcelain").strip() == ""  # working tree restored


@sc("SC-003-10")
def test_previous_collapses_repeated_places(watch_world):
    world, ids = watch_world
    t = now()
    for hours, loc in [(40, "ntop"), (30, "ntop"), (20, "bag"), (1, "ntop")]:
        world.record_sighting({"item": "steve-madden-watch", "location": ids[loc],
                               "seen_at": (t - timedelta(hours=hours)).isoformat()})
    prev = world.previous("steve-madden-watch")
    assert [p["location"] for p in prev] == [ids["bag"], ids["ntop"]]
    assert prev[1]["count"] == 2 and prev[1]["from"] < prev[1]["to"]
    assert all(len(p["commit"]) == 40 for p in prev)
