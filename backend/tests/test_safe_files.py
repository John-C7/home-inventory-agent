"""Safe photo and settings files (spec 056): a cut-off or overlapping write loses nothing.

The programs in SC-056-04 are real, separate processes on one data folder."""
import asyncio
import hashlib
import io
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

from lastseen import api, events, reminders, safefile, sync
from lastseen.devices import Devices
from lastseen.photos import blob_path, store_photo

from .conftest import build_room

sc = pytest.mark.scenario
BACKEND = Path(__file__).resolve().parents[1]
TWO_DAYS = 2 * 24 * 3600


def jpg(color) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="JPEG")
    return buf.getvalue()


def age(path: Path, seconds: float = TWO_DAYS) -> None:
    then = time.time() - seconds
    os.utime(path, (then, then))


@sc("SC-056-01")
def test_uploading_again_repairs_a_cut_off_photo(tmp_path):
    root = tmp_path / "blobs"
    sha = store_photo(root, jpg((10, 20, 30)))["sha"]
    path = blob_path(root, sha)
    path.write_bytes(path.read_bytes()[:40])                 # the power went halfway through
    store_photo(root, jpg((10, 20, 30)))
    assert hashlib.sha256(path.read_bytes()).hexdigest() == sha


@sc("SC-056-02")
def test_a_write_that_fails_partway_leaves_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / "config" / "labels.json"
    safefile.write_atomic(path, b"old")

    def power_cut(*_):
        raise OSError("power cut")
    monkeypatch.setattr(os, "replace", power_cut)
    with pytest.raises(OSError):
        safefile.write_atomic(path, b"new")
    assert path.read_bytes() == b"old" and [p.name for p in path.parent.iterdir()] == ["labels.json"]


@sc("SC-056-03")
def test_clean_up_leaves_photos_younger_than_a_day(world):
    build_room(world)
    old, new, again = (store_photo(world.blobs, jpg(c))["sha"] for c in ((200, 0, 0), (0, 200, 0), (0, 0, 200)))
    age(blob_path(world.blobs, old))
    age(blob_path(world.blobs, again))
    store_photo(world.blobs, jpg((0, 0, 200)))               # uploaded again, not saved yet
    for dry_run in (True, False):
        out = world.prune_orphan_blobs(dry_run=dry_run)
        assert [o["sha"] for o in out["orphans"]] == [old] and out["recent_count"] == 2
    assert not blob_path(world.blobs, old).exists()
    assert blob_path(world.blobs, new).exists() and blob_path(world.blobs, again).exists()


SNOOZER = """
import sys, time
from pathlib import Path
from lastseen import reminders
data, n, start = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
print("READY", flush=True)
while not start.exists():
    time.sleep(0.01)
for k in range(25):
    reminders.set_snooze(data, "low_stock", f"thing-{n}-{k}")
"""


@sc("SC-056-04")
def test_programs_snoozing_at_once_keep_every_snooze(tmp_path):
    data, start = tmp_path / "data", tmp_path / "start"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(BACKEND), os.environ.get("PYTHONPATH")]))}
    procs = [subprocess.Popen([sys.executable, "-c", SNOOZER, str(data), str(n), str(start)], env=env, cwd=BACKEND,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for n in range(4)]
    for p in procs:
        assert p.stdout.readline().strip() == "READY", p.stderr.read()
    start.write_text("")
    for p in procs:
        _, err = p.communicate(timeout=120)
        assert p.returncode == 0, err
    assert len(reminders.load_config(data)["snoozed"]) == 100


@sc("SC-056-04")
def test_a_phone_removed_by_one_program_stays_removed(tmp_path):
    first = Devices(tmp_path)
    _, key = first.pair(first.new_code(), "Old phone")
    second = Devices(tmp_path)                               # a second server on the same folder
    second.remove(second.list()[0]["id"])
    assert not first.knows(key)
    first.pair(first.new_code(), "New phone")
    assert [d["name"] for d in Devices(tmp_path).list()] == ["New phone"]


@sc("SC-056-08")
def test_settings_that_cannot_be_read_are_not_replaced_by_defaults(tmp_path, monkeypatch):
    path = reminders.reminders_config_path(tmp_path)
    reminders.save_config(tmp_path, {"interval_minutes": 77})
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())    # saved by hand in Windows PowerShell
    assert reminders.set_snooze(tmp_path, "low_stock", "a")["interval_minutes"] == 77

    real = Path.read_text

    def held(self, *args, **kwargs):
        if self == path:
            raise OSError("held by another program")
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", held)
    with pytest.raises(OSError):
        reminders.set_snooze(tmp_path, "low_stock", "b")
    monkeypatch.undo()
    assert reminders.load_config(tmp_path)["interval_minutes"] == 77

    path.write_text("{half", encoding="utf-8")
    reminders.set_snooze(tmp_path, "low_stock", "c")
    assert [p.read_text(encoding="utf-8") for p in path.parent.glob("reminders.json.broken-*")] == ["{half"]


@sc("SC-056-02")
@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses to move a file over an open one")
def test_a_write_waits_for_a_file_that_is_open(tmp_path):
    path = tmp_path / "labels.json"
    safefile.write_atomic(path, b"old")
    held = open(path, "rb")
    threading.Timer(0.3, held.close).start()
    safefile.write_atomic(path, b"new")
    assert path.read_bytes() == b"new"


@sc("SC-056-06")
def test_a_new_remote_is_not_up_to_date(world, tmp_path, monkeypatch):
    build_room(world)
    sync.configure_sync(world, str(tmp_path / "first.git"))
    real = world.repo.git
    monkeypatch.setattr(world.repo, "git", lambda *a, **k: "" if a[0] == "push" else real(*a, **k))
    sync.sync_push(world)
    assert sync.sync_status(world)["up_to_date"]
    sync.configure_sync(world, str(tmp_path / "second.git"))
    assert not sync.sync_status(world)["up_to_date"]


@sc("SC-056-05")
def test_a_snooze_pressed_while_a_reminder_is_sent_stays(world):
    build_room(world)

    def sender(url, payload):
        reminders.set_snooze(world.data_dir, "low_stock", "batteries")
        return 200
    out = reminders.dispatch_reminders(world, webhook_url="https://hooks.example.test/x", force=True, sender=sender)
    cfg = reminders.load_config(world.data_dir)
    assert out["delivered"] and cfg["last_sent_at"] and "low_stock:batteries" in cfg["snoozed"]


@sc("SC-056-06")
def test_a_remote_changed_during_a_push_stays_changed(world, tmp_path, monkeypatch):
    build_room(world)
    sync.configure_sync(world, str(tmp_path / "first.git"))
    real = world.repo.git

    def git(*args, **kwargs):
        if args[0] != "push":
            return real(*args, **kwargs)
        sync.configure_sync(world, str(tmp_path / "second.git"))
        return ""
    monkeypatch.setattr(world.repo, "git", git)
    sync.sync_push(world)
    cfg = sync.load_sync_config(world.data_dir)
    assert cfg["remote_url"] == str(tmp_path / "second.git") and cfg["last_synced_head"] is None


@sc("SC-056-07")
@pytest.mark.parametrize("url", ["/api/photos", "/api/events/photo"])
def test_picture_work_happens_off_the_main_thread(empty_client, monkeypatch, url):
    seen = []

    def off_the_loop(root, data):
        try:
            asyncio.get_running_loop()
            seen.append("on the main thread")
        except RuntimeError:
            seen.append("off it")
        return store_photo(root, data)
    monkeypatch.setattr(api, "store_photo", off_the_loop)
    monkeypatch.setattr(events, "store_photo", off_the_loop)
    assert empty_client.post(url, files={"file": ("a.jpg", jpg((1, 2, 3)), "image/jpeg")}).status_code == 201
    assert seen == ["off it"]
