"""Draws the app's icons (spec 054): a pin on dark, as in the manifest. Run it from backend/: uv run python ../scripts/make_icons.py"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "web" / "public" / "icons"
INK, PIN = "#1c1917", "#e08a1a"
S = 4                                                      # drawn four times too big, then shrunk: smooth edges


def draw(size: int, pin: float, corner: float) -> Image.Image:
    """`pin`: its height as a share of the icon. `corner`: the radius, 0 for a full square the phone cuts to shape."""
    n = size * S
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, n - 1, n - 1), radius=n * corner, fill=INK)
    h = n * pin
    r = h * 0.36
    cx, top = n / 2, (n - h) / 2
    cy = top + r
    tip = top + h
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=PIN)
    # the sides leave the circle where a line to the tip just touches it
    far = tip - cy
    ty = cy + r * r / far
    tx = r * (1 - (r / far) ** 2) ** 0.5
    d.polygon([(cx - tx, ty), (cx + tx, ty), (cx, tip)], fill=PIN)
    e = r * 0.42
    d.ellipse((cx - e, cy - e, cx + e, cy + e), fill="#ffffff")
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, pin, corner in (("icon-192", 192, 0.66, 0.21), ("icon-512", 512, 0.66, 0.21),
                                    ("maskable-512", 512, 0.52, 0), ("apple-touch-180", 180, 0.6, 0)):
        img = draw(size, pin, corner)
        (img if corner else img.convert("RGB")).save(OUT / f"{name}.png", optimize=True)
