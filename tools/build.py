"""Makes dist/, the folder a website uses, from src/.

    python tools/build.py            needs Python 3.9 or later, nothing else
    python tools/build.py --zip      also makes release/depth-ui-<version>.zip

Joins the style files into two and copies the scripts and fonts as they are.
It writes the editor help files from src/editor-help.json. The type files
(dist/js/*.d.ts) are made by npm run build:types, which needs Node.
It also finds the themes in the CSS and writes their names into
src/js/themes.js and src/js/head.js, so adding a theme means only its CSS,
and writes the version from package.json into the docs and src/js/version.js.
"""
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, DIST = ROOT / "src", ROOT / "dist"
VERSION = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]

# Order matters: themes set the colors, base and the components use them.
# Every file in src/css/themes/ is a theme.
THEME_FILES = [f"themes/{p.name}" for p in sorted((SRC / "css" / "themes").glob("*.css"))]
TOKENS = ["tokens.css", *THEME_FILES]
COMPONENTS = ["button", "card", "list", "nav", "hero", "form", "panel", "skeleton"]

# A theme name goes into scripts and picture addresses, so it must be plain
THEME_NAME = re.compile(r"[a-z][a-z0-9-]{0,31}")
# [data-dp-theme="fig"], with ' or no quotes too. The value is taken whole, so odd names are caught.
THEME_SELECTOR = re.compile(r"""\[\s*data-dp-theme\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s\]]*))\s*(?:[is]\s*)?\]""")
COMMENT = re.compile(r"/\*.*?\*/", re.S)


def find_themes(css):
    """The theme names in some CSS, in order and once each. Raises ValueError for a name that isn't plain."""
    names = []
    for match in THEME_SELECTOR.finditer(COMMENT.sub("", css)):
        name = next(group for group in match.groups() if group is not None)
        if not THEME_NAME.fullmatch(name):
            raise ValueError(f"the theme name {name[:40]!r} isn't plain: use a-z, 0-9 and hyphens, up to 32, starting with a letter")
        if name not in names:
            names.append(name)
    return names


def read(name):
    return (SRC / "css" / name).read_text(encoding="utf-8").strip()


def layer(name, files):
    body = "\n\n".join(read(f) for f in files)
    return f"@layer depth.{name} {{\n{body}\n}}"


def write(name, text):
    (DIST / name).write_text(text + "\n", encoding="utf-8", newline="\n")


def update(path, text):
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8", newline="\n")


def write_themes(themes):
    listed = ", ".join(f"'{name}'" for name in themes)
    update(SRC / "js" / "themes.js", f"""/* Made by tools/build.py from the themes in src/css. To add a theme, add its
   CSS file to src/css/themes/ and run the build: this list follows. */

/**
 * The names of the themes in Depth UI's CSS, in the order the panel offers them.
 * @example THEMES.includes('orchard') // true
 * @type {{string[]}}
 */
export const THEMES = [{listed}];
""")
    head = SRC / "js" / "head.js"
    text = head.read_text(encoding="utf-8")
    new, found = re.subn(r"(var themes = )\[[^\]]*\];", rf"\g<1>[{listed}];", text)
    if found != 1:
        sys.exit("src/js/head.js has no line 'var themes = [...];' for the theme list")
    update(head, new)


def write_editor_data(version):
    """Writes the files that give editors hover help and autocomplete, from src/editor-help.json."""
    help_ = json.loads((SRC / "editor-help.json").read_text(encoding="utf-8"))
    classes, attributes, tokens = help_["classes"], help_["attributes"], help_["tokens"]

    def with_values(entry):
        values = entry.get("values", {})
        return entry["description"] + (" Values: " + ", ".join(values) + "." if values else "")

    def dump(name, data):
        write(name, json.dumps(data, indent=2, ensure_ascii=False))

    dump("depth-ui.web-types.json", {
        "$schema": "https://json.schemastore.org/web-types",
        "name": "depth-ui",
        "version": version,
        "description-markup": "markdown",
        "contributions": {
            "html": {"attributes": [
                {"name": name, "description": with_values(entry), "value": {"kind": "plain", "type": "string"}}
                for name, entry in attributes.items()]},
            "css": {
                "classes": [{"name": name, "description": text} for name, text in classes.items()],
                "properties": [{"name": name, "description": text} for name, text in tokens.items()],
            },
        },
    })
    dump("vscode.html-data.json", {
        "version": 1.1,
        "globalAttributes": [
            {"name": "class", "description": "Depth UI classes start with dp-.",
             "values": [{"name": name, "description": text} for name, text in classes.items()]},
            *[{"name": name, "description": entry["description"],
               **({"values": [{"name": value, "description": text} for value, text in entry["values"].items()]} if "values" in entry else {})}
              for name, entry in attributes.items()],
        ],
    })
    dump("vscode.css-data.json", {
        "version": 1.1,
        "properties": [{"name": name, "description": text} for name, text in tokens.items()],
    })


def main():
    try:
        first = ["tokens.css", *THEME_FILES]
        rest = sorted(p.relative_to(SRC / "css").as_posix() for p in (SRC / "css").rglob("*.css"))
        themes = find_themes("\n".join(read(f) for f in first + [f for f in rest if f not in first]))
    except ValueError as error:
        sys.exit(f"src/css: {error}")
    write_themes(themes)
    # The scripts tell their version too, as dp.version
    script = SRC / "js" / "version.js"
    update(script, re.sub(r"(export const version = ')[^']*", rf"\g<1>{VERSION}", script.read_text(encoding="utf-8")))

    shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir()
    # The docs show the version in their footer
    for page in (ROOT / "docs").glob("*.html"):
        text = page.read_text(encoding="utf-8")
        update(page, re.sub(r"(<span data-doc-version>)[^<]*", rf"\g<1>{VERSION}", text))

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
    write_editor_data(VERSION)

    print(f"themes: {', '.join(themes)}")
    for file in sorted(DIST.glob("*.css")):
        print(f"{file.name:24} {file.stat().st_size / 1024:6.1f} KB")

    if "--zip" in sys.argv:
        target = ROOT / "release" / f"depth-ui-{VERSION}"
        target.parent.mkdir(exist_ok=True)
        print(shutil.make_archive(str(target), "zip", DIST))


if __name__ == "__main__":
    main()
