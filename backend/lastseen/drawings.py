"""Drawings by Claude, in SVG code (spec 066). Pure: numpy, Pillow and the standard library, no files, no network.

Going out: `ask` is the words to paste with the photos, with each garment's id and what `palette` and `proportions` measured.
Coming back: `read` takes an SVG file, a web page or a whole answer with code in it, and answers one clean drawing per garment.
Nothing is trusted: `_clean` builds a new tree from the elements and attributes that only draw, so scripts, links, pictures,
fonts, style sheets and animations are gone, and `_weigh` refuses code that would take a browser forever.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import numpy as np
from PIL import Image

from . import closet
from .studio import KNOWN


def palette(picture: Image.Image, most: int = 5) -> list[tuple[str, int]]:
    """[(#rrggbb, percent)] of a cut-out, most of it first: measured, because a model guessing colours by eye is often off."""
    rgba = picture.convert("RGBA")
    rgba.thumbnail((160, 160), Image.NEAREST)                                     # averaging would invent colours along every edge
    px = np.asarray(rgba, dtype=np.float32)
    rgb = px[px[..., 3] > 230][:, :3]
    if len(rgb) < 40:
        return []
    lab = closet.to_lab(rgb)
    # Farthest-first starts, then a few rounds of k-means: the same picture always gives the same colours.
    seeds = [int(np.linalg.norm(lab - np.median(lab, axis=0), axis=1).argmin())]
    while len(seeds) < 8:
        gap = np.min([np.linalg.norm(lab - lab[s], axis=1) for s in seeds], axis=0)
        seeds.append(int(np.argsort(gap)[int(len(gap) * 0.985)]))              # not the very farthest: that's a stray pixel
    mid = lab[seeds]
    for _ in range(12):
        near = np.linalg.norm(lab[:, None] - mid[None], axis=2).argmin(axis=1)
        mid = np.array([lab[near == k].mean(axis=0) if (near == k).any() else mid[k] for k in range(len(mid))])
    groups = sorted(((lab[near == k].mean(axis=0), near == k) for k in range(len(mid)) if (near == k).any()), key=lambda g: -g[1].sum())
    kept: list[list] = []
    for where, mine in groups:                                                    # folds make several shades of one cloth
        same = next((k for k in kept if np.linalg.norm((k[0] - where) * [0.5, 1, 1]) < 11), None)
        if same:
            same[1] = same[1] | mine
        else:
            kept.append([where, mine])
    out = []
    for _, mine in sorted(kept, key=lambda k: -k[1].sum()):
        light = lab[mine][:, 0]                                                   # the cloth's own colour is where no fold shades it
        lit = (light >= np.quantile(light, 0.55)) & (light <= np.quantile(light, 0.9))
        out.append(("#%02x%02x%02x" % tuple(int(round(v)) for v in np.median(rgb[mine][lit], axis=0)), round(100 * float(mine.mean()))))
    return [o for o in out if o[1] >= 2][:most]


def proportions(picture: Image.Image) -> float | None:
    """Width over height of the garment itself."""
    box = picture.convert("RGBA").getchannel("A").point(lambda v: 255 if v > 127 else 0).getbbox()
    return round((box[2] - box[0]) / (box[3] - box[1]), 2) if box else None


_HOW = """How to draw them
- Look first. For each photo note the outline, neckline or collar, sleeve length, hem, closure and how many buttons, pockets, seams, straps, soles, the pattern and the print. Then draw what is there. Don't add anything that isn't, and leave plain what you can't make out. The photos were cut out by a program: ragged edges, holes and stray bits of background aren't part of the thing.
- Ironed and at its best: laid flat, upright, straight and symmetrical, seen from the front, buttons, zips and snaps closed (a neckline with nothing to close stays as it is), sleeves slightly away from the body. The photo's creases, tilt, hanger, price tag and neck label don't belong to it. A pair of shoes stays a pair, seen from the side the photo shows: draw one and mirror it.
- Use smooth curves (C and S in paths), not straight polygons: cloth has soft corners, rounded shoulders and a slightly curved hem. Draw each part (body, sleeves, collar, cuffs, waistband, sole) as its own closed shape, with what is behind drawn first, such as the inside back of the neck.
- The colours and the width ÷ height above were measured by the same program. Use the colours for the cloth and the print as they are, don't restyle them. Two exceptions: white cloth measures grey or bluish in a dim room, so draw it a soft white; and a colour that only the background has isn't part of the thing. Where a number and the photo disagree, the photo is right. The list leaves out small touches, and a fine check or knit measures as a blend: take those from the photo by eye. Shade with slightly darker and slightly lighter versions of the same colour, close enough that the colour stays true all over: cloth is matt, only leather, rubber and metal shine. Wear that was made on purpose, like washed denim, stays.
- Pattern: count it in the photo (how many stripes from shoulder to hem, how many checks across) and draw that many, at that width, in that order. Use <pattern> or repeated shapes, clipped to each part, and turned with the sleeve.
- Print, logo or picture: draw it at its real size and place, from simple shapes, with its real colours. Letter only what you can read for certain, as shapes and not as <text>.
- Make it look like cloth, the same way on every one: light from the top left; a soft gradient across the body and each sleeve; three to six faint, blurred fold shadows where cloth hangs from the shoulder, under the arm and at the waist; seams as thin darker lines and stitching as fine dashes; ribbing, quilting, knit or denim shown with fine lines or a small pattern. No black outlines, no cartoon look, no shadow on the ground, no background."""

_FILE = """What to give me
One plain SVG file named lastseen-drawings.svg that I can download. If you can't make files, give the whole code in one code block. No web page, no React, no script, no <style>, no <image>, no fonts or links from outside. <use> is fine for mirroring, with a # address in the same file.
{squares} with the id listed above, like this:
{shape}
In each square the thing is centred, on nothing (transparent), and its longer side is 900. Give every gradient, pattern, clipPath and filter an id that starts with the id of its square, so no two are the same.
Before you answer, read your code once more against each photo: right id, right number of stripes and buttons, sleeves joined to the body, nothing outside its square, every tag closed."""


def ask(rows: list[dict]) -> str:
    """The words to paste. `rows` are {name, color, tag, palette, proportions}."""
    lines = []
    for n, r in enumerate(rows, 1):
        colour = r.get("color") or ""
        what = r["name"] + (f" ({colour})" if colour and colour.lower() not in r["name"].lower() else "")
        said = [f"id ls{r['tag']}"]
        if r.get("palette"):
            said.append("colours measured " + ", ".join(f"{c} {p}%" for c, p in r["palette"]))
        if r.get("proportions"):
            said.append(f"width ÷ height in the photo {r['proportions']}")
        if r.get("about"):
            said.append(r["about"])
        lines.append(f"{n}. {what}: {'; '.join(said)}")
    head = ("Attached is a photo of something I own." if len(rows) == 1 else f"Attached are {len(rows)} photos of things I own, in this order.")
    shape = "\n".join([f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {1000 * len(rows)} 1000">',
                       *(f'  <svg id="ls{r["tag"]}" x="{1000 * n}" y="0" width="1000" height="1000" viewBox="0 0 1000 1000"> … </svg>'
                         for n, r in enumerate(rows)), "</svg>"])
    squares = "One square of 1000 × 1000, an <svg>" if len(rows) == 1 else f"{len(rows)} squares of 1000 × 1000 side by side, each an <svg>"
    return (f"{head} Draw {'it' if len(rows) == 1 else 'each one'} for my wardrobe app as a detailed SVG illustration that looks like a product "
            f"picture in an online shop.\n\n" + "\n".join(lines) + ("\n\n" + KNOWN if any(r.get("about") for r in rows) else "") + f"\n\n{_HOW}\n\n{_FILE.format(squares=squares, shape=shape)}")


# ── coming back ───────────────────────────────────────────────────────────────
SVG, XLINK = "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG)
MAX_CODE = 2 * 1024 * 1024
MAX_OUT = 8 * 1024 * 1024
MAX_THINGS = 24
MAX_SHAPES = 20_000            # drawn shapes, copies by <use> counted each time
MAX_DEEP = 40
SIDE = 1024                    # how big one garment is drawn

_DRAWS = {"use", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text"}
_ELEMENTS = _DRAWS | {"svg", "g", "defs", "symbol", "title", "desc", "tspan", "linearGradient", "radialGradient", "stop", "clipPath", "mask",
                      "pattern", "filter", "feGaussianBlur", "feOffset", "feBlend", "feFlood", "feComposite", "feMerge", "feMergeNode",
                      "feColorMatrix", "feComponentTransfer", "feFuncR", "feFuncG", "feFuncB", "feFuncA", "feDropShadow", "feTurbulence",
                      "feDisplacementMap", "feMorphology", "feTile", "feDiffuseLighting", "feSpecularLighting", "feDistantLight",
                      "fePointLight", "feSpotLight"}
# What a group hands down to what's in it, so that a square taken off its sheet keeps it.
_HANDED = set("""fill fill-opacity fill-rule stroke stroke-width stroke-opacity stroke-linecap stroke-linejoin stroke-miterlimit
    stroke-dasharray stroke-dashoffset color visibility clip-rule color-interpolation color-interpolation-filters paint-order
    shape-rendering font-family font-size font-weight font-style text-anchor letter-spacing""".split())
_LOOKS = _HANDED | set("""opacity display overflow clip-path mask filter stop-color stop-opacity flood-color flood-opacity lighting-color
    vector-effect dominant-baseline""".split())
_SHAPE = set("""d x y x1 y1 x2 y2 cx cy r rx ry fx fy fr width height points transform viewBox preserveAspectRatio offset
    gradientUnits gradientTransform spreadMethod patternUnits patternContentUnits patternTransform clipPathUnits maskUnits
    maskContentUnits filterUnits primitiveUnits pathLength dx dy rotate textLength lengthAdjust in in2 result stdDeviation mode
    operator k1 k2 k3 k4 values type tableValues slope intercept amplitude exponent radius baseFrequency numOctaves seed
    stitchTiles scale xChannelSelector yChannelSelector surfaceScale diffuseConstant specularConstant specularExponent azimuth
    elevation z pointsAtX pointsAtY pointsAtZ limitingConeAngle edgeMode""".split())
_IN_STYLE = {"mix-blend-mode", "isolation", "transform", "transform-origin", "transform-box"}     # browsers read these from style for certain
_LONG = {"d", "points", "values", "tableValues"}
_INSIDE = re.compile(r"""url\(\s*(['"]?)#([\w.:-]+)\1\s*\)""")
_TAG = re.compile(r"ls-?([0-9a-f]{7})", re.I)
_SCRIPTY = re.compile(r"(?:strokeWidth|className|stopColor)=|=\{|\{/\*")
_CUT_OFF = "The code stops halfway. Ask Claude to go on, or to draw fewer things at a time."
_AN_APP = "This is a web app's code, not a drawing. Ask Claude for one plain SVG file."
_NOTHING = "There's no drawing in this. Look for code that starts with <svg."


class Unreadable(ValueError):
    """What's wrong with the code, in words for the person who pasted it."""


@dataclass(frozen=True)
class Drawing:
    tag: str | None                # the garment's own, from its id
    svg: str                       # a whole file: nothing in it but shapes


def read(text: str, tags: list[str]) -> list[Drawing]:
    """One drawing per garment in `text`. `tags` are the pack's, in order: they say which is which when the ids got lost."""
    if len(text) > MAX_CODE:
        raise Unreadable("This code is too long to be a drawing.")
    pieces, cut_off = _svgs(text)
    roots, wrong = [], None
    for piece, line in pieces:
        try:
            roots.append(_parse(piece, line))
        except Unreadable as exc:                                                  # a word about <svg> in the answer, or a first try
            wrong = wrong or exc
    known: dict[str, ET.Element] = {}
    for e in (e for root in roots for e in root.iter() if e.get("id")):
        known.setdefault(e.get("id"), e)
    found: dict[str, str] = {}
    loose: list[str] = []
    size = 0
    for root in roots:
        above = {child: e for e in root.iter() for child in e}
        named = [e for e in root.iter() if e.tag in (_q("svg"), _q("g"), _q("symbol")) and _TAG.fullmatch(e.get("id") or "") and _draws(e)]
        squares = [e for e in root if e.tag == _q("svg") and _draws(e)]
        if len(named) + len(squares) > 2 * MAX_THINGS:
            raise Unreadable(f"There are too many drawings in this. lastseen takes {MAX_THINGS} at a time.")
        inside = {a for e in named for a in _upwards(e, above)}
        nameless = [e for e in squares if e not in inside] if named or len(squares) > 1 else [root] if _draws(root) else []
        for e in [*named, *nameless]:
            svg = _alone(e, above, known)
            size += len(svg)
            if size > MAX_OUT:
                raise Unreadable("This drawing is too complicated to open safely. Ask Claude for a simpler one.")
            if e in named:
                found[_TAG.fullmatch(e.get("id"))[1].lower()] = svg                # the same id twice: a later try in the same chat
            else:
                loose.append(svg)
    left = [t for t in tags if t not in found]
    # By order only when the numbers agree. Otherwise nobody knows, and the page asks.
    out = [Drawing(t, svg) for t, svg in found.items()] + [Drawing(left[n] if len(loose) == len(left) else None, svg) for n, svg in enumerate(loose)]
    if len(out) < len(tags) and cut_off:
        raise Unreadable(_CUT_OFF)
    if not out:
        raise wrong or Unreadable(_AN_APP if _SCRIPTY.search(text) else _CUT_OFF if re.search(r"<svg>\s*<\w", text) else _NOTHING)
    return out


def _q(name: str) -> str:
    return f"{{{SVG}}}{name}"


def _draws(e: ET.Element) -> bool:
    return any(c.tag[len(SVG) + 2:] in _DRAWS for c in e.iter())


def _upwards(e: ET.Element, above: dict) -> list[ET.Element]:
    """The element and everything it's in, itself first."""
    out = [e]
    while out[-1] in above:
        out.append(above[out[-1]])
    return out


def _without(text: str, start: str, end: str) -> str:
    """The text with its comments gone and its lines where they were. One look from front to back, however odd the text."""
    out, at = [], 0
    while (a := text.find(start, at)) >= 0 and (b := text.find(end, a + len(start))) >= 0:
        out += [text[at:a], "\n" * text.count("\n", a, b)]
        at = b + len(end)
    return "".join(out) + text[at:]


def _svgs(text: str) -> tuple[list[tuple[str, int]], bool]:
    """([(each outermost <svg>…</svg>, the line it starts on)], whether one was never closed)."""
    text = _without(text, "<!--", "-->")
    low, spans, waiting, at = text.lower(), [], [], 0
    if len(low) != len(text):                                                      # a few letters grow when made small
        low = text
    for m in re.finditer(r"<svg(?=[\s>/])|</svg", low):
        if m.start() < at:
            continue
        end = low.find(">", m.end())
        if end < 0:
            waiting += [(m.start(), True)] if m[0] == "<svg" else []
            break
        at = end
        if m[0] == "<svg":
            if low[end - 1] != "/":
                waiting.append((m.start(), "=" in low[m.end():end]))
        elif waiting:
            start = waiting.pop()[0]
            while spans and spans[-1][0] > start:                                  # squares in a sheet: the sheet is what counts
                spans.pop()
            spans.append((start, end + 1))
    # A bare <svg> that nothing closes is a word in a sentence. One with attributes was going to be a drawing.
    out, line, done = [], 1, 0
    for a, b in spans:
        line += text.count("\n", done, a)
        out.append((text[a:b], line))
        done = a
    return out, any(real for _, real in waiting)


def _parse(code: str, line: int) -> ET.Element:
    if "<!" in code.replace("<![CDATA[", ""):                                      # no DOCTYPE, so no entities of its own
        raise Unreadable("This code holds more than a drawing, so lastseen left it alone. Ask Claude for one plain SVG file.")
    head, rest = code.split(">", 1)
    head = "<svg" + head[4:]
    for prefix, address in (("xmlns", SVG), ("xmlns:xlink", XLINK)):
        if not re.search(rf"\s{prefix}\s*=", head):
            head = head.replace("<svg", f'<svg {prefix}="{address}"', 1)
    code = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", f"{head}>{rest}".replace("&nbsp;", " "))
    try:
        root = ET.fromstring(code)
    except (ET.ParseError, ValueError) as exc:
        at = line + getattr(exc, "position", (1, 0))[0] - 1
        raise Unreadable(_AN_APP if _SCRIPTY.search(code)
                         else f"There's a mistake in the code, near line {at}. Ask Claude to check it and give you the whole file again.") from exc
    clean = _clean(root, _rules(root), 0)
    if clean is None or clean.tag != _q("svg"):
        raise Unreadable(_NOTHING)
    return clean


def _rules(root: ET.Element) -> dict[str, dict[str, str]]:
    """What a <style> says about one class (`.navy{fill:#123}`): asked not to, but it's a habit. Anything cleverer is left out."""
    out: dict[str, dict[str, str]] = {}
    for e in root.iter(_q("style")):
        for rule in _without(e.text or "", "/*", "*/").split("}")[:2000]:
            names, brace, body = rule.rpartition("{")
            for name in names.split(",") if brace else ():
                if re.fullmatch(r"\.[\w-]+", name.strip()):
                    out.setdefault(name.strip()[1:], {}).update(_declared(body))
    return out


def _declared(style: str) -> dict[str, str]:
    pairs = (d.split(":", 1) for d in style.split(";") if ":" in d)
    return {k.strip().lower(): v.replace("!important", "").strip() for k, v in pairs if k.strip().lower() in _LOOKS | _IN_STYLE}


def _safe(value: str) -> str | None:
    """A look's value, or None when it points anywhere but into this drawing."""
    if len(value) > 1000:
        return None
    value = re.sub(r"var\(\s*--[\w-]+\s*,([^()]*)\)", lambda m: m[1].strip(), value)
    left = _INSIDE.sub("", value).lower()
    return None if any(bad in left for bad in ("url", "javascript:", "data:", "expression", "@import", "\\", "var(")) else value


def _clean(e: ET.Element, rules: dict, deep: int) -> ET.Element | None:
    """The same drawing with only what's on the lists, or None for an element that isn't."""
    if not isinstance(e.tag, str) or not e.tag.startswith(f"{{{SVG}}}") or e.tag[len(SVG) + 2:] not in _ELEMENTS:
        return None
    if deep > MAX_DEEP:
        raise Unreadable("This drawing is too complicated to open safely.")
    out = ET.Element(e.tag)
    for k, v in e.attrib.items():
        if k in _SHAPE and (k in _LONG or len(v) <= 1000):
            out.set(k, v)
    if re.fullmatch(r"[\w.:-]{1,200}", e.get("id") or ""):
        out.set("id", e.get("id"))
    looks = {k: v for k, v in e.attrib.items() if k in _LOOKS or (k in _IN_STYLE and k != "transform")}
    for name in (e.get("class") or "").split()[:20]:
        looks |= rules.get(name, {})
    looks |= _declared(e.get("style") or "")
    for k in looks.keys() - _IN_STYLE:
        if (v := _safe(looks[k])) is not None:
            out.set(k, v)
    css = ";".join(f"{k}:{looks[k]}" for k in sorted(looks.keys() & _IN_STYLE) if re.fullmatch(r"[-\w.%(), ]{1,200}", looks[k]) and "url" not in looks[k].lower())
    if css:
        out.set("style", css)
    href = e.get("href") or e.get(f"{{{XLINK}}}href")
    if href and re.fullmatch(r"#[\w.:-]{1,200}", href):
        out.set("href", href)
    if out.tag == _q("feTurbulence"):
        out.set("numOctaves", str(int(min(4, _number(out.get("numOctaves"), 1)))))
    for size in ("stdDeviation", "radius"):
        if out.get(size) and any(_number(n, 81) > 80 for n in re.split(r"[\s,]+", out.get(size).strip())):
            out.set(size, "80")
    out.text, out.tail = (e.text if out.tag in (_q("text"), _q("tspan")) else None), (e.tail if deep and "tspan" in e.tag else None)
    for child in e:
        kept = _clean(child, rules, deep + 1)
        if kept is not None:
            out.append(kept)
        elif out.tag == _q("filter"):                                              # half a filter can blank what it's on
            return None
    return out


def _number(value: str | None, other: float) -> float:
    """A number that a drawing can hold, or `other`."""
    m = re.match(r"\s*[-+]?(\d{1,12}(\.\d{0,12})?|\.\d{1,12})(?![\d.eE])", value or "")
    return float(m[0]) if m and abs(float(m[0])) <= 1e6 else other


def _points(e: ET.Element) -> list[str]:
    """The ids that an element points at."""
    return ([e.get("href")[1:]] if e.get("href") else []) + [m[2] for k, v in e.attrib.items() if k in _LOOKS for m in _INSIDE.finditer(v)]


def _alone(thing: ET.Element, above: dict, known: dict[str, ET.Element]) -> str:
    """One thing as a file of its own, with whatever it points at, wherever in the answer that was."""
    up = _upwards(thing, above)[1:]
    root, stored = [thing, *up][-1], any(e.tag == _q("defs") for e in up) or thing.tag == _q("symbol")
    out = ET.Element(_q("svg"))
    for e in reversed(up):                                                         # what the sheet says about every square
        for k, v in e.attrib.items():
            if k in _HANDED:
                out.set(k, v)
    if thing.tag != _q("g"):
        for k, v in thing.attrib.items():
            if k not in ("x", "y", "transform", "style"):
                out.set(k, v)
        out.extend(list(thing))
    elif stored:                                                                   # kept in <defs> and shown with <use>: its own square
        out.set("viewBox", "0 0 1000 1000")
        out.append(thing)
    else:                                                                          # a group: where the sheet puts it, without the others
        inner = thing
        for e in up[:-1]:
            shell = ET.Element(e.tag, e.attrib)
            shell.append(inner)
            inner = shell
        for k in ("viewBox", "width", "height"):
            if root.get(k):
                out.set(k, root.get(k))
        out.append(inner)
    has = {e.get("id") for e in out.iter() if e.get("id")}
    defs, look = ET.Element(_q("defs")), [out]
    while look:
        for p in [p for e in look.pop().iter() for p in _points(e)]:
            if p in known and p not in has:
                defs.append(known[p])
                has |= {e.get("id") for e in known[p].iter() if e.get("id")}
                look.append(known[p])
    if len(defs):
        out.insert(0, defs)
    _weigh(out)
    return _out(out)


def _weigh(root: ET.Element) -> None:
    """Refuse a drawing whose copies of copies come to millions of shapes, or go round in a circle."""
    by_id: dict[str, ET.Element] = {}
    for e in root.iter():
        if e.get("id"):
            by_id.setdefault(e.get("id"), e)                                       # a browser takes the first, too
    known: dict[ET.Element, int] = {}

    def weight(e: ET.Element, inside: frozenset) -> int:
        if e in inside or len(inside) > 200:
            raise Unreadable("This drawing copies itself without end. Ask Claude to draw it again.")
        if e not in known:
            now = inside | {e}
            known[e] = 1 + sum(weight(c, now) for c in e) + sum(weight(by_id[p], now) for p in _points(e) if p in by_id)
            if known[e] > MAX_SHAPES:
                raise Unreadable("This drawing is too complicated to open safely. Ask Claude for a simpler one.")
        return known[e]

    weight(root, frozenset())


def _out(root: ET.Element) -> str:
    """With a size of its own: a browser can't draw an SVG picture without one."""
    box = [_number(n, 0) for n in re.split(r"[\s,]+", (root.get("viewBox") or "").strip()) if n]
    if len(box) != 4 or min(box[2:]) < 0.01:
        w, h = (_number(v, 1000) if "%" not in v else 1000 for v in (root.get("width") or "", root.get("height") or ""))
        box = [0, 0, w if w >= 1 else 1000, h if h >= 1 else 1000]
    root.set("viewBox", " ".join(f"{n:g}" for n in box))
    k = min(4 * SIDE / max(box[2:]), SIDE / min(box[2:]))
    root.set("width", str(max(1, round(box[2] * k))))
    root.set("height", str(max(1, round(box[3] * k))))
    return ET.tostring(root, encoding="unicode")
