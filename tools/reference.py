"""Writes docs/javascript.html: every public export of src/js/depth-ui.js, from its
JSDoc, the types they name, and every event in src/js/events.d.ts.

The page around the lists is tools/javascript.html, which holds the introduction.
tools/jsdoc.py reads the source. Everything from it is escaped, so it shows as text.
"""
import html
import re

from jsdoc import ENTRY, ReferenceSourceError, join_lines, list_exports, read_events, read_export, read_typedefs
from names import place_names
from page_reader import NAME

# An event no docs page mentions is explained under this group of the reference
EVENT_SECTIONS = {"dp:settings": "settings"}


def render_code(text):
    """Names and code read left to right, also on a right-to-left page."""
    return f'<code dir="ltr">{html.escape(text)}</code>'


def render_name(text):
    """The text of a heading that is a name, kept left to right."""
    return f'<span dir="ltr">{html.escape(text)}</span>'


def render_text(text):
    """Source text as HTML: escaped, with the library's own names set as code."""
    pieces = re.split(rf"(\bdp\.[\w.]+\w(?:\([^()]*\))?|\b[a-z]\w*\(\)|{NAME.pattern})", text)
    # The split puts what matched at the odd places
    return "".join(render_code(piece) if i % 2 else html.escape(piece) for i, piece in enumerate(pieces))


def group_lines(description):
    """A description as ["p" or "ul", lines]: "- " starts a list item, and indented lines continue it."""
    groups = [["", []]]
    for line in description.split("\n"):
        kind, lines = groups[-1]
        if line.startswith("- "):
            if kind != "ul":
                groups.append(["ul", []])
            groups[-1][1].append(line[2:])
        elif kind == "ul" and line.startswith("  "):
            lines[-1] += " " + line.strip()
        elif not line.strip():
            groups.append(["", []])
        elif kind == "p":
            lines.append(line)
        else:
            groups.append(["p", [line]])
    return [group for group in groups if group[0]]


def render_description(description):
    return "".join(
        '<ul class="doc-prose">' + "".join(f"<li>{render_text(line)}</li>" for line in lines) + "</ul>" if kind == "ul"
        else f'<p class="doc-prose">{render_text(" ".join(lines))}</p>'
        for kind, lines in group_lines(description))


def render_signature(entry):
    name = f"dp.{entry['name']}"
    if not entry["is_function"]:
        return name
    arguments = [f"[{a['name']}]" if a["optional"] else a["name"] for a in entry["arguments"] if "." not in a["name"]]
    return f"{name}({', '.join(arguments)})"


def render_code_block(code, label):
    return (f'<div class="doc-code"><div class="doc-code-bar"><span>JavaScript</span>'
            f'<button type="button" class="dp-button dp-button--plain dp-button--small" data-doc-copy hidden>Copy</button></div>'
            f'<pre dir="ltr" tabindex="0" role="region" aria-label="{html.escape(label)}" data-doc-code><code>{html.escape(code)}</code></pre></div>')


def make_anchor(name):
    return re.sub(r"[^\w]+", "-", name)


def render_argument(argument):
    # A long name such as options.isEmpty may wrap after its dot, not inside a word
    name = render_code(argument["name"]).replace(".", ".<wbr>")
    optional = ", optional" if argument["optional"] else ""
    return (f'<tr><th scope="row">{name}</th>'
            f'<td data-label="Type">{render_code(argument["type"])}{optional}</td>'
            f'<td data-label="What it is">{render_text(argument["about"])}</td></tr>')


def render_arguments(name, arguments):
    if not arguments:
        return ""
    return (f'<div class="doc-slots"><table class="dp-table"><caption class="dp-hidden">Arguments of dp.{html.escape(name)}</caption>'
            f'<thead><tr><th scope="col">Argument</th><th scope="col">Type</th><th scope="col">What it is</th></tr></thead>'
            f'<tbody>{"".join(map(render_argument, arguments))}</tbody></table></div>')


def render_fact(label, kind, about=""):
    """A line such as "Returns: boolean" with its explanation."""
    code = f"{render_code(kind)} " if kind else ""
    return f'<p class="doc-prose"><strong>{label}:</strong> {code}{render_text(about)}</p>'


def render_export(entry):
    name, heading = entry["name"], make_anchor(entry["name"])
    result = render_fact("Returns", entry["type"], entry["returns"]) if entry["is_function"] else render_fact("Value", entry["type"])
    throws = "".join(render_fact("Throws", kind, join_lines(about)) for kind, about in entry["throws"])
    example = render_code_block("\n".join(entry["examples"]), f"Example of dp.{name}") if entry["examples"] else ""
    return (f'<section class="doc-api" aria-labelledby="{heading}">'
            f'<h3 id="{heading}">{render_name(f"dp.{name}" + ("()" if entry["is_function"] else ""))}</h3>'
            f'<p class="doc-api-signature">{render_code(render_signature(entry))}</p>'
            f'{render_description(entry["description"])}{render_arguments(name, entry["arguments"])}{result}{throws}{example}</section>')


def render_group(group, entries):
    """One h2 with its index and exports: the plain names, or a namespace such as dp.settings."""
    title = f"dp.{group}" if group else "Functions and values"
    links = "".join(f'<li><a href="#{make_anchor(e["name"])}">{render_code("dp." + e["name"])}</a></li>' for e in entries)
    return (f'<h2 id="{make_anchor(group or "exports")}">{render_name(title) if group else title}</h2><ul class="doc-api-index">{links}</ul>'
            + "".join(map(render_export, entries)))


def group_entries(entries):
    """The exports by namespace, the plain names first, with what every page needs at their head."""
    groups = {}
    for entry in sorted(entries, key=lambda entry: entry["name"] not in ("start", "refresh")):
        groups.setdefault(entry["name"].rpartition(".")[0], []).append(entry)
    return dict(sorted(groups.items(), key=lambda item: bool(item[0])))


def list_used_types(entries, named):
    """The named types the exports show, and those these are made of, by name."""
    texts = [entry["type"] for entry in entries] + [a["type"] for entry in entries for a in entry["arguments"]]
    used = {}
    while texts:
        for word in re.findall(r"\w+", texts.pop()):
            if word in named and word not in used:
                used[word] = named[word]
                texts.append(named[word]["definition"])
    return dict(sorted(used.items()))


def render_type(name, kind):
    # An object's braces say nothing to a reader; its description does
    holds = "" if kind["definition"].startswith("{") else render_fact("Holds", kind["definition"])
    return (f'<section class="doc-api" aria-labelledby="type-{name}"><h3 id="type-{name}">{render_name(name)}</h3>'
            f'{render_description(kind["about"])}{holds}</section>')


def render_types(types):
    if not types:
        return ""
    return '<h2 id="types">Types</h2>' + "".join(render_type(*item) for item in types.items())


def link_event(name, places, titles, groups):
    """The address and the words of the link to where an event's part is explained."""
    if address := places.get(name):
        return address, titles[address.split("#")[0]]
    group = EVENT_SECTIONS.get(name)
    if group not in groups:
        raise ReferenceSourceError(f"the event {name} is on no docs page: mention it where its part is explained, "
                                   "or give it a group of the reference in EVENT_SECTIONS of tools/reference.py")
    return f"#{make_anchor(group)}", f"dp.{group}"


def render_event_row(event):
    name = event["name"]
    detail = render_code(event["detail"]) if event["detail"] else "None"
    return (f'<tr><th scope="row"><a href="#event-{make_anchor(name)}">{render_code(name)}</a></th>'
            f'<td data-label="Sent by">{render_text(event["sent_by"])}</td><td data-label="detail">{detail}</td>'
            f'<td data-label="Can be stopped">{"Yes, with preventDefault()" if event["cancelable"] else "No"}</td></tr>')


def render_event_table(events):
    return ('<div class="doc-slots"><table class="dp-table"><caption class="dp-hidden">All events</caption>'
            '<thead><tr><th scope="col">Event</th><th scope="col">Sent by</th><th scope="col"><code>detail</code></th>'
            f'<th scope="col">Can be stopped</th></tr></thead><tbody>{"".join(map(render_event_row, events))}</tbody></table></div>')


def render_events(events, titles, pages, groups):
    places = place_names([event["name"] for event in events], pages)
    out = '<h2 id="events">Events</h2>' + render_event_table(events)
    for event in events:
        name, heading = event["name"], f"event-{make_anchor(event['name'])}"
        address, words = link_event(name, places, titles, groups)
        out += (f'<section class="doc-api" aria-labelledby="{heading}"><h3 id="{heading}">{render_name(name)}</h3>'
                f'<p class="doc-prose">{render_text(event["about"])}</p>'
                f'<p class="doc-prose"><strong>Sent on</strong> {render_text(event["on"])}. <strong>Part:</strong> '
                f'<a href="{html.escape(address)}">{html.escape(words)}</a></p></section>')
    return out


def make_reference(source, template, titles, pages):
    """The reference page as HTML, before the build adds the docs shell.

    source(file) reads a file of src/js, template is tools/javascript.html, and
    titles and pages are each docs page's title and PageReader, to link each
    event to its part.
    """
    exports = list_exports(source, ENTRY)
    objects, named = read_typedefs(source, dict.fromkeys(file for _, file, _ in exports))
    entries = [read_export(source, *export, objects) for export in exports]
    groups = group_entries(entries)
    body = ("".join(render_group(*item) for item in groups.items())
            + render_types(list_used_types(entries, named))
            + render_events(read_events(source("events.d.ts")), titles, pages, groups))
    page, found = re.subn(r"<!-- reference -->", lambda _: body, template)
    if found != 1:
        raise ReferenceSourceError("tools/javascript.html needs one <!-- reference --> where the lists go")
    return page
