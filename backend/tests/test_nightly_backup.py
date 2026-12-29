"""Spec 058: the nightly encrypted backup, its weekly test, and getting everything back."""
import hashlib
import io
import json
import shutil
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from PIL import Image

from .conftest import app_client, build_room
from lastseen import crypt, jobs, labels, nightly, reminders, sync
from lastseen.api import create_app
from lastseen.backup import BackupError
from lastseen.errors import DomainError
from lastseen.photos import find_blob, store_photo
from lastseen.service import World
from lastseen.util import iso, now

sc = pytest.mark.scenario


def photo(world, colour) -> str:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), colour).save(buf, format="JPEG")
    return store_photo(world.blobs, buf.getvalue())["sha"]


@pytest.fixture
def home(world):
    ids = build_room(world)
    world.create_item({"name": "Zebra umbrella", "location": ids["shelf"], "photo": photo(world, (1, 2, 3))})
    world.create_item({"name": "Drill", "location": ids["bag"], "photo": photo(world, (200, 2, 3))})
    return world


@pytest.fixture
def place(tmp_path) -> Path:
    (tmp_path / "usb").mkdir()
    return tmp_path / "usb"


@pytest.fixture
def on(home, place) -> dict:
    key = nightly.setup(home.data_dir, str(place))["recovery_key"]
    return {"world": home, "place": place, "key": key, "folder": place / f"lastseen-{crypt.Keys(key).id}"}


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def same_home(a: World, folder: Path) -> None:
    b = World(folder)
    assert b.repo.head() == a.repo.head() and b.store.snapshot() == a.store.snapshot()
    for item in a.store.items():
        if item.get("photo"):
            assert find_blob(b.blobs, item["photo"]).read_bytes() == find_blob(a.blobs, item["photo"]).read_bytes()
    b.store.close()


@sc("SC-058-01")
def test_a_backup_brings_everything_back(on, tmp_path, monkeypatch, capsys):
    w = on["world"]
    monkeypatch.setenv("LASTSEEN_ALLOW_PRIVATE_WEBHOOKS", "1")
    reminders.save_config(w.data_dir, {"enabled": True, "interval_minutes": 90, "webhook_url": "http://127.0.0.1/SECRETHOOK",
                                       "muted_kinds": ["low_stock"]})
    reminders.set_snooze(w.data_dir, "checkup_due", "drill")
    labels.save(w.data_dir, "https://pc.tail1.ts.net", ())
    sync.configure_sync(w, "https://me:SECRETPW@nas.example/home.git")
    out = jobs.do(w, "backup")
    assert out["new"] and out["photos"] == 2 and out["missing"] == []

    monkeypatch.setenv("LASTSEEN_RECOVERY_KEY", on["key"].lower().replace("-", " "))
    from lastseen import cli
    cli.main(["restore", str(on["place"]), "--into", str(tmp_path / "back")])
    assert "Restored 2 things" in capsys.readouterr().out
    same_home(w, tmp_path / "back")
    cfg = reminders.load_config(tmp_path / "back")
    assert (cfg["enabled"], cfg["interval_minutes"], cfg["muted_kinds"], cfg["webhook_url"]) == (True, 90, ["low_stock"], None)
    assert "checkup_due:drill" in cfg["snoozed"]
    assert labels.load(tmp_path / "back", ())["base"] == "https://pc.tail1.ts.net"
    assert sorted(p.name for p in (tmp_path / "back" / "config").iterdir() if not p.name.startswith(".")) == ["labels.json", "reminders.json"]
    keys = crypt.Keys(on["key"])
    opened = b"".join(keys.unseal(rel, data) for rel, data in files(on["folder"]).items() if rel != "README.txt")
    assert b"checkup_due:drill" in opened                   # so the search below looks in the right place
    opened += b"".join(files(tmp_path / "back").values())   # the history is packed: look at it unpacked too
    for secret in (b"SECRETHOOK", b"SECRETPW", on["key"].encode(), on["key"].replace("-", "").encode()):
        assert secret not in opened


@sc("SC-058-02")
def test_nothing_can_be_read_or_changed_without_the_key(on, tmp_path):
    w = on["world"]
    jobs.do(w, "backup")
    shas = [i["photo"] for i in w.store.items()]
    for rel, data in files(on["folder"]).items():
        assert not any(s in rel for s in shas) and b"\xff\xd8\xff" not in data[:64]
        for plain in (b"zebra", b"PACK", w.repo.head().encode(), *(s.encode() for s in shas)):
            assert plain not in data.lower() if plain == b"zebra" else plain not in data
    into = tmp_path / "back"
    with pytest.raises(BackupError, match="belongs to this key"):
        nightly.restore_folder(on["place"], crypt.new_key(), into)
    typo = ("B" if on["key"][0] != "B" else "C") + on["key"][1:]
    with pytest.raises(BackupError, match="typing mistake"):
        nightly.restore_folder(on["place"], typo, into)
    a, b = sorted((on["folder"] / "photos").glob("*/*"))
    before = a.read_bytes(), b.read_bytes()
    a.write_bytes(before[1])
    b.write_bytes(before[0])
    with pytest.raises(BackupError, match="can't be opened"):
        nightly.restore_folder(on["place"], on["key"], into)
    a.write_bytes(before[0])
    b.write_bytes(before[1])
    history = next(on["folder"].glob("backups/*/history"))
    data = bytearray(history.read_bytes())
    data[len(data) // 2] ^= 1
    history.write_bytes(data)
    with pytest.raises(BackupError, match="can't be opened"):
        nightly.restore_folder(on["folder"], on["key"], into)
    assert not into.exists()


@sc("SC-058-03")
def test_only_what_is_new_is_copied(on):
    w = on["world"]
    first = jobs.do(w, "backup")
    was = files(on["folder"])
    again = jobs.do(w, "backup")
    assert not again["new"] and again["stamp"] == first["stamp"] and files(on["folder"]) == was
    assert "Nothing changed" in jobs.load(w.data_dir)["last"]["backup"]["detail"]
    w.create_item({"name": "Lamp", "photo": photo(w, (9, 200, 9))})
    third = jobs.do(w, "backup")
    assert third["new"] and third["new_photos"] == 1 and third["photos"] == 3
    now_ = files(on["folder"])
    assert {k: v for k, v in now_.items() if k in was and k.startswith("photos/")} == {k: v for k, v in was.items() if k.startswith("photos/")}
    reminders.save_config(w.data_dir, {"interval_minutes": 45})             # a setting alone is worth a backup too
    assert jobs.do(w, "backup")["new"]


@sc("SC-058-04")
@pytest.mark.parametrize("stop_at", [0, 1, 2])
def test_a_backup_that_was_cut_off_doesnt_count(on, tmp_path, monkeypatch, stop_at):
    w = on["world"]
    jobs.do(w, "backup")
    before = tmp_path / "before"
    shutil.copytree(w.data_dir, before)
    w.create_item({"name": "Lamp", "photo": photo(w, (9, 200, 9))})
    real, wrote = nightly.write_atomic, []

    class Killed(BaseException):
        pass

    def write(path, data, **how):
        if "lastseen-" in str(path) and "usb" in str(path):
            if len(wrote) == stop_at:
                raise Killed
            wrote.append(path)
        return real(path, data, **how)
    monkeypatch.setattr(nightly, "write_atomic", write)
    with pytest.raises(Killed):
        jobs.do(w, "backup")
    monkeypatch.undo()
    nightly.restore_folder(on["place"], on["key"], tmp_path / "old")
    then, old = World(before), World(tmp_path / "old")
    assert old.repo.head() == then.repo.head() != w.repo.head()
    then.store.close(), old.store.close()
    jobs.do(w, "backup")
    nightly.restore_folder(on["place"], on["key"], tmp_path / "new")
    same_home(w, tmp_path / "new")
    assert all((p / "manifest").exists() for p in (on["folder"] / "backups").iterdir())      # what was cut off is gone


@sc("SC-058-05")
@pytest.mark.parametrize("what", ["photos/*/*", "backups/*/history", "backups/*/manifest"])
def test_the_weekly_test_finds_damage_and_the_next_backup_repairs_it(on, what):
    w = on["world"]
    jobs.do(w, "backup")
    assert jobs.do(w, "test")["counts"]["items"] == 2
    last = lambda: jobs.load(w.data_dir)["last"]            # noqa: E731
    assert nightly.status(w.data_dir, last())["problem"] is None
    victim = next(on["folder"].glob(what))
    victim.write_bytes(victim.read_bytes()[:100])
    with pytest.raises(DomainError) as exc:
        jobs.do(w, "test")
    assert exc.value.code == "backup_test_failed"
    assert "test restore failed" in nightly.status(w.data_dir, last())["problem"]
    jobs.do(w, "backup")
    assert nightly.due(w.data_dir, "test", last())          # not only next week
    assert jobs.do(w, "test")["blobs"] == 2
    assert nightly.status(w.data_dir, last())["problem"] is None


@sc("SC-058-05")
def test_when_the_backup_and_its_test_are_due(on):
    w, runner = on["world"], jobs.JobRunner(on["world"])
    assert runner._due("backup", {}) and not runner._due("test", {})
    t = now()
    ran = lambda days: {"started_at": iso(t - timedelta(days=days)), "last_ok_at": iso(t - timedelta(days=days)), "failures": 0}  # noqa: E731
    assert not runner._due("backup", {"backup": ran(0)}) and runner._due("backup", {"backup": ran(1.01)})
    assert runner._due("test", {"backup": ran(0)})
    assert not runner._due("test", {"backup": ran(0), "test": ran(6)}) and runner._due("test", {"backup": ran(0), "test": ran(7)})
    nightly.turn_off(w.data_dir)
    assert not runner._due("backup", {}) and not runner._due("test", {"backup": ran(0)})


@sc("SC-058-06")
def test_an_unplugged_drive(on, tmp_path):
    w, place = on["world"], on["place"]
    place.rename(tmp_path / "away")
    for _ in range(2):                                      # not there at all, then an empty folder where it's plugged in
        with pytest.raises(DomainError) as exc:
            jobs.do(w, "backup")
        assert exc.value.code == "backup_place_missing" and "plugged in" in exc.value.detail and exc.value.status >= 500
        assert not place.exists() or not list(place.iterdir())
        place.mkdir(exist_ok=True)
    last = jobs.load(w.data_dir)["last"]
    assert nightly.status(w.data_dir, last)["problem"] is None
    last["backup"]["last_ok_at"] = iso(now() - timedelta(days=4))
    assert "no backup for over 3 days" in nightly.status(w.data_dir, last)["problem"]
    place.rmdir()
    (tmp_path / "away").rename(place)
    assert jobs.do(w, "backup")["new"]


@sc("SC-058-07")
def test_which_backups_are_kept():
    day = datetime(2026, 12, 29, 3)
    stamps = [f"{day - timedelta(days=n):%Y%m%dT%H%M%S}" for n in range(500)] + ["20261229T120000"]
    keep = nightly.worth_keeping(stamps)
    assert "20261229T120000" in keep and "20261229T030000" not in keep      # the newest of the day
    assert {f"202612{d}T030000" for d in range(23, 29)} <= keep
    assert {"20261130T030000", "20260131T030000"} <= keep and "20251231T030000" not in keep
    assert len(keep) <= 7 + 5 + 12 and nightly.worth_keeping(stamps[:1]) == set(stamps[:1])


@sc("SC-058-07")
def test_photos_of_a_kept_backup_stay(on, tmp_path, monkeypatch):
    w = on["world"]
    clock = datetime(2026, 10, 1, 3).astimezone()
    monkeypatch.setattr(nightly, "now", lambda: clock)
    old = w.store.item("drill")["photo"]
    jobs.do(w, "backup")
    w.update_item("drill", {"photo": photo(w, (0, 0, 90))})
    for n in range(1, 4):                                   # the old photo is only in October's backup now
        clock = datetime(2026, 11, n, 3).astimezone()
        w.create_item({"name": f"Thing {n}"})
        jobs.do(w, "backup")
    vault = nightly.Vault.ours(w.data_dir)
    first = vault.stamps()[0]
    nightly.restore_folder(on["place"], on["key"], tmp_path / "oct", first)
    assert find_blob(tmp_path / "oct" / "blobs", old)
    monkeypatch.setattr(nightly, "worth_keeping", lambda stamps: set(stamps[-1:]))
    vault._forget()
    assert len(vault.stamps()) == 1 and not (on["folder"] / vault._photo(old)).exists()
    assert len(list((on["folder"] / "photos").glob("*/*"))) == 2


@sc("SC-058-08")
def test_the_key_is_shown_once(home, place):
    app = create_app(home.data_dir, web_dist=place / "none")
    c = app_client(app)
    assert c.get("/api/backup").json()["on"] is False
    assert c.post("/api/backup/run").json()["error"] == "backup_off"
    for bad in ("usb", str(place / "nope"), str(home.data_dir / "config"), ""):
        assert c.put("/api/backup", json={"place": bad}).status_code == 422, bad
    made = c.put("/api/backup", json={"place": str(place)})
    key = made.json()["recovery_key"]
    assert len(key.split("-")) == 9 and made.headers["cache-control"] == "no-store"
    assert c.post("/api/backup/run").json()["new"] and c.post("/api/backup/test").json()["blobs"] == 2
    said = json.dumps([c.get("/api/backup").json(), c.put("/api/backup", json={"place": str(place)}).json(), c.get("/api/storage/jobs").json()])
    assert key not in said and '"recovery_key": null' in said
    assert c.post("/api/backup/check-key", json={"key": key.lower()}).json()["ok"]
    assert c.post("/api/backup/check-key", json={"key": crypt.new_key()}).json()["error"] == "wrong_key"
    assert c.post("/api/backup/check-key", json={"key": "abcd"}).status_code == 422
    assert c.get("/api/backup").json()["key_checked_at"]
    was = files(place)
    fresh = c.put("/api/backup", json={"place": str(place), "fresh_key": True}).json()["recovery_key"]
    assert fresh and fresh != key and {k: files(place)[k] for k in was} == was
    assert c.delete("/api/backup").json()["on"] is False
    assert c.put("/api/backup", json={"place": str(place)}).json()["recovery_key"] is None       # the same key goes on
    app.state.world.store.close()


@sc("SC-058-08")
def test_a_paired_phone_cant_touch_the_backup(home, place):
    app = create_app(home.data_dir, web_dist=place / "none")
    code = app_client(app).post("/api/devices/code").json()["code"]
    from fastapi.testclient import TestClient
    phone = TestClient(app, base_url="https://testserver", headers={"X-Lastseen": "1"})
    assert phone.post("/api/devices/pair", json={"code": code}).status_code == 201
    for method, path in (("PUT", ""), ("DELETE", ""), ("POST", "/run"), ("POST", "/test"), ("POST", "/check-key")):
        assert phone.request(method, "/api/backup" + path, json={"place": str(place), "key": "x"}).json()["error"] == "computer_only"
    app.state.world.store.close()


@sc("SC-058-09")
def test_a_lost_photo_doesnt_stop_the_rest(on, tmp_path):
    w = on["world"]
    drill = w.store.item("drill")["photo"]
    find_blob(w.blobs, drill).unlink()
    out = jobs.do(w, "backup")
    assert out["missing"] == [drill] and out["photos"] == 1
    assert "1 photo is missing" in jobs.load(w.data_dir)["last"]["backup"]["detail"]
    assert jobs.do(w, "test")["blobs"] == 1
    assert nightly.restore_folder(on["place"], on["key"], tmp_path / "back")["missing"] == 1


@sc("SC-058-10")
def test_saving_goes_on_during_a_backup(on, tmp_path, monkeypatch):
    w = on["world"]
    began, saved, real = threading.Event(), threading.Event(), nightly.describe_snapshot

    def slow(snap):
        began.set()
        assert saved.wait(20), "a save waited for the backup"
        return real(snap)
    monkeypatch.setattr(nightly, "describe_snapshot", slow)
    out = {}
    t = threading.Thread(target=lambda: out.update(jobs.do(w, "backup")))
    head = w.repo.head()
    t.start()
    assert began.wait(20)
    w.create_item({"name": "Lamp"})
    saved.set()
    t.join(20)
    assert nightly.restore_folder(on["place"], on["key"], tmp_path / "back")["head"] == head


@sc("SC-058-11")
def test_old_passphrase_bundles_still_open():
    # Made by lastseen before spec 058: encrypt_bytes(b"# v2 git bundle\nhello " * 5, "correct horse")
    old = bytes.fromhex(OLD)
    assert sync.decrypt_bytes(old, "correct horse") == b"# v2 git bundle\nhello " * 5
    with pytest.raises(DomainError):
        sync.decrypt_bytes(old, "wrong")
    new = sync.encrypt_bytes(b"abc", "correct horse")
    assert new.startswith(b"LSE2") and sync.decrypt_bytes(new, "correct horse") == b"abc"
    for bad in (new[:-1], new[:10], b"nope", new[:40] + b"x" + new[41:]):
        with pytest.raises(DomainError):
            sync.decrypt_bytes(bad, "correct horse")


def test_recovery_keys():
    key = crypt.new_key()
    assert crypt.read_key(key) == crypt.read_key(f" {key.replace('-', '').lower().replace('o', '0').replace('i', '1')} ")
    for bad in ("", "x", key[:-1], key + "A", key.replace(key[5], "A" if key[5] != "A" else "B", 1)):
        with pytest.raises(crypt.WontOpen):
            crypt.read_key(bad)
    assert hashlib.sha256(crypt.read_key(key)).digest() and crypt.Keys(key).id != crypt.Keys(crypt.new_key()).id


OLD = "4c53453165a75d582310e193ca179f9df1686a10022bdd5dde124898af1167a8be1fa499e4efe173c7052659a2e0c5646d4bc2d71e7bfbd091cd8bcd9daef0d522efa06711cd49dcfd1d661148f3292dd1732dbb98db895ca99c51ad11688343bf462472148d54eabddc93d60991540c71418bf77669bf8ad7bd000cf390ac913ba80924eca1bbd4a1b7aec2a624aa584ecee6ddc624e0acf8ec55d2f9bed841174f4db5acc228c8dfc20d8c9cf4dc00eb3b"
