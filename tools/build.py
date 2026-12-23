"""Makes dist/, the folder a website uses, from src/.

    python tools/build.py            needs Python 3.9 or later, nothing else
    python tools/build.py --zip      also makes release/depth-ui-<version>.zip

Joins the style files into two and copies the scripts and fonts as they are.
It writes the editor help files from src/editor-help.json. The type files
(dist/js/*.d.ts) are made by npm run build:types, which needs Node.
It also finds the themes in the CSS and writes their names into
src/js/themes.js and src/js/head.js, so adding a theme means only its CSS,
and writes the version from package.json into the docs, the README and
src/js/version.js, so no page shows an old release.
"""
import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, DIST = ROOT / "src", ROOT / "dist"
VERSION = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
RELEASE = ".".join(VERSION.split(".")[:2])  # 0.3.0 -> 0.3, as in CDN links like @0.3

# Order matters: themes set the colors, base and the components use them.
# Every file in src/css/themes/ is a theme.
THEME_FILES = [f"themes/{p.name}" for p in sorted((SRC / "css" / "themes").glob("*.css"))]
TOKENS = ["tokens.css", *THEME_FILES]
COMPONENTS = ["button", "card", "list", "nav", "hero", "form", "panel", "skeleton", "sidebar"]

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


def stamp_versions():
    """Writes the current version wherever the docs and README name one.

    CDN links get it in both forms (@0.3 and @0.3.0), and the docs text gets it
    through <span data-doc-version> (0.3.0) and <span data-doc-release> (0.3).
    """
    pages = [*(ROOT / "docs").glob("*.html"), ROOT / "docs" / "docs.js", ROOT / "README.md"]
    for page in pages:
        text = page.read_text(encoding="utf-8")
        text = re.sub(r"(depth-ui@)\d+\.\d+\.\d+", rf"\g<1>{VERSION}", text)
        text = re.sub(r"(depth-ui@)\d+\.\d+(?![.\d])", rf"\g<1>{RELEASE}", text)
        text = re.sub(r"(<span data-doc-version>)[^<]*", rf"\g<1>{VERSION}", text)
        text = re.sub(r"(<span data-doc-release>)[^<]*", rf"\g<1>{RELEASE}", text)
        text = re.sub(r"(The Depth UI version, such as `')[^']*", rf"\g<1>{VERSION}", text)
        update(page, text)


def write_docs_nav():
    """Writes every docs page's sidebar and the overview list on index.html from docs/pages.json.

    One list, so the groups and their order are the same on every page. A page
    in docs/ that the list leaves out (or a listed page that is gone) stops the
    build, so no page is left where the nav can't reach it.
    """
    docs = ROOT / "docs"
    nav = json.loads((docs / "pages.json").read_text(encoding="utf-8"))
    groups = [group for group in nav["groups"] if group["pages"]]
    listed = [page["file"] for group in groups for page in group["pages"]]
    present = sorted(path.name for path in docs.glob("*.html"))
    orphans = [name for name in present if name not in listed and name not in nav["unlisted"]]
    missing = [name for name in listed if name not in present]
    if orphans or missing:
        sys.exit(f"docs/pages.json: add {orphans} to a group" if orphans else f"docs/pages.json lists pages that don't exist: {missing}")

    current_mark = ' aria-current="page"'

    def side(current):
        return "".join(
            f'<p class="doc-side-group">{html.escape(group["name"])}</p><ul class="doc-pages">'
            + "".join(
                f'<li><a href="{page["file"]}"{current_mark if page["file"] == current else ""}>{html.escape(page["title"])}</a></li>'
                for page in group["pages"]
            )
            + "</ul>"
            for group in groups
        )

    overview = "".join(
        f'<h3 class="doc-group-title">{html.escape(group["name"])}</h3><ul class="dp-list dp-list--columns">'
        + "".join(
            f'<li class="dp-list-item"><h4 class="dp-list-title"><a href="{page["file"]}">{html.escape(page["title"])}</a></h4>'
            f'<p class="dp-list-text">{html.escape(page["about"])}</p></li>'
            for page in group["pages"]
        )
        + "</ul>"
        for group in groups[1:]  # the Start pages are the page you are on and its neighbors
    )
    for name in listed:
        page = docs / name
        text = page.read_text(encoding="utf-8")
        text = re.sub(r'(<div class="doc-menu-pages">).*?(</div>)', lambda m: m.group(1) + side(name) + m.group(2), text, count=1, flags=re.S)
        text = re.sub(r'(<nav class="doc-side" aria-label="All pages">).*?(</nav>)', lambda m: m.group(1) + side(name) + m.group(2), text, count=1, flags=re.S)
        if name == "index.html":
            text = re.sub(r'(<h2 id="components">[^<]*</h2>).*?(<h2 id="support">)', lambda m: m.group(1) + overview + m.group(2), text, count=1, flags=re.S)
        update(page, text)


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
    text = re.sub(r"(export const version = ')[^']*", rf"\g<1>{VERSION}", script.read_text(encoding="utf-8"))
    update(script, re.sub(r"(such as ')[^']*", rf"\g<1>{VERSION}", text))

    shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir()
    write_docs_nav()
    stamp_versions()

    head = f"/* Depth UI {VERSION}, MIT license. Made by tools/build.py; edit src/ instead. */\n"
    order = "@layer depth.tokens, depth.base, depth.components, depth.rendered;\n"
    write("depth-ui.css", "\n\n".join([
        head + order + read("fonts.css"),
        layer("tokens", TOKENS),
        layer("base", ["base.css"]),
        layer("components", [f"components/{c}.css" for c in COMPONENTS]),
    ]))
    write("depth-ui-rendered.css", head + order + layer("rendered", ["rendered.css"]))
    # TypeScript wants a type file for import 'depth-ui/css'; a stylesheet exports nothing
    write("css.d.ts", "/* Lets TypeScript accept import 'depth-ui/css' and 'depth-ui/rendered.css'. */\nexport {};\n")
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
