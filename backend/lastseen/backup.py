"""A portable export and a restore that proves it (spec 035, ADR-0016).

    lastseen export --out ~/lastseen-20261003.tar.gz
    lastseen restore ~/lastseen-20261003.tar.gz --into ~/lastseen-restored

An archive is a gzip'd tar with exactly these members:
- `MANIFEST.json`: the format, the commit it was made at, the counts of every projection table, the photos, and the
  sha256 and size of each other part;
- `world.bundle`: the whole world repo (`git bundle create --all`);
- `items.csv`: the CSV export (spec 035), for a spreadsheet;
- `blobs/<2 hex>/<sha256>.jpg` (or `.webp`, a garment's picture): every photo something refers to. A photo's file name is the sha256 of its bytes.

Settings (`data/config`), Google imports (`data/imports`), derived maps (`data/maps`), models and the SQLite projection
are never in it (ADR-0009: maps and the projection are rebuilt from git and the photos).

Export reads `data/` only: it bundles the repo, clones the bundle into a temporary folder and rebuilds a projection
there, so the counts, the photos and the CSV all come from exactly the commit in the bundle, and the live projection and
world repo are never touched. Restore checks everything in a temporary folder before it writes, and removes what it
wrote if the restored world doesn't match the manifest.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
from pathlib import Path

import yaml

from . import proc as procs
from .photos import SHA_RE, blob_files, find_blob

FORMAT = "lastseen-export/1"
PARTS = ("world.bundle", "items.csv")
MEMBERS = ("MANIFEST.json", *PARTS)
BLOB_MEMBER = re.compile(r"blobs/([0-9a-f]{2})/([0-9a-f]{64})\.(?:jpg|webp)")
LOG_DIRS_WITH_PHOTOS = ("sightings", "events", "checks", "uses", "laundry", "searches", "loans")


class BackupError(RuntimeError):
    """Export or restore stopped. The message is a sentence for the person running it."""


class CouldntFinish(BackupError):
    """A restore stopped for a reason of this computer's, like a full disk. It says nothing about the backup."""


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git(*args: str, cwd: Path | None = None) -> str:
    proc = procs.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.autocrlf=false", *args],
                     cwd=cwd, text=True, encoding="utf-8", errors="replace",
                     env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if proc.returncode != 0:
        raise BackupError(f"git {args[0]} failed: {(proc.stderr or proc.stdout).strip()}")
    return proc.stdout


def _clone(bundle: Path, dest: Path) -> str:
    """Clone a bundle into `dest` (a world repo) and forget where it came from. Returns HEAD."""
    _git("-c", "core.symlinks=false", "clone", "-q", "-c", "core.symlinks=false", "--no-checkout", str(bundle.resolve()), str(dest))
    # lastseen only ever saves plain files. A link would lead out of the home, to whatever its maker likes (spec 065).
    odd = [line for line in _git("ls-tree", "-r", "HEAD", cwd=dest).splitlines() if not line.startswith(("100644 blob ", "100755 blob "))]
    if odd:
        raise BackupError(f"This backup holds something that isn't a plain file ({odd[0].split(chr(9), 1)[-1]}), so it wasn't restored.")
    _git("checkout", "-q", "HEAD", "--", ".", cwd=dest)
    _git("remote", "remove", "origin", cwd=dest)
    return _git("rev-parse", "HEAD", cwd=dest).strip()


def _version() -> str:
    try:
        from importlib.metadata import version
        return version("lastseen")
    except Exception:  # noqa: BLE001
        return "unknown"


def referenced_blobs(repo_root: Path) -> set[str]:
    """Every photo a world repo refers to: items' photos, photos on log records (sightings, events) and room photos."""
    root = Path(repo_root)
    found: set[str] = set()

    def take(value) -> None:
        if isinstance(value, str) and SHA_RE.fullmatch(value):
            found.add(value)
    for path in sorted((root / "items").glob("*.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        take(doc.get("photo"))
        take((doc.get("purchase") or {}).get("receipt_ref"))          # spec 039
        take((doc.get("wardrobe") or {}).get("picture"))              # spec 053
        take(doc.get("picture"))                                      # spec 062, and its other versions
        for version in doc.get("pictures") or []:
            take(version.get("sha"))
            take(version.get("full"))                                 # spec 066
        take((doc.get("last_seen") or {}).get("photo"))
    for log in LOG_DIRS_WITH_PHOTOS:
        for path in sorted((root / log).rglob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if '"photo"' in line:
                    try:
                        take(json.loads(line).get("photo"))
                    except ValueError:
                        continue
    # The retired photo map (spec 048) left `scans/` in older histories: its photos are still part of them.
    for path in sorted((root / "scans").glob("*.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for shot in doc.get("shots") or []:
            take((shot or {}).get("photo"))
    return found


def _counts(world) -> dict[str, int]:
    return {k: len(v) for k, v in world.store.snapshot().items()}


def _close(world) -> None:
    try:
        world.store.close()
    except Exception:  # noqa: BLE001
        pass


def _rmtree(path: Path) -> None:
    """Remove a directory tree even when git packfiles carry read-only attributes on Windows."""
    def _clear_readonly(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    shutil.rmtree(path, onexc=_clear_readonly)


def take_snapshot(data_dir: Path, tmp_dir: Path, seen: frozenset[str] | set[str] = frozenset()) -> dict:
    """The world as it is at this moment, checked: `tmp_dir/world.bundle`, and what a clone of it rebuilds to. Reads
    `data_dir` only, so saving goes on. `files` are the photos it refers to; the ones that aren't there, or whose bytes don't
    match their name, are in `missing` and `damaged`. Photos in `seen` aren't read again."""
    from .service import World
    from .worldrepo import WorldRepo

    bundle = tmp_dir / "world.bundle"
    try:
        WorldRepo(data_dir / "world").bundle(bundle)
    except subprocess.CalledProcessError as exc:
        raise BackupError(f"git couldn't bundle the world repo: {(exc.stderr or '').strip()}") from None
    # The self-check: the bundle, cloned and rebuilt, is what the manifest describes.
    check_dir = tmp_dir / "check"
    head = _clone(bundle, check_dir / "world")
    check = World(check_dir)
    try:
        if check.repo.head() != head:
            raise BackupError("The bundle's clone didn't come back at the same commit. Nothing was written.")
        counts, csv_text = _counts(check), check.export_csv()
    finally:
        _close(check)
    blobs = sorted(referenced_blobs(check_dir / "world"))
    files = {s: find_blob(data_dir / "blobs", s) for s in blobs}
    missing = [s for s in blobs if not files[s]]
    damaged = []
    for sha in blobs:
        procs.check_time()
        if files[sha] and sha not in seen and sha256_of(files[sha]) != sha:
            damaged.append(sha)
    return {"head": head, "counts": counts, "csv": csv_text, "blobs": blobs, "files": files, "missing": missing,
            "damaged": damaged}


def describe_snapshot(snap: dict) -> dict:
    """What every kind of backup says about itself."""
    from .store import SCHEMA_VERSION
    from .util import iso, now
    counts = snap["counts"]
    return {"lastseen": _version(), "created_at": iso(now()), "head": snap["head"], "schema": SCHEMA_VERSION,
            "items": counts["items"], "sightings": counts["sightings"], "counts": counts, "blobs": snap["blobs"]}


def export_archive(data_dir: Path, out: Path) -> dict:
    """Write a self-checked archive of `data_dir` to `out` (which must not exist). Returns the manifest."""
    data_dir, out = Path(data_dir).expanduser(), Path(out).expanduser()
    world_dir = data_dir / "world"
    if not (world_dir / ".git").exists():
        raise BackupError(f"There's no world repo in {data_dir}, so there's nothing to back up.")
    if out.resolve().is_relative_to(data_dir.resolve()):
        raise BackupError(f"Write the backup outside {data_dir}: export never writes into the folder it backs up, and a "
                          "backup kept there is lost with it.")
    if out.exists():
        raise BackupError(f"{out} exists already. Choose another --out, so an older backup isn't overwritten.")
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + ".part")
    with tempfile.TemporaryDirectory(prefix="lastseen-export-") as tmp:
        tmp_dir = Path(tmp)
        snap = take_snapshot(data_dir, tmp_dir)
        blobs, files = snap["blobs"], snap["files"]
        if snap["missing"]:
            missing, source = snap["missing"], data_dir / "blobs"
            more = f" and {len(missing) - 3} more" if len(missing) > 3 else ""
            raise BackupError(f"{len(missing)} {'photo' if len(missing) == 1 else 'photos'} the world refers to "
                              f"{'is' if len(missing) == 1 else 'are'} missing from {source}: "
                              f"{', '.join(missing[:3])}{more}. Nothing was written.")
        if snap["damaged"]:
            raise BackupError(f"The photo {snap['damaged'][0]} in {data_dir / 'blobs'} doesn't match its name (sha256): it's "
                              "damaged. Nothing was written.")
        (tmp_dir / "items.csv").write_text(snap["csv"], encoding="utf-8", newline="\n")
        manifest = {
            "format": FORMAT, **describe_snapshot(snap),
            "parts": {p: {"sha256": sha256_of(tmp_dir / p), "bytes": (tmp_dir / p).stat().st_size} for p in PARTS},
        }
        (tmp_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                                              encoding="utf-8", newline="\n")

        def anonymous(info: tarfile.TarInfo) -> tarfile.TarInfo:
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mode = 0o644
            return info
        try:
            with tarfile.open(part, "w:gz") as tar:
                for name in MEMBERS:
                    tar.add(tmp_dir / name, arcname=name, filter=anonymous)
                for sha in blobs:
                    tar.add(files[sha], arcname=f"blobs/{sha[:2]}/{files[sha].name}", filter=anonymous)
            part.replace(out)
        except BaseException:
            part.unlink(missing_ok=True)
            raise
    return manifest


def restore_archive(archive: Path, into: Path) -> dict:
    """Restore an archive into an empty (or new) folder, and prove it: the commit and every count must match the
    manifest. On any failure the folder is left as it was found (empty or absent)."""
    archive, into = Path(archive).expanduser(), Path(into).expanduser()
    if not archive.is_file():
        raise BackupError(f"There's no file at {archive}.")
    refuse_full(into)
    with tempfile.TemporaryDirectory(prefix="lastseen-restore-") as tmp:
        stage = Path(tmp)
        manifest = _unpack(archive, stage)

        def photo(sha: str, folder: Path) -> None:
            kept = find_blob(stage / "blobs", sha)
            shutil.copyfile(kept, folder / kept.name)
        return put_back(manifest, stage / "world.bundle", photo, into)


def refuse_full(into: Path) -> None:
    if into.exists() and (not into.is_dir() or any(into.iterdir())):
        raise BackupError(f"{into} isn't empty. Restore into a new or empty folder, so nothing in it is overwritten.")


def put_back(manifest: dict, bundle: Path, photo, into: Path, more=None) -> dict:
    """The second half of every restore. `photo(sha, folder)` puts one photo in a folder. Photos the backup says it doesn't
    have (`missing`) stay missing; anything else that differs stops it. `more(manifest, into)` puts back what else there is.
    A backup made by a lastseen with other tables may count differently, so its counts are only reported (`differs`): the
    commit, the bundle and the photos are what's checked."""
    from .service import World
    from .store import SCHEMA_VERSION

    refuse_full(into)
    existed, world, known = into.exists(), None, set(manifest.get("missing") or [])
    try:
        (into / "blobs").mkdir(parents=True, exist_ok=True)
        head = _clone(bundle, into / "world")
        if head != manifest["head"]:
            raise BackupError(f"The bundle is at {head[:7]}, but the manifest says {manifest['head'][:7]}.")
        photos = [s for s in manifest["blobs"] if s not in known]
        for sha in photos:
            procs.check_time()
            folder = into / "blobs" / sha[:2]
            folder.mkdir(parents=True, exist_ok=True)
            photo(sha, folder)
        world = World(into)                 # a new projection: World rebuilds it from the clone
        counts = _counts(world)
        off = [f"{k} {counts.get(k)} instead of {v}" for k, v in sorted(manifest["counts"].items())
               if counts.get(k) != v]
        if off and manifest.get("schema") == SCHEMA_VERSION:
            raise BackupError("The restored world doesn't match the backup: " + "; ".join(off) + ".")
        missing = [s for s in referenced_blobs(into / "world") if s not in known and not find_blob(into / "blobs", s)]
        if missing:
            raise BackupError(f"The world refers to {len(missing)} photos the archive doesn't have: {missing[0]}.")
        if more:
            more(manifest, into)
    except BaseException as exc:
        if world is not None:
            _close(world)
        _empty(into, keep=existed)
        if isinstance(exc, (BackupError, procs.TookTooLong, procs.Stopped, KeyboardInterrupt, SystemExit)):
            raise
        kind = CouldntFinish if isinstance(exc, OSError) else BackupError
        raise kind(f"Restore stopped: {exc}. {into} was left empty.") from exc
    _close(world)
    return {"head": manifest["head"], "counts": counts, "blobs": len(photos), "into": str(into.resolve()), "differs": off}


def _unpack(archive: Path, stage: Path) -> dict:
    """Extract only the members a backup has, then check the manifest's sha256 for each part and each photo."""
    try:
        tar = tarfile.open(archive, "r:gz")
    except (tarfile.TarError, OSError):
        raise BackupError(f"{archive} isn't a lastseen backup: it isn't a .tar.gz file.") from None
    with tar:
        try:
            members = tar.getmembers()
        except (tarfile.TarError, OSError, EOFError):
            raise BackupError(f"{archive} is damaged: its tar data can't be read. Nothing was restored.") from None
        for m in members:
            if not m.isfile() or (m.name not in MEMBERS and not BLOB_MEMBER.fullmatch(m.name)):
                raise BackupError(f"The archive holds something a lastseen backup doesn't: {m.name}. "
                                  "Nothing was restored.")
        for m in members:
            dest = stage / m.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            src = tar.extractfile(m)
            if src is None:
                raise BackupError(f"{m.name} in the archive can't be read. Nothing was restored.")
            with src, open(dest, "wb") as fh:
                shutil.copyfileobj(src, fh)
    try:
        manifest = json.loads((stage / "MANIFEST.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise BackupError("The archive has no readable MANIFEST.json, so it can't be checked. Nothing was restored.") \
            from None
    if manifest.get("format") != FORMAT:
        raise BackupError(f"This archive's format is {manifest.get('format')!r}; this lastseen reads {FORMAT!r}.")
    for name in PARTS:
        path = stage / name
        want = (manifest.get("parts") or {}).get(name, {}).get("sha256")
        if not path.is_file() or not want:
            raise BackupError(f"The archive has no {name}. Nothing was restored.")
        got = sha256_of(path)
        if got != want:
            raise BackupError(f"sha256 mismatch for {name}: the manifest says {want[:12]}…, the file is {got[:12]}…. "
                              "The archive is damaged, so nothing was restored.")
    listed = set(manifest.get("blobs") or [])
    present = {p.stem for p in blob_files(stage / "blobs")}
    if listed - present:
        raise BackupError(f"The photo {sorted(listed - present)[0]} is in the manifest but not in the archive. "
                          "Nothing was restored.")
    if present - listed:
        raise BackupError(f"The photo {sorted(present - listed)[0]} is in the archive but not in the manifest. "
                          "Nothing was restored.")
    for sha in sorted(listed):
        got = sha256_of(find_blob(stage / "blobs", sha))
        if got != sha:
            raise BackupError(f"sha256 mismatch for the photo {sha}: it's damaged, so nothing was restored.")
    return manifest


def _empty(into: Path, keep: bool) -> None:
    """Put the target back as restore found it: empty, or not there at all."""
    if into.exists():
        for child in into.iterdir():
            if child.is_dir() and not child.is_symlink():
                _rmtree(child)
            else:
                try:
                    os.chmod(child, stat.S_IWRITE)
                except OSError:
                    pass
                child.unlink(missing_ok=True)
        if not keep:
            into.rmdir()
