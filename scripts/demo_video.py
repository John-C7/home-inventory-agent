"""Make the README's demo (docs/demo) from stills of the invented sample home.

    python scripts/demo_video.py STILLS PHONE_STILLS [OUT]

STILLS is `web/shots/demo` (from `npx playwright test --project=demo`), PHONE_STILLS is `mobile/dist/shots` (from `npm run pictures`).
CI keeps both on the branch `screenshots/pr-N`. Needs Pillow, ffmpeg and `npm ci` in mobile/ (for its font).
"""
import json
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1920, 1080, 30
WIN = (240, 214, 1440, 810)                         # where the screen sits: x, y, width, height
INK, DEEP, AMBER = (8, 47, 43), (11, 92, 83), (217, 130, 24)
FONTS = Path(__file__).parent.parent / "mobile/node_modules/@expo-google-fonts/ibm-plex-sans-condensed"
SCENES = [("find", 5.0, "Find anything", "Type it. See where it is."), ("map", 4.0, "Open any shelf", "A map of your home, and what's on it."),
          ("catalog", 4.0, "Your wardrobe, digitised", "Clothes, shoes and desk, from photos."),
          ("product", 4.6, "Buy it again, or share it", "Link anything you own to the real product.")]
PHONES = ("2-find", "8-catalog", "5-logged-offline")
TITLE, PHONE, END = 2.2, 4.2, 2.4


def font(name, size):
    return ImageFont.truetype(str(FONTS / name / f"IBMPlexSansCondensed_{name}.ttf"), size)


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def between(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


def rounded(size, r):
    m = Image.new("L", (size[0] * 2, size[1] * 2))
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size[0] * 2 - 1, size[1] * 2 - 1), r * 2, fill=255)
    return m.resize(size, Image.LANCZOS)


def backdrop():
    small = Image.new("RGB", (32, 18))
    for y in range(18):
        for x in range(32):
            small.putpixel((x, y), tuple(round(v) for v in between(DEEP, INK, min(1, (x / 32 + y / 18) / 1.7))))
    return small.resize((W, H), Image.BICUBIC)


def shadow(base, box, r):
    s = Image.new("L", (W, H))
    ImageDraw.Draw(s).rounded_rectangle((box[0], box[1] + 18, box[0] + box[2], box[1] + box[3] + 18), r, fill=130)
    base.paste((0, 20, 18), (0, 0), s.filter(ImageFilter.GaussianBlur(26)))


def words(im, y, text, f, fill, seen=1.0):
    if seen <= 0:
        return
    layer = Image.new("L", (W, f.size * 2))
    ImageDraw.Draw(layer).text((W // 2, f.size), text, font=f, fill=round(255 * seen), anchor="mm")
    im.paste(fill, (0, round(y - f.size + (1 - seen) * 14)), layer)


def arrow(im, x, y, press):
    s = 4
    a = Image.new("RGBA", (120 * s, 120 * s))
    d = ImageDraw.Draw(a)
    if 0 < press < 1:
        r = (12 + 40 * press) * s
        d.ellipse((60 * s - r, 60 * s - r, 60 * s + r, 60 * s + r), outline=(*AMBER, round(255 * (1 - press))), width=6 * s)
    p = [(0, 0), (0, 34), (8, 27), (14, 40), (20, 37), (14, 25), (25, 25)]
    d.polygon([((60 + u) * s, (60 + v) * s) for u, v in p], fill=(20, 26, 28, 255))
    d.line([((60 + u) * s, (60 + v) * s) for u, v in (*p, p[0])], fill=(255, 255, 255, 255), width=3 * s, joint="curve")
    a = a.resize((120, 120), Image.LANCZOS)
    im.paste(a, (round(x) - 60, round(y) - 60), a)


def main(stills, phones, out):
    steps = json.loads((stills / "steps.json").read_text())
    load = lru_cache(None)(lambda f: Image.open(f).convert("RGB"))
    empty, mask = backdrop(), rounded(WIN[2:], 18)
    room = empty.copy()
    shadow(room, WIN, 18)
    big, line, huge = font("700Bold", 66), font("500Medium", 34), font("700Bold", 150)
    pin = Image.open(Path(__file__).parent.parent / "web/public/icons/icon-512.png").convert("RGBA").resize((190, 190), Image.LANCZOS)
    pin.putalpha(rounded((190, 190), 42))

    def view(a, b, t):
        """The part of the 1280 x 720 page that shows: from a to b."""
        return between(a, b, ease(t))
    whole = (0, 0, 1280, 720)

    def scene(name, long, title, sub, t):
        mine = [s for s in steps if s["scene"] == name]
        close = {"find": (232, 0, 1048, 589.5), "map": (232, 60, 1048, 589.5), "catalog": (232, 0, 1048, 589.5), "product": (232, 0, 1048, 589.5)}[name]
        ripple = -1.0
        if name == "find":
            i = max(0, min(len(mine) - 1, int((t - .9) / .1) + 1 if t > .9 else 0))
            box, aim = view(whole, close, (t - .3) / 1.6), None
        else:
            # Each press: the arrow travels, presses, and the next still appears.
            each = (long - 1.5) / max(1, len(mine) - 1)
            i = min(len(mine) - 1, int(t / each))
            into = t / each - i
            aim, last = mine[i]["at"], mine[i - 1]["at"] if i else [980, 640]
            if mine[i]["press"]:
                aim = between(last, aim, ease(into / .62))
                ripple = (into - .68) / .32
            box = view(whole, close, (t - .2) / 1.8)
        im = room.copy()
        page = load(stills / mine[i]["file"])
        k = page.width / 1280
        im.paste(page.resize(WIN[2:], Image.LANCZOS, box=(box[0] * k, box[1] * k, (box[0] + box[2]) * k, (box[1] + box[3]) * k)), WIN[:2], mask)
        if aim:
            z = WIN[2] / box[2]
            arrow(im, WIN[0] + (aim[0] - box[0]) * z, WIN[1] + (aim[1] - box[1]) * z, ripple)
        words(im, 86, title, big, (255, 255, 255), ease(t / .4))
        words(im, 156, sub, line, (176, 222, 214), ease((t - .15) / .4))
        return im

    def title(t):
        im = empty.copy()
        up = ease(t / .6)
        p = pin.copy()
        p.putalpha(p.getchannel("A").point(lambda v: round(v * up)))
        im.paste(p, (W // 2 - 95, round(270 + 40 * (1 - up))), p)
        words(im, 590, "lastseen", huge, (255, 255, 255), ease((t - .2) / .5))
        words(im, 740, "Where did I last see it?", font("500Medium", 54), (176, 222, 214), ease((t - .55) / .5))
        return im

    def phone(t):
        im = empty.copy()
        for n, name in enumerate(PHONES):
            seen = ease((t - .15 - n * .22) / .7)
            if not seen:
                continue
            still = load(phones / f"{name}-light.png")
            h, w = 790, round(790 * still.width / still.height)
            x, y = W // 2 - w // 2 + (n - 1) * (w + 90), round(232 + (1 - seen) * 700)
            shadow(im, (x - 12, y - 12, w + 24, h + 24), 52)
            im.paste((16, 20, 22), (x - 12, y - 12), rounded((w + 24, h + 24), 52))
            im.paste(still.resize((w, h), Image.LANCZOS), (x, y), rounded((w, h), 40))
        words(im, 86, "In your pocket, even offline", big, (255, 255, 255), ease(t / .4))
        words(im, 156, "The phone app keeps its own copy and syncs later.", line, (176, 222, 214), ease((t - .15) / .4))
        return im

    def end(t):
        im = empty.copy()
        words(im, 440, "Your things. Your devices.", font("700Bold", 104), (255, 255, 255), ease(t / .5))
        words(im, 580, "Private by design, and yours to run.", font("500Medium", 50), (176, 222, 214), ease((t - .3) / .5))
        words(im, 720, "github.com/John-C7/home-inventory-agent", font("500Medium", 36), (244, 190, 110), ease((t - .6) / .5))
        return im

    parts = [(TITLE, title), *[(s[1], lambda t, s=s: scene(*s, t)) for s in SCENES], (PHONE, phone), (END, end)]
    out.mkdir(parents=True, exist_ok=True)
    mp4, gif, fade = out / "lastseen.mp4", out / "lastseen.gif", 8
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)], stdin=subprocess.PIPE)
    last = None
    for long, draw in parts:
        for n in range(round(long * FPS)):
            im = draw(n / FPS)
            if last and n < fade:
                im = Image.blend(last, im, (n + 1) / (fade + 1))
            ff.stdin.write(im.tobytes())
        last = im
    ff.stdin.close()
    if ff.wait():
        sys.exit("ffmpeg stopped")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-vf",
                    "fps=12,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=160:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
                    str(gif)], check=True)
    for f in (mp4, gif):
        print(f, f"{f.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3] if len(sys.argv) > 3 else "docs/demo"))
