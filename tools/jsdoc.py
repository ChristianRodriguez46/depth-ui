"""Reads what the JavaScript reference shows from src/js: the exports of the entry module,
their JSDoc, the named types and the events. Anything it can't read stops with a
ReferenceSourceError that names the file and says what to write.
"""
import re

ENTRY = "depth-ui.js"
# A JSDoc block right before a declaration; it can't run past the end of another block
BLOCK = r"/\*\*((?:(?!\*/).)*)\*/\s*"
KNOWN_TAGS = ("example", "param", "property", "returns", "sentBy", "stoppable", "template", "throws", "type", "typedef")


class ReferenceSourceError(Exception):
    """The source has something the reference can't show. The message says what to change."""


def list_exports(source, file, prefix=""):
    """The public names a module gives out, as (name shown, file it is declared in, name there), in source order."""
    found = []
    # An export list may run over several lines
    for statement in re.findall(r"^export\b\s*(?:\{[^}]*\})?[^\n]*", source(file), re.M):
        if match := re.match(r"export \* as (\w+) from '\./([\w/-]+\.js)'", statement):
            found += list_exports(source, match[2], f"{prefix}{match[1]}.")
        elif match := re.match(r"export\s*\{([^}]*)\}\s*from\s*'\./([\w/-]+\.js)'", statement):
            for part in filter(None, (part.strip() for part in match[1].split(","))):
                names = re.fullmatch(r"([\w$]+)(?:\s+as\s+([\w$]+))?", part)
                if not names:
                    raise ReferenceSourceError(f"src/js/{file}: write each name of an export list as name or name as other, not {part!r}")
                found.append((prefix + (names[2] or names[1]), match[2], names[1]))
        elif match := re.match(r"export (?:async )?(?:function|const) ([\w$]+)", statement):
            found.append((prefix + match[1], file, match[1]))
        else:
            raise ReferenceSourceError(f"src/js/{file}: the JavaScript reference can't read {statement!r}. "
                                       "Write export function, export const or export { name } from './file.js'.")
    return found


def split_enclosed(text, pair):
    """Splits "{inside} rest" into the two, for the given pair of brackets; pairs inside are counted."""
    opening, closing = pair
    if not text.startswith(opening):
        return "", text
    depth = 0
    for i, char in enumerate(text):
        depth += {opening: 1, closing: -1}.get(char, 0)
        if not depth:
            return text[1:i], text[i + 1:].strip()
    return "", text


def split_type(text):
    """Splits "{type} rest" into the type, without its import('...'), and the rest."""
    kind, rest = split_enclosed(text, "{}")
    return re.sub(r"import\('[^']*'\)\.", "", kind), rest


def join_lines(text):
    return " ".join(text.split())


def read_block(block, file):
    """One JSDoc block as its description and a list of (tag, text)."""
    parts = [["", []]]
    for line in (re.sub(r"^\s*\* ?", "", line) for line in block.strip().split("\n")):
        if match := re.match(r"@(\w+) ?(.*)", line):
            if match[1] not in KNOWN_TAGS:
                known = ", ".join(f"@{tag}" for tag in KNOWN_TAGS)
                raise ReferenceSourceError(f"src/js/{file}: the JavaScript reference doesn't know @{match[1]}. Write one of {known}.")
            parts.append([match[1], [match[2]]])
        else:
            parts[-1][1].append(line)
    description, *tags = [(tag, "\n".join(lines).strip()) for tag, lines in parts]
    return description[1], tags


def read_argument(text, file, tag="param"):
    """A @param or @property as {name, type, optional, about}."""
    kind, rest = split_type(text)
    bracketed, after = split_enclosed(rest, "[]")
    if bracketed:
        name, rest = bracketed.split("=")[0].strip(), after
    else:
        name, rest = (*rest.split(maxsplit=1), "", "")[:2]
    about = rest.strip()
    if not kind or not re.fullmatch(r"[A-Za-z_$][\w$.]*", name) or not about.startswith("- "):
        raise ReferenceSourceError(f'src/js/{file}: write "@{tag} {{type}} name - what it is"; the reference can\'t read {text!r}')
    return {"name": name, "type": kind, "optional": bool(bracketed), "about": join_lines(about[2:])}


def read_typedefs(source, files):
    """The named types of the files, as two dicts.

    objects is {name: [its properties]}. named is the other types, as
    {name: {definition, about}}; a name that only brings in another file's type
    is neither.
    """
    objects, named = {}, {}
    for file in files:
        for block in re.findall(BLOCK, source(file), re.S):
            about, tags = read_block(block, file)
            properties = [read_argument(value, file, tag) for tag, value in tags if tag == "property"]
            for value in (value for tag, value in tags if tag == "typedef" and not value.startswith("{import(")):
                definition, rest = split_type(value)
                name = next(iter(rest.split()), None)
                if not name:
                    raise ReferenceSourceError(f'src/js/{file}: write "@typedef {{type}} Name"; the reference can\'t read {value!r}')
                if properties:
                    objects[name] = properties
                else:
                    named[name] = {"definition": definition, "about": about}
    return objects, named


def list_properties(argument, objects):
    """The rows under an options object: what its @typedef says it takes."""
    return [{**part, "name": f"{argument['name']}.{part['name']}"}
            for word in re.findall(r"\w+", argument["type"]) for part in objects.get(word, [])]


def add_tag(entry, tag, value, objects, file):
    """Puts what one JSDoc tag says into the entry."""
    if tag == "param":
        argument = read_argument(value, file)
        entry["arguments"] += [argument, *list_properties(argument, objects)]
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


def read_signature(code):
    """The arguments a function takes, from the code that follows its name: the name
    of each, or None for one that is taken apart, such as { send, sent }."""
    # It can't read a default value with a regular expression that holds a quote, bracket or comma,
    # or with one template string inside another
    # Brackets and commas inside strings and comments are not the signature's
    code = re.sub(r"('(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`)|/\*.*?\*/|//[^\n]*",
                  lambda match: "0" if match[1] else " ", code, flags=re.S)
    if bare := re.match(r"\s*=\s*(?:async\s+)?([\w$]+)\s*=>", code):
        return [bare[1]]
    inside, _ = split_enclosed(code[code.index("("):], "()")
    parts, depth = [""], 0
    for char in inside:
        depth += (char in "([{") - (char in ")]}")
        if char == "," and not depth:
            parts.append("")
        else:
            parts[-1] += char
    names = (re.match(r"(?:\.\.\.)?([\w$]*)", part.strip())[1] for part in parts if part.strip())
    return [name or None for name in names]


def check_arguments(taken, described, shown, file):
    """Stops the build unless there is one @param for each argument the function takes, in order.

    described is the names the @param tags give; a dotted one, such as options.size,
    is part of the argument before the dot.
    """
    given = [name for name in described if "." not in name]
    # An argument taken apart has no name of its own: a @param that names no other argument names it
    spare = (name for name in given if name not in taken)
    wanted = [name or next(spare, None) for name in taken]
    if extra := [name for name in described if name.split(".")[0] not in wanted]:
        raise ReferenceSourceError(f"src/js/{file}: {shown} takes no argument called {extra[0]}. "
                                   "Take that @param out, or give it the argument's name.")
    if missing := [(place, name) for place, name in enumerate(wanted, 1) if name not in given]:
        place, name = missing[0]
        raise ReferenceSourceError(f"src/js/{file}: {shown} has no @param for argument {place}. "
                                   f"Write @param {{type}} {name or 'options'} - what it is.")
    if given != wanted:
        raise ReferenceSourceError(f"src/js/{file}: write one @param of {shown} for each argument, in this order: {', '.join(wanted)}.")


def read_export(source, shown, file, name, objects):
    """Everything the page says about one export."""
    # The declaration of this name, "export function name" or "export const name". The second
    # group matches only when a const holds a function: = (, = function or = argument =>
    declaration = rf"export (?:(?:async )?(function) |const ){re.escape(name)}(?![\w$])( = (?:async )?(?:\(|function\b|[\w$]+ =>))?"
    code = source(file)
    match = re.search(BLOCK + declaration, code, re.S)
    description, tags = read_block(match[1], file) if match else ("", [])
    if not description:
        raise ReferenceSourceError(f"src/js/{file}: {name} is exported by {ENTRY} and has no description. "
                                   "Add a /** comment */ above its export function or export const.")
    entry = {"name": shown, "description": description, "arguments": [], "returns": "", "type": "", "throws": [], "examples": [],
             "is_function": bool(match[2] or match[3])}
    for tag, value in tags:
        add_tag(entry, tag, value, objects, file)
    if entry["is_function"]:
        # From the end of the name, so the "(" of a const's value is still there
        signature = code[match.end() - len(match[3] or ""):]
        described = [read_argument(value, file)["name"] for tag, value in tags if tag == "param"]
        check_arguments(read_signature(signature), described, shown, file)
    given = {tag for tag, _ in tags}
    if entry["is_function"] and "returns" not in given:
        raise ReferenceSourceError(f"src/js/{file}: {name} has no @returns. Write @returns {{void}}, or the type and what it gives back.")
    if not entry["is_function"] and "type" not in given:
        raise ReferenceSourceError(f"src/js/{file}: {name} has no @type. Write @type {{type}} in its comment.")
    return entry


def read_events(text):
    """The events of events.d.ts, as {name, on, about, detail, sent_by, stoppable}."""
    events = []
    for interface, members in re.findall(r"interface (\w+) \{(.*?)\n    \}", text, re.S):
        on = "an element" if interface == "GlobalEventHandlersEventMap" else "document"
        for block, _, name, detail in re.findall(BLOCK + r"\s*(['\"])(dp:[\w-]+)\2: CustomEvent<([^\n]*)>;", members, re.S):
            about, tags = read_block(block, "events.d.ts")
            marks = dict(tags)
            if not marks.get("sentBy"):
                raise ReferenceSourceError(f"src/js/events.d.ts: say who sends {name}, with @sentBy")
            events.append({"name": name, "on": on, "about": join_lines(about), "detail": "" if detail == "null" else detail,
                           "sent_by": join_lines(marks["sentBy"]), "stoppable": "stoppable" in marks})
    listed = {name for _, name in re.findall(r"(['\"])(dp:[\w-]+)\1: ", text)}
    if missing := listed - {event["name"] for event in events if event["about"]}:
        raise ReferenceSourceError(f"src/js/events.d.ts: give each event a /** description */: {sorted(missing)}")
    return events
