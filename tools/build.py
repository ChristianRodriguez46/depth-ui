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
# Files in src/css/utilities/: classes you put on a part, so their layer comes last
UTILITIES = ["layout"]
# The cascade layers, weakest first. Both written style files start with it.
ORDER = "@layer depth.tokens, depth.base, depth.components, depth.rendered, depth.utilities;\n"
COMPONENTS = ["button", "card", "list", "nav", "hero", "form", "panel", "skeleton", "breadcrumb", "badge", "spinner", "progress", "fold", "close", "toast", "dialog"]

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
    """Writes each docs page's sidebar, kicker and Previous/Next links, and the overview list on index.html, from docs/pages.json.

    One list, so the groups and their order are the same on every page. The
    kicker is the page's group, unless the page has a "kicker" of its own. A page
    in docs/ that the list leaves out, a listed page that is gone, or a page
    without one of those places stops the build before any page is written.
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
    def pager_link(side_name, label, page):
        return f'<a class="doc-pager-{side_name}" href="{page["file"]}"><span>{label}</span> {html.escape(page["title"])}</a>'

    def fill(text, name, start, end, content):
        """Puts content between the start and end patterns, and stops the build if the page lacks them."""
        new, found = re.subn(f"({start}).*?({end})", lambda m: m.group(1) + content + m.group(2), text, count=1, flags=re.S)
        if not found:
            sys.exit(f"docs/{name} has no place for part of the nav: it needs {start} ... {end}")
        return new

    pages = [{"kicker": group["name"], **page} for group in groups for page in group["pages"]]
    written = {}
    for i, entry in enumerate(pages):
        name = entry["file"]
        text = (docs / name).read_text(encoding="utf-8")
        text = fill(text, name, '<div class="doc-menu-pages">', "</div>", side(name))
        text = fill(text, name, '<nav class="doc-side" aria-label="All pages">', "</nav>", side(name))
        text = fill(text, name, '<p class="doc-head-kicker">', "</p>", html.escape(entry["kicker"]))
        pager = pager_link("prev", "Previous", pages[i - 1]) if i else ""
        if i + 1 < len(pages):
            pager += pager_link("next", "Next", pages[i + 1])
        text = fill(text, name, '<nav class="doc-pager" aria-label="Previous and next page">', "</nav>", pager)
        if name == "index.html":
            text = fill(text, name, "<!-- overview:begin -->", "<!-- overview:end -->", overview)
        written[name] = text
    for name, text in written.items():
        update(docs / name, text)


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

    write_docs_nav()  # first: a mistake in the nav stops the build while dist/ is still whole
    shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir()
    stamp_versions()

    head = f"/* Depth UI {VERSION}, MIT license. Made by tools/build.py; edit src/ instead. */\n"
    write("depth-ui.css", "\n\n".join([
        head + ORDER + read("fonts.css"),
        layer("tokens", TOKENS),
        layer("base", ["base.css"]),
        layer("components", [f"components/{c}.css" for c in COMPONENTS]),
        layer("utilities", [f"utilities/{u}.css" for u in UTILITIES]),
    ]))
    write("depth-ui-rendered.css", head + ORDER + layer("rendered", ["rendered.css"]))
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
