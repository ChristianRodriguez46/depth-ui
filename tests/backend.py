"""A small backend for trying the parts of Depth UI against real endpoints.

    python tests/backend.py

Started like that, it listens on one fixed port and other local pages may share
it, each in a space of its own: add ?space=a-name to every endpoint. Only the
origins in SHARED_ORIGINS, and those given with --allow, may call it. Whoever
starts it stops it.

It tests this library, not other people's backends, and it is never released.
Its page sends URLSearchParams. A real site may send FormData as multipart,
and this server doesn't read that.

To add an endpoint, write a function that takes an Ask and gives a Reply, and
give it a row in ROUTES. Its method is then allowed, and the wishes in the
address work for it too. A path may end in a number, written {number}.
"""
import argparse
import contextlib
import html
import http.server
import json
import re
import secrets
import sqlite3
import sys
import threading
import time
import traceback
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple
from urllib.parse import parse_qs, parse_qsl, urlsplit

import backend_data

ROOT = Path(__file__).resolve().parent.parent
PAGE = Path(__file__).with_name("backend_page.html")
SHARED_PORT = 4395
# The local previews that may call the shared backend, each written out in full
SHARED_ORIGINS = tuple(f"http://127.0.0.1:{port}" for port in (4350, 4351, 4380, 4381, 4382, 4383, 4384))
MOST_BODY_BYTES = 4096
MOST_BYTES_READ = 65536
LONGEST_WAIT_MS = 5000
WRITING = ("POST", "PUT", "PATCH", "DELETE")
FILE_ROUTES = {("POST", "/api/uploads")}   # their body is a file itself, and its name is in the address
ELSEWHERE = ("cross-site", "same-site")   # what a browser says of a request another website makes
FILE_TYPES = {".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2"}
POLICY = ("default-src 'none'; script-src 'self' 'nonce-{nonce}'; style-src 'self'; font-src 'self'; img-src data:; "
          "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")


class Ask(NamedTuple):
    """What a route gets: the database in a transaction, the space, the address and the body."""

    db: sqlite3.Connection
    space: str
    query: dict[str, str]
    body: dict[str, str]   # a form's answers, or for a file route the file's name and size
    number: int | None = None   # the one in the path, for a route written with {number}


class Reply(NamedTuple):
    status: int
    content: str | bytes
    kind: str = "application/json"


def reply(status: int, answer: object) -> Reply:
    return Reply(status, json.dumps(answer))


def get_orders(ask: Ask) -> Reply:
    orders = backend_data.list_orders(ask.db, ask.space)
    if ask.query.get("as") != "html":
        return reply(200, orders)
    items = "".join(f'<li class="dp-list-item"><p class="dp-list-title">{html.escape(order["name"])}</p>'
                    f'<p class="dp-list-text">{order["quantity"]} x {html.escape(order["item"])}</p></li>' for order in orders)
    return Reply(200, f'<!doctype html><title>Orders</title><ul class="dp-list" id="orders">{items}</ul>', "text/html")


def post_order(ask: Ask) -> Reply:
    return reply(201, backend_data.save_order(ask.db, ask.space, ask.body))


def delete_order(ask: Ask) -> Reply:
    backend_data.remove_order(ask.db, ask.space, ask.number)
    return reply(200, {"removed": ask.number})


def post_upload(ask: Ask) -> Reply:
    return reply(201, backend_data.save_upload(ask.db, ask.space, ask.body["name"], int(ask.body["size"])))


def put_draft(ask: Ask) -> Reply:
    backend_data.save_draft(ask.db, ask.space, ask.body)
    return reply(200, {"saved": "draft"})


def get_search(ask: Ask) -> Reply:
    return reply(200, backend_data.list_orders(ask.db, ask.space, ask.query.get("q", "")))


def post_reset(ask: Ask) -> Reply:
    backend_data.start_over(ask.db, ask.space, empty=ask.body.get("rows") == "none")
    return reply(200, {"started": "over"})


ROUTES: dict[tuple[str, str], Callable[[Ask], Reply]] = {
    ("GET", "/api/orders"): get_orders,
    ("POST", "/api/orders"): post_order,
    ("DELETE", "/api/orders/{number}"): delete_order,
    ("POST", "/api/uploads"): post_upload,
    ("PUT", "/api/drafts/1"): put_draft,
    ("GET", "/api/search"): get_search,
    ("POST", "/api/reset"): post_reset,
}


def find_route(method: str, path: str) -> tuple[Callable[[Ask], Reply] | None, int | None]:
    """The function for a request and the number in its path: a route written out in full wins over one with {number}."""
    if (method, path) in ROUTES:
        return ROUTES[method, path], None
    found = re.fullmatch("(.*)/([0-9]{1,6})", path)
    if found and (method, f"{found[1]}/{{number}}") in ROUTES:
        return ROUTES[method, f"{found[1]}/{{number}}"], int(found[2])
    return None, None


class WishedFailure(Exception):
    """A 500 asked for in the address. Raised inside the transaction, so nothing is saved."""


class Handler(http.server.BaseHTTPRequestHandler):
    """One request. HTTP/1.0, so every request has a connection of its own and a dropped one is not sent again."""

    server: "Backend"
    timeout = 10

    def log_message(self, *args: object) -> None:
        pass

    def send(self, answer: Reply, **headers: str) -> None:
        content = answer.content.encode() if isinstance(answer.content, str) else answer.content
        self.send_response(answer.status)
        given = {"Content-Type": f"{answer.kind}; charset=utf-8", "Content-Length": str(len(content)),
                 "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", **headers}
        origin = self.headers.get("Origin")
        if origin in self.server.origins:
            given |= {"Access-Control-Allow-Origin": origin, "Vary": "Origin"}
        for name, value in given.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(content)

    def refuse(self, status: int, message: str) -> None:
        self.send(reply(status, {"message": message}))

    def is_allowed(self, path: str) -> bool:
        """The server checks this itself, before anything is read or written: hiding an answer from a page is not enough."""
        # A name on the internet can be pointed at this computer, so the Host has to be the server's own address
        if self.headers.get("Host") != self.server.url.removeprefix("http://"):
            return False
        origin = self.headers.get("Origin")
        if origin is None:
            # A picture or a script on another website sends no Origin, and could still fill up the spaces
            is_foreign = path.startswith("/api/") and self.headers.get("Sec-Fetch-Site") in ELSEWHERE
            return self.command not in WRITING and not is_foreign
        return origin in self.server.origins

    def take_body(self) -> bytes | None:
        """Reads what was sent, also for a request that is then refused: closing on unread bytes would lose the answer. None when its length is no number."""
        size = backend_data.read_number(self.headers.get("Content-Length", "0"))
        return None if size is None else self.rfile.read(min(size, MOST_BYTES_READ))

    def read_answers(self, sent: bytes) -> dict[str, str] | None:
        """The answers of a form sent URL-encoded, or None after refusing a body that is too large or of another kind."""
        if len(sent) > MOST_BODY_BYTES:
            self.refuse(413, "That is too much at once.")
        elif sent and self.headers.get_content_type() != "application/x-www-form-urlencoded":
            self.refuse(415, "Send the answers URL-encoded.")
        else:
            return dict(parse_qsl(sent.decode("utf-8", "replace"), keep_blank_values=True))
        return None

    def read_file(self, sent: bytes, name: str) -> dict[str, str] | None:
        """The name and size of a file that was sent, or None after refusing one that is too large. What is in it is dropped."""
        if len(sent) > MOST_BODY_BYTES:
            self.refuse(413, "That is too much at once.")
            return None
        return {"name": name, "size": str(len(sent))}

    def send_page(self) -> None:
        nonce = secrets.token_urlsafe(16)
        page = PAGE.read_text(encoding="utf-8").replace("{nonce}", nonce)
        self.send(Reply(200, page, "text/html"), Content_Security_Policy=POLICY.format(nonce=nonce))

    def send_file(self, path: str) -> None:
        file = (ROOT / path.lstrip("/")).resolve()
        if not file.is_relative_to(ROOT / "dist") or file.suffix not in FILE_TYPES or not file.is_file():
            self.refuse(404, "Nothing here.")
            return
        self.send(Reply(200, file.read_bytes(), FILE_TYPES[file.suffix]))

    def handle_request(self) -> None:
        address = urlsplit(self.path)
        sent = self.take_body()
        if not self.is_allowed(address.path):
            self.refuse(403, "This page may not use this server.")
        elif sent is None:
            self.refuse(400, "The length of the body is not a number.")
        elif self.command == "GET" and address.path == "/":
            self.send_page()
        elif self.command == "GET" and address.path.startswith("/dist/"):
            self.send_file(address.path)
        elif self.command == "GET" and address.path == "/api/situations":
            self.send(reply(200, backend_data.SITUATIONS))
        elif self.command == "GET" and address.path == "/api/words":
            items = [{"key": key, "name": one} for key, (one, _, _) in backend_data.ITEMS.items()]
            self.send(reply(200, {"items": items, "sentences": backend_data.SENTENCES}))
        else:
            query = {name: values[-1] for name, values in parse_qs(address.query, keep_blank_values=True).items()}
            self.handle_api(address.path, query, sent)

    def handle_api(self, path: str, query: dict[str, str], sent: bytes) -> None:
        """Everything that reads or writes the rows of a space."""
        space = query.get("space", backend_data.SPACE)
        try:
            self.server.shop.open_space(space)
        except backend_data.Refused as refused:
            self.send(reply(refused.status, refused.answer))
            return
        if self.command == "GET" and path == "/api/view":
            self.send(reply(200, self.server.shop.view(space)))
        else:
            self.handle_route(path, space, query, sent)

    def handle_route(self, path: str, space: str, query: dict[str, str], sent: bytes) -> None:
        route, number = find_route(self.command, path)
        if not route:
            self.refuse(404, "Nothing here.")
            return
        is_file = (self.command, path) in FILE_ROUTES
        body = self.read_file(sent, query.get("name", "")) if is_file else self.read_answers(sent)
        if body is None:
            return
        shop = self.server.shop
        entry = shop.log(space, method=self.command, path=self.path, body=body)
        status, told = "none", "The connection was closed without an answer."
        try:
            wait = backend_data.read_number(query.get("wait", ""))
            if wait:
                time.sleep(min(wait, LONGEST_WAIT_MS) / 1000)   # before the database is locked, so others go on
            answer = self.run_route(route, space, query, body, number)
            if query.get("answer") == "drop":
                # The work is done and saved, then the answer is lost: the case in which a page can't know
                self.close_connection = True
                return
            status, told = answer.status, json.loads(answer.content) if answer.kind == "application/json" else "A part of a page."
        finally:
            shop.finish(entry, status, told)   # however the request went, its line gets an end
        self.send(answer)

    def run_route(self, route: Callable[[Ask], Reply], space: str, query: dict[str, str], body: dict[str, str], number: int | None) -> Reply:
        """Runs a route in one transaction. A wished 401 never reaches it, and a wished 500 takes back what it wrote."""
        wish = query.get("answer")
        if wish == "401":
            return reply(401, {"message": "Sign in first."})
        try:
            with self.server.shop.transaction() as db:
                answer = route(Ask(db, space, query, body, number))
                if wish == "500":
                    raise WishedFailure
                return answer
        except backend_data.Refused as refused:
            return reply(refused.status, refused.answer)
        except Exception as error:
            if not isinstance(error, WishedFailure):
                traceback.print_exc()
            return reply(500, {"message": "Something went wrong."})   # never the text of the error

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = handle_request

    def do_OPTIONS(self) -> None:
        """What a browser asks before a PUT or a DELETE from another origin."""
        if not self.is_allowed(self.path) or not self.headers.get("Origin"):
            self.refuse(403, "This page may not use this server.")
            return
        methods = ", ".join(sorted({method for method, _ in ROUTES}))
        self.send(Reply(204, b""), Access_Control_Allow_Methods=methods, Access_Control_Allow_Headers="Content-Type")


class Backend(http.server.ThreadingHTTPServer):
    """The server on 127.0.0.1 with its own new database."""

    # On Windows, reusing an address lets a second server take a port that is in use
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, port: int = 0, allowed: tuple[str, ...] = ()) -> None:
        super().__init__(("127.0.0.1", port), Handler)
        self.shop = backend_data.Shop()
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.origins = {self.url, *allowed}

    def handle_error(self, request: object, client_address: object) -> None:
        if not isinstance(sys.exc_info()[1], ConnectionError):   # a browser closing early is fine
            traceback.print_exc()


@contextlib.contextmanager
def running(port: int = 0, allowed: tuple[str, ...] = ()) -> Iterator[Backend]:
    """A backend that answers while the block runs, and is stopped however the block ends."""
    server = Backend(port, allowed)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def take_pictures(folder: Path) -> None:
    """Runs every situation and saves a picture of its four views, wide and on a phone, then the whole page twice."""
    from playwright.sync_api import sync_playwright   # only this command needs it

    def open_page(server: Backend, width: int, height: int = 900, **saved: str):
        context = browser.new_context(viewport={"width": width, "height": height}, color_scheme="light", reduced_motion="reduce")
        context.add_init_script(f"localStorage.setItem('depth-ui', JSON.stringify({json.dumps(saved)}))")
        page = context.new_page()
        page.goto(server.url)
        page.wait_for_selector("body[data-ready]")
        page.evaluate("document.querySelector('.dp-panel-button').hidden = true")   # it floats over the views
        return page

    def play(page, situation: dict) -> None:
        page.get_by_role("button", name=situation["title"], exact=True).click()
        page.wait_for_selector(f"body[data-ran={situation['name']}]")

    folder.mkdir(parents=True, exist_ok=True)
    with running() as server, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        for suffix, width in (("", 1440), ("-phone", 375)):
            page = open_page(server, width, height=4000)   # the step fits, so nothing of it is left unpainted
            for situation in backend_data.SITUATIONS:
                play(page, situation)
                step = page.locator("#step")
                step.evaluate("(part) => { part.style.padding = '0.75rem 1rem'; }")   # room around the headings, in the picture only
                step.screenshot(path=folder / f"{situation['name']}{suffix}.png")
        for name, saved in (("dark", {"look": "dark"}), ("rendered", {"version": "rendered"})):
            page = open_page(server, 1440, **saved)
            play(page, backend_data.SITUATIONS[1])
            # a window as tall as the page: a stitched full-page picture cuts the background off after one window
            page.set_viewport_size({"width": 1440, "height": page.evaluate("document.documentElement.scrollHeight")})
            page.screenshot(path=folder / f"whole-page-{name}.png")
        browser.close()
    print(f"Pictures saved in {folder}")


def is_running(url: str) -> bool:
    """Whether what answers at an address is this backend."""
    try:
        with urllib.request.urlopen(f"{url}/api/situations", timeout=2) as answer:
            return json.load(answer)[0]["name"] == backend_data.SITUATIONS[0]["name"]
    except (OSError, ValueError, LookupError, TypeError):
        return False


def serve(port: int, allowed: tuple[str, ...]) -> None:
    """Serves until Ctrl+C. Where the backend already runs on the port, it says so and starts no second one."""
    try:
        with running(port, allowed) as server:
            print(f"Test backend at {server.url}/  (Ctrl+C stops it)", flush=True)
            with contextlib.suppress(KeyboardInterrupt):
                while True:
                    time.sleep(1)
    except OSError:
        url = f"http://127.0.0.1:{port}"
        if not is_running(url):
            sys.exit(f"Port {port} is taken by something else.")
        print(f"The test backend already runs at {url}/")
        if set(allowed) - set(SHARED_ORIGINS):
            print("The running one keeps its own list of allowed origins: --allow counts only for a backend that it starts.")


def read_origin(text: str) -> str:
    """An origin --allow takes: a local http one, written with its port."""
    if not re.fullmatch(r"http://(127\.0\.0\.1|localhost):[0-9]{1,5}", text):
        raise argparse.ArgumentTypeError("write it as http://127.0.0.1:<port> or http://localhost:<port>")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="The test backend of Depth UI.")
    parser.add_argument("--port", type=int, default=SHARED_PORT, help=f"{SHARED_PORT} if left out")
    parser.add_argument("--allow", action="append", default=[], type=read_origin, metavar="ORIGIN", help="one more local origin that may call it")
    parser.add_argument("--pictures", type=Path, metavar="FOLDER", help="save a picture of every situation, then stop (needs Playwright)")
    asked = parser.parse_args()
    if asked.pictures:
        take_pictures(asked.pictures)
        return
    serve(asked.port, (*SHARED_ORIGINS, *asked.allow))


if __name__ == "__main__":
    main()
