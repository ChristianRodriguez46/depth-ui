"""The test backend's data: a sample bakery in a database that lives in memory,
and the table of situations the page, the checks and the pictures read.

Every query takes its values as parameters. Nothing is written to disk.
"""
import json
import re
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager

SPACE = "page"   # the space of a request that names none
SPACE_NAME = re.compile(r"[a-z0-9-]{1,32}")
MOST_SPACES = 20
FIRST_NUMBER = 1001
MOST_ROWS = 50
MOST_NAME = 60
MOST_NOTE = 200
MOST_FILE_NAME = 60
MOST_EACH_ORDER = 6
LOW_STOCK = 2

ITEMS = {   # key: (one of it, several of it, how many are baked)
    "rye": ("Rye loaf", "Rye loaves", 20),
    "bun": ("Cinnamon bun", "Cinnamon buns", 3),
    "roll": ("Seeded roll", "Seeded rolls", 0),
    "cookie": ("Box of oat cookies", "Boxes of oat cookies", 12),
}
SAMPLE_ORDERS = [("Sample Alex", "rye", 1), ("Sample Robin", "cookie", 2), ("Sample Kit", "rye", 2)]

PERSON = {"name": "Sample Jordan", "item": "rye", "quantity": "1", "note": ""}

# Every sentence that the server or the table of situations shares with the page. {name} is filled in by whoever says it.
SENTENCES = {
    "missing_name": "Tell us whose order it is.",
    "saved": "Order {number} is saved for {name}.",
    "draft": "Draft saved.",
    "kept": "Your answers are still here.",
    "signed_out": "You are not signed in, so your {thing} was not saved.",
    "failed": "The server failed, so your {thing} was not saved. Your answers are still here.",
    "no_answer": "No answer came, so we can't tell if your order was saved. Look at the saved orders before you send it again.",
    "no_answer_draft": "No answer came, so we can't tell if your draft was saved. Your answers are still here.",
    "unreadable": "The backend's answer isn't JSON, so we can't tell if your {thing} was saved. Your answers are still here.",
    "one_found": "1 order found.",
    "many_found": "{count} orders found.",
    "removed": "Order {number} removed.",
    "none_left": "It was the last one.",
    "uploading": "Uploading {number} of {count}",
    "uploaded": "Uploaded",
    "not_uploaded": "The file was not uploaded.",
}


def read_number(text: str) -> int | None:
    """A number written in plain digits, at most six of them, or None."""
    return int(text) if re.fullmatch("[0-9]{1,6}", text) else None


def situation(key: str, title: str, answers: str, shows: str, said: list[str], seen: str, part: str = "order",
              press: str = "send", wish: str = "", added: int = 0, starts_empty: bool = False, **fields: str) -> dict:
    """
    One row of the table: what to do, and what must then be true. said is what a
    screen reader hears, seen a script that is true on the page when it shows
    what it should, and added how many orders are saved by it.
    """
    given = {**PERSON, **fields} if part == "order" else fields
    return {"name": key, "title": title, "answers": answers, "shows": shows, "said": said, "seen": seen, "part": part,
            "press": press, "wish": wish, "added": added, "starts_empty": starts_empty, "fields": given}


SITUATIONS = [
    situation("saved", "Saved", "201 with a number", "a success message with the number",
              ["Sending", SENTENCES["saved"].format(number=1004, name=PERSON["name"])],
              "() => document.querySelector('.dp-form-status').textContent.includes('saved') && !document.querySelector('#order-name').value",
              added=1),
    situation("low", "Nearly gone", "201, and 2 left", "a notice about what is left",
              ["Sending", SENTENCES["saved"].format(number=1004, name=PERSON["name"]) + " Only 2 cinnamon buns are left."],
              "() => document.querySelector('#notices .dp-alert:not(.dp-alert--danger) .dp-alert-title')?.textContent === 'Only 2 left'",
              added=1, item="bun"),
    situation("wrong", "A field is wrong", "422 with a message for each field", "the message at each field, and a summary",
              ["Sending", "2 answers need a look: Name on the order, How many."],
              """() => ['order-name', 'order-quantity'].every((id) => document.getElementById(id).matches('[aria-invalid=true][aria-describedby]'))
                  && [...document.querySelectorAll('.dp-field-error')].filter((line) => line.textContent).length === 2
                  && document.activeElement.id === 'order-name'""",
              name="   ", quantity="12"),
    situation("sold", "Sold out", "409, sold out", "the form's own message, with the answers kept",
              ["Sending", f"Seeded rolls are sold out. Nothing was saved. {SENTENCES['kept']}"],
              "() => document.querySelector('#order-name').value === 'Sample Jordan' && document.querySelector('.dp-form-status').textContent.includes('sold out')",
              item="roll"),
    situation("signedout", "Not signed in", "401, not signed in", "an alert with what to do next",
              ["Sending", SENTENCES["signed_out"].format(thing="order")],
              "() => document.querySelector('#notices .dp-alert--danger')?.textContent.includes('Sign in') && !!document.querySelector('#order-name').value",
              wish="answer=401"),
    situation("failed", "The server failed", "500, a failure", "an error that stays, and a way to try again",
              ["Sending", SENTENCES["failed"].format(thing="order")],
              "() => [...document.querySelectorAll('#notices .dp-alert--danger button')].some((button) => button.textContent === 'Send again')",
              wish="answer=500"),
    situation("lost", "Lost connection", "no answer at all", "that no answer came, and to look before sending again",
              ["Sending", SENTENCES["no_answer"]],
              "() => [...document.querySelectorAll('#notices .dp-alert--danger button')].map((button) => button.textContent).join() === 'Load the saved orders,Send again'",
              wish="answer=drop", added=1),
    situation("empty", "Nothing saved yet", "an empty list", "the empty message",
              ["Nothing to show in the saved orders"],
              "() => document.querySelector('#table-region [data-dp-when=empty]').checkVisibility()",
              part="list", press="load", starts_empty=True),
    situation("draft", "Draft saved", "200, the draft is saved", "\"Draft saved.\", with the answers kept",
              ["Sending", SENTENCES["draft"]],
              "() => document.querySelector('#order-note').value === 'Ring the bell twice.' && document.querySelector('#saved-draft').textContent.includes('Ring the bell')",
              press="draft", note="Ring the bell twice."),
    situation("late", "An old answer comes late", "the first search slow, the second quick", "the newest results",
              ["Loading the search results", "Finished loading the search results", SENTENCES["one_found"]],
              "() => document.querySelector('#search-region [data-dp-content]').textContent === 'Sample Robin2 x Box of oat cookies'",
              part="search", press="search", wish="wait=400", first="sample", second="cookie"),
    situation("removed", "Remove an order", "200 once the message is closed", "the message with Undo, and nothing deleted yet",
              [SENTENCES["removed"].format(number=1002)],
              "() => !document.querySelector('#remove-1002').checkVisibility() && document.querySelector('.dp-toasts .dp-toast-action')?.textContent === 'Undo'",
              part="list", press="remove"),
    situation("keeps", "The list keeps up", "the list, then one more order, then a 500", "the old rows all the time, and \"Not up to date\"",
              ["Finished loading the saved orders, 4 items"],
              "() => document.querySelectorAll('#table-region tbody tr').length === 4 && document.querySelector('#stale').checkVisibility()",
              part="list", press="keep", wish="answer=500", added=1),
    situation("files", "Three files", "201 for each file", "one message, from \"Uploading 1 of 3\" to \"Uploaded\"",
              [SENTENCES["uploading"].format(number=1, count=3), f"Done: {SENTENCES['uploaded']}"],
              "() => [...document.querySelectorAll('.dp-toasts .dp-toast-text')].map((text) => text.textContent).join() === 'Done: Uploaded'",
              part="list", press="upload-three", wish="wait=400"),
    situation("eight", "It fails eight times", "500 each time", "one message, not eight, read once",
              [f"Error: {SENTENCES['not_uploaded']}"],
              "() => document.querySelectorAll('.dp-toasts .dp-toast').length === 1",
              part="list", press="upload-eight", wish="answer=500"),
]


class Refused(Exception):
    """An order the shop will not take, with the status and the answer to send."""

    def __init__(self, status: int, **answer: object) -> None:
        super().__init__(status)
        self.status = status
        self.answer = answer


class Shop:
    """One database for all threads. Its lock is held for a whole transaction."""

    def __init__(self) -> None:
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        self.logs: dict[str, list[dict]] = {}
        self.requests = 0
        self.spaces: set[str] = set()
        self.db.executescript("""
            CREATE TABLE orders (space TEXT, number INTEGER, name TEXT, item TEXT, quantity INTEGER, note TEXT, PRIMARY KEY (space, number));
            CREATE TABLE drafts (space TEXT PRIMARY KEY, answers TEXT);
            CREATE TABLE uploads (space TEXT, name TEXT, size INTEGER);
        """)

    def open_space(self, space: str) -> None:
        """Gives a new space its sample orders. Raises Refused for a bad name or one space too many."""
        if not SPACE_NAME.fullmatch(space):
            raise Refused(400, message="A space's name is up to 32 lowercase letters, numbers and dashes.")
        with self.transaction() as db:
            if space in self.spaces:
                return
            if len(self.spaces) >= MOST_SPACES:
                raise Refused(429, message="There are too many spaces. Restart the server to clear them.")
            start_over(db, space)
            self.spaces.add(space)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """The database, for one request. Any error takes back all it wrote."""
        with self.lock:
            try:
                yield self.db
                self.db.commit()
            except BaseException:
                self.db.rollback()
                raise

    def log(self, space: str, **facts: object) -> dict:
        """Notes a request as it arrives. Give what this returns to finish() with the answer."""
        with self.lock:
            self.requests += 1
            entry = {"id": self.requests, "status": None, "answer": None, **facts}
            entries = self.logs.setdefault(space, [])
            entries.append(entry)
            del entries[:-20]
            return entry

    def finish(self, entry: dict, status: object, answer: object) -> None:
        """Adds to a noted request what was answered."""
        with self.lock:
            entry.update(status=status, answer=answer)

    def view(self, space: str) -> dict:
        """The backend developer's view: the requests, and what is saved now."""
        self.open_space(space)
        with self.transaction() as db:
            return {"log": [dict(entry) for entry in self.logs.get(space, [])], "rows": list_orders(db, space), "draft": read_draft(db, space),
                    "uploads": list_uploads(db, space)}


def start_over(db: sqlite3.Connection, space: str, empty: bool = False) -> None:
    """Puts a space back to the sample orders, or to none at all."""
    db.execute("DELETE FROM orders WHERE space = ?", (space,))
    db.execute("DELETE FROM drafts WHERE space = ?", (space,))
    db.execute("DELETE FROM uploads WHERE space = ?", (space,))
    if not empty:
        db.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, '')",
                       [(space, number, *order) for number, order in enumerate(SAMPLE_ORDERS, FIRST_NUMBER)])


def list_orders(db: sqlite3.Connection, space: str, words: str = "") -> list[dict]:
    """The saved orders, oldest first; with words, those whose name or item holds them."""
    rows = db.execute("SELECT number, name, item, quantity FROM orders WHERE space = ? ORDER BY number", (space,))
    orders = [{**dict(row), "item": ITEMS[row["item"]][0]} for row in rows]
    wanted = words.strip().casefold()
    return [order for order in orders if wanted in f"{order['name']} {order['item']}".casefold()]


def count_left(db: sqlite3.Connection, space: str, item: str) -> int:
    """How many of an item can still be ordered. The sample orders were baked on top."""
    ordered = db.execute("SELECT COALESCE(SUM(quantity), 0) FROM orders WHERE space = ? AND item = ? AND number >= ?",
                         (space, item, FIRST_NUMBER + len(SAMPLE_ORDERS))).fetchone()[0]
    return ITEMS[item][2] - ordered


def say_left(item: str, left: int) -> str:
    """How many of an item are left, in a sentence."""
    one, several, _ = ITEMS[item]
    if not left:
        return f"{several} are sold out."
    return f"Only 1 {one.lower()} is left." if left == 1 else f"Only {left} {several.lower()} are left."


def read_answers(answers: dict[str, str]) -> tuple[str, str, int, str]:
    """The checked name, item, quantity and note of an order. Raises Refused with a message for each field."""
    name, item, note = answers.get("name", "").strip(), answers.get("item", ""), answers.get("note", "").strip()
    quantity = read_number(answers.get("quantity", "")) or 0
    errors = {}
    if not 0 < len(name) <= MOST_NAME:
        errors["name"] = SENTENCES["missing_name"] if not name else f"Use at most {MOST_NAME} characters."
    if item not in ITEMS:
        errors["item"] = "Pick something from the list."
    if not 0 < quantity <= MOST_EACH_ORDER:
        errors["quantity"] = f"Order 1 to {MOST_EACH_ORDER} at a time."
    if len(note) > MOST_NOTE:
        errors["note"] = f"Use at most {MOST_NOTE} characters."
    if errors:
        raise Refused(422, errors=errors)
    return name, item, quantity, note


def save_order(db: sqlite3.Connection, space: str, answers: dict[str, str]) -> dict:
    """Saves one order and gives its number and how many are left. Raises Refused."""
    name, item, quantity, note = read_answers(answers)
    left = count_left(db, space, item)
    if quantity > left:
        raise Refused(409, message=f"{say_left(item, left)} Nothing was saved.")
    rows, number = db.execute("SELECT COUNT(*), COALESCE(MAX(number), ?) + 1 FROM orders WHERE space = ?", (FIRST_NUMBER - 1, space)).fetchone()
    if rows >= MOST_ROWS:
        raise Refused(429, message="The list is full. Start over to empty it.")
    db.execute("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", (space, number, name, item, quantity, note))
    left -= quantity
    notice = {"notice": say_left(item, left)} if left <= LOW_STOCK else {}
    return {"number": number, "name": name, "left": left, **notice}


def remove_order(db: sqlite3.Connection, space: str, number: int) -> None:
    """Takes one order away. Raises Refused when there is none of that number."""
    if not db.execute("DELETE FROM orders WHERE space = ? AND number = ?", (space, number)).rowcount:
        raise Refused(404, message="There is no such order.")


def save_upload(db: sqlite3.Connection, space: str, name: str, size: int) -> dict:
    """Notes a file's name and size, never what is in it. Raises Refused."""
    if not 0 < len(name.strip()) <= MOST_FILE_NAME:
        raise Refused(422, message=f"A file's name is 1 to {MOST_FILE_NAME} characters.")
    if len(list_uploads(db, space)) >= MOST_ROWS:
        raise Refused(429, message="The list is full. Start over to empty it.")
    db.execute("INSERT INTO uploads VALUES (?, ?, ?)", (space, name.strip(), size))
    return {"name": name.strip(), "size": size}


def list_uploads(db: sqlite3.Connection, space: str) -> list[dict]:
    return [dict(row) for row in db.execute("SELECT name, size FROM uploads WHERE space = ? ORDER BY rowid", (space,))]


def save_draft(db: sqlite3.Connection, space: str, answers: dict[str, str]) -> None:
    """Keeps the answers as they are, unchecked."""
    db.execute("INSERT OR REPLACE INTO drafts VALUES (?, ?)", (space, json.dumps(answers)))


def read_draft(db: sqlite3.Connection, space: str) -> dict | None:
    row = db.execute("SELECT answers FROM drafts WHERE space = ?", (space,)).fetchone()
    return json.loads(row[0]) if row else None
