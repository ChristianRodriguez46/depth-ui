"""Makes dist/, the folder a website uses, from src/.

    python tools/build.py            needs Python 3.9 or later, nothing else
    python tools/build.py --zip      also makes release/depth-ui-<version>.zip

Joins the style files into two and copies the scripts and fonts as they are.
It also writes the version from package.json into the docs and src/js/version.js.
"""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, DIST = ROOT / "src", ROOT / "dist"
VERSION = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]

# Order matters: themes set the colors, base and the components use them
TOKENS = ["tokens.css", "themes/fig.css", "themes/orchard.css", "themes/harbor.css"]
COMPONENTS = ["button", "card", "list", "nav", "hero", "form", "panel", "skeleton"]


def read(name):
    return (SRC / "css" / name).read_text(encoding="utf-8").strip()


def layer(name, files):
    body = "\n\n".join(read(f) for f in files)
    return f"@layer depth.{name} {{\n{body}\n}}"


def write(name, text):
    (DIST / name).write_text(text + "\n", encoding="utf-8", newline="\n")


shutil.rmtree(DIST, ignore_errors=True)
DIST.mkdir()
# The docs show the version in their footer
for page in (ROOT / "docs").glob("*.html"):
    text = page.read_text(encoding="utf-8")
    new = re.sub(r"(<span data-doc-version>)[^<]*", rf"\g<1>{VERSION}", text)
    if new != text:
        page.write_text(new, encoding="utf-8", newline="\n")

# The scripts tell their version too, as dp.version
script = SRC / "js" / "version.js"
text = script.read_text(encoding="utf-8")
new = re.sub(r"(export const version = ')[^']*", rf"\g<1>{VERSION}", text)
if new != text:
    script.write_text(new, encoding="utf-8", newline="\n")

head = f"/* Depth UI {VERSION}, MIT license. Made by tools/build.py; edit src/ instead. */\n"
order = "@layer depth.tokens, depth.base, depth.components, depth.rendered;\n"
write("depth-ui.css", "\n\n".join([
    head + order + read("fonts.css"),
    layer("tokens", TOKENS),
    layer("base", ["base.css"]),
    layer("components", [f"components/{c}.css" for c in COMPONENTS]),
]))
write("depth-ui-rendered.css", head + order + layer("rendered", ["rendered.css"]))
shutil.copytree(SRC / "js", DIST / "js")
shutil.copytree(SRC / "fonts", DIST / "fonts")
shutil.copy(ROOT / "LICENSE", DIST / "LICENSE")

for file in sorted(DIST.glob("*.css")):
    print(f"{file.name:24} {file.stat().st_size / 1024:6.1f} KB")

if "--zip" in sys.argv:
    target = ROOT / "release" / f"depth-ui-{VERSION}"
    target.parent.mkdir(exist_ok=True)
    print(shutil.make_archive(str(target), "zip", DIST))
