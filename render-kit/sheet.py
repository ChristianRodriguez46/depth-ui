"""Puts the finished pictures of one object or backdrop side by side, to check them by eye.

    uv run --with pillow python render-kit/sheet.py name picture.png

Each object stands on the ground color of its own theme. Light looks are in the top row, dark in the bottom row.
"""
import json
import os
import sys

from PIL import Image

if len(sys.argv) < 3:
    sys.exit("usage: sheet.py name picture.png")
name, out = sys.argv[1], sys.argv[2]
here = os.path.dirname(os.path.abspath(__file__))
assets = os.path.join(os.path.dirname(here), "assets")
folder = next((f for f in (os.path.join(assets, kind, name) for kind in ("objects", "backdrops")) if os.path.isdir(f)), None)
if not folder:
    sys.exit(f"no pictures of {name} yet: run render.py and pack.py first")
with open(os.path.join(here, "themes.json")) as fh:
    themes = json.load(fh)

rows = [[look for look in themes if look.endswith(end)] for end in ("light", "dark")]
first = Image.open(os.path.join(folder, next(iter(themes)) + ".webp"))
width, height = 560, round(560 * first.height / first.width)
sheet = Image.new("RGB", (width * max(map(len, rows)), height * 2))
for y, row in enumerate(rows):
    for x, look in enumerate(row):
        path = os.path.join(folder, look + ".webp")
        if not os.path.exists(path):
            print("missing:", look)
            continue
        ground = Image.new("RGBA", (width, height), themes[look]["ground"])
        ground.alpha_composite(Image.open(path).convert("RGBA").resize((width, height), Image.LANCZOS))
        sheet.paste(ground.convert("RGB"), (x * width, y * height))
sheet.save(out)
print("saved", out)
