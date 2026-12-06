"""Spec 035: a portable export (git bundle + photos + CSV + manifest) and a restore that proves it (ADR-0016)."""
import io
import json
import tarfile
from pathlib import Path

import pytest
from PIL import Image

from lastseen import cli
from lastseen.backup import BackupError, export_archive, restore_archive
from lastseen.photos import blob_path, store_photo
from lastseen.service import World

from .conftest import build_room

sc = pytest.mark.scenario


def jpeg(colour: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 24), colour).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def lived_in(tmp_path) -> World:
    """Sightings, photos on an item and a sighting, an undone sighting, and a photo nothing refers to."""
    w = World(tmp_path / "data")
    ids = build_room(w)
    item_photo = store_photo(w.blobs, jpeg((200, 30, 30)))["sha"]
    seen_photo = store_photo(w.blobs, jpeg((30, 200, 30)))["sha"]
    w.unreferenced = store_photo(w.blobs, jpeg((30, 30, 200)))["sha"]
    keys = w.create_item({"name": "House keys", "photo": item_photo, "location": ids["shelf"]})["id"]
    wallet = w.create_item({"name": "Wallet", "location": ids["ntop"]})["id"]
    w.record_sighting({"item": keys, "location": ids["ntop"], "photo": seen_photo})
    undo_me = w.record_sighting({"item": wallet, "location": ids["bag"]})["commit"]
    w.undo_commit(undo_me)
    w.referenced = {item_photo, seen_photo}
    return w


def members(archive: Path) -> list[str]:
    with tarfile.open(archive, "r:gz") as tar:
        return tar.getnames()


@sc("SC-035-07")
def test_export_then_restore_reproduces_the_world(lived_in, tmp_path):
    w = lived_in
    out = tmp_path / "backup.tar.gz"
    manifest = export_archive(w.data_dir, out)
    assert manifest["head"] == w.repo.head()
    assert manifest["items"] == 2 and manifest["sightings"] == 4
    assert set(manifest["blobs"]) == w.referenced
    names = members(out)
    assert w.unreferenced not in " ".join(names)
    assert {"MANIFEST.json", "world.bundle", "items.csv"} <= set(names)

    target = tmp_path / "restored"
    result = restore_archive(out, target)
    assert result["head"] == manifest["head"]
    restored = World(target)
    assert restored.repo.head() == manifest["head"]
    assert restored.store.snapshot() == w.store.snapshot()
    for sha in w.referenced:
        assert blob_path(restored.blobs, sha).read_bytes() == blob_path(w.blobs, sha).read_bytes()
    assert not blob_path(restored.blobs, w.unreferenced).exists()
    # the restored repo doesn't point at the temporary bundle it came from
    assert restored.repo.git("remote").strip() == ""
    assert restored.repo.git("branch", "--show-current").strip() == "main"


@sc("SC-035-07")
def test_the_cli_round_trip(lived_in, tmp_path, capsys):
    out = tmp_path / "cli.tar.gz"
    cli.main(["--data", str(lived_in.data_dir), "export", "--out", str(out)])
    said = capsys.readouterr().out
    assert out.exists() and "2 things" in said and "2 photos" in said
    cli.main(["restore", str(out), "--into", str(tmp_path / "r")])
    assert "Restored" in capsys.readouterr().out
    assert World(tmp_path / "r").store.snapshot() == lived_in.store.snapshot()


@sc("SC-035-07")
def test_the_sample_home_exports(sample, tmp_path):
    manifest = export_archive(sample.data_dir, tmp_path / "s.tar.gz")
    assert manifest["items"] == len(sample.store.items(include_archived=True))
    assert manifest["counts"]["commits"] == sample.store.count("commits")
    target = tmp_path / "s"
    restore_archive(tmp_path / "s.tar.gz", target)
    assert World(target).store.snapshot() == sample.store.snapshot()


@sc("SC-035-07")
def test_default_out_doesnt_overwrite(lived_in, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    first = cli.default_out()
    first.write_bytes(b"x")
    assert cli.default_out() != first and cli.default_out().name.endswith("-2.tar.gz")


@sc("SC-035-08")
def test_export_fails_on_a_missing_photo(lived_in, tmp_path, capsys):
    gone = sorted(lived_in.referenced)[0]
    blob_path(lived_in.blobs, gone).unlink()
    out = tmp_path / "broken.tar.gz"
    with pytest.raises(BackupError) as exc:
        export_archive(lived_in.data_dir, out)
    assert gone in str(exc.value)
    assert not out.exists() and not list(tmp_path.glob("broken*"))
    with pytest.raises(SystemExit) as stop:
        cli.main(["--data", str(lived_in.data_dir), "export", "--out", str(out)])
    assert stop.value.code != 0 and gone in capsys.readouterr().err


def rewrite(archive: Path, dest: Path, change) -> None:
    """Copy a tar.gz, letting `change(name, data)` return new bytes for a member (or None to drop it)."""
    with tarfile.open(archive, "r:gz") as src, tarfile.open(dest, "w:gz") as out:
        for m in src.getmembers():
            data = src.extractfile(m).read() if m.isfile() else b""
            new = change(m.name, data)
            if new is None:
                continue
            info = tarfile.TarInfo(m.name)
            info.size = len(new)
            out.addfile(info, io.BytesIO(new))


@sc("SC-035-08")
def test_restore_fails_on_a_changed_byte(lived_in, tmp_path, capsys):
    good = tmp_path / "good.tar.gz"
    export_archive(lived_in.data_dir, good)
    bad = tmp_path / "bad.tar.gz"

    def flip(name, data):
        if name != "world.bundle":
            return data
        mid = len(data) // 2
        return data[:mid] + bytes([data[mid] ^ 0xFF]) + data[mid + 1:]
    rewrite(good, bad, flip)
    target = tmp_path / "empty"
    target.mkdir()
    with pytest.raises(BackupError) as exc:
        restore_archive(bad, target)
    assert "sha256" in str(exc.value) and "world.bundle" in str(exc.value)
    assert list(target.iterdir()) == []
    with pytest.raises(SystemExit) as stop:
        cli.main(["restore", str(bad), "--into", str(target)])
    assert stop.value.code != 0 and "sha256" in capsys.readouterr().err
    assert list(target.iterdir()) == []


@sc("SC-035-08")
def test_restore_refuses_what_it_shouldnt_touch(lived_in, tmp_path):
    good = tmp_path / "good.tar.gz"
    export_archive(lived_in.data_dir, good)
    busy = tmp_path / "busy"
    busy.mkdir()
    (busy / "notes.txt").write_text("mine")
    with pytest.raises(BackupError) as exc:
        restore_archive(good, busy)
    assert "isn't empty" in str(exc.value) and (busy / "notes.txt").read_text() == "mine"

    extra = tmp_path / "extra.tar.gz"
    with tarfile.open(good, "r:gz") as src, tarfile.open(extra, "w:gz") as out:
        for m in src.getmembers():
            out.addfile(m, src.extractfile(m))
        info = tarfile.TarInfo("../escape.txt")
        info.size = 2
        out.addfile(info, io.BytesIO(b"hi"))
    with pytest.raises(BackupError) as exc:
        restore_archive(extra, tmp_path / "t1")
    assert "escape.txt" in str(exc.value)
    assert not (tmp_path / "escape.txt").exists() and not (tmp_path / "t1").exists()

    # a manifest that names a different commit: the restored world doesn't match it
    def lie(name, data):
        if name != "MANIFEST.json":
            return data
        m = json.loads(data)
        m["counts"]["sightings"] += 1
        return json.dumps(m).encode()
    liar = tmp_path / "liar.tar.gz"
    rewrite(good, liar, lie)
    target = tmp_path / "t2"
    target.mkdir()
    with pytest.raises(BackupError) as exc:
        restore_archive(liar, target)
    assert "sightings" in str(exc.value)
    assert list(target.iterdir()) == []


@sc("SC-035-09")
def test_exports_never_contain_local_only_data(lived_in, tmp_path):
    d = lived_in.data_dir
    (d / "config").mkdir()
    (d / "config" / "settings.yaml").write_text("token: secret\n")
    (d / "imports").mkdir()
    (d / "imports" / "timeline.json").write_text("{}")
    (d / "maps" / "room-1").mkdir(parents=True)
    (d / "maps" / "room-1" / "map.json").write_text("{}")
    (d / "models").mkdir()
    (d / "models" / "depth.onnx").write_bytes(b"0")
    out = tmp_path / "x.tar.gz"
    export_archive(d, out)
    names = members(out)
    allowed = {"MANIFEST.json", "world.bundle", "items.csv"}
    assert all(n in allowed or (n.startswith("blobs/") and n.endswith(".jpg")) for n in names), names
    assert not any(part in n for n in names for part in ("config", "imports", "maps", "models", "lastseen.db"))
    with tarfile.open(out, "r:gz") as tar:
        manifest = json.loads(tar.extractfile("MANIFEST.json").read())
    assert set(manifest["parts"]) == {"world.bundle", "items.csv"}


def _tree(root: Path) -> dict[str, tuple[int, int]]:
    return {str(p.relative_to(root)): (p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(root.rglob("*"))
            if p.is_file()}


@sc("SC-035-09")
def test_export_never_writes_into_data(lived_in, tmp_path):
    d = lived_in.data_dir
    lived_in.store.conn.close()
    before = _tree(d)
    export_archive(d, tmp_path / "out.tar.gz")
    assert _tree(d) == before                          # not one file in data/ added, changed or touched
    with pytest.raises(BackupError) as exc:
        export_archive(d, d / "inside.tar.gz")
    assert "outside" in str(exc.value)
    assert _tree(d) == before
