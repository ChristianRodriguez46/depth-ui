"""Packs rendered frames into the web files.

    uv run --with pillow python render-kit/pack.py out_folder name

Reads what render.py made in out_folder/<look>/.
An object becomes:
       assets/objects/<name>/<look>.webp         the still, 960x960, under 50 KB
       assets/objects/<name>/<look>-sway.webp    one sheet, 7 across by 5 down, 480x480 cells, aim under 350 KB
       The still and frame 18 of the sheet show the same view, so a page can swap one for the other.
A backdrop becomes:
       assets/backdrops/<name>/<look>.webp       1600x1000, under 90 KB
"""
import io
import os
import sys

from PIL import Image

STILL_LIMIT = 50 * 1024
SHEET_LIMIT = 350 * 1024
WIDE_LIMIT = 90 * 1024
COLS, ROWS, CELL, FRAMES = 7, 5, 480, 35

if len(sys.argv) < 3:
    sys.exit("usage: pack.py out_folder name")
src, name = sys.argv[1], sys.argv[2]
here = os.path.dirname(os.path.abspath(__file__))
kind = "backdrops" if os.path.exists(os.path.join(here, "backdrops", name + ".py")) else "objects"
dest = os.path.join(os.path.dirname(here), "assets", kind, name)
os.makedirs(dest, exist_ok=True)


def save_webp(image, path, limit, steps):
    """Try each (quality, scale) step until the file fits. Returns bytes written."""
    for quality, scale in steps:
        img = image
        if scale != 1:
            side = round(image.width * scale)
            img = image.resize((side, round(image.height * scale)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, "WEBP", quality=quality, alpha_quality=quality, method=6)
        size = buf.tell()
        print(f"   try quality {quality} scale {scale}: {size / 1024:.1f} KB")
        if size <= limit:
            break
    with open(path, "wb") as fh:
        fh.write(buf.getvalue())
    return size


def load(look, file):
    return Image.open(os.path.join(src, look, file + ".png"))


looks = sorted(d for d in os.listdir(src) if os.path.isdir(os.path.join(src, d)))
for look in looks:
    print(look)
    still_steps = [(q, 1) for q in (88, 80, 72, 64, 56, 48, 40, 32)]
    if kind == "backdrops":
        size = save_webp(load(look, "still").convert("RGB"), os.path.join(dest, f"{look}.webp"), WIDE_LIMIT, still_steps)
        print(f"   {size / 1024:.1f} KB" + ("   WARNING: over the limit" if size > WIDE_LIMIT else ""))
        continue
    s1 = save_webp(load(look, "still").convert("RGBA"), os.path.join(dest, f"{look}.webp"), STILL_LIMIT, still_steps)

    sheet = Image.new("RGBA", (COLS * CELL, ROWS * CELL), (0, 0, 0, 0))
    for n in range(1, FRAMES + 1):
        cell = load(look, f"frame-{n:02d}").convert("RGBA")
        sheet.paste(cell, (((n - 1) % COLS) * CELL, ((n - 1) // COLS) * CELL))
    sheet_steps = [(q, 1) for q in (80, 70, 60, 50, 42, 34, 28, 22)]
    s2 = save_webp(sheet, os.path.join(dest, f"{look}-sway.webp"), SHEET_LIMIT, sheet_steps)
    print(f"   still {s1 / 1024:.1f} KB, sheet {s2 / 1024:.1f} KB")
    if s1 > STILL_LIMIT or s2 > SHEET_LIMIT:
        print("   WARNING: over the limit")
