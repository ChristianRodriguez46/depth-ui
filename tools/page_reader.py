"""Reads a docs page once for everything the build needs from it: its headings and the names it mentions."""
import re
from html.parser import HTMLParser

NAME = re.compile(r"(?<![\w-])(?:data-dp-[a-z0-9-]+|--dp-[a-z0-9-]+|dp-[a-z0-9-]+|dp:[a-z-]+)(?<!-)")
# How strongly a mention says "this page explains the name"
EXAMPLE, TEXT, REFERENCE = 1, 2, 3
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# What is inside one of these belongs to an example, not to the docs
SAMPLE_MARKS = ("data-doc-preview", "data-dp-region")
SAMPLE_TAGS = ("pre", "script")


class PageReader(HTMLParser):
    """What is inside <main> of a docs page.

    headings is the h2 and h3 as (level, id, text), for the On this page list and
    the search. Those of an example are left out, and a heading without an id gets
    the id of the one before it, so a search result still lands in the right section.
    mentions is {name: [strength, anchor, count]}: each name with its strongest
    mention and the section of that one.
    """

    def __init__(self, text):
        super().__init__()
        self.headings = []
        self.mentions = {}
        self.open = []  # (tag, whether it starts or sits in an example)
        self.anchor = ""
        self.heading = None  # [level, id, text parts] while inside one
        self.cells = 0  # how many cells the current table row has had
        self.feed(text)

    def is_inside(self, *tags):
        return any(tag in tags for tag, _ in self.open)

    def is_in_sample(self):
        return bool(self.open) and self.open[-1][1]

    def note(self, text, strength):
        for name in NAME.findall(text):
            entry = self.mentions.setdefault(name, [0, "", 0])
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
        if tag not in VOID:
            is_sample = self.is_in_sample() or tag in SAMPLE_TAGS or any(mark in attrs for mark in SAMPLE_MARKS)
            self.open.append((tag, is_sample))
        if not inside_main:
            return
        if tag in ("h2", "h3") and not self.is_in_sample():
            self.anchor = attrs.get("id") or self.anchor
            self.heading = [int(tag[1]), self.anchor, []]
        self.note(" ".join([*attrs, attrs.get("class") or "", attrs.get("style") or ""]), EXAMPLE)

    def handle_endtag(self, tag):
        if self.heading and tag == f"h{self.heading[0]}":
            level, anchor, parts = self.heading
            self.headings.append((level, anchor, " ".join("".join(parts).split())))
            self.heading = None
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] == tag:
                del self.open[i:]
                return

    def handle_data(self, data):
        if self.heading:
            self.heading[2].append(data)
        if not self.is_inside("main"):
            return
        if self.is_in_sample():
            strength = EXAMPLE
        elif self.heading or (self.cells == 1 and self.is_inside("th", "td") and not self.is_inside("thead")):
            strength = REFERENCE
        else:
            strength = TEXT
        self.note(data, strength)
