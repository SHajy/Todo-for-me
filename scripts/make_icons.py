"""Render the PWA icons (192/512, maskable 512) with Pillow. Dev-time only: pip install pillow."""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "static" / "icons"
SS = 4  # supersampling


def render(size: int, maskable: bool) -> Image.Image:
    n = size * SS
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    grad = Image.new("RGBA", (n, n))
    px = grad.load()
    for y in range(n):
        for x in range(n):
            t = (x + y) / (2 * n)
            px[x, y] = (int(99 + (67 - 99) * t), int(102 + (56 - 102) * t), int(241 + (202 - 241) * t), 255)
    mask = Image.new("L", (n, n), 0)
    d = ImageDraw.Draw(mask)
    if maskable:
        d.rectangle([0, 0, n, n], fill=255)
    else:
        d.rounded_rectangle([0, 0, n - 1, n - 1], radius=int(n * 0.22), fill=255)
    img.paste(grad, (0, 0), mask)
    scale = 0.62 if maskable else 1.0  # keep the glyph inside the maskable safe zone
    off = n * (1 - scale) / 2
    pts = [(142 / 512, 262 / 512), (220 / 512, 340 / 512), (370 / 512, 172 / 512)]
    pts = [(off + x * n * scale, off + y * n * scale) for x, y in pts]
    ImageDraw.Draw(img).line(pts, fill="white", width=int(46 / 512 * n * scale), joint="curve")
    r = int(23 / 512 * n * scale)
    for x, y in (pts[0], pts[-1]):
        ImageDraw.Draw(img).ellipse([x - r, y - r, x + r, y + r], fill="white")
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    render(192, False).save(OUT / "icon-192.png")
    render(512, False).save(OUT / "icon-512.png")
    render(512, True).save(OUT / "icon-maskable-512.png")
    render(180, True).save(OUT / "apple-touch-icon.png")
    print("icons written to", OUT)
