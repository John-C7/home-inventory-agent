"""Photo blobs (spec 003 SC-003-07): EXIF-free, content-addressed, outside git."""
from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .safefile import locked, patiently, write_atomic

MAX_BYTES = 20 * 1024 * 1024
MAX_EDGE = 2560
MAX_PIXELS = 65_000_000     # what a phone's sharpest setting makes; the largest camera chips make more
_unpacking = threading.Lock()   # one at a time: the worst of them takes half a gigabyte for a moment
GRACE_S = 24 * 3600        # clean-up leaves a photo this long: it may not have been saved yet (spec 056)
SHA_RE = re.compile(r"[0-9a-f]{64}")


class PhotoError(ValueError):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}


def is_heif(data: bytes) -> bool:
    return len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in HEIF_BRANDS


def heif_to_jpeg(data: bytes) -> bytes:
    """iPhone photos are HEIC, which Pillow can't read. macOS ships `sips`, which converts them and
    keeps their EXIF (the focal length and capture time are read from it before it's stripped).
    The temporary files live in a private temp dir that's removed straight after."""
    sips = shutil.which("sips")
    if not sips:
        raise PhotoError(415, "unsupported_photo", "HEIC photos need macOS (sips) to convert. "
                         "Or set the iPhone camera to \u201cMost Compatible\u201d (JPEG).")
    with tempfile.TemporaryDirectory(prefix="lastseen-heic-") as tmp:
        src, dst = Path(tmp) / "in.heic", Path(tmp) / "out.jpg"
        src.write_bytes(data)
        proc = subprocess.run([sips, "-s", "format", "jpeg", "-s", "formatOptions", "92", str(src), "--out", str(dst)],
                              capture_output=True, timeout=60)
        if proc.returncode != 0 or not dst.exists():
            raise PhotoError(415, "unsupported_photo", "This HEIC photo couldn't be converted.")
        return dst.read_bytes()


def normalise_upload(data: bytes) -> bytes:
    """Bytes Pillow can read: HEIC is converted to JPEG first (metadata kept for now, stripped on store)."""
    if len(data) > MAX_BYTES:
        raise PhotoError(413, "photo_too_large", "Photos must be 20 MB or smaller.")
    return heif_to_jpeg(data) if is_heif(data) else data


# A blob is a photo (.jpg) or, since spec 053, a garment's cut-out picture (.webp, which can be transparent).
SUFFIXES = {".jpg": "image/jpeg", ".webp": "image/webp"}


def blob_path(root: Path, sha: str, suffix: str = ".jpg") -> Path:
    return root / sha[:2] / f"{sha}{suffix}"


def find_blob(root: Path, sha: str) -> Path | None:
    """The file of a blob, whichever kind it is, or None."""
    if not SHA_RE.fullmatch(sha or ""):
        return None
    return next((p for s in SUFFIXES if (p := blob_path(root, sha, s)).is_file()), None)


def blob_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.suffix in SUFFIXES and p.is_file()) if root.exists() else []


def open_upload(data: bytes) -> Image.Image:
    """An uploaded picture, the right way up and no bigger than we keep. Its metadata is left behind on saving."""
    data = normalise_upload(data)
    if len(data) > MAX_BYTES:
        raise PhotoError(413, "photo_too_large", "Photos must be 20 MB or smaller.")
    try:
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_PIXELS:          # a small file can unpack to gigabytes
            raise PhotoError(413, "photo_too_large", "That picture is over 65 megapixels. Make it smaller first.")
        with _unpacking:
            return _upright(img)
    except PhotoError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, zlib.error, Image.DecompressionBombError) as exc:
        raise PhotoError(415, "unsupported_photo",
                         "Upload a JPEG, PNG, WebP or HEIC image.") from exc


def _upright(img: Image.Image) -> Image.Image:
    img.load()
    img = ImageOps.exif_transpose(img)          # keep the orientation, then drop all EXIF
    img.thumbnail((MAX_EDGE, MAX_EDGE))
    return img


def store_photo(root: Path, data: bytes) -> dict:
    """Re-encode as JPEG without any metadata. Returns {sha, width, height, bytes}."""
    return store_image(root, open_upload(data).convert("RGB"))


def store_image(root: Path, img: Image.Image) -> dict:
    """Keep a picture under the sha256 of its bytes: transparent ones as WebP, the rest as JPEG, no metadata."""
    buf = io.BytesIO()
    if img.mode == "RGBA":
        suffix = ".webp"
        clean = Image.fromarray(np.asarray(img))        # pixels only: nothing in `info` comes along
        clean.save(buf, format="WEBP", quality=84, method=5)     # 6 takes up to 3 s for 1% fewer bytes
    else:
        suffix = ".jpg"
        img = img.copy()
        img.info = {}                                            # Pillow would write a JPEG's comment again
        img.save(buf, format="JPEG", quality=88, optimize=True)  # no exif= → no metadata written
    out = buf.getvalue()
    sha = hashlib.sha256(out).hexdigest()
    path = blob_path(root, sha, suffix)
    with photo_lock(root):
        if path.is_file() and patiently(path.read_bytes) == out:
            patiently(lambda: os.utime(path))                # uploaded again: new, as far as clean-up goes
        else:
            write_atomic(path, out)                          # missing, or cut off: write it whole
    return {"sha": sha, "width": img.width, "height": img.height, "bytes": len(out)}


def photo_lock(root: Path):
    """Held while a photo is written or removed, so clean-up can't take one that has just been uploaded."""
    return locked(root.parent / ".photos.lock")


def is_recent(path: Path) -> bool:
    return time.time() - path.stat().st_mtime < GRACE_S


def remove_if_old(root: Path, path: Path) -> bool:
    with photo_lock(root):
        if not path.is_file() or is_recent(path):
            return False
        patiently(path.unlink, patience=0.5)        # short: clean-up holds the save gate
        return True


def remove_leftovers(root: Path) -> None:
    """Temporary files of writes that were cut off."""
    for tmp in root.rglob(".*.tmp") if root.exists() else []:
        remove_if_old(root, tmp)


def photo_exists(root: Path, sha: str) -> bool:
    return find_blob(root, sha) is not None
