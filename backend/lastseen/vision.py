"""The AI in the closet (spec 053, ADR-0025): two small models that run on this computer's processor.

Nothing here talks to the internet except `download`, which you start yourself (`lastseen models`), and which only
fetches the two files named below and checks each against its sha256. Without the files everything still works:
`Vision.ready` is False, and the closet falls back to `closet.plain_mask` and what you type.
"""
from __future__ import annotations

import hashlib
import json
import threading
import urllib.request
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import numpy as np
from PIL import Image

LABELS = Path(__file__).with_name("closet_labels.json")
VECTORS = Path(__file__).with_name("closet_labels.npy")


@dataclass(frozen=True)
class ModelFile:
    name: str
    what: str
    url: str
    sha256: str
    bytes: int
    licence: str


FILES: tuple[ModelFile, ...] = (
    ModelFile("closet-cutout.onnx", "cuts a garment out of its photo", "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx", 
              "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8", 4574861, "Apache-2.0"),
    ModelFile("closet-labels.onnx", "says what a garment is", 
              "https://huggingface.co/Marqo/marqo-fashionSigLIP/resolve/c56244cc94f92419e8369fa71efdaf403b124ce8/onnx/vision_model_q4.onnx", 
              "a864016eff2d8829ec6088b1593c3c9e75a70e0413e0f02d4a4bbfddc3ef89d3", 61181030, "Apache-2.0"),
)


class ModelError(RuntimeError):
    """A download stopped. The message is a sentence for the person running it."""


def package_installed() -> bool:
    import importlib.util
    return importlib.util.find_spec("onnxruntime") is not None


def session(path: Path):
    import onnxruntime as ort
    opts = ort.SessionOptions()
    opts.log_severity_level = 3
    return ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])


def outline(sess, img: Image.Image) -> np.ndarray:
    """U²-Net's idea of the main object, floats 0–1 at 320 × 320."""
    x = np.asarray(img.convert("RGB").resize((320, 320), Image.LANCZOS), dtype=np.float32)
    x = (x / max(1.0, float(x.max())) - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    out = sess.run(None, {sess.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0, 0]
    lo, hi = float(out.min()), float(out.max())
    return ((out - lo) / max(1e-6, hi - lo)).astype(np.float32)


def embed(sess, img: Image.Image) -> np.ndarray:
    """The picture as a unit vector, comparable with the label vectors."""
    if img.mode == "RGBA":
        flat = Image.new("RGB", img.size, (255, 255, 255))
        flat.paste(img, (0, 0), img)
        img = flat
    x = np.asarray(img.convert("RGB").resize((224, 224), Image.BICUBIC), dtype=np.float32) / 127.5 - 1
    outs = sess.run(None, {sess.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})
    v = next(o for o in outs if o.ndim == 2)[0].astype(np.float32)
    return v / np.linalg.norm(v)


class Vision:
    """The two models in `data/models`, opened the first time they're needed."""
    SAME_LOOK = 0.94          # cosine above which two cut-outs of one colour are probably one garment (ADR-0025)

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self._lock = threading.Lock()

    def _path(self, f: ModelFile) -> Path:
        return self.folder / f.name

    def _present(self, f: ModelFile) -> bool:
        p = self._path(f)
        return p.is_file() and p.stat().st_size == f.bytes        # the sha256 was checked when it was downloaded

    @property
    def ready(self) -> bool:
        return package_installed() and all(self._present(f) for f in FILES)

    def status(self) -> dict:
        missing = [f for f in FILES if not self._present(f)]
        why = ("" if self.ready else "onnxruntime isn't installed: run `make install`." if not package_installed()
               else "run “make models” once to download them (on Windows, “./dev.ps1 models”).")
        return {"ready": self.ready, "why": why, "download_bytes": sum(f.bytes for f in missing),
                "models": [{"name": f.name, "what": f.what, "bytes": f.bytes, "licence": f.licence, "present": self._present(f)}
                           for f in FILES]}

    def download(self, say=lambda text: None, fetch=urllib.request.urlopen) -> None:
        """Fetch what's missing. A file only gets its real name once its sha256 matches, so a cut-off or changed
        download is never used."""
        self.folder.mkdir(parents=True, exist_ok=True)
        for f in FILES:
            if self._present(f):
                continue
            say(f"Downloading {f.name} ({f.bytes / 1e6:.0f} MB) from {f.url.split('/')[2]}…")
            part = self._path(f).with_suffix(".part")
            digest = hashlib.sha256()
            try:
                request = urllib.request.Request(f.url, headers={"User-Agent": "lastseen"})
                with fetch(request, timeout=60) as src, open(part, "wb") as out:
                    while chunk := src.read(1 << 20):
                        digest.update(chunk)
                        out.write(chunk)
                if digest.hexdigest() != f.sha256:
                    raise ModelError(f"{f.name} isn't the file lastseen expects (its sha256 is different), so it was thrown away.")
                part.replace(self._path(f))
            except OSError as exc:
                raise ModelError(f"{f.name} couldn't be downloaded: {exc}. Nothing was changed; try again.") from exc
            finally:
                part.unlink(missing_ok=True)

    @cached_property
    def _cutout(self):
        return session(self._path(FILES[0]))

    @cached_property
    def _labeller(self):
        return session(self._path(FILES[1]))

    @cached_property
    def _bank(self) -> tuple[dict, np.ndarray]:
        return json.loads(LABELS.read_text(encoding="utf-8")), np.load(VECTORS).astype(np.float32)

    def outline(self, img: Image.Image) -> np.ndarray:
        with self._lock:
            return outline(self._cutout, img)

    def embed(self, img: Image.Image) -> np.ndarray:
        with self._lock:
            return embed(self._labeller, img)

    def describe(self, vector: np.ndarray, only: tuple[str, ...] | None = None) -> dict:
        labels, vectors = self._bank
        return describe(vector, labels, vectors, only)


def _chances(sims: np.ndarray, warmth: float = 1.0) -> np.ndarray:
    e = np.exp((sims - sims.max()) * warmth)
    return e / e.sum()


def describe(vector: np.ndarray, labels: dict, vectors: np.ndarray, only: tuple[str, ...] | None = None) -> dict:
    """The nearest type and pattern to a picture, how likely each colour is, and whether it's a garment at all.
    `sure` is a clear lead for the type. `only` keeps to types of these categories (spec 062: a shoe rack holds shoes)."""
    sims = 100.0 * (vectors @ vector)
    ends = np.cumsum([len(labels[k]) for k in KINDS])
    types, patterns, other, colours = np.split(sims, ends[:-1])
    if only:
        types = np.where([t[1] in only for t in labels["types"]], types, -np.inf)
    chance, best = _chances(types), int(types.argmax())
    name, category, _ = labels["types"][best]
    pattern = _chances(patterns)
    p = int(pattern.argmax())
    return {"type": name, "category": category, "pattern": labels["patterns"][p][0] if p and pattern[p] >= PATTERN_SURE else None,
            "colours": _chances(colours), "sure": bool(chance[best] >= TYPE_SURE), "garment": bool(types.max() >= other.max())}


KINDS = ("types", "patterns", "other", "colours")         # the order of the vectors in closet_labels.npy
PATTERN_SURE = 0.6
TYPE_SURE = 0.6
