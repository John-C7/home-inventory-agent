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


FILES: tuple[ModelFile, ...] = ()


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
    x = np.asarray(img.convert("RGB").resize((224, 224), Image.BICUBIC), dtype=np.float32) / 127.5 - 1
    outs = sess.run(None, {sess.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})
    v = next(o for o in outs if o.ndim == 2)[0].astype(np.float32)
    return v / np.linalg.norm(v)
