"""Photo blobs (spec 003 SC-003-07): EXIF-free, content-addressed, outside git."""
from __future__ import annotations

import hashlib
import io
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 20 * 1024 * 1024
MAX_EDGE = 2560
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


def blob_path(root: Path, sha: str) -> Path:
    return root / sha[:2] / f"{sha}.jpg"


def store_photo(root: Path, data: bytes) -> dict:
    """Re-encode as JPEG without any metadata. Returns {sha, width, height, bytes}."""
    data = normalise_upload(data)
    if len(data) > MAX_BYTES:
        raise PhotoError(413, "photo_too_large", "Photos must be 20 MB or smaller.")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise PhotoError(415, "unsupported_photo",
                         "Upload a JPEG, PNG, WebP or HEIC image.") from exc
    img = ImageOps.exif_transpose(img)          # keep the orientation, then drop all EXIF
    img = img.convert("RGB")
    img.thumbnail((MAX_EDGE, MAX_EDGE))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88, optimize=True)  # no exif= → no metadata written
    out = buf.getvalue()
    sha = hashlib.sha256(out).hexdigest()
    path = blob_path(root, sha)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(out)
    return {"sha": sha, "width": img.width, "height": img.height, "bytes": len(out)}


def photo_exists(root: Path, sha: str) -> bool:
    return bool(SHA_RE.fullmatch(sha or "")) and blob_path(root, sha).exists()
