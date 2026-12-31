"""Turning a photo of a garment into a clean picture and a few words (spec 053). Pure: numpy and Pillow, no files.

- `plain_mask` finds the garment on a plain background without any model: the background is what the photo's edge looks
  like, spread inwards for as long as the colour stays the same.
- `tidy` keeps the main shape of a mask (from here or from the model in `vision.py`) and closes small holes.
- `cut` makes the picture: background gone, cropped to the garment, centred on a square, 480 px.
- `colour_of` names the garment's main colour from its own pixels.
"""
from __future__ import annotations

import hashlib

import numpy as np
from PIL import Image, ImageFilter

WORK = 256                     # masks are worked out at this size: fast, and finer than a fold of cloth needs
PICTURE = 480                  # the picture's side: sharp at the size a closet shows, on a 2x screen too
MARGIN = 0.05
SAME_PICTURE = 3.0             # mean Lab distance under which two cut-outs are one picture saved twice
PIXEL_FLOOR = 0.05
PLAIN_LIMIT = 9.0              # how much the edge of the photo may vary (Lab units) and still count as plain

# The words lastseen uses for colours, and the sRGB each stands for. `web/src/lib/closet.ts` draws with the same table.
COLOURS: dict[str, str] = {
    "white": "#f4f4f2", "cream": "#efe6d2", "beige": "#d9c7a7", "khaki": "#a99a6c", "brown": "#6e4a2f",
    "black": "#1c1c1e", "charcoal": "#3b3f45", "grey": "#8a8f98", "light grey": "#c6c9cd", "navy": "#1f2d4d",
    "blue": "#3563a8", "light blue": "#9cc0e8", "teal": "#1f7a78", "green": "#3f7d4e", "olive": "#6b6b3a",
    "yellow": "#e3bf3c", "gold": "#c9a54b", "orange": "#d9772b", "red": "#b8332f", "maroon": "#6d2230",
    "pink": "#e29db2", "purple": "#6f4c94", "lilac": "#b9a5d6",
}


def garment_tag(item_id: str) -> str:
    """A short id for a garment, like git's short ids: 7 hex digits of the sha256 of its item id. Item ids never change,
    so neither does the tag, and nothing has to be stored to look one up."""
    return hashlib.sha256(item_id.encode("utf-8")).hexdigest()[:7]


def picture_of(doc: dict) -> str | None:
    """A thing's cut-out. Clothes keep theirs in `wardrobe` (spec 053), everything else in `picture` (spec 062)."""
    return doc.get("picture") or (doc.get("wardrobe") or {}).get("picture")


def versions_of(doc: dict) -> list[dict]:
    """Every picture lastseen has of a thing, oldest first: the photo, its cut-out, and versions made from them. `shown` is the
    one you see everywhere. A version whose `sha` is a cut-out may name the picture it was cut from as `full`, and the
    photo it's a version of as `of` (spec 066)."""
    out: dict[str, dict] = {}
    for sha, kind in ((doc.get("photo"), "photo"), ((doc.get("wardrobe") or {}).get("picture"), "cutout")):
        if sha:
            out.setdefault(sha, {"sha": sha, "kind": kind, "at": None})
    for v in doc.get("pictures") or []:
        out.setdefault(v["sha"], {"sha": v["sha"], "kind": v["kind"], "at": v.get("at")} | {k: v[k] for k in ("full", "of") if v.get(k)})
    if doc.get("picture"):
        out.setdefault(doc["picture"], {"sha": doc["picture"], "kind": "cutout", "at": None})
    shown = picture_of(doc) or doc.get("photo")
    return [v | {"shown": v["sha"] == shown} for v in out.values()]


def to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB 0–255 (…, 3) → CIE Lab (D65), where distances are close to how different two colours look."""
    c = np.asarray(rgb, dtype=np.float32) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]], dtype=np.float32)
    xyz = (c @ m.T) / np.array([0.95047, 1.0, 1.08883], dtype=np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


_NAMES = list(COLOURS)
_NAMED = to_lab(np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in COLOURS.values()], dtype=np.float32))


def _grow(m: np.ndarray) -> np.ndarray:
    out = m.copy()
    out[1:] |= m[:-1]
    out[:-1] |= m[1:]
    out[:, 1:] |= m[:, :-1]
    out[:, :-1] |= m[:, 1:]
    return out


def _spread(seed: np.ndarray, allowed: np.ndarray) -> np.ndarray:
    """Everything in `allowed` that touches `seed`, step by step."""
    cur = seed & allowed
    count = -1
    for _ in range(allowed.size):
        nxt = cur
        for _ in range(8):
            nxt = _grow(nxt) & allowed
        n = int(nxt.sum())
        if n == count:
            break
        cur, count = nxt, n
    return cur


def _edge(shape: tuple[int, int]) -> np.ndarray:
    e = np.zeros(shape, dtype=bool)
    e[0] = e[-1] = True
    e[:, 0] = e[:, -1] = True
    return e


def small(img: Image.Image, side: int = WORK) -> Image.Image:
    s = side / max(img.size)
    return img.convert("RGB").resize((max(8, round(img.width * s)), max(8, round(img.height * s))), Image.LANCZOS)


def plain_mask(img: Image.Image) -> np.ndarray | None:
    """The garment in a photo with a plain background, as floats 0–1 at the working size. None when the edge of the
    photo isn't one colour (a patterned bedspread, a room), or when what's left can't be a garment."""
    lab = to_lab(np.asarray(small(img).filter(ImageFilter.GaussianBlur(1)), dtype=np.float32))
    h, w = lab.shape[:2]
    band = max(2, min(h, w) // 40)
    ring = np.ones((h, w), dtype=bool)
    ring[band:-band, band:-band] = False
    edge = lab[ring]
    centre = np.median(edge, axis=0)
    # A shadow changes how light a wall is more than its colour, so lightness counts for less.
    weight = np.array([0.55, 1.0, 1.0], dtype=np.float32)
    off = np.linalg.norm((edge - centre) * weight, axis=1)
    spread = float(np.percentile(off, 75))
    if spread > PLAIN_LIMIT:
        return None
    tolerance = max(5.0, min(15.0, spread * 2.2 + 3.5))
    like = np.linalg.norm((lab - centre) * weight, axis=2) < tolerance
    background = _spread(_edge((h, w)), like)
    mask = tidy((~background).astype(np.float32))
    share = float((mask > 0.5).mean())
    return mask if 0.04 <= share <= 0.93 else None


def tidy(mask: np.ndarray) -> np.ndarray:
    """The main shape of a mask: crumbs away (a pair of shoes stays two shapes), pinholes closed, edges kept soft."""
    solid = mask > 0.5
    left = solid.copy()
    parts: list[np.ndarray] = []
    for _ in range(12):
        if not left.any():
            break
        # start from the pixel deepest inside what's left, so the big shapes come first
        core = left
        while True:
            inner = ~_grow(~core)
            inner[_edge(core.shape)] = False
            if not inner.any():
                break
            core = inner
        seed = np.zeros_like(left)
        y, x = np.argwhere(core)[0]
        seed[y, x] = True
        part = _spread(seed, left)
        parts.append(part)
        left &= ~part
    if not parts:
        return np.zeros_like(mask, dtype=np.float32)
    biggest = max(int(p.sum()) for p in parts)
    keep = np.zeros_like(solid)
    for p in parts:
        if p.sum() >= 0.2 * biggest:
            keep |= p
    # Holes that don't reach the edge and are small are glare or a button; a big one is a real gap (a handle, a collar).
    outside = _spread(_edge(keep.shape), ~keep)
    holes = ~keep & ~outside
    if holes.sum() < 0.03 * keep.sum():
        keep |= holes
    near = _grow(keep)
    out = np.where(near, np.maximum(mask, keep & (mask > 0.5)), 0.0)
    return np.where(keep & ~solid, 1.0, out).astype(np.float32)


def cut(img: Image.Image, mask: np.ndarray, side: int = PICTURE) -> Image.Image:
    """The garment alone on a transparent square: cropped to it, centred, with a small margin."""
    rgb = img.convert("RGB")
    alpha = Image.fromarray((np.clip(mask, 0, 1) * 255).astype(np.uint8)).resize(rgb.size, Image.BICUBIC)
    # A slightly tighter, softer edge: no halo of the old background, no staircase.
    a = np.asarray(alpha.filter(ImageFilter.GaussianBlur(max(1.0, max(rgb.size) / 700))), dtype=np.float32) / 255
    a = np.clip((a - 0.5) / 0.35, 0, 1)
    ys, xs = np.nonzero(a > 0.05)
    if not len(ys):
        raise ValueError("nothing left to cut out")
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    piece = rgb.crop(box)
    piece.putalpha(Image.fromarray((a * 255).astype(np.uint8)).crop(box))
    fit = round(side * (1 - 2 * MARGIN))
    scale = fit / max(piece.size)
    piece = piece.resize((max(1, round(piece.width * scale)), max(1, round(piece.height * scale))), Image.LANCZOS)
    out = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    out.paste(piece, ((side - piece.width) // 2, (side - piece.height) // 2))
    return out


def colour_shares(picture: Image.Image) -> np.ndarray:
    """How well each named colour fits the cut-out's own pixels (its opaque ones, grouped into three), summing to 1.
    All zeros when there's next to nothing to look at."""
    px = np.asarray(picture.convert("RGBA").resize((96, 96), Image.BOX), dtype=np.float32)
    lab = to_lab(px[px[..., 3] > 200][:, :3])
    if len(lab) < 12:
        return np.zeros(len(_NAMES), dtype=np.float32)
    centres = lab[np.argsort(lab[:, 0])[[len(lab) // 8, len(lab) // 2, -len(lab) // 8 - 1]]]
    for _ in range(12):
        nearest = np.linalg.norm(lab[:, None] - centres[None], axis=2).argmin(axis=1)
        centres = np.stack([lab[nearest == k].mean(axis=0) if (nearest == k).any() else centres[k] for k in range(3)])
    sizes = np.bincount(nearest, minlength=3) / len(lab)
    # Folds and shadow split one cloth into lighter and darker groups, so lightness counts for less than hue.
    d = np.linalg.norm((_NAMED[None] - centres[:, None]) * np.array([0.7, 1.0, 1.0], dtype=np.float32), axis=2)
    fit = np.exp(-((d - d.min(axis=1, keepdims=True)) / 8.0) ** 2)
    fit /= fit.sum(axis=1, keepdims=True)
    return (sizes[:, None] * fit).sum(axis=0).astype(np.float32)


def colour_of(picture: Image.Image, seen: np.ndarray | None = None) -> str:
    """The name of a cut-out's main colour. `seen` is how likely the model finds each colour, when it's here: it knows
    a white shoe with black stripes is a white shoe, and the pixels keep it honest."""
    shares = colour_shares(picture)
    if not shares.any():
        return ""
    return _NAMES[int((shares if seen is None else (shares + PIXEL_FLOOR) * seen).argmax())]


def nearest_colour(lab: np.ndarray) -> str:
    """The word for one Lab colour."""
    return _NAMES[int(np.linalg.norm((_NAMED - lab) * np.array([0.7, 1.0, 1.0], dtype=np.float32), axis=1).argmin())]


def own_alpha(img: Image.Image) -> np.ndarray | None:
    """The mask of a picture that arrives already cut out (a transparent PNG or WebP), else None."""
    if img.mode not in ("RGBA", "LA") and "transparency" not in img.info:
        return None
    a = np.asarray(img.convert("RGBA").getchannel("A"), dtype=np.float32) / 255
    clear = float((a < 0.05).mean())
    return a if 0.05 <= clear <= 0.97 else None


def fingerprint(picture: Image.Image) -> np.ndarray:
    """A rough 16 × 16 look at a cut-out, to recognise the same picture saved twice without any model."""
    flat = Image.new("RGB", picture.size, (255, 255, 255))
    flat.paste(picture, (0, 0), picture)
    lab = to_lab(np.asarray(flat.resize((16, 16), Image.BOX), dtype=np.float32))
    return lab.reshape(-1, 3)


def looks_same(a: np.ndarray, b: np.ndarray) -> bool:
    return float(np.linalg.norm(a - b, axis=1).mean()) < SAME_PICTURE
