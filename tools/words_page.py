"""Writes the two lists on docs/words.html from src/js/words.js: the table of every
word, from its @typedefs, and the English as a setWords() call to copy."""
import html
import re

from jsdoc import ReferenceSourceError, read_typedefs
from reference import render_code, render_code_block, render_text

SOURCE = "words.js"


def find_english(source):
    """The lines inside `const ENGLISH = { ... };`, as they are written."""
    found = re.search(r"^const ENGLISH = \{\n(.*?)\n\};$", source, re.S | re.M)
    if not found:
        raise ReferenceSourceError(f"src/js/{SOURCE}: docs/words.html needs `const ENGLISH = {{ ... }};`")
    return found[1]


def describe_facts(kind):
    """What a function of this type gets, for a reader."""
    if kind == "string":
        return "Text only, no function"
    found = re.search(r"\(\(([^()]*)\) =>", kind)
    return render_code(found[1]) if found and found[1] else "Nothing"


def render_row(name, word):
    return (f'<tr><th scope="row">{render_code(name)}</th><td data-label="What it says">{render_text(word["about"])}</td>'
            f'<td data-label="A function gets">{describe_facts(word["type"])}</td></tr>')


def render_table(source):
    objects, _ = read_typedefs(lambda _: source, [SOURCE])
    words = [(word["name"], word) for word in objects["Words"] if word["name"] != "panel"]
    words += [(f"panel.{word['name']}", word) for word in objects["PanelWords"]]
    rows = "".join(render_row(*word) for word in words)
    return ('<div class="doc-slots doc-words"><table class="dp-table dp-table--stack"><caption class="dp-hidden">Every word</caption><thead><tr>'
            '<th scope="col">Name</th><th scope="col">What it says</th><th scope="col">A function gets</th>'
            f"</tr></thead><tbody>{rows}</tbody></table></div>")


def make_word_lists(source):
    """The table and the code to copy, by the name of their place on the page."""
    return {
        "words-table": render_table(source),
        "words-english": render_code_block(html.unescape(f"dp.setWords({{\n{find_english(source)}\n}});"), "Every word in English, as a setWords() call"),
    }
