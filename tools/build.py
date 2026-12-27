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
It writes docs/javascript.html from the comments in src/js, and the search
index with every public name and the page that explains it.
"""
import html
import json
import re
import shutil
import sys
from pathlib import Path

from names import own_page, place_names
from open_tags import VOID, OpenTags
from reference import ReferenceSourceError, make_reference

ROOT = Path(__file__).resolve().parent.parent
SRC, DIST = ROOT / "src", ROOT / "dist"
VERSION = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
RELEASE = ".".join(VERSION.split(".")[:2])  # 0.3.0 -> 0.3, as in CDN links like @0.3

# Order matters: themes set the colors, base and the components use them.
# Every file in src/css/themes/ is a theme.
THEME_FILES = [f"themes/{p.name}" for p in sorted((SRC / "css" / "themes").glob("*.css"))]
TOKENS = ["tokens.css", *THEME_FILES]
COMPONENTS = ["button", "card", "tiles", "list", "nav", "hero", "form", "panel", "skeleton", "breadcrumb", "badge", "spinner", "progress", "fold", "close", "toast", "dialog", "field", "sidebar", "menu"]
# Files in src/css/utilities/: classes you put on a part, so their layer comes last
UTILITIES = ["layout", "depth"]
# The cascade layers, weakest first. Both written style files start with it.
ORDER = "@layer depth.tokens, depth.base, depth.components, depth.rendered, depth.utilities;\n"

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


REPOSITORY = "https://github.com/ChristianRodriguez46/depth-ui"
REFERENCE_PAGE = "javascript.html"  # made from the comments in src/js, not kept by hand


class Headings(OpenTags):
    """Collects a docs page's h2 and h3 as (level, id, text), for the On this page list and the search.

    Headings inside a preview or a loading region belong to the sample, not to
    the docs. A heading without an id gets the id of the one before it, so a
    search result still lands in the right section.
    """

    SAMPLES = ("data-doc-preview", "data-dp-region")

    def __init__(self, text):
        super().__init__()
        self.found = []  # self.open keeps whether each tag starts or sits in sample content
        self.anchor = ""
        self.heading = None  # [level, id, text parts] while inside one
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        attrs = dict(attrs)
        skipped = (self.open and self.open[-1][1]) or any(name in attrs for name in self.SAMPLES)
        self.open_tag(tag, skipped)
        if tag in ("h2", "h3") and not skipped and any(name == "main" for name, _ in self.open):
            self.anchor = attrs.get("id") or self.anchor
            self.heading = [int(tag[1]), self.anchor, []]

    def handle_endtag(self, tag):
        if self.heading and tag == f"h{self.heading[0]}":
            level, anchor, parts = self.heading
            self.found.append((level, anchor, " ".join("".join(parts).split())))
            self.heading = None
        super().handle_endtag(tag)

    def handle_data(self, data):
        if self.heading:
            self.heading[2].append(data)


def write_docs_nav():
    """Writes the shell of each docs page from docs/pages.json: the top bar, the sidebar, the On this page
    lists, the kicker, the Previous/Next links, the overview list on index.html and the search index in docs/search-index.js.

    One list, so the groups and their order are the same on every page. The
    kicker is the page's group, unless the page has a "kicker" of its own. A page
    in docs/ that the list leaves out, a listed page that is gone, or a page
    without one of those places stops the build before any page is written.
    A page needs no part of the shell of its own: an older top bar is replaced,
    and the lists are added where they belong.
    """
    docs = ROOT / "docs"
    nav = json.loads((docs / "pages.json").read_text(encoding="utf-8"))
    groups = [group for group in nav["groups"] if group["pages"]]
    listed = [page["file"] for group in groups for page in group["pages"]]
    present = sorted({path.name for path in docs.glob("*.html")} | {REFERENCE_PAGE})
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

    playground = next((group for group in groups if group["name"] == "Playground"), None)

    def top_bar(current):
        """The bar across the top. The menu becomes the sheet on phones, so it holds everything but the search."""
        section = "themes.html" if current == "themes.html" else "index.html"
        links = [("index.html", "Docs"), ("../index.html#examples", "Examples")]
        if playground:
            links.append((playground["pages"][0]["file"], "Playground"))
            if any(page["file"] == current for page in playground["pages"]):
                section = playground["pages"][0]["file"]
        links += [("themes.html", "Themes"), ("https://christianrodriguez46.github.io/", "Portfolio")]
        group_names = [group["name"] for group in groups]

        def link(address, title):
            mark = f' aria-current="{"page" if current == address else "true"}"' if address == section else ""
            # The phone sheet lists the page groups below, so docs.css leaves out a top link with a group's name
            repeats = " data-doc-repeats" if title in group_names else ""
            return f'                <li{repeats}><a href="{address}"{mark}>{title}</a></li>'

        def switch(setting, label, options):
            choices = "".join(f'<option value="{value}">{text}</option>' for value, text in options)
            return f'                <label><span class="dp-hidden">{label}</span><select data-doc-setting="{setting}">{choices}</select></label>'

        return "\n".join([
            '<header class="dp-nav">',
            '        <a class="dp-nav-brand" href="../index.html">Depth UI</a>',
            '        <button type="button" class="doc-search-open" data-doc-search-open aria-haspopup="dialog" hidden>Search <kbd>Ctrl K</kbd></button>',
            '        <button type="button" class="dp-nav-toggle" popovertarget="doc-menu">Menu</button>',
            '        <nav class="dp-nav-menu" id="doc-menu" popover aria-label="Main">',
            '            <button type="button" class="dp-nav-close" popovertarget="doc-menu" popovertargetaction="hide">Close</button>',
            '            <ul class="dp-nav-links">',
            *[link(*entry) for entry in links],
            "            </ul>",
            '            <div class="doc-switches" data-doc-switches hidden>',
            switch("version", "Version", [("basic", "Basic"), ("rendered", "Rendered")]),
            switch("look", "Light or dark", [("", "Auto"), ("light", "Light"), ("dark", "Dark")]),
            "            </div>",
            f'            <a class="doc-bar-link" href="{REPOSITORY}/blob/main/CHANGELOG.md">'
            f'<span class="dp-hidden">Changelog, version </span><span data-doc-version>{VERSION}</span></a>',
            f'            <a class="doc-bar-link" href="{REPOSITORY}">Code</a>',
            f'            <div class="doc-menu-pages">{side(current)}</div>',
            "        </nav>",
            "    </header>",
        ])

    def on_this_page(headings, name):
        """One list of the page's h2: inline on narrow screens (doc-toc), a rail on wide ones (doc-rail)."""
        items = "".join(f'<li><a href="#{html.escape(anchor)}">{html.escape(text)}</a></li>' for level, anchor, text in headings if level == 2)
        return (f'<nav class="{name}" aria-labelledby="{name}-title">'
                f'<p class="doc-toc-title" id="{name}-title">On this page</p><ul>{items}</ul></nav>') if items else ""

    def add_lists(text, name, headings):
        """Adds the On this page rail before <main> and the inline list under the page head. A page with no h2 gets neither."""
        # Taken out first, so a second build changes nothing
        text = re.sub(r'\n[ \t]*<nav class="doc-(?:toc|rail)".*?</nav>', "", text)
        if not on_this_page(headings, "doc-toc"):
            return text
        for pattern, content in (
            (r'(?=\n([ \t]*)<main class="doc-main")', on_this_page(headings, "doc-rail")),
            (r'<header class="doc-head">.*?\n([ \t]*)</header>', on_this_page(headings, "doc-toc")),
        ):
            text, found = re.subn(pattern, lambda m: f"{m.group(0)}\n{m.group(1)}{content}", text, count=1, flags=re.S)
            if not found:
                sys.exit(f"docs/{name} has no place for the On this page list: it needs {pattern}")
        return text

    def fill(text, name, start, end, content):
        """Puts content between the start and end patterns, and stops the build if the page lacks them."""
        new, found = re.subn(f"({start}).*?({end})", lambda m: m.group(1) + content + m.group(2), text, count=1, flags=re.S)
        if not found:
            sys.exit(f"docs/{name} has no place for part of the nav: it needs {start} ... {end}")
        return new

    pages = [{"kicker": group["name"], "group": group["name"], **page} for group in groups for page in group["pages"]]
    texts = {page["file"]: (docs / page["file"]).read_text(encoding="utf-8") for page in pages if page["file"] != REFERENCE_PAGE}
    texts[REFERENCE_PAGE] = make_reference_page({page["file"]: page["title"] for page in pages}, texts)
    written = {}
    index = []
    for i, entry in enumerate(pages):
        name = entry["file"]
        text = texts[name]
        text, found = re.subn(r'<header class="dp-nav">.*?</header>', lambda _: top_bar(name), text, count=1, flags=re.S)
        if not found:
            sys.exit(f'docs/{name} has no <header class="dp-nav"> for the top bar')
        # The version and light or dark switches are in the top bar; the bar on the page keeps the example colors
        text = re.sub(r"<fieldset><legend>(?:Version|Light or dark)</legend>.*?</fieldset>", "", text)
        text = fill(text, name, '<nav class="doc-side" aria-label="All pages">', "</nav>", side(name))
        text = fill(text, name, '<p class="doc-head-kicker">', "</p>", html.escape(entry["kicker"]))
        pager = pager_link("prev", "Previous", pages[i - 1]) if i else ""
        if i + 1 < len(pages):
            pager += pager_link("next", "Next", pages[i + 1])
        text = fill(text, name, '<nav class="doc-pager" aria-label="Previous and next page">', "</nav>", pager)
        if name == "index.html":
            text = fill(text, name, "<!-- overview:begin -->", "<!-- overview:end -->", overview)
        headings = Headings(text).found
        text = add_lists(text, name, headings)
        written[name] = text
        index.append({
            "file": name,
            "title": entry["title"],
            "group": entry["group"],
            "headings": [[anchor, heading] for _, anchor, heading in headings],
        })
    for name, text in written.items():
        update(docs / name, text)
    write_search_index(docs, index, find_names(written))


def make_reference_page(titles, pages):
    """The JavaScript reference without its docs shell. titles and pages are those of the other docs pages."""
    template = (ROOT / "tools" / REFERENCE_PAGE).read_text(encoding="utf-8").replace("{release}", RELEASE)
    try:
        return make_reference(lambda file: (SRC / "js" / file).read_text(encoding="utf-8"), template, titles, pages)
    except ReferenceSourceError as error:
        sys.exit(str(error))


def find_names(pages):
    """Every public name of editor-help.json as [name, description, address], for the search.

    A name no page mentions is warned about, and leads to its part's page or the overview.
    """
    help_ = json.loads((SRC / "editor-help.json").read_text(encoding="utf-8"))
    described = {**help_["classes"], **{name: entry["description"] for name, entry in help_["attributes"].items()}, **help_["tokens"]}
    internal = {name for names in help_["internal"].values() for name in names}
    public = {name: text for name, text in described.items() if name not in internal}
    places = place_names(public, pages)
    if unplaced := [name for name in public if name not in places]:
        print(f"warning: no docs page mentions {', '.join(unplaced)}")
    return [[name, text, places.get(name) or own_page(name, pages)] for name, text in public.items()]


def write_search_index(docs, pages, names):
    """Writes docs/search-index.js, one page or name to a line, which docs.js searches. The text is data, never markup."""
    def data(entries):
        lines = ",\n".join(json.dumps(entry, ensure_ascii=False) for entry in entries)
        literal = lines.replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${")
        return f"JSON.parse(`[\n{literal}\n]`)"

    update(docs / "search-index.js",
           "/* Every docs page, its headings and every public name, for the search. Written by tools/build.py; do not edit. */\n"
           f"export default {data(pages)};\n"
           f"export const names = {data(names)};\n")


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
