"""Writes docs/javascript.html: every public export of src/js/depth-ui.js, from its
JSDoc, and every event in src/js/events.d.ts.

The page around the lists is tools/javascript.html, which holds the introduction.
Everything from the source is escaped, so it shows as text. A public export with
no description stops the build.
"""
import html
import re

from names import NAME, place_names

ENTRY = "depth-ui.js"
# A JSDoc block right before a declaration; it can't run past the end of another block
BLOCK = r"/\*\*((?:(?!\*/).)*)\*/\s*"
# An event no docs page mentions is explained on the page given here
EVENT_PAGES = {"dp:settings": "panel.html"}


class ReferenceSourceError(Exception):
    """The source has something the reference can't show. The message says what to change."""


def list_exports(source, file, prefix=""):
    """The public names a module gives out, as (name shown, file it is declared in, name there), in source order."""
    found = []
    for line in re.findall(r"^export\b.*", source(file), re.M):
        if match := re.match(r"export \* as (\w+) from '\./([\w/-]+\.js)'", line):
            found += list_exports(source, match[2], f"{prefix}{match[1]}.")
        elif match := re.match(r"export \{([^}]*)\} from '\./([\w/-]+\.js)'", line):
            found += [(prefix + name.strip(), match[2], name.strip()) for name in match[1].split(",")]
        elif match := re.match(r"export (?:async )?(?:function|const) (\w+)", line):
            found.append((prefix + match[1], file, match[1]))
        else:
            raise ReferenceSourceError(f"src/js/{file}: the JavaScript reference can't read this export: {line}")
    return found


def split_type(text):
    """Splits "{type} rest" into the type and the rest; braces inside the type are counted."""
    if not text.startswith("{"):
        return "", text
    depth = 0
    for i, char in enumerate(text):
        depth += {"{": 1, "}": -1}.get(char, 0)
        if not depth:
            return re.sub(r"import\('[^']*'\)\.", "", text[1:i]), text[i + 1:].strip()
    return "", text


def join_lines(text):
    return " ".join(text.split())


def read_block(block):
    """One JSDoc block as its description and a list of (tag, text)."""
    parts = [["", []]]
    for line in (re.sub(r"^\s*\* ?", "", line) for line in block.strip().split("\n")):
        if match := re.match(r"@(\w+) ?(.*)", line):
            parts.append([match[1], [match[2]]])
        else:
            parts[-1][1].append(line)
    description, *tags = [(tag, "\n".join(lines).strip()) for tag, lines in parts]
    return description[1], tags


def read_argument(text):
    """A @param or @property as {name, type, optional, about}."""
    kind, rest = split_type(text)
    name, about = re.match(r"(\[[^\]]*\]|[\w.]+)\s*(?:- )?(.*)", rest, re.S).groups()
    return {"name": name.strip("[]").split("=")[0], "type": kind, "optional": name.startswith("["), "about": join_lines(about)}


def read_typedefs(sources):
    """The object types declared with @typedef, as {name: [its properties]}."""
    typedefs = {}
    for text in sources:
        for block in re.findall(BLOCK, text, re.S):
            tags = read_block(block)[1]
            names = [split_type(value)[1].split()[0] for tag, value in tags if tag == "typedef"]
            properties = [read_argument(value) for tag, value in tags if tag == "property"]
            if names and properties:
                typedefs[names[0]] = properties
    return typedefs


def list_properties(argument, typedefs):
    """The rows under an options object: what its @typedef says it takes."""
    return [{**part, "name": f"{argument['name']}.{part['name']}"}
            for word in re.findall(r"\w+", argument["type"]) for part in typedefs.get(word, [])]


def add_tag(entry, tag, value, typedefs):
    """Puts what one JSDoc tag says into the entry. Tags the page doesn't show are passed over."""
    if tag == "param":
        argument = read_argument(value)
        entry["arguments"] += [argument, *list_properties(argument, typedefs)]
    elif tag == "returns":
        kind, about = split_type(value)
        entry["type"] = "" if kind == "void" else kind
        entry["returns"] = "Nothing." if kind == "void" else join_lines(about)
    elif tag == "throws":
        entry["throws"].append(split_type(value))
    elif tag == "type":
        entry["type"] = split_type(value)[0]
    elif tag == "example":
        entry["examples"].append(value)


def read_export(source, shown, file, name, typedefs):
    """Everything the page says about one export."""
    match = re.search(BLOCK + rf"export (?:async )?(function|const) {name}\b", source(file), re.S)
    description, tags = read_block(match[1]) if match else ("", [])
    if not description:
        raise ReferenceSourceError(f"src/js/{file}: {name} is exported by {ENTRY} and has no description. Add a /** comment */ above it.")
    entry = {"name": shown, "description": description, "arguments": [], "returns": "Nothing.", "type": "", "throws": [], "examples": [],
             # An arrow function is declared as a const, so its tags tell
             "is_function": match[2] == "function" or any(tag in ("param", "returns") for tag, _ in tags)}
    for tag, value in tags:
        add_tag(entry, tag, value, typedefs)
    return entry


def read_events(text):
    """The events of events.d.ts, as {name, on, about}."""
    events = []
    for interface, members in re.findall(r"interface (\w+) \{(.*?)\n    \}", text, re.S):
        on = "an element" if interface == "GlobalEventHandlersEventMap" else "document"
        for about, name in re.findall(BLOCK + r"'(dp:[\w-]+)'", members, re.S):
            events.append({"name": name, "on": on, "about": join_lines(read_block(about)[0])})
    listed = set(re.findall(r"'(dp:[\w-]+)': ", text))
    if missing := listed - {event["name"] for event in events if event["about"]}:
        raise ReferenceSourceError(f"src/js/events.d.ts: give each event a /** description */: {sorted(missing)}")
    return events


def render_text(text):
    """Source text as HTML: escaped, with the library's own names set as code."""
    pieces = re.split(rf"(\bdp\.[\w.]+\w(?:\([^()]*\))?|\b[a-z]\w*\(\)|{NAME.pattern})", text)
    # The split puts what matched at the odd places
    return "".join(f"<code>{html.escape(piece)}</code>" if i % 2 else html.escape(piece) for i, piece in enumerate(pieces))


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
            f'<pre tabindex="0" role="region" aria-label="{html.escape(label)}" data-doc-code><code>{html.escape(code)}</code></pre></div>')


def make_anchor(name):
    return re.sub(r"[^\w]+", "-", name)


def render_argument(argument):
    # A long name such as options.isEmpty may wrap after its dot, not inside a word
    name = html.escape(argument["name"]).replace(".", ".<wbr>")
    optional = ", optional" if argument["optional"] else ""
    return (f'<tr><th scope="row"><code>{name}</code></th>'
            f'<td data-label="Type"><code>{html.escape(argument["type"])}</code>{optional}</td>'
            f'<td data-label="What it is">{render_text(argument["about"])}</td></tr>')


def render_arguments(name, arguments):
    if not arguments:
        return ""
    return (f'<div class="doc-slots"><table class="dp-table"><caption class="dp-hidden">Arguments of dp.{html.escape(name)}</caption>'
            f'<thead><tr><th scope="col">Argument</th><th scope="col">Type</th><th scope="col">What it is</th></tr></thead>'
            f'<tbody>{"".join(map(render_argument, arguments))}</tbody></table></div>')


def render_fact(label, kind, about=""):
    """A line such as "Returns: boolean" with its explanation."""
    code = f"<code>{html.escape(kind)}</code> " if kind else ""
    return f'<p class="doc-prose"><strong>{label}:</strong> {code}{render_text(about)}</p>'


def render_export(entry):
    name, heading = entry["name"], make_anchor(entry["name"])
    result = render_fact("Returns", entry["type"], entry["returns"]) if entry["is_function"] else render_fact("Value", entry["type"])
    throws = "".join(render_fact("Throws", kind, join_lines(about)) for kind, about in entry["throws"])
    example = render_code_block("\n".join(entry["examples"]), f"Example of dp.{name}") if entry["examples"] else ""
    return (f'<section class="doc-api" aria-labelledby="{heading}">'
            f'<h3 id="{heading}">dp.{html.escape(name)}{"()" if entry["is_function"] else ""}</h3>'
            f'<p class="doc-api-signature"><code>{html.escape(render_signature(entry))}</code></p>'
            f'{render_description(entry["description"])}{render_arguments(name, entry["arguments"])}{result}{throws}{example}</section>')


def render_group(group, entries):
    """One h2 with its index and exports: the plain names, or a namespace such as dp.settings."""
    title = f"dp.{group}" if group else "Functions and values"
    links = "".join(f'<li><a href="#{make_anchor(e["name"])}"><code>dp.{html.escape(e["name"])}</code></a></li>' for e in entries)
    return (f'<h2 id="{make_anchor(group or "exports")}">{html.escape(title)}</h2><ul class="doc-api-index">{links}</ul>'
            + "".join(map(render_export, entries)))


def render_exports(entries):
    groups = {}
    # start and refresh are what every page needs, so they lead
    for entry in sorted(entries, key=lambda entry: entry["name"] not in ("start", "refresh")):
        groups.setdefault(entry["name"].rpartition(".")[0], []).append(entry)
    # The plain names come before the namespaces
    return "".join(render_group(*item) for item in sorted(groups.items(), key=lambda item: bool(item[0])))


def render_events(events, titles, pages):
    places = place_names([event["name"] for event in events], pages)
    out = '<h2 id="events">Events</h2>'
    for event in events:
        name, heading = event["name"], f"event-{make_anchor(event['name'])}"
        address = places.get(name) or EVENT_PAGES.get(name)
        if not address:
            raise ReferenceSourceError(f"the event {name} is on no docs page: mention it where its part is explained, or add it to EVENT_PAGES in tools/reference.py")
        out += (f'<section class="doc-api" aria-labelledby="{heading}"><h3 id="{heading}">{html.escape(name)}</h3>'
                f'<p class="doc-prose">{render_text(event["about"])}</p>'
                f'<p class="doc-prose"><strong>Sent on</strong> {render_text(event["on"])}. <strong>Part:</strong> '
                f'<a href="{html.escape(address)}">{html.escape(titles[address.split("#")[0]])}</a></p></section>')
    return out


def make_reference(source, template, titles, pages):
    """The reference page as HTML, before the build adds the docs shell.

    source(file) reads a file of src/js, template is tools/javascript.html, and
    titles and pages are each docs page's title and HTML, to link each event to
    its part.
    """
    exports = list_exports(source, ENTRY)
    typedefs = read_typedefs(source(file) for file in dict.fromkeys(file for _, file, _ in exports))
    body = (render_exports([read_export(source, *export, typedefs) for export in exports])
            + render_events(read_events(source("events.d.ts")), titles, pages))
    page, found = re.subn(r"<!-- reference -->", lambda _: body, template)
    if found != 1:
        raise ReferenceSourceError("tools/javascript.html needs one <!-- reference --> where the lists go")
    return page
