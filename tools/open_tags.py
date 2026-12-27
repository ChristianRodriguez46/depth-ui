"""The base of the build's HTML readers: it keeps the tags that are open around the text."""
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class OpenTags(HTMLParser):
    """An HTMLParser whose self.open lists the open tags as (tag, whatever the reader keeps for it)."""

    def __init__(self):
        super().__init__()
        self.open = []

    def open_tag(self, tag, kept):
        if tag not in VOID:
            self.open.append((tag, kept))

    def handle_endtag(self, tag):
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] == tag:
                del self.open[i:]
                return
