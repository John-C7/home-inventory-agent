"""Shop-style pictures by way of your own AI app (spec 066). Pure: numpy and Pillow, no files, no network.

Going out:
- `sendable` makes the picture an AI app gets: the garment large on one plain colour, or the whole photo.
- `sheet` puts up to four on one picture, so one answer brings four back, each in its own quarter.
- `instructions` are the words to paste.

Coming back:
- `split` takes a sheet apart again.
- `look` measures a cut-out, `distance` says how far two looks are apart (which garment is this?), and `changes` says in
  words what an AI app altered (is this still my garment?). It can't read a logo: people check that, side by side.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
from PIL import Image

from . import closet

SEND = 1536                    # the side of a picture that goes out: every app shrinks bigger ones
SHEET = 2048                   # four garments on one picture
QUALITY = 92
CODE = re.compile(r"(?<![0-9a-z])ls-?([0-9a-f]{7})(?![0-9a-z])", re.I)

# Backgrounds to ask for. Each garment gets the one it stands out from most: a white shirt on white can't be cut out.
BACKDROPS: dict[str, tuple[int, int, int]] = {
    "plain white (#ffffff)": (255, 255, 255), "plain mid grey (#8c8c8c)": (140, 140, 140), "plain sky blue (#8ec5ea)": (142, 197, 234)}
_WEIGHT = np.array([0.5, 1.0, 1.0], dtype=np.float32)        # folds and light change lightness more than hue


@dataclass(frozen=True)
class Look:
    main: np.ndarray            # Lab of the cloth
    extra: float                # how much of it is another colour: a print, a logo, stripes
    shape: np.ndarray           # the outline, 48 × 48
    aspect: float
    grid: np.ndarray            # 8 × 8 Lab, NaN outside the garment


def look(picture: Image.Image) -> Look | None:
    """What a cut-out looks like, or None when there's next to nothing on it."""
    rgba = picture.convert("RGBA")
    box = rgba.getchannel("A").point(lambda v: 255 if v > 127 else 0).getbbox()
    if not box or min(box[2] - box[0], box[3] - box[1]) < 8:
        return None
    piece = rgba.crop(box)
    px = np.asarray(piece.resize((96, 96), Image.BOX), dtype=np.float32)
    solid = px[..., 3] > 200
    if solid.sum() < 60:
        return None
    lab = closet.to_lab(px[..., :3])
    cloth = lab[solid] * _WEIGHT
    # The main colour is the one most of the cloth is close to, not the average: a white tee with a red print is white.
    some = cloth[:: max(1, len(cloth) // 240)]
    near = (np.linalg.norm(some[:, None] - cloth[None], axis=2) < 9).sum(axis=1)
    around = np.linalg.norm(cloth - some[near.argmax()], axis=1) < 9
    main = cloth[around].mean(axis=0)
    extra = float((np.linalg.norm(cloth - main, axis=1) > 20).mean())
    grid = np.full((8, 8, 3), np.nan, dtype=np.float32)
    for y in range(8):
        for x in range(8):
            part = np.s_[y * 12:(y + 1) * 12, x * 12:(x + 1) * 12]
            if solid[part].mean() > 0.6:
                grid[y, x] = (lab[part][solid[part]] * _WEIGHT).mean(axis=0)
    alpha = np.asarray(piece.getchannel("A").resize((48, 48), Image.BOX), dtype=np.float32) > 127
    return Look(main / _WEIGHT, extra, alpha, (box[2] - box[0]) / (box[3] - box[1]), grid)


def _colour_gap(a: Look, b: Look) -> float:
    return float(np.linalg.norm((a.main - b.main) * _WEIGHT))


def _overlap(a: Look, b: Look) -> float:
    return float((a.shape & b.shape).sum() / max(1, (a.shape | b.shape).sum()))


def distance(a: Look, b: Look, alike: float | None = None) -> float:
    """0 is the same garment, 1 is nothing like it. `alike` is what the closet's model says (a cosine), when it's here: it
    sees past a crumpled shirt and an ironed one having different outlines."""
    both = ~np.isnan(a.grid[..., 0]) & ~np.isnan(b.grid[..., 0])
    fine = float(np.linalg.norm(a.grid[both] - b.grid[both], axis=1).mean()) if both.any() else 40.0
    d = (0.35 * min(1.0, _colour_gap(a, b) / 30) + 0.25 * (1 - _overlap(a, b))
         + 0.2 * min(1.0, fine / 40) + 0.2 * min(1.0, abs(float(np.log(a.aspect / b.aspect))) * 1.5))
    return d if alike is None else 0.5 * d + 0.5 * min(1.0, max(0.0, 1 - alike) / 0.4)


def changes(mine: Look, theirs: Look) -> list[dict]:
    """What the AI app seems to have altered, as {what, say}. Empty means nothing measurable, not that it's faithful."""
    out = []
    gap = _colour_gap(mine, theirs)
    if gap > 11:
        was, now = closet.nearest_colour(mine.main), closet.nearest_colour(theirs.main)
        out.append({"what": "colour", "say": f"The colour went from {was} to {now}." if was != now
                    else f"The {was} is a different shade."})
    if mine.extra > 0.04 and theirs.extra < mine.extra * 0.35:
        out.append({"what": "print", "say": "A print, logo or second colour looks smaller or gone."})
    elif theirs.extra > 0.06 and theirs.extra > mine.extra * 3 + 0.03:
        out.append({"what": "print", "say": "There's a print or second colour that your photo doesn't show."})
    if _overlap(mine, theirs) < 0.72 or abs(float(np.log(mine.aspect / theirs.aspect))) > 0.35:
        out.append({"what": "shape", "say": "The shape is different: check the sleeves, the length and the collar."})
    return out


# ── going out ─────────────────────────────────────────────────────────────────
def backdrop(looks: list[Look | None]) -> str:
    """The background every one of these garments stands out from."""
    known = [l for l in looks if l]
    labs = {name: closet.to_lab(np.array(rgb, dtype=np.float32)) for name, rgb in BACKDROPS.items()}
    if not known:
        return next(iter(BACKDROPS))
    # white first: it's what shops use, so another only wins when white is too close
    gaps = {name: min(float(np.linalg.norm((l.main - lab) * [0.55, 1, 1])) for l in known) for name, lab in labs.items()}
    first = next(iter(gaps))
    return first if gaps[first] > 22 else max(gaps, key=gaps.get)


def _on(img: Image.Image, side: int, colour: tuple[int, int, int], margin: float) -> Image.Image:
    fit = round(side * (1 - 2 * margin))
    k = min(fit / img.width, fit / img.height)
    img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    out = Image.new("RGB", (side, side), colour)
    out.paste(img, ((side - img.width) // 2, (side - img.height) // 2), img if img.mode == "RGBA" else None)
    return out


def sendable(photo: Image.Image, mask: np.ndarray | None, background: str, side: int = SEND) -> Image.Image:
    """One garment on a plain square, cut from the photo at full size. Without a mask it's the photo itself."""
    colour = BACKDROPS[background]
    if mask is None:
        whole = photo.convert("RGB")
        whole.thumbnail((side, side), Image.LANCZOS)
        return whole
    return _on(closet.cut(photo, mask, side), side, colour, 0.0)


def sheet(pictures: list[Image.Image], background: str) -> Image.Image:
    """Up to four pictures in quarters: top left, top right, bottom left, bottom right."""
    half = SHEET // 2
    out = Image.new("RGB", (SHEET, SHEET), BACKDROPS[background])
    for n, p in enumerate(pictures[:4]):
        out.paste(_on(p.convert("RGB"), half, BACKDROPS[background], 0.04), ((n % 2) * half, (n // 2) * half))
    return out


QUARTERS = ("top left", "top right", "bottom left", "bottom right")
_KEEP = ("Keep it exactly the garment in my photo: the same colour, fabric, pattern, print, logo, lettering, collar, buttons, zips, "
         "pockets, seams, length and fit. Don't add, remove or redesign anything. Where something is hidden or unclear, leave it "
         "plain instead of inventing it.")
# Said only when product details go along (spec 067).
KNOWN = ("Where I say which product it is, that's so. Use what you know about it to get right what my photo shows unclearly, like a logo, "
         "stitching or a sole. Where the two disagree, my photo is right: mine may be older or worn in another way.")
_LOOK = ("Make it look like a photo in an online shop: clean, ironed and smooth, with no creases, dust or stains. Clothes are laid "
         "flat and symmetrical, seen from the front. Shoes and accessories keep the angle of my photo. Soft, even light, true colours, "
         "realistic fabric. No person, hanger, mannequin, props, shadow, text or watermark. The whole thing is in the picture, centred, "
         "filling most of it.")


def instructions(rows: list[dict], together: bool = False) -> str:
    """The words to paste. `rows` are {name, color, file, background}; `together` is one sheet of four."""
    def what(r: dict) -> str:
        colour = r.get("color") or ""
        return r["name"] + (f" ({colour})" if colour and colour.lower() not in r["name"].lower() else "") + (f": {r['about']}" if r.get("about") else "")

    keep = _KEEP + ("\n\n" + KNOWN if any(r.get("about") for r in rows) else "")
    if together:
        where = "\n".join(f"- {QUARTERS[i].capitalize()}: {what(r)}" for i, r in enumerate(rows))
        empty = "" if len(rows) == 4 else " Leave the empty quarters empty."
        return (f"Edit the attached picture. It shows {len(rows)} of my own things, one in each quarter.\n\n"
                f"Give me back one square picture, as large as you can, with the same things in the same quarters, none touching "
                f"another.{empty}\n{where}\n\n{keep}\n\n{_LOOK}\n\nThe background is {rows[0]['background']} everywhere, with no "
                "lines between the quarters.")
    if len(rows) == 1:
        head, tail = "Edit the attached photo of something I own, and give me back one square picture, as large as you can.", ""
        items = f"It's this: {what(rows[0])}. The background is {rows[0]['background']}, flat and even."
    else:
        head = (f"Edit the {len(rows)} attached photos of things I own. Give me back {len(rows)} separate square pictures, as large as "
                "you can: one for each photo, in the same order. Never put two in one picture.")
        items = "\n".join(f"{i}. {r['file']}: {what(r)}. Background: {r['background']}, flat and even." for i, r in enumerate(rows, 1))
        tail = "\n\nIf you can name the files you give me, use the names above. If you can't make them all at once, make the first and go on when I say so."
    return f"{head}\n\n{items}\n\n{keep}\n\n{_LOOK}{tail}"


# ── coming back ───────────────────────────────────────────────────────────────
def code_in(filename: str) -> str | None:
    """The garment's tag in a file name lastseen made, if the AI app kept it."""
    m = CODE.search(filename or "")
    return m.group(1).lower() if m else None


def is_blank(img: Image.Image) -> bool:
    """One even colour: an AI app left this quarter empty."""
    return float(np.asarray(img.convert("RGB").resize((64, 64), Image.BOX), dtype=np.float32)[4:-4, 4:-4].std(axis=(0, 1)).max()) < 3


def has_gutters(img: Image.Image) -> bool:
    """Nothing but background along both middle lines: a sheet of four, not one thing in the middle."""
    lab = closet.to_lab(np.asarray(img.convert("RGB").resize((128, 128), Image.BOX), dtype=np.float32)) * _WEIGHT
    back = np.median(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]), axis=0)
    return all(float((np.linalg.norm(line - back, axis=1) < 12).mean()) > 0.95 for line in (lab[64], lab[63], lab[:, 64], lab[:, 63]))


def drawn_in(mask: np.ndarray) -> np.ndarray:
    """The outline a hair tighter: a bright, flat background leaves a thin light line around dark cloth otherwise."""
    outside = mask <= 0.5
    near = outside.copy()
    near[1:] |= outside[:-1]
    near[:-1] |= outside[1:]
    near[:, 1:] |= outside[:, :-1]
    near[:, :-1] |= outside[:, 1:]
    return np.where(near & ~outside, 0.62, mask).astype(np.float32)


def split(img: Image.Image, count: int) -> list[Image.Image]:
    """The quarters of a sheet that came back, in order."""
    w, h = img.width // 2, img.height // 2
    return [img.crop(((n % 2) * w, (n // 2) * h, (n % 2 + 1) * w, (n // 2 + 1) * h)) for n in range(min(count, 4))]
