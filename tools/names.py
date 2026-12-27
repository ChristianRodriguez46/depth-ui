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

PREFIX = re.compile(r"^(?:data-dp-|--dp-|dp-|dp:)")
SHARED_PAGE = "themes.html"
# A name no page mentions yet, and with no page of its own, opens the page of its topic: the first word of the name
TOPIC_PAGES = {
    "bend": "themes.html",
    "contrast": "panel.html",
    "glass": "themes.html",
    "links": "panel.html",
    "reset": "form.html",
    "section": "layout.html",
    "shadow": "themes.html",
    "shape": "loading.html",
    "spacing": "panel.html",
    "step": "themes.html",
    "text": "panel.html",
    "tilt": "card.html",
}


def part_of(name):
    """The first word of a name: tile for dp-tile--wide."""
    return PREFIX.sub("", name).split("-")[0]


def is_own_page(name, file):
    """Whether the page is the one for the part the name belongs to: tiles.html for dp-tile--wide."""
    part = part_of(name)
    stem = file.removesuffix(".html")
    return stem in (part, f"{part}s") or part == f"{stem}s" or (part == "nav" and stem == "navigation")


def find_fallback_page(name, files):
    """Where a name no page mentions leads: the page of its part or topic, or else the overview."""
    if own := next((file for file in files if is_own_page(name, file)), None):
        return own
    page = TOPIC_PAGES.get(part_of(name), "index.html")
    if page not in files:
        raise ValueError(f"tools/names.py sends {name} to {page}, which docs/pages.json doesn't list")
    return page


def place_names(names, pages):
    """Where each name is explained.

    pages is {file: PageReader} in the order of the nav. Returns {name: address}
    for the names some page mentions; the rest are left out.
    """
    order = list(pages)
    places = {}
    for name in names:
        candidates = [file for file in order if name in pages[file].mentions]
        if not candidates:
            continue
        best = max(candidates, key=lambda file: (
            pages[file].mentions[name][0], is_own_page(name, file), file == SHARED_PAGE, pages[file].mentions[name][2], -order.index(file)))
        anchor = pages[best].mentions[name][1]
        places[name] = f"{best}#{anchor}" if anchor else best
    return places
