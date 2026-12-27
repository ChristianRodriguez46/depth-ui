"""Finds which docs page and section explains each public name, for the search and the JavaScript reference.

A name is a class, a data-dp-* attribute, a --dp-* setting or a dp:* event.
When several pages mention one, the first of these that tells them apart wins:

1. how the page mentions it: a reference table row or a heading, before the
   text, before example markup;
2. the part's own page: card.html for dp-card--side and --dp-card-side-width;
3. the Themes page, where the settings every part shares are explained;
4. the number of mentions, then the order of the pages in docs/pages.json.

The link goes to the closest heading above the strongest mention on that page.
"""
import re

from open_tags import OpenTags

NAME = re.compile(r"(?<![\w-])(?:data-dp-[a-z0-9-]+|--dp-[a-z0-9-]+|dp-[a-z0-9-]+|dp:[a-z-]+)(?<!-)")
PREFIX = re.compile(r"^(?:data-dp-|--dp-|dp-|dp:)")
# How strongly a mention says "this page explains the name"
EXAMPLE, TEXT, REFERENCE = 1, 2, 3
SHARED_PAGE = "themes.html"


class Mentions(OpenTags):
    """The names a docs page mentions inside <main>, each with its strongest mention and the section of that one."""

    def __init__(self, text):
        super().__init__()
        self.found = {}  # name: [strength, anchor, count]
        self.anchor = ""
        self.cells = 0  # how many cells the current table row has had
        self.feed(text)

    def is_inside(self, *tags):
        return any(tag in tags for tag, _ in self.open)

    def is_in_sample(self):
        return any("data-doc-preview" in attrs or "data-dp-region" in attrs or tag in ("pre", "script") for tag, attrs in self.open)

    def note(self, text, strength):
        for name in NAME.findall(text):
            entry = self.found.setdefault(name, [0, "", 0])
            entry[2] += 1
            if strength > entry[0]:
                entry[:2] = strength, self.anchor

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        inside_main = self.is_inside("main")
        if tag == "tr":
            self.cells = 0
        elif tag in ("th", "td"):
            self.cells += 1
        if tag in ("h2", "h3") and inside_main and not self.is_in_sample():
            self.anchor = attrs.get("id") or self.anchor
        self.open_tag(tag, attrs)  # self.open keeps each tag's attributes
        if inside_main:
            self.note(" ".join([*attrs, attrs.get("class") or "", attrs.get("style") or ""]), EXAMPLE)

    def handle_data(self, data):
        if not self.is_inside("main"):
            return
        if self.is_in_sample():
            strength = EXAMPLE
        elif self.is_inside("h2", "h3") or (self.cells == 1 and self.is_inside("th", "td") and not self.is_inside("thead")):
            strength = REFERENCE
        else:
            strength = TEXT
        self.note(data, strength)


def is_own_page(name, file):
    """Whether the page is the one for the part the name belongs to: tiles.html for dp-tile--wide."""
    part = PREFIX.sub("", name).split("-")[0]
    stem = file.removesuffix(".html")
    return stem in (part, f"{part}s") or part == f"{stem}s" or (part == "nav" and stem == "navigation")


def own_page(name, files):
    """The page of the name's part, or the overview: where a name no page mentions leads."""
    return next((file for file in files if is_own_page(name, file)), "index.html")


def place_names(names, pages):
    """Where each name is explained.

    pages is {file: HTML} in the order of the nav. Returns {name: address} for
    the names some page mentions; the rest are left out.
    """
    mentions = {file: Mentions(text).found for file, text in pages.items()}
    order = list(pages)
    places = {}
    for name in names:
        candidates = [file for file in order if name in mentions[file]]
        if candidates:
            best = max(candidates, key=lambda file: (
                mentions[file][name][0], is_own_page(name, file), file == SHARED_PAGE, mentions[file][name][2], -order.index(file)))
            anchor = mentions[best][name][1]
            places[name] = f"{best}#{anchor}" if anchor else best
    return places
