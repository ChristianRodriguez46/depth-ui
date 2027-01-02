"""Checks the sample page and the docs in a real browser (your installed Chrome).

    uv run --with-requirements tests/requirements.txt python tests/check.py

Looks at: errors, sideways scroll, accessibility (axe), the jump when a
skeleton is replaced, the loading states, the form, the keyboard, saved
choices, reduced motion, no JavaScript and high contrast mode.
"""
import base64
import contextlib
import re
import functools
import io
import json
import http.client
import http.server
import sys
import threading
import time
import urllib.parse
from html import unescape
from pathlib import Path

from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

import backend
import backend_data

ROOT = Path(__file__).resolve().parent.parent
SHOP = "examples/coffee-shop/index.html"
DOCS = [f"docs/{p.name}" for p in sorted((ROOT / "docs").glob("*.html"))]
checked = []   # the name of every check that ran
failures = []


waits = {}   # part of an address -> seconds the server holds it back
moves = {}   # part of an address -> where the server redirects it (302)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        for part, seconds in waits.items():
            if part in self.path:
                time.sleep(seconds)
        for part, address in moves.items():
            if part in self.path:
                self.send_response(302)
                self.send_header("Location", address)
                self.end_headers()
                return
        super().do_GET()


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128

    def handle_error(self, request, client_address):
        pass   # the browser closing a connection early is fine


class Elsewhere(Quiet):
    """Another site, which lets every page read its files"""
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()


server = Server(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=server.serve_forever, daemon=True).start()
elsewhere = Server(("127.0.0.1", 0), functools.partial(Elsewhere, directory=str(ROOT)))
threading.Thread(target=elsewhere.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_port}/"


def note(name, detail=""):
    """A known difference in this engine: always printed, never a pass or a fail"""
    print(f"NOTE  {name}  {detail}")


def check(name, passed, detail=""):
    checked.append(name)
    if not passed:
        failures.append(name)
    if not passed or "-v" in sys.argv:
        print(f"{'ok  ' if passed else 'FAIL'}  {name}  {detail}")


def open_page(browser, path, width=1280, height=800, saved=None, expect_errors=False, before=None, whole=False, **context):
    c = browser.new_context(viewport={"width": width, "height": height}, **context)
    if saved:
        c.add_init_script(f"localStorage.getItem('depth-ui') || localStorage.setItem('depth-ui', JSON.stringify({saved}))")
    page = c.new_page()
    page.problems = []
    if not expect_errors:
        page.on("console", lambda m: m.type == "error" and page.problems.append(f"{m.text} {m.location.get('url', '')}"))
        page.on("pageerror", lambda e: page.problems.append(str(e)))
    if before:
        before(page)
    page.goto(BASE + path)
    if whole:
        page.evaluate(SHOW_ALL)
    return page


# A page that is a playground shows one example and closed folds. This opens all of it, for the checks that read a whole page.
SHOW_ALL = """() => {
    document.querySelectorAll('[data-doc-topic]').forEach((topic) => (topic.hidden = false));
    document.querySelectorAll('.doc-lookup').forEach((fold) => (fold.open = true));
}"""


def layout(browser):
    """Every page in both versions, light and dark, at three widths"""
    nav = json.loads((ROOT / "docs" / "pages.json").read_text(encoding="utf-8"))
    listed = {page["file"] for group in nav["groups"] for page in group["pages"]} | set(nav["unlisted"])
    orphans = sorted(Path(path).name for path in DOCS if Path(path).name not in listed)
    check("docs: every page is in docs/pages.json, so the nav reaches it", not orphans, orphans)
    for path in ["index.html", SHOP, "examples/coffee-shop/about.html", "examples/coffee-shop/menu.html", *DOCS]:
        for version in VERSIONS:
            for look in ("light", "dark"):
                for width, text, contrast in ((1280, "", ""), (375, "", ""), (320, "150", ""), (1280, "", "more")):
                    name = f"{path} {version} {look} {width}px {text}{' more contrast' if contrast else ''}"
                    saved = {"version": version, "text": text, "contrast": contrast}
                    page = open_page(browser, path, width, saved=saved, color_scheme=look, reduced_motion="reduce")
                    page.wait_for_timeout(450)
                    page.evaluate(SHOW_ALL)
                    over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
                    check(f"no sideways scroll: {name}", over <= 0, f"{over}px")
                    check(f"no errors: {name}", not page.problems, page.problems[:2])
                    if width == 1280 or text:  # the axe scan: wide, large text, and stronger contrast
                        found = Axe().run(page).response["violations"]
                        check(f"axe: {name}", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
                    page.context.close()


def themes(browser):
    for theme in ("fig", "orchard", "harbor"):
        for version in ("basic", "rendered"):
            for look in ("light", "dark"):
                page = open_page(browser, SHOP, saved={"version": version, "theme": theme}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(450)
                found = Axe().run(page).response["violations"]
                check(f"axe: shop {theme} {version} {look}", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
                page.context.close()

    # Broken or edited saved settings: the page keeps its own, with no errors
    for text in ['{', '"dark"', '{"theme":"../../x","look":"javascript:alert(1)","text":"200","version":{"a":1}}']:
        page = open_page(browser, SHOP, before=lambda p: p.add_init_script(f"localStorage.setItem('depth-ui', {text!r})"))
        page.wait_for_timeout(300)
        found = page.evaluate("['theme', 'look', 'text', 'version'].map((n) => document.documentElement.getAttribute('data-dp-' + n))")
        check(f"broken saved settings are ignored: {text}", found == ["fig", None, None, "rendered"] and not page.problems, (found, page.problems[:2]))
        page.context.close()

    # The docs site reads the portfolio's saved colors; odd ones fall back to gold
    for text in ['{"vision":"constructor","look":"constructor"}', '{"scheme":"x\\" y","look":"noon"}', '{"scheme":{"a":1}}', '7', '"gold"', '{']:
        page = open_page(browser, "index.html", before=lambda p: p.add_init_script(f"localStorage.setItem('display', {text!r})"))
        page.wait_for_timeout(300)
        found = page.evaluate("[document.documentElement.dataset.site, document.documentElement.dataset.dpLook]")
        check(f"docs site ignores odd saved colors: {text}", found == ["gold", None] and not page.problems, (found, page.problems[:2]))
        page.context.close()

    # The docs keep the portfolio's colors; a picked theme restyles only the examples
    page = open_page(browser, "docs/card.html", saved={"theme": "harbor"})
    page.wait_for_timeout(300)
    css = "(e, name) => getComputedStyle(e).getPropertyValue(name).trim()"
    found = page.evaluate(f"""() => {{ const css = {css}; const root = document.documentElement, box = document.querySelector('[data-doc-preview]');
        return [root.dataset.site, css(root, '--dp-ground'), css(box, '--dp-ground'), box.dataset.dpTheme, css(root, '--dp-font-title')]; }}""")
    check("docs: the page keeps the portfolio colors with a theme picked", found[0] == "gold" and found[1] != found[2] and found[3] == "harbor" and "Playfair" in found[4], found)
    page.check("input[name=doc-theme][value=orchard]", force=True)
    page.wait_for_timeout(100)
    themes = page.evaluate("[...document.querySelectorAll('[data-doc-preview]')].map((box) => box.dataset.dpTheme)")
    check("docs: the Example colors choice restyles every example", themes and set(themes) == {"orchard"} and page.evaluate("document.documentElement.dataset.site") == "gold", themes[:3])
    page.context.close()

    # A hostile address on the sample page: nothing odd lands on <html>
    page = open_page(browser, "docs/sample.html?theme=x%22%20onload%3Dalert(1)&look=javascript:1&version=evil")
    page.wait_for_timeout(300)
    found = page.evaluate("['theme', 'look', 'version'].map((n) => document.documentElement.getAttribute('data-dp-' + n))")
    names = page.evaluate("[...document.documentElement.attributes].map((a) => a.name).filter((n) => !['lang', 'class', 'style'].includes(n) && !n.startsWith('data-dp-'))")
    check("hostile sample address is ignored", found[0] in ("fig", None) and found[1] != "javascript:1" and found[2] != "evil" and not names and not page.problems, (found, names, page.problems[:2]))
    page.context.close()
    page = open_page(browser, "docs/sample.html?theme=harbor&look=dark&version=basic")
    check("valid sample address is used", page.evaluate("document.documentElement.getAttribute('data-dp-theme')") == "harbor")
    page.context.close()


SHIFT = """new PerformanceObserver((list) => {
    for (const entry of list.getEntries()) { window.shift = (window.shift || 0) + entry.value; }
}).observe({ type: 'layout-shift' })"""


# A list of rows, each with a button, in a page long enough to scroll
KEEP_SETUP = """async ({ shell, css }) => {
    window.dp = await import(new URL('/dist/js/depth-ui.js', location.href));
    document.body.innerHTML = `<style>${css}</style><div style="height: 300px">Above</div>${shell}<p id="below">Below</p><div style="height: 2000px"></div>`;
    window.region = document.querySelector('#list');
    window.range = (from, to) => Array.from({ length: to - from + 1 }, (_, at) => from + at);
    window.rows = (numbers) => numbers.map((number) => {
        const row = document.createElement('li');
        row.id = `row-${number}`;
        row.className = 'dp-list-item';
        row.innerHTML = `<span class="dp-list-title">Sample order ${number}</span><button type="button" id="remove-${number}">Remove</button>`;
        return row;
    });
    window.load = (numbers, render = window.rows) => dp.fill(region, { name: 'your orders', source: async () => numbers, render, keep: true });
    await load(range(1, 40));
}"""
KEEP_LIST = '<section data-dp-region id="list"><ul class="dp-list" data-dp-content></ul></section>'


def loading_keep(browser):
    """keep: what the visitor is reading and focus stay where they are, and nothing moves"""
    def ready(shell=KEEP_LIST, css="", **options):
        options.setdefault("reduced_motion", "no-preference")
        page = open_page(browser, "docs/button.html", saved={"version": "basic"}, **options)
        page.evaluate(KEEP_SETUP, {"shell": shell, "css": css})
        page.wait_for_timeout(500)
        return page

    # Where a row sits on the screen, before new rows come in above it and after
    moved = """async ({ scroll, after, mark }) => {
        const scroller = scroll ? document.querySelector(scroll.box) ?? document.scrollingElement : null;
        if (scroll) scroller.scrollTo({ top: scroll.to, behavior: 'instant' });
        await new Promise(requestAnimationFrame);
        const place = () => Math.round(document.querySelector(mark).getBoundingClientRect().top);
        const before = place();
        await load(after === 'one less' ? range(2, 40) : [101, 102, 103, ...range(1, 40)]);
        await new Promise((resolve) => setTimeout(resolve, 100));
        return [before, place()];
    }"""
    for shell, css, box, to, mark, what in (
            (KEEP_LIST, "", "html", 900, "#row-15", "the page, part way down the list"),
            (KEEP_LIST, "html { scroll-behavior: smooth }", "html", 900, "#row-15", "a page that scrolls smoothly"),
            (KEEP_LIST, "", "html", 2900, "#below", "the page, past the list"),
            (KEEP_LIST, "#list ul { max-height: 300px; overflow: auto }", "#list ul", 500, "#row-12", "a list that scrolls itself"),
            (f'<div id="outer" style="height: 300px; overflow: auto">{KEEP_LIST}</div>', "", "#outer", 800, "#row-14", "a box around the list")):
        for after in ("more", "one less"):
            page = ready(shell, css)
            page.evaluate("document.documentElement.style.scrollBehavior ||= ''")
            found = page.evaluate(moved, {"scroll": {"box": box, "to": to}, "after": after, "mark": mark})
            check(f"keep: what is read stays in place: {what}, {after}", abs(found[0] - found[1]) <= 1, found)
            page.context.close()

    # Elements that have no box, and ones that stay where they are as the page scrolls, say nothing of the reader's place
    for kind, what in (("input", "a hidden input in each row"), ("menu", "a closed menu in each row"), ("head", "a table head that sticks")):
        page = ready('<section data-dp-region id="list"><div data-dp-content></div></section>', "th { position: sticky; top: 0 }")
        found = page.evaluate("""async (kind) => {
            const withFirst = (numbers, name, set) => rows(numbers).map((row) => {
                const first = document.createElement(name);
                set(first, row);
                row.prepend(first);
                return row;
            });
            const render = {
                input: (numbers) => withFirst(numbers, 'input', (input) => Object.assign(input, { type: 'hidden', name: 'order' })),
                menu: (numbers) => withFirst(numbers, 'div', (menu, row) => { menu.setAttribute('popover', ''); menu.textContent = `Edit ${row.id}`; }),
                head: (numbers) => {
                    const table = document.createElement('table');
                    table.className = 'dp-table';
                    table.innerHTML = '<thead><tr><th>Order</th></tr></thead><tbody></tbody>';
                    table.tBodies[0].append(...numbers.map((number) => {
                        const row = document.createElement('tr');
                        row.id = `row-${number}`;
                        row.insertCell().textContent = `Sample order ${number}`;
                        return row;
                    }));
                    return [table];
                }
            }[kind];
            await load(range(1, 120), render);
            document.querySelector('#row-60').scrollIntoView({ block: 'center', behavior: 'instant' });
            const place = () => Math.round(document.querySelector('#row-60').getBoundingClientRect().top);
            const before = place();
            await load([201, 202, 203, ...range(1, 120)], render);
            return [before, place()];
        }""", kind)
        check(f"keep: what is read stays in place with {what}", abs(found[0] - found[1]) <= 1, found)
        page.context.close()

    # New rows that arrive while the page is still on its way somewhere
    for how, mark, what in (("scrollTo({ top: 1500 })", "#row-30", "a smooth scroll"),
                            ("document.querySelector('a').click()", "#below", "a click on a link to a place on the page")):
        page = ready(css="html { scroll-behavior: smooth }")
        page.evaluate("document.body.insertAdjacentHTML('afterbegin', '<a href=\"#below\">Below the list</a>')")
        found = page.evaluate("""async ({ how, mark }) => {
            const rest = () => new Promise((resolve) => {
                let at;
                const look = () => (scrollY === at ? resolve() : ((at = scrollY), setTimeout(look, 300)));
                setTimeout(look, 300);
            });
            const place = () => Math.round(document.querySelector(mark).getBoundingClientRect().top);
            // where the mark ends up when nothing arrives on the way
            (0, eval)(how);
            await rest();
            const goal = place();
            scrollTo({ top: 0, behavior: 'instant' });
            (0, eval)(how);
            while (scrollY < 600) await new Promise(requestAnimationFrame); // the scroll is well under way
            await load([101, 102, 103, ...range(1, 40)]);
            await rest();
            return [goal, place(), Math.round(scrollY)];
        }""", {"how": how, "mark": mark})
        check(f"keep: new rows don't stop {what} part way", abs(found[1] - found[0]) <= 2 and found[2] > 500, found)
        page.context.close()

    # Focus in the empty message, which goes when rows arrive
    empty_shell = ('<section data-dp-region id="list"><div data-dp-when="empty"><button type="button">Check again</button>'
                   '<button type="button" id="remove-2">Same</button></div><ul class="dp-list" data-dp-content></ul></section>')
    for name, now_on, what in (("Check again", "list", "the region"), ("Same", "remove-2", "the element of the same id")):
        page = ready(empty_shell)
        page.evaluate("load([])")
        page.get_by_role("button", name=name).focus()
        page.evaluate("load([1, 2, 3])")
        wait_until(lambda: page.evaluate("document.activeElement.id") == now_on)
        found = page.evaluate("document.activeElement.id")
        check(f"keep: focus in the empty message goes to {what} when rows arrive", found == now_on, found)
        page.context.close()

    page = ready()
    found = page.evaluate("""async () => {
        await load([101, ...range(1, 40)]);
        return [scrollY, Math.round(document.querySelector('#row-101').getBoundingClientRect().top - region.getBoundingClientRect().top)];
    }""")
    check("keep: at the start of the list, what is new shows there", found[0] == 0 and found[1] <= 1, found)
    page.context.close()

    # The box inside what render() gave back is a new one each time
    page = ready('<section data-dp-region id="list"><div data-dp-content></div></section>', ".scroller { max-height: 300px; overflow: auto }")
    found = page.evaluate("""async () => {
        const boxed = (numbers) => { const box = document.createElement('div'); box.className = 'scroller'; const list = document.createElement('ul'); list.append(...rows(numbers)); box.append(list); return box; };
        await load(range(1, 40), boxed);
        region.querySelector('.scroller').scrollTo({ top: 500, behavior: 'instant' });
        const place = () => Math.round(region.querySelector('#row-12').getBoundingClientRect().top);
        const before = place();
        await load([101, 102, ...range(1, 40)], boxed);
        return [before, place(), region.querySelector('.scroller').scrollTop > 500];
    }""")
    check("keep: a scrolled box that is drawn anew stays at what was read", abs(found[0] - found[1]) <= 1 and found[2], found)
    page.context.close()

    page = ready()
    page.evaluate("scrollTo({ top: 600, behavior: 'instant' })")
    page.locator("#remove-14").focus()
    page.keyboard.press("Tab")
    page.wait_for_timeout(300)
    state = """() => [document.activeElement.id, document.activeElement.matches(':focus-visible'), Math.round(document.activeElement.getBoundingClientRect().top),
        document.activeElement.isConnected]"""
    before = page.evaluate(state)
    page.evaluate("load([101, 102, ...range(1, 40)])")
    page.wait_for_timeout(100)
    after = page.evaluate(state)
    found = page.evaluate("document.getAnimations().filter((one) => one.playState === 'running').length")
    check("keep: focus goes to the same button with its ring, and the page does not scroll",
          before[0] == after[0] and after[1] and after[3] and abs(before[2] - after[2]) <= 1, (before, after))
    check("keep: nothing moves or fades", found == 0, found)
    # focus out of sight: a scroll away from it is not undone
    page.evaluate("scrollTo({ top: 0, behavior: 'instant' })")
    page.evaluate("load(range(1, 41))")
    page.wait_for_timeout(100)
    found = page.evaluate("[scrollY, document.activeElement.id]")
    check("keep: focus that is out of sight does not pull the page to it", found == [0, after[0]], found)
    page.evaluate("load(range(30, 40))")
    page.wait_for_timeout(100)
    found = page.evaluate("[scrollY, document.activeElement.id]")
    check("keep: with its button gone, focus goes to the list and the page stays", found == [0, "list"], found)
    page.context.close()

    # The samples of the docs, each copied into an empty page
    page = open_sample(browser, "loading.html", "loading-keep", before=lambda page: page.clock.install())
    page.clock.run_for(1000)
    before = page.locator("li").count()
    page.clock.run_for(30_500)
    found = [before, page.locator("li").count(), page.locator("#stale").is_visible()]
    check("keep: the loading page's sample gets a new order 30 seconds later", found == [before, before + 1, False] and before and not page.problems,
          (found, page.problems[:2]))
    page.context.close()

    # Called again by a site's own code, the sample still goes on only once
    page = open_sample(browser, "loading.html", "loading-keep", added="window.load = load;", before=lambda page: page.clock.install())
    page.clock.run_for(1000)
    page.evaluate("load(); load(); load(); undefined")
    page.clock.run_for(1000)
    before = page.locator("li").count()
    page.clock.run_for(30_500)
    found = [before, page.locator("li").count()]
    check("keep: the loading page's sample called again three times asks once every 30 seconds", found[1] == before + 1 and before, found)
    page.context.close()

    page = open_sample(browser, "states.html", "states-keep")
    found = [page.get_by_text("No new orders").is_visible()]
    for _ in range(2):
        page.get_by_role("button", name="Check again").click()
        page.wait_for_timeout(500)
        found += [page.locator("li:visible").count(), page.get_by_text("No new orders").is_visible()]
    check("keep: the states page's sample goes from its empty message to the orders, and keeps them", found == [True, 1, False, 2, False] and not page.problems,
          (found, page.problems[:2]))
    page.context.close()


def loading(browser):
    region_states(browser)
    loading_keep(browser)
    waits["menu.html"] = 1.5
    # A modal dialog makes the rest of the page inert, so messages are read from inside it
    page = open_page(browser, "docs/button.html")
    page.wait_for_timeout(300)
    found = page.evaluate("""async () => {
        const dp = await import(new URL('../dist/js/depth-ui.js', location.href));
        const dialog = document.createElement('dialog');
        dialog.innerHTML = '<button type="button">Close</button>';
        document.body.append(dialog);
        const opened = new Promise((done) => dialog.addEventListener('toggle', done, { once: true }));
        dialog.showModal();
        await opened; // toggle comes a moment after showModal(); the library's capture listener has run by now
        const ready = !!dialog.querySelector('[role=status]');
        dp.announce('Saved');
        await new Promise((done) => setTimeout(done, 200));
        const inside = dialog.querySelector('[role=status]').textContent;
        dp.announce('Sent');
        dialog.close();
        await new Promise((done) => setTimeout(done, 200));
        return { ready, inside, page: document.getElementById('dp-status').textContent };
    }""")
    check("status: an open modal dialog has its own line", found["ready"], found)
    check("status: messages are read from inside an open modal dialog", found["inside"] == "Saved", found)
    check("status: a message said as the dialog closes is said again on the page", found["page"] == "Sent", found)
    page.context.close()
    for version in ("basic", "rendered"):
        for width in (375, 1280):
            for text in ("", "150"):
                name = f"{version} {width}px {text}"
                page = open_page(browser, SHOP, width, saved={"version": version, "text": text})
                region = page.locator("#food-region")
                page.wait_for_timeout(150)
                page.evaluate("document.querySelector('#food-region').scrollIntoView({ behavior: 'instant' })")
                page.wait_for_timeout(500)
                box = region.bounding_box()
                check(f"skeleton shows: {name}", region.get_attribute("data-dp-region") == "loading" and region.get_attribute("aria-busy") == "true")
                check(f"one loading message: {name}", page.locator("#dp-status").inner_text() == "Loading the menu")
                shape = page.evaluate("""() => { const s = getComputedStyle(document.querySelector('#food-region .dp-list-title'), '::after');
                    return [s.visibility, s.opacity, s.animationName, s.backgroundAttachment] }""")
                check(f"shimmer runs: {name}", shape[0] == "visible" and shape[1] == "1" and "dp-shimmer" in shape[2], shape)
                page.evaluate(SHIFT)
                page.wait_for_function("document.querySelector('#food-region').dataset.dpRegion === 'ready'")
                page.wait_for_timeout(200)
                after = region.bounding_box()
                # With large text on a phone lines wrap in ways nobody can know
                # beforehand, so there the size may differ by a line or two
                near = abs(box["height"] - after["height"])
                check(f"same size after loading: {name}", near < (1 if not text else box["height"] * 0.06), (box["height"], after["height"]))
                check(f"says it finished: {name}", page.locator("#dp-status").inner_text() == "Finished loading the menu, 8 items")
                check(f"no jump: {name}", page.evaluate("window.shift || 0") < (0.01 if not text else 0.05), page.evaluate("window.shift || 0"))
                page.context.close()

    waits.clear()
    for width in (375, 1280):
        page = open_page(browser, SHOP, width, before=lambda p: p.add_init_script(SHIFT))
        page.wait_for_timeout(1500)
        check(f"nothing jumps while the page starts: {width}px", page.evaluate("window.shift || 0") < 0.02, page.evaluate("window.shift || 0"))
        page.context.close()
    page = open_page(browser, SHOP, before=lambda p: p.add_init_script("""
        window.seen = 0;
        new MutationObserver(() => requestAnimationFrame(() => {
            const slot = document.querySelector('#food-region [data-dp-state=loading] .dp-list-title');
            if (slot && getComputedStyle(slot, '::after').opacity === '1') { window.seen += 1; }
        })).observe(document, { childList: true, subtree: true, attributes: true });"""))
    page.wait_for_function("document.querySelector('#food-region').dataset.dpRegion === 'ready'")
    check("a fast load shows no skeleton and says nothing", page.evaluate("window.seen") == 0 and page.locator("#dp-status").inner_text() == "",
          (page.evaluate("window.seen"), page.locator("#dp-status").inner_text()))
    page.context.close()

    # Error, then "Try again" from the keyboard
    page = open_page(browser, SHOP, expect_errors=True, before=lambda p: p.route("**/menu.html", lambda r: r.abort()))
    page.wait_for_selector("[data-dp-when=error]:not([hidden])")
    check("error is read out", page.locator("#dp-status").inner_text() == "Couldn't load the menu. Use the Try again button.")
    page.unroute("**/menu.html")
    page.locator("[data-dp-retry]").focus()
    page.keyboard.press("Enter")
    page.wait_for_function("document.querySelector('#food-region').dataset.dpRegion === 'ready'")
    check("retry works and keeps focus in the region", page.evaluate("document.querySelector('#food-region').contains(document.activeElement)"))
    page.context.close()

    page = open_page(browser, SHOP, before=lambda p: p.route("**/menu.html", lambda r: r.fulfill(body='<ul id="items"></ul>', content_type="text/html")))
    page.wait_for_selector("[data-dp-when=empty]:not([hidden])")
    check("empty state shows", page.locator("#food-region [data-dp-content]").is_hidden())
    page.context.close()

    # A part with things that would run: none of them may
    attack = """<ul id="items" onclick="window.ran = 'onclick'">
        <li class="dp-list-item" onmouseover="window.ran = 'onmouseover'">
            <img src="missing.webp" alt="" onerror="window.ran = 'onerror'">
            <a href=" JaVa&#9;Script:window.ran = 'link'" id="bad-link">Bad</a>
            <a href="about.html" id="good-link">Good</a>
            <script>window.ran = 'script'</script>
            <svg><a xlink:href="javascript:window.ran = 'svg'"><text>x</text></a></svg>
            <iframe srcdoc="<script>parent.ran = 'srcdoc'</script>"></iframe>
            <template id="held"><img src="missing.webp" alt="" onerror="window.ran = 'template'"><script>window.ran = 'template'</script>
                <template><a href="javascript:window.ran = 'nested'" onclick="window.ran = 'nested'">Bad</a></template></template>
        </li></ul>"""
    page = open_page(browser, SHOP, expect_errors=True, before=lambda p: p.route("**/menu.html", lambda r: r.fulfill(body=attack, content_type="text/html")))
    page.on("dialog", lambda d: d.dismiss())
    page.wait_for_function("document.querySelector('#food-region').dataset.dpRegion === 'ready'")
    page.hover("#food-region .dp-list-item")
    page.wait_for_timeout(300)
    left = page.evaluate("""() => [...document.querySelectorAll('#food-region *')].flatMap((e) =>
        [...e.attributes].filter((a) => a.name.startsWith('on') || a.name === 'srcdoc' || /^\\s*j\\s*a\\s*v\\s*a\\s*s\\s*c\\s*r\\s*i\\s*p\\s*t\\s*:/i.test(a.value))
            .map((a) => `${e.tagName} ${a.name}`).concat(e.tagName === 'SCRIPT' ? ['SCRIPT'] : []))""")
    check("a loaded part runs nothing", page.evaluate("window.ran || ''") == "" and not left, (page.evaluate("window.ran || ''"), left))
    held = page.evaluate("""() => {
        const outer = document.querySelector('#held').content;
        const inner = outer.querySelector('template').content;
        document.body.append(outer.cloneNode(true), inner.cloneNode(true));
        return [...outer.querySelectorAll('*'), ...inner.querySelectorAll('*')].map((e) => [e.tagName, ...e.getAttributeNames()].join(' '));
    }""")
    page.wait_for_timeout(300)
    check("what a template holds runs nothing when it is used", page.evaluate("window.ran || ''") == "" and held == ["IMG src alt", "TEMPLATE", "A"], held)
    check("a loaded part keeps safe links", page.get_attribute("#good-link", "href") == "about.html")
    refused = page.evaluate("""async () => {
        const { fetchHtml } = await import('/dist/js/depth-ui.js');
        const tries = ['https://example.com/menu.html', '//example.com/menu.html', 'javascript:alert(1)', 'data:text/html,<p id=items>'];
        return Promise.all(tries.map((a) => fetchHtml(a, '#items').then(() => 'read ' + a, () => 'refused')));
    }""")
    check("fetchHtml refuses other sites", set(refused) == {"refused"}, refused)
    page.context.close()

    # A redirect within the site, such as a folder getting its slash, is
    # followed. One to another site is refused, even when that site allows it
    # (made by the test server, since WebKit can't fake a redirect in a route)
    page = open_page(browser, SHOP)
    away = f"http://127.0.0.1:{elsewhere.server_port}/examples/coffee-shop/menu.html"
    moves.update({"moved-away.html": away, "moved-here.html": BASE + "examples/coffee-shop/menu.html"})
    moved = page.evaluate("""async () => {
        const { fetchHtml } = await import('/dist/js/depth-ui.js');
        const read = (address) => fetchHtml(address, '#items').then((part) => part ? 'read' : 'none', (e) => e.message);
        const plain = await fetch('moved-away.html').then((r) => r.url, (e) => e.message);
        return [await read('moved-here.html'), await read('moved-away.html'), plain];
    }""")
    check("fetchHtml follows a redirect within the site", moved[0] == "read", moved)
    check("fetchHtml refuses a redirect to another site", "only reads pages of this site" in moved[1] and moved[2] == away, moved)
    moves.clear()
    page.context.close()


def pictures(browser):
    waits["fig-light.webp"] = 1.2
    c = browser.new_context(viewport={"width": 1280, "height": 800})
    page = c.new_page()
    page.goto(BASE + SHOP, wait_until="commit")
    page.wait_for_selector(".dp-object[data-dp-state=loading]", state="attached")
    page.evaluate(SHIFT)
    before = page.locator(".dp-object").bounding_box()
    page.wait_for_selector(".dp-object[data-dp-live]", timeout=8000)
    check("object: shape, still and live have the same size", before == page.locator(".dp-object").bounding_box())
    check("object: no longer marked as loading", page.locator(".dp-object[data-dp-state]").count() == 0)
    check("object: nothing jumps", page.evaluate("window.shift || 0") < 0.01, page.evaluate("window.shift || 0"))
    page.context.close()
    waits.clear()

    asked = []
    page = open_page(browser, SHOP, saved={"version": "basic"}, before=lambda p: p.on("request", lambda r: asked.append(r.url)))
    page.wait_for_timeout(2500)
    check("Basic downloads no frames and no effects", not [u for u in asked if "sway" in u or "/effects/glass" in u or "/effects/tilt" in u], asked)
    page.context.close()


# One of each state, in a themed preview: on the page's own surface, a deep card and a spark card
FIELD_STATES = """<div class="dp-form">
<div class="dp-field"><label class="dp-field-label" for="t-bare">Bare <span class="dp-field-hint">(optional)</span></label>
  <input class="dp-input" id="t-bare" value="a"><p class="dp-field-hint">Untied hint</p></div>
<div class="dp-field"><input class="dp-input" id="t-readonly" aria-label="a" value="a" readonly></div>
<div class="dp-field"><input class="dp-input" id="t-disabled" aria-label="a" value="a" disabled></div>
<div class="dp-field"><div class="dp-input-group" id="t-group-off"><input class="dp-input" aria-label="a" value="a" disabled><span class="dp-input-group-text">kg</span></div></div>
<div class="dp-field"><input class="dp-input" id="t-wrong" aria-label="a" aria-invalid="true"></div>
<div class="dp-field"><textarea class="dp-input" id="t-area" aria-label="a"></textarea></div>
<div class="dp-field"><select class="dp-input" id="t-list" aria-label="a"><option>a</option></select></div>
<div class="dp-field"><div class="dp-input-group" id="t-group"><input class="dp-input" aria-label="a"><button type="button" class="dp-button dp-button--small">Go</button></div></div>
<div class="dp-field"><div class="dp-one-time-code" id="t-code"><input class="dp-one-time-code-input" aria-label="a" maxlength="4"></div></div>
<div class="dp-field"><div class="dp-choices"><label class="dp-choice"><input type="checkbox"><span id="t-chip">a</span></label>
  <label class="dp-choice"><input type="checkbox" aria-invalid="true"><span id="t-chip-wrong">a</span></label></div></div>
<div class="dp-field"><label class="dp-switch">a<input type="checkbox" role="switch" id="t-switch" aria-invalid="true"></label></div>
</div>"""

FIELD_LOOK = """() => {
    const look = (id) => { const s = getComputedStyle(document.getElementById(id));
        return { edge: s.borderTopStyle, width: s.borderTopWidth, color: s.borderTopColor, fill: s.backgroundColor, radius: s.borderTopLeftRadius,
                 ring: s.outlineStyle, shadow: s.boxShadow, code: [s.getPropertyValue('--dp-code-line'), s.getPropertyValue('--dp-code-fill')].join('|') }; };
    return Object.fromEntries([...document.querySelectorAll('[id^=t-]')].map((element) => [element.id, look(element.id)]));
}"""


# A form as written for 0.5.0: everything it shows is tied by hand, and it has what a page may hold besides
OLD_FORM = """<form class="dp-form" action="#">
<div class="dp-field dp-form-row" id="old-row"><label class="dp-field-label" for="old-first">First <!--a comment--></label>
  <input class="dp-input" id="old-first" required></div>
<div class="dp-field"><label class="dp-field-label" for="old-mail">Email</label>
  <input class="dp-input" id="old-mail" type="email" required aria-describedby="old-mail-hint">
  <p class="dp-field-hint" id="old-mail-hint">Only for this order.</p>
  <p class="dp-field-hint" style="display: none">Shown to members.</p>
  <p class="dp-field-error" hidden>That address is taken.</p></div>
<div class="dp-field"><label><input type="checkbox" name="terms" required> Terms</label>
  <label><input type="checkbox" name="news" checked> News</label></div>
<div class="dp-actions"><button class="dp-button" type="submit">Send</button></div>
</form>"""

# Every attribute of the form, and where its controls and words sit
OLD_FORM_LOOK = """() => { const form = document.querySelector('[data-doc-preview] form');
    return [...form.querySelectorAll('*')].map((e) => { const s = getComputedStyle(e), r = e.getBoundingClientRect(), o = form.getBoundingClientRect();
        const place = e.getClientRects().length ? [r.x - o.x, r.y - o.y, r.width].map(Math.round).join() : 'no box'; // a hidden one has no place to compare
        return [e.localName, [...e.attributes].map((a) => `${a.name}=${a.value}`).sort().join(' '), place, s.display, s.borderTopStyle, s.borderTopWidth, s.borderTopColor, s.backgroundColor]; }); }"""

# Both states at once, and a theme whose fields have no edge of their own
STATE_EDGES = """() => { const at = document.querySelector('[data-doc-preview]');
    at.innerHTML = `<div style="--dp-field-fill: #eee; --dp-field-line: transparent">
      <input class="dp-input" id="e-open"><input class="dp-input" id="e-readonly" readonly><input class="dp-input" id="e-disabled" disabled>
      <input class="dp-input" id="e-both" readonly disabled>
      <div class="dp-input-group" id="e-group"><input class="dp-input" readonly disabled></div>
      <div class="dp-input-group" id="e-group-disabled"><input class="dp-input" disabled></div>
      <div class="dp-one-time-code" id="e-code"><input class="dp-one-time-code-input" maxlength="4" disabled></div></div>`;
    const style = (id) => getComputedStyle(document.getElementById(id));
    return { edges: ['e-both', 'e-disabled', 'e-group', 'e-group-disabled'].map((id) => `${style(id).borderTopStyle} ${style(id).borderTopWidth}`),
             colors: ['e-open', 'e-readonly', 'e-disabled', 'e-group'].map((id) => style(id).borderTopColor),
             code: style('e-code').getPropertyValue('--dp-code-line') }; }"""


def field_keeps_old_forms(browser):
    """A form written for 0.5.0 stays as it was, and the two states keep their edges"""
    page = open_page(browser, "docs/form.html", reduced_motion="reduce")
    page.evaluate("(html) => { document.querySelector('[data-doc-preview]').innerHTML = html; }", OLD_FORM)
    before = page.evaluate(OLD_FORM_LOOK)
    page.evaluate("async () => (await import('../dist/js/depth-ui.js')).refresh(document.querySelector('[data-doc-preview]'))")
    after = page.evaluate(OLD_FORM_LOOK)
    changed = [pair for pair in zip(before, after) if pair[0] != pair[1]]
    check("fields: an older form keeps its attributes and its look, with hidden words left untied", len(before) == len(after) and not changed, changed[:3])
    columns = page.evaluate("getComputedStyle(document.getElementById('old-row')).gridTemplateColumns.split(' ').length")
    check("fields: a field that is also a form row keeps its columns", columns > 1, columns)
    found = page.evaluate(STATE_EDGES)
    check("fields: read only and disabled at once looks disabled", found["edges"][0] == found["edges"][1] and found["edges"][2] == found["edges"][3] and "dashed" in found["edges"][0], found["edges"])
    open_edge, *state_edges = found["colors"]
    check("fields: the states keep an edge when the field's own line is clear",
          open_edge == "rgba(0, 0, 0, 0)" and "rgba(0, 0, 0, 0)" not in state_edges and "transparent" not in found["code"], found)
    page.context.close()


def field_ties_what_shows(browser):
    """Only words a visitor can see are tied, as soon as they show, and a field in a popover keeps one error line"""
    page = open_page(browser, "docs/form.html", reduced_motion="reduce")
    page.evaluate("""async () => {
        document.querySelector('[data-doc-preview]').innerHTML = `
            <div class="dp-field"><label for="s-taken">Email</label><input class="dp-input" id="s-taken">
              <p class="dp-field-error" style="visibility: hidden">That address is taken</p></div>
            <div class="dp-field"><label for="s-late">Name</label><input class="dp-input" id="s-late"><p class="dp-field-hint" id="s-hint" hidden>As on your card</p></div>
            <form data-dp-form><div class="dp-field" popover id="s-field"><label for="s-empty">City</label><input class="dp-input" id="s-empty" required></div><button>Send</button></form>`;
        document.getElementById('s-late').addEventListener('input', (event) => { document.getElementById('s-hint').hidden = !event.target.value; });
        (await import('../dist/js/depth-ui.js')).refresh(document.querySelector('[data-doc-preview]'));
    }""")
    described = "(id) => document.getElementById(id).getAttribute('aria-describedby')"
    check("fields: an error that can't be seen isn't read out", page.evaluate(described, "s-taken") is None, page.evaluate(described, "s-taken"))
    page.fill("#s-late", "A")
    shown = page.evaluate(described, "s-late")
    page.fill("#s-late", "")
    check("fields: a hint the page shows while typing is tied at once, and let go once it hides", shown == "s-hint" and page.evaluate(described, "s-late") is None, shown)
    page.evaluate("""() => { document.getElementById('s-field').showPopover(); const form = document.querySelector('[data-doc-preview] form'); for (let n = 0; n < 3; n += 1) form.requestSubmit(); }""")
    lines = page.locator("#s-field .dp-field-error").count()
    check("fields: a field that is a popover gets one error line, however often it is sent", lines == 1, lines)
    page.context.close()


def field_structure(browser):
    """Every kind of field: what is tied to it, how each state shows and what the --dp-field- settings reach"""
    put = "([html, card]) => { const at = document.querySelector('[data-doc-preview]'); at.innerHTML = card ? `<div class=\"dp-card ${card}\">${html}</div>` : html; }"
    for card in ("", "dp-card--deep", "dp-card--spark"):
        name = card or "the page"
        page = open_page(browser, "docs/form.html", reduced_motion="reduce")
        page.evaluate(put, [FIELD_STATES, card])
        page.evaluate("async () => { const dp = await import('../dist/js/depth-ui.js'); dp.refresh(document.querySelector('[data-doc-preview]')); }")
        tied = page.evaluate("""() => (document.getElementById('t-bare').getAttribute('aria-describedby') || '').split(' ')
            .filter(Boolean).map((id) => document.getElementById(id).textContent)""")
        check(f"fields: a hint nobody tied is tied, the label's own mark isn't, on {name}", tied == ["Untied hint"], tied)
        found = page.evaluate(FIELD_LOOK)
        edges = [found[one]["edge"] for one in ("t-bare", "t-readonly", "t-disabled", "t-group-off")]
        check(f"fields: editable, read only and disabled have their own edge, on {name}", edges == ["solid", "double", "dashed", "dashed"], edges)
        check(f"fields: a wrong chip differs from a right one, on {name}", found["t-chip-wrong"]["shadow"] != found["t-chip"]["shadow"], found["t-chip-wrong"])
        check(f"fields: a wrong switch gets a ring, on {name}", found["t-switch"]["ring"] == "solid", found["t-switch"])
        if card:
            fill = found["t-group-off"]["fill"]
            check(f"fields: a disabled group keeps the card's color, on {name}", fill == "rgba(0, 0, 0, 0)", fill)
        page.context.close()

    for version in VERSIONS:
        page = open_page(browser, "docs/form.html", saved={"version": version}, reduced_motion="reduce")
        page.evaluate(put, [FIELD_STATES, ""])
        before = page.evaluate(FIELD_LOOK)
        page.evaluate("document.documentElement.setAttribute('style', '--dp-field-fill: rgb(1, 2, 3); --dp-field-line: rgb(4, 5, 6); --dp-field-radius: 7px')")
        page.wait_for_timeout(300)
        after = page.evaluate(FIELD_LOOK)
        boxes = {one: (after[one]["fill"], after[one]["color"], after[one]["radius"]) for one in ("t-bare", "t-area", "t-list", "t-group")}
        check(f"fields: the settings reach every box, {version}", all(box == ("rgb(1, 2, 3)", "rgb(4, 5, 6)", "7px") for box in boxes.values()), boxes)
        check(f"fields: the settings reach the code boxes, {version}", after["t-code"]["code"] == "rgb(4, 5, 6)|rgb(1, 2, 3)", after["t-code"]["code"])
        check(f"fields: the settings leave states and chips alone, {version}",
              after["t-disabled"]["fill"] == before["t-disabled"]["fill"] and after["t-chip"] == before["t-chip"], (after["t-disabled"], after["t-chip"]))
        page.context.close()

    if ENGINE == "chrome":  # WebKit has no forced colors
        page = open_page(browser, "docs/form.html", forced_colors="active", reduced_motion="reduce")
        page.evaluate(put, [FIELD_STATES, ""])
        found = page.evaluate(FIELD_LOOK)
        widths = [found[one]["width"] for one in ("t-wrong", "t-chip-wrong")]
        check("fields: in forced colors a wrong box has a thicker edge", widths == ["3px", "3px"] and found["t-bare"]["width"] != "3px", (widths, found["t-bare"]["width"]))
        page.context.close()

    for name, width, direction in (("320px", 320, "ltr"), ("right to left", 375, "rtl"), ("wide", 1280, "ltr")):
        page = open_page(browser, "docs/form.html", width, saved={"text": "150"} if width == 320 else None, reduced_motion="reduce")
        page.evaluate(f"document.documentElement.dir = '{direction}'")
        # Every example with its errors showing
        for button in page.locator(".doc-preview [type=submit]").all()[:2]:
            button.click()
        out = page.evaluate("""[...document.querySelectorAll('.doc-preview .dp-field > *')].filter((part) => { if (!part.getClientRects().length) return false;
            const outer = part.parentElement.getBoundingClientRect(), box = part.getBoundingClientRect();
            return box.left < outer.left - 1 || box.right > outer.right + 1; }).map((part) => part.outerHTML.slice(0, 80))""")
        check(f"fields: every part stays in its field, {name}", not out, out[:3])
        over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        check(f"fields: no sideways scroll with every kind, {name}", over <= 0, over)
        last = page.evaluate("[...document.querySelectorAll('.doc-preview .dp-field:has(> .dp-field-error:not(:empty))')].map((f) => f.lastElementChild.className)")
        check(f"fields: the error is last in its field, {name}", len(last) >= 3 and set(last) == {"dp-field-error"}, last)
        found = Axe().run(page).response["violations"]
        check(f"axe: every kind of field, with problems, {name}", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
        page.context.close()


# Forms to send with no button inside, one outside, and two to choose between. send() waits until the test answers it.
SEND_FORMS = """async () => {
    const dp = await import('/dist/js/depth-ui.js');
    document.body.insertAdjacentHTML('afterbegin', `
        <form id="none" class="dp-form"><input class="dp-input" name="q" aria-label="Question"></form>
        <form id="far" class="dp-form"><input class="dp-input" name="q" aria-label="Note"></form>
        <button type="submit" form="far" id="outside" class="dp-button">Send note</button>
        <form id="two" class="dp-form"><input class="dp-input" name="title" aria-label="Title">
            <button type="submit" name="do" value="draft" id="draft" class="dp-button">Save draft</button>
            <button type="submit" name="do" value="publish" id="publish" class="dp-button">Publish</button></form>`);
    window.sends = [];
    for (const id of ['none', 'far', 'two']) {
        dp.enhanceForm(document.getElementById(id), { send: (data) => new Promise((done) => window.sends.push({ data: [...data], done })) });
    }
}"""


# Two forms with an answer missing, one with send() and one that goes to its own action. In each, and outside it, a
# button that asks for no checks.
SKIP_FORMS = """async () => {
    const dp = await import('/dist/js/depth-ui.js');
    const form = (id) => `<form id="${id}" class="dp-form" action="/never">
            <div class="dp-field"><label class="dp-label" for="${id}-title">Title</label><input class="dp-input" id="${id}-title" name="title" required></div>
            <button type="submit" name="do" value="publish" class="dp-button">Publish</button>
            <button type="submit" name="do" value="draft" formnovalidate class="dp-button">Save draft</button></form>
        <button type="submit" form="${id}" name="do" value="far" formnovalidate class="dp-button" data-of="${id}">Save from here</button>`;
    document.body.innerHTML = `<main>${form('sends')}${form('goes')}</main>`;
    window.went = [];
    dp.enhanceForm(document.getElementById('sends'), { send: async (data) => void window.went.push(data.get('do')) });
    dp.enhanceForm(document.getElementById('goes'));
    document.addEventListener('submit', (event) => {
        if (event.target.id !== 'goes') return;
        if (!event.defaultPrevented) window.went.push(event.submitter.value);
        event.preventDefault();
    });
}"""


def form_button_skips_checks(browser):
    page = open_page(browser, SHOP, reduced_motion="reduce")
    page.evaluate(SKIP_FORMS)
    left = """(id) => { const form = document.getElementById(id); return {
        went: window.went.splice(0), invalid: form.dataset.dpState === 'invalid' || form.querySelectorAll('[aria-invalid]').length > 0,
        words: [...form.querySelectorAll('.dp-field-error')].map((line) => line.textContent).join('') }; }"""
    for form in ("sends", "goes"):
        inside, outside = page.locator(f"#{form} [value=draft]"), page.locator(f"[data-of={form}]")
        for name, button, value in (("in the form", inside, "draft"), ("outside it", outside, "far")):
            page.click(f"#{form} [value=publish]")
            failed = page.evaluate(left, form)
            button.click()
            page.wait_for_timeout(100)
            found = page.evaluate(left, form)
            check(f"form: a button that asks for no checks {name} skips them, and only that one: {form}",
                  failed["went"] == [] and failed["invalid"] and failed["words"] and found == {"went": [value], "invalid": False, "words": ""}, (failed, found))
    page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        document.body.innerHTML = `<dialog id="box" class="dp-dialog" aria-label="Sample"><form class="dp-form">
            <input class="dp-input" name="method" aria-label="Method" required>
            <button type="submit" class="dp-button">Send</button>
            <button type="submit" formmethod="dialog" formnovalidate class="dp-button">Cancel</button></form></dialog>`;
        dp.enhanceForm(document.querySelector('form'), { send: async () => void window.went.push('sent') });
        document.getElementById('box').showModal();
    }""")
    page.get_by_role("button", name="Cancel").click()
    page.wait_for_timeout(100)
    found = page.evaluate("[document.getElementById('box').open, went.length]")
    check("form: Cancel closes its dialog and sends nothing", found == [False, 0], found)
    check("form: no errors while skipping the checks", not page.problems, page.problems[:2])
    page.context.close()


def form_sends_without_saved_button(browser):
    page = open_page(browser, SHOP, reduced_motion="reduce")
    page.evaluate(SEND_FORMS)
    seen = """(id) => ({ sends: window.sends.length, state: document.getElementById(id).dataset.dpState,
        busy: [...document.querySelectorAll('[data-dp-busy]')].map((button) => button.id),
        data: window.sends.at(-1)?.data })"""

    def answer(form):
        page.evaluate("window.sends.at(-1)?.done()")
        page.wait_for_selector(f"#{form}[data-dp-state=sent]", timeout=2000)
        page.evaluate("window.sends.length = 0")

    for form, button in (("none", []), ("far", ["outside"])):
        page.press(f"#{form} input", "Enter")
        page.press(f"#{form} input", "Enter")
        found = page.evaluate(seen, form)
        check(f"form: Enter sends once, and only the button there is shows busy: {form}", found["sends"] == 1 and found["state"] == "sending" and found["busy"] == button, (found, page.problems))
        if found["sends"]:
            answer(form)
    page.click("#outside")
    page.click("#outside", force=True)  # it says it is disabled while it sends
    found = page.evaluate(seen, "far")
    check("form: a button outside the form sends once and shows busy", found["sends"] == 1 and found["busy"] == ["outside"], found)
    if found["sends"]:
        answer("far")
    page.click("#publish")
    page.click("#draft", force=True)
    found = page.evaluate(seen, "two")
    check("form: the pressed button's value goes along and it alone shows busy",
          found["sends"] == 1 and found["busy"] == ["publish"] and found["data"] == [["title", ""], ["do", "publish"]], found)
    answer("two")
    page.press("#two input", "Enter")
    found = page.evaluate(seen, "two")
    check("form: Enter counts as the first button", found["busy"] == ["draft"] and found["data"] == [["title", ""], ["do", "draft"]], found)
    answer("two")
    check("form: no button is left busy", page.locator("[data-dp-busy]").count() == 0 and not page.problems, page.problems)
    page.context.close()


# A form whose words come from the server's answer. "long" is one word wider than any phone.
ANSWER_FORM = """async () => {
    const dp = await import('/dist/js/depth-ui.js');
    document.body.innerHTML = `<main class="dp-card"><form class="dp-form">
        <div class="dp-field"><label class="dp-field-label" for="pick">Pick</label>
            <select class="dp-input" id="pick" name="pick"><option>ok</option><option>sold out</option><option>long</option></select></div>
        <button type="submit" class="dp-button">Send</button></form></main>`;
    const long = '<b>' + 'Cardamom'.repeat(12) + '</b>';
    dp.enhanceForm(document.querySelector('form'), {
        send: async (data) => {
            if (data.get('pick') === 'sold out') throw new Error('Refused', { cause: { message: 'The oat cookie is <b>sold out</b>.' } });
            return { words: data.get('pick') === 'long' ? long : 'Order 1042 received.' };
        },
        sent: (answer) => answer.words,
        failed: (error) => error.cause?.message
    });
    window.said = [];
    new MutationObserver(() => window.said.push(document.getElementById('dp-status').textContent))
        .observe(document.getElementById('dp-status') ?? (dp.announce(''), document.getElementById('dp-status')), { childList: true });
}"""


def form_shows_server_words(browser):
    page = open_page(browser, SHOP, 320, reduced_motion="reduce", expect_errors=True)
    page.evaluate(ANSWER_FORM)
    shown = """() => { const status = document.querySelector('.dp-form-status'); return [status.textContent, status.children.length,
        window.said.splice(0).filter((words) => words && words !== 'Sending')]; }"""
    for pick, words in (("ok", "Order 1042 received."), ("sold out", "The oat cookie is <b>sold out</b>."), ("long", "<b>" + "Cardamom" * 12 + "</b>")):
        page.select_option("#pick", pick)
        page.wait_for_timeout(200)
        page.evaluate("window.said.length = 0")
        page.click("form [type=submit]")
        page.wait_for_timeout(300)
        found = page.evaluate(shown)
        check(f"form: the server's words show as text and are read out once: {pick}", found == [words, 0, [words]], found)
    wide = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
    check("form: a long answer without spaces does not scroll the page sideways", wide[0] <= wide[1], wide)
    page.context.close()


def form_wraps_long_message(browser):
    for text in ("100%", "200%"):
        page = open_page(browser, SHOP, 320, reduced_motion="no-preference")
        page.evaluate("""async (text) => {
            const dp = await import('/dist/js/depth-ui.js');
            document.documentElement.style.fontSize = text;
            const word = 'Cardamom'.repeat(12);
            document.body.innerHTML = `<main><form class="dp-form"><div class="dp-field"><label class="dp-field-label" for="code">Code</label>
                <input class="dp-input" id="code" required data-dp-missing="${word}"></div>
                <button type="submit" class="dp-button">Send</button></form></main>`;
            dp.enhanceForm(document.querySelector('form'));
        }""", text)
        page.get_by_role("button", name="Send").click()
        found = page.evaluate("""() => [document.documentElement.scrollWidth, innerWidth,
            Math.round(document.querySelector('form').scrollWidth - document.querySelector('form').clientWidth)]""")
        check(f"form: a long word in a field's message wraps at 320 px with {text} text", found[0] <= found[1] and found[2] <= 0, found)
        page.context.close()


def form_follows_outside_field(browser):
    page = open_page(browser, SHOP, reduced_motion="reduce")
    page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        document.body.innerHTML = `<main><form id="split" class="dp-form">
                <div class="dp-field"><label class="dp-field-label" for="near">Name</label><input class="dp-input" id="near" required></div>
                <button type="submit" class="dp-button">Send</button></form>
            <div class="dp-field"><label class="dp-field-label" for="away">Phone</label><input class="dp-input" id="away" form="split" required></div></main>`;
        dp.enhanceForm(document.querySelector('form'));
    }""")
    seen = """() => ({ line: document.getElementById('away').closest('.dp-field').querySelector('.dp-field-error').textContent,
        marked: document.getElementById('away').hasAttribute('aria-invalid'), summary: document.querySelector('.dp-form-status').textContent })"""
    page.click("#split [type=submit]")
    page.click("#split [type=submit]")
    before = page.evaluate(seen)
    page.fill("#away", "555 0100")
    after = page.evaluate(seen)
    check("form: a field outside the form loses its message once its answer is right", bool(before["line"]) and before["marked"]
          and after["line"] == "" and not after["marked"], (before, after))
    check("form: the summary follows a field outside the form", before["summary"].startswith("2 answers") and after["summary"].startswith("1 answer needs"), (before, after))
    page.context.close()


# A required, empty field in each kind of closed fold. Names and words are samples.
def sample_field(name, value=""):
    return (f'<div class="dp-field"><label class="dp-field-label" for="{name}">{name}</label>'
            f'<input class="dp-input" id="{name}" name="{name}" value="{value}" required></div>')


def sample_fold(inside, name=""):
    return f'<details class="dp-fold"{f' name="{name}"' if name else ""}><summary>More</summary>{inside}</details>'


def sample_tabs(inside):
    return ('<div class="dp-tabs"><div class="dp-tabs-list" aria-label="Sample"><a class="dp-tabs-tab" href="#one">One</a>'
            '<a class="dp-tabs-tab" href="#two">Two</a></div><section class="dp-tabs-panel" id="one"><p>Sample</p></section>'
            f'<section class="dp-tabs-panel" id="two">{inside}</section></div>')


FOLDED_FIELDS = {
    "in a fold": sample_fold(sample_field("code")),
    "in a fold without dp-fold": f'<details><summary>More</summary>{sample_field("code")}</details>',
    "in a fold in a fold": sample_fold(sample_fold(sample_field("code"))),
    "in a fold in a tab": sample_tabs(sample_fold(sample_field("code"))),
    "in a tab in a fold": sample_fold(sample_tabs(sample_field("code"))),
    "in folds that share a name": sample_fold(sample_field("near", "Sample"), "one") + sample_fold(sample_field("code"), "one"),
    "the first of two, in folds that share a name": sample_fold(sample_field("code"), "one") + sample_fold(sample_field("other"), "one"),
}


def form_opens_folds(browser):
    page = open_page(browser, SHOP, reduced_motion="reduce")
    for where, fields in FOLDED_FIELDS.items():
        page.evaluate("""async (html) => {
            const dp = await import('/dist/js/depth-ui.js');
            document.body.innerHTML = `<main><form class="dp-form">${html}<button type="submit" class="dp-button">Send</button></form></main>`;
            dp.start({ panel: false });
            dp.enhanceForm(document.querySelector('form'), { send: async () => {} });
        }""", fields)
        page.get_by_role("button", name="Send").click()
        page.wait_for_timeout(200)
        found = page.evaluate("""() => { const field = document.getElementById('code');
            return [document.activeElement.id, field.checkVisibility(), field.closest('.dp-field').querySelector('.dp-field-error').textContent]; }""")
        check(f"form: the wrong field is shown and gets focus: {where}", found == ["code", True, "Please fill this in."], found)
    check("form: no errors while opening folds", not page.problems, page.problems[:2])
    page.context.close()


# An order form whose server refuses when the test says so. Names and words are samples.
ORDER_FORM = """async ([before, after]) => {
    const dp = await import('/dist/js/depth-ui.js');
    document.body.innerHTML = `<main><form class="dp-form">${before}
        <div class="dp-field"><label class="dp-field-label" for="name">Name on the order</label><input class="dp-input" id="name" name="name" value="Sample" required></div>
        <div class="dp-field"><label class="dp-field-label" for="quantity">How many</label><input class="dp-input" id="quantity" name="quantity" value="9" required></div>
        ${after}<button type="submit" class="dp-button">Send</button></form></main>`;
    dp.start({ panel: false });
    window.sends = 0;
    dp.enhanceForm(document.querySelector('form'), {
        send: () => new Promise((resolve, reject) => {
            window.sends++;
            window.refuse = (cause) => reject(new Error('Refused', { cause }));
        }),
        failed: (error) => error.cause.message,
        fieldErrors: (error) => error.cause.errors
    });
    window.said = [];
    dp.announce('');
    new MutationObserver(() => window.said.push(document.getElementById('dp-status').textContent))
        .observe(document.getElementById('dp-status'), { childList: true });
}"""

BOTH_WRONG = {"errors": {"quantity": "Order 1 to 6 at a time.", "name": "Tell us whose order it is."}}
ONE_WRONG = {"errors": {"quantity": "Order 1 to 6 at a time."}}
BOTH_SUMMARY = "2 answers need a look: Name on the order, How many."

# What a visitor has after an answer
ANSWERED = """() => { const line = (id) => document.getElementById(id)?.closest('.dp-field').querySelector('.dp-field-error')?.textContent ?? '';
    return { focus: document.activeElement.id || document.activeElement.localName, name: line('name'), quantity: line('quantity'),
        form: document.querySelector('.dp-form-status').textContent, state: document.querySelector('form').dataset.dpState,
        heard: window.said.splice(0).filter((words) => words && words !== 'Sending'), sends: window.sends }; }"""


def order_page(browser, before="", after="", **context):
    page = open_page(browser, SHOP, reduced_motion="no-preference", expect_errors=True, **context)
    page.evaluate(ORDER_FORM, [before, after])
    page.wait_for_timeout(200)
    page.evaluate("window.said.length = 0")
    return page


def refuse_order(page, cause):
    page.wait_for_function("typeof window.refuse === 'function'")
    page.evaluate("(cause) => { const refuse = window.refuse; window.refuse = undefined; refuse(cause); }", cause)
    page.wait_for_timeout(300)
    return page.evaluate(ANSWERED)


def send_order(page, cause):
    page.get_by_role("button", name="Send").click()
    return refuse_order(page, cause)


def form_shows_field_errors(browser):
    page = order_page(browser)
    found = send_order(page, BOTH_WRONG)
    check("form fields: two messages from the server, the summary read once, focus on the first in page order",
          found == {"focus": "name", "name": "Tell us whose order it is.", "quantity": "Order 1 to 6 at a time.", "form": BOTH_SUMMARY,
                    "state": "error", "heard": [BOTH_SUMMARY], "sends": 1}, found)
    described = page.evaluate("document.getElementById(document.getElementById('name').getAttribute('aria-describedby')).textContent")
    check("form fields: the message is tied to its control", described == "Tell us whose order it is.", described)
    found = send_order(page, {**BOTH_WRONG, "message": "The oat cookie is sold out."})
    check("form fields: the general words come before the summary", found["heard"] == [f"The oat cookie is sold out. {BOTH_SUMMARY}"], found)
    check_axe(page, "form fields: a refused form")
    found = send_order(page, ONE_WRONG)
    check("form fields: one message leaves the line empty, moves focus and says nothing more",
          found["focus"] == "quantity" and found["form"] == "" and found["heard"] == [], found)
    for turn in ("once", "again"):
        page.locator("#quantity").press("Enter")
        found = refuse_order(page, ONE_WRONG)
        line = "1 answer needs a look: How many."
        check(f"form fields: the same answer refused {turn} is named and read out, for focus does not move",
              found["focus"] == "quantity" and found["form"] == line and found["heard"] == [f"{line} Order 1 to 6 at a time."], found)
    page.context.close()


def form_keeps_place_on_late_answer(browser):
    page = order_page(browser)
    page.get_by_role("button", name="Send").click()
    page.locator("#quantity").focus()
    found = refuse_order(page, {"errors": {"name": "Tell us whose order it is."}, "message": "Sold out."})
    line = "Sold out. 1 answer needs a look: Name on the order."
    check("form fields: a visitor who went elsewhere keeps their place, sees the field named and hears why",
          found["focus"] == "quantity" and found["form"] == line and found["heard"] == [f"{line} Tell us whose order it is."], found)
    page.get_by_role("button", name="Send").click()
    page.locator("#quantity").fill("2")
    found = refuse_order(page, BOTH_WRONG)
    check("form fields: an answer changed since the press gets no message", found["quantity"] == "" and found["name"] and found["focus"] == "quantity", found)
    page.context.close()


def form_in_closing_dialog(browser):
    """The server refuses after the visitor has closed the dialog with the form, or while it is still leaving"""
    put_in_dialog = """() => { const form = document.querySelector('form');
        const dialog = Object.assign(document.createElement('dialog'), { className: 'dp-dialog' });
        form.replaceWith(dialog); dialog.append(form); dialog.showModal(); }"""
    page = order_page(browser)
    page.evaluate(put_in_dialog)
    page.get_by_role("button", name="Send").click()
    page.keyboard.press("Escape")
    # It closes once its motion is over, and only then does focus have its place
    page.wait_for_function("!document.querySelector('dialog').open && document.activeElement !== document.body")
    before = page.evaluate("document.activeElement.localName")
    found = refuse_order(page, BOTH_WRONG)
    is_open = page.evaluate("document.querySelector('dialog').open")
    check("form fields: a dialog closed meanwhile stays closed, focus stays, and the words wait in it",
          not is_open and found["focus"] == before and found["form"] == BOTH_SUMMARY and found["name"], (is_open, before, found))
    page.context.close()

    page = order_page(browser)
    page.evaluate(put_in_dialog)
    page.get_by_role("button", name="Send").click()
    page.wait_for_function("typeof window.refuse === 'function'")
    page.evaluate("""async (cause) => { const dp = await import('/dist/js/depth-ui.js');
        dp.hide(document.querySelector('dialog')); window.refuse(cause); }""", ONE_WRONG)
    page.wait_for_function("!document.querySelector('dialog').open")
    page.wait_for_timeout(300)
    found = page.evaluate(ANSWERED)
    line = "1 answer needs a look: How many."
    check("form fields: an answer that comes while its dialog closes names the field, and is read out",
          found["form"] == line and found["heard"] == [f"{line} Order 1 to 6 at a time."], found)
    page.context.close()


def form_field_errors_go_on_change(browser):
    for how in ("a click", "Enter", "a tap"):
        page = order_page(browser, **({"has_touch": True} if how == "a tap" else {}))
        send_order(page, BOTH_WRONG)
        quantity = page.locator("#quantity")
        quantity.fill("")
        quantity.press_sequentially("2")
        typing = page.evaluate(ANSWERED)
        check(f"form fields: the message stays while the answer is typed, before {how}", typing["quantity"] == "Order 1 to 6 at a time.", typing)
        send = page.get_by_role("button", name="Send")
        if how == "Enter":
            quantity.press("Enter")
        elif how == "a tap":
            send.tap()
        else:
            send.click()
        page.wait_for_timeout(200)
        found = page.evaluate(ANSWERED)
        check(f"form fields: {how} right after fixing a field sends once, with the old messages gone",
              found["sends"] == 2 and found["quantity"] == "" and found["name"] == "" and found["form"] == "", found)
        found = refuse_order(page, ONE_WRONG)
        marked = page.evaluate("document.getElementById('quantity').getAttribute('aria-invalid')")
        check(f"form fields: the same field refused again after {how} has its message and mark",
              found["quantity"] == "Order 1 to 6 at a time." and marked == "true", (found, marked))
        page.context.close()

    page = order_page(browser, after='<button type="button" class="dp-button" id="other" onclick="window.pressed = true">Other</button>')
    send_order(page, BOTH_WRONG)
    page.locator("#name").fill("Sample Robin")
    page.locator("#other").click()
    page.wait_for_timeout(100)
    found = page.evaluate(ANSWERED)
    check("form fields: a press that takes focus away reaches its button, and then the message goes",
          page.evaluate("window.pressed === true") and found["name"] == "" and found["form"] == "1 answer needs a look: How many.", found)
    page.locator("#quantity").focus()
    page.keyboard.type("1")
    page.keyboard.press("Tab")
    found = page.evaluate(ANSWERED)
    check("form fields: Tab away from a fixed field takes its message and the summary", found["quantity"] == "" and found["form"] == "", found)
    page.context.close()


def form_field_errors_reach_every_kind(browser):
    choices = "".join(f'<label class="dp-choice"><input type="radio" name="size" value="{value}" {"checked" if value == "Large" else ""}><span>{value}</span></label>'
                      for value in ("Small", "Large"))
    group = f'<fieldset class="dp-field"><legend>Size</legend><div class="dp-choices">{choices}</div></fieldset>'
    page = order_page(browser, before=sample_fold(group))
    found = send_order(page, {"errors": {"size": "Sold out in that size."}})
    seen = page.evaluate("""() => [document.activeElement.value, document.querySelector('details').open, document.activeElement.checkVisibility(),
        document.querySelectorAll('[aria-invalid]').length, document.querySelector('fieldset .dp-field-error').textContent]""")
    check("form fields: a refused radio group in a closed fold opens, is marked once and focuses the chosen one",
          seen == ["Large", True, True, 2, "Sold out in that size."] and found["form"] == "", (seen, found))
    page.get_by_role("radio", name="Small").check()
    left = page.evaluate("[document.querySelectorAll('[aria-invalid]').length, document.querySelector('fieldset .dp-field-error').textContent]")
    check("form fields: choosing another one takes the group's message away", left == [0, ""], left)
    page.context.close()

    word = "Cardamom" * 12
    page = open_page(browser, SHOP, 320, reduced_motion="no-preference", expect_errors=True)
    page.evaluate(ORDER_FORM, ["", ""])
    found = send_order(page, {"errors": {"name": f"<b>{word}</b>"}, "message": word})
    wide = page.evaluate("[document.documentElement.scrollWidth, innerWidth, document.querySelectorAll('.dp-field-error b').length]")
    check("form fields: a server's long word with HTML is text, and does not widen the page",
          found["name"] == f"<b>{word}</b>" and wide[0] <= wide[1] and wide[2] == 0, (found, wide))
    page.context.close()


def form_docs_server_answer(browser):
    """The example on the form page works in the page, and copied into an empty one without a server"""
    docs = open_page(browser, "docs/form.html", reduced_motion="no-preference", expect_errors=True)
    example = docs.locator('[data-doc-example="server-answer"]')
    copied = example.locator("[data-doc-code] code").inner_text() + example.locator('[aria-label^="Script code"] code').first.inner_text()
    # the example loads the library from the CDN; here it is the one just built
    copied = copied.replace("https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@0.7/dist", BASE + "dist")
    empty = open_page(browser, SHOP, reduced_motion="no-preference", expect_errors=True)
    empty.route("**/copied.html", lambda route: route.fulfill(content_type="text/html", body=f'<!doctype html><html lang="en"><title>Sample</title>{copied}'))
    empty.goto(BASE + "copied.html")
    empty.wait_for_selector(".dp-form-status", state="attached")
    for where, page, form in (("on the page", docs, example), ("copied into an empty page", empty, empty)):
        send = form.get_by_role("button", name="Send the order")
        send.click()
        page.wait_for_function("document.querySelector('#order').dataset.dpState === 'error'")
        found = [page.locator("#order .dp-form-status").inner_text(), page.locator("#order .dp-field-error").all_inner_texts()]
        check(f"form docs: the server's answer shows at the fields {where}",
              found == ["Nothing was ordered. 2 answers need a look: Name on the order, How many.",
                        ["There is already an order under this name.", "Order 1 to 6 at a time."]], found)
        page.locator("#order [name=quantity]").fill("2")
        send.click()
        page.wait_for_function("document.querySelector('#order').dataset.dpState === 'sent'")
        said = page.locator("#order .dp-form-status").inner_text()
        check(f"form docs: a right answer is sent {where}", said == "Order 1042 is saved.", said)
    docs.context.close()
    empty.context.close()


# A site's own growing fold, the usual way, without a class of ours
GROWING_DETAILS = """<style>:root { interpolate-size: allow-keywords; }
    details.grows::details-content { block-size: 0; overflow: clip; transition: block-size 0.4s, content-visibility 0.4s allow-discrete; }
    details.grows[open]::details-content { block-size: auto; }</style>"""


def motion_folds():
    """Folds that open with motion on: by kind, what is in the form"""
    tall = sample_field("near", "Sample") + '<div style="block-size: 300px">Sample</div>'
    return {
        "in a dp-fold": sample_fold(sample_field("code")),
        "in a fold in a fold": sample_fold(sample_fold(sample_field("code"))),
        "in a fold in a tab": sample_tabs(sample_fold(sample_field("code"))),
        "in a site's own growing details": GROWING_DETAILS + f'<details class="grows"><summary>More</summary>{sample_field("code")}</details>',
        "in a fold below one that closes": (f'<details class="dp-fold" name="one" open><summary>First</summary>{tall}</details>'
                                            f'<div style="block-size: 500px">Sample</div>' + sample_fold(sample_field("code"), "one")),
    }


# Where the wrong field is once focus has had time to arrive
ARRIVED = """() => { const field = document.getElementById('code'); const box = field.getBoundingClientRect();
    return [document.activeElement.id, box.top >= 0 && box.bottom <= innerHeight,
        field.closest('.dp-field').querySelector('.dp-field-error')?.textContent ?? '']; }"""


def form_opens_folds_in_motion(browser):
    """One press of Send reaches a folded field with motion on, by our own check and by the server's word"""
    for by, words in (("our check", "Please fill this in."), ("the server", "This code has expired.")):
        for where, fields in motion_folds().items():
            page = open_page(browser, SHOP, 800, 500, reduced_motion="no-preference")
            if by == "the server":
                fields = fields.replace('name="code" value="" required', 'name="code" value="SAMPLE"')
            page.evaluate("""async ([html, words]) => {
                const dp = await import('/dist/js/depth-ui.js');
                document.body.innerHTML = `<main><form class="dp-form">${html}<div style="block-size: 600px">Sample</div>
                    <button type="submit" class="dp-button">Send</button></form></main>`;
                dp.start({ panel: false });
                dp.enhanceForm(document.querySelector('form'), {
                    send: async () => { throw new Error('Refused', { cause: { errors: { code: words } } }); },
                    fieldErrors: (error) => error.cause.errors
                });
            }""", [fields, words])
            page.wait_for_timeout(600)
            page.get_by_role("button", name="Send").click()
            page.wait_for_timeout(900)
            found = page.evaluate(ARRIVED)
            check(f"form, with motion: one press reaches the field {where}, by {by}", found == ["code", True, words], found)
            page.context.close()


def form_follows_a_waiting_visitor(browser):
    # typing goes on in the field where Enter was pressed, as the answer arrives
    page = order_page(browser)
    page.locator("#name").press("Enter")
    page.wait_for_function("typeof window.refuse === 'function'")
    page.locator("#name").press("End")
    page.keyboard.type(" and")
    page.evaluate("setTimeout(() => window.refuse({ errors: { quantity: 'Order 1 to 6 at a time.' } }), 100)")
    page.keyboard.type(" Robin typed on", delay=30)
    page.wait_for_timeout(300)
    found = page.evaluate("[document.activeElement.id, document.getElementById('name').value, document.getElementById('quantity').value]")
    check("form fields: every letter typed while the answer arrives stays in its field",
          found == ["name", "Sample and Robin typed on", "9"], found)
    page.context.close()

    # a site that disables its button while it sends drops the focus on the page
    page = order_page(browser)
    page.evaluate("""() => { const button = document.querySelector('[type=submit]');
        button.addEventListener('click', () => setTimeout(() => (button.disabled = true))); }""")
    page.get_by_role("button", name="Send").click()
    page.wait_for_function("document.activeElement === document.body")
    found = refuse_order(page, ONE_WRONG)
    check("form fields: focus that fell to the page still goes to the wrong field", found["focus"] == "quantity", found)
    page.context.close()


def form_field_errors_go_without_a_mouseup(browser):
    # a drag ends with dragend and no mouseup
    page = order_page(browser, after='<a id="dragged" href="#sample" draggable="true">Drag me</a><div id="drop" style="block-size: 60px">Sample</div>')
    send_order(page, BOTH_WRONG)
    page.locator("#dragged").drag_to(page.locator("#drop"))
    page.locator("#quantity").focus()
    page.keyboard.type("1")
    page.keyboard.press("Tab")
    page.wait_for_timeout(100)
    found = page.evaluate(ANSWERED)
    check("form fields: after a drag a message still goes on change", found["quantity"] == "", found)
    page.context.close()

    # a mask that writes the value itself keeps change from firing in WebKit
    page = order_page(browser)
    send_order(page, BOTH_WRONG)
    page.evaluate("document.getElementById('quantity').addEventListener('input', (event) => (event.target.value = event.target.value.slice(0, 2)))")
    page.locator("#quantity").focus()
    page.keyboard.press("End")
    page.keyboard.type("1")
    page.keyboard.press("Tab")
    page.wait_for_timeout(100)
    found = page.evaluate(ANSWERED)
    check("form fields: a field whose mask writes the value loses its message on leaving it", found["quantity"] == "", found)
    page.context.close()


def form_survives_a_redraw(browser):
    # a framework draws the inside of the form anew while it sends
    page = order_page(browser)
    page.get_by_role("button", name="Send").click()
    page.evaluate("() => { const form = document.querySelector('form'); form.innerHTML = form.innerHTML; }")
    found = refuse_order(page, BOTH_WRONG)
    lines = page.locator("form .dp-form-status").count()
    busy = page.locator("form [data-dp-busy], form [aria-disabled]").count()
    check("form redraw: one form line with the summary, the messages at the new fields, no button left busy",
          lines == 1 and found["form"] == BOTH_SUMMARY and found["name"] and found["focus"] == "name" and not busy, (lines, busy, found))
    page.context.close()

    page = order_page(browser)
    page.get_by_role("button", name="Send").click()
    page.evaluate("() => { document.body.tabIndex = -1; document.querySelector('form').remove(); window.said.splice(0); }")
    page.wait_for_function("typeof window.refuse === 'function'")
    page.evaluate("(cause) => window.refuse(cause)", BOTH_WRONG)
    page.wait_for_timeout(300)
    found = page.evaluate("[window.said.filter(Boolean), document.activeElement.localName]")
    check("form redraw: a form taken off the page while it sends is not read out and moves no focus",
          found == [[], "body"] and not page.problems, (found, page.problems))
    page.context.close()


def form_takes_names_not_ids(browser):
    # the id of one control is the name of another: a server goes by names
    town = ('<div class="dp-field"><label class="dp-field-label" for="town">Town</label><input class="dp-input" id="town" name="city"></div>'
            '<div class="dp-field"><label class="dp-field-label" for="zip">Area</label><input class="dp-input" id="zip" name="town"></div>')
    page = order_page(browser, after=town)
    warned = []
    page.on("console", lambda message: message.type == "warning" and warned.append(message.text))
    send_order(page, {"errors": {"town": "We don't deliver there.", "name": "Tell us whose order it is."}})
    found = page.evaluate("[...document.querySelectorAll('[aria-invalid]')].map((control) => control.id)")
    check("form names: a server's name that is another control's id marks the control of that name", found == ["name", "zip"] and not warned, (found, warned))
    page.evaluate("async () => (await import('/dist/js/depth-ui.js')).enhanceForm(document.querySelector('form'), { Sent: 'Thanks.' })")
    page.wait_for_timeout(100)
    check("form names: a mistyped option is answered with the nearest one", any('no option "Sent". Did you mean sent?' in one for one in warned), warned)
    page.context.close()


def form_keeps_a_draft(browser):
    page = open_page(browser, SHOP, 375, 500, reduced_motion="reduce")
    page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        document.body.innerHTML = `<main><div style="block-size: 600px"></div><form class="dp-form">
            <div class="dp-field"><label class="dp-field-label" for="note">Note</label><textarea class="dp-input" id="note" name="note"></textarea></div>
            <div class="dp-actions"><button type="submit" class="dp-button" name="do" value="send">Send</button>
            <button type="submit" class="dp-button" name="do" value="draft" formnovalidate data-dp-keep-answers>Save draft</button></div>
            </form><div style="block-size: 600px"></div></main>`;
        window.went = [];
        window.resets = 0;
        const form = document.querySelector('form');
        form.addEventListener('reset', () => window.resets++);
        dp.enhanceForm(form, { send: async (data) => void window.went.push(data.get('do')), sent: (answer, data) => (data.get('do') === 'draft' ? 'Draft saved.' : 'Sent.') });
    }""")
    seen = """() => ({ note: document.getElementById('note').value, words: document.querySelector('.dp-form-status').textContent,
        state: document.querySelector('form').dataset.dpState ?? null, focus: document.activeElement.value || document.activeElement.id,
        scroll: Math.round(scrollY), resets: window.resets })"""
    page.fill("#note", "Sample note")
    draft = page.get_by_role("button", name="Save draft")
    draft.scroll_into_view_if_needed()
    draft.focus()
    before = page.evaluate(seen)
    draft.press("Enter")
    page.wait_for_timeout(200)
    after = page.evaluate(seen)
    check("form: after Save draft the answers, the focus and the scroll place stay", after == {**before, "words": "Draft saved.", "state": "sent"}, (before, after))
    page.fill("#note", "Sample note, changed")
    changed = page.evaluate(seen)
    check("form: the next change takes the draft words away", changed["words"] == "" and changed["state"] is None, changed)
    page.get_by_role("button", name="Send").click()
    page.wait_for_timeout(200)
    sent = page.evaluate(seen)
    check("form: another button empties the form", sent["note"] == "" and sent["resets"] == 1 and sent["words"] == "Sent.", sent)
    for script, resets in (("form.requestSubmit()", 2), ("form.requestSubmit(form.querySelector('[data-dp-keep-answers]'))", 2)):
        page.fill("#note", "Sample note")
        page.evaluate(f"(form => {script})(document.querySelector('form'))")
        page.wait_for_timeout(200)
        found = page.evaluate(seen)
        check(f"form: a script keeps the answers only by naming such a button: {script[:40]}", found["resets"] == resets, found)
    page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        dp.enhanceForm(document.querySelector('form'), { send: () => new Promise((done) => setTimeout(done, 400)), sent: 'Draft saved.' });
    }""")
    page.fill("#note", "Sample note")
    draft.click()
    page.locator("#note").press_sequentially(", and more")
    page.wait_for_timeout(700)
    typed = page.evaluate(seen)
    said = page.locator("#dp-status").text_content()
    check("form: typing while a draft is sent: the words are read out and don't stay", (typed["words"], typed["state"], said) == ("", None, "Draft saved."), (typed, said))
    check("form: no errors while keeping a draft", not page.problems, page.problems[:2])
    page.context.close()


def forms(browser):
    # Fields, choices and errors on a deep or spark card take the card's colors and stay readable
    page = open_page(browser, SHOP, reduced_motion="reduce")
    fails = page.evaluate("() => {" + COLOR_MATH + """
        const controls = '<input class="dp-input" value="a" placeholder="b"><textarea class="dp-input">a</textarea><select class="dp-input"><option>a</option></select>'
            + '<input class="dp-input" value="a" disabled><input class="dp-input" value="a" aria-invalid="true">'
            + '<input class="dp-input" value="a" readonly>'
            + ['', 'checked', 'disabled', 'checked disabled'].map((state) => `<label class="dp-choice"><input type="checkbox" ${state}><span>a</span></label>`).join('')
            + '<p class="dp-field-error">a</p>';
        const holder = document.createElement('div');
        holder.innerHTML = ['deep', 'spark'].map((tone) => `<div class="dp-card dp-card--${tone}">${controls}</div>`).join('');
        document.body.append(holder);
        const fails = new Set();
        const resolve = (card, color) => { const probe = card.appendChild(document.createElement('i')); probe.style.color = color;
            const found = rgba(getComputedStyle(probe).color); probe.remove(); return found; };
        // What is behind a chip or an error: the card's color, or both ends of the gradient a Rendered deep card paints instead
        const surfaces = (card) => {
            const own = rgba(getComputedStyle(card).backgroundColor);
            return own[3] === 255 ? [own] : ['var(--dp-deep)', 'color-mix(in oklab, var(--dp-deep) 88%, #fff)'].map((color) => resolve(card, color));
        };
        eachSetting((version, name) => {
            for (const control of holder.querySelectorAll('.dp-input')) {
                const style = getComputedStyle(control), fill = rgba(style.backgroundColor);
                const pairs = [['text', style.color, 4.5], ['border', style.borderTopColor, 3]];
                if (control.placeholder) pairs.push(['placeholder', getComputedStyle(control, '::placeholder').color, 4.5]);
                for (const [what, color, need] of pairs) {
                    const found = fill[3] < 255 ? 0 : ratio(over(rgba(color), fill), fill);
                    if (found < need) fails.add(`${name} ${control.parentElement.classList[1]} ${control.outerHTML.slice(1, 40)}: ${what} ${found.toFixed(2)} < ${need}`);
                }
            }
            for (const mark of holder.querySelectorAll('.dp-choice span, .dp-field-error')) {
                const style = getComputedStyle(mark), chip = mark.matches('span'), own = rgba(style.backgroundColor);
                const state = chip ? [...mark.previousElementSibling.attributes].map((a) => a.name).filter((n) => n !== 'type').join(' ') : 'error';
                for (const card of surfaces(mark.closest('.dp-card'))) {
                    const fill = chip ? own : card;
                    const pairs = [['text', ratio(rgba(style.color), fill), 4.5]];
                    if (chip) pairs.push(['border', ratio(rgba(style.borderTopColor), card), 3]);
                    if (state === 'checked') pairs.push(['checked against the card', ratio(fill, card), 3]);
                    for (const [what, found, need] of pairs) {
                        if (fill[3] < 255 || found < need) fails.add(`${name} ${mark.closest('.dp-card').classList[1]} ${state || 'choice'}: ${what} ${found.toFixed(2)} < ${need}`);
                    }
                }
            }
        });
        return [...fails];
    }""")
    check("form: fields, choices and errors on deep and spark cards are readable", not fails, (len(fails), fails[:6]))
    page.context.close()
    field_structure(browser)
    field_keeps_old_forms(browser)
    field_ties_what_shows(browser)
    form_sends_without_saved_button(browser)
    form_button_skips_checks(browser)
    form_shows_server_words(browser)
    form_follows_outside_field(browser)
    form_opens_folds(browser)
    form_opens_folds_in_motion(browser)
    form_wraps_long_message(browser)
    form_shows_field_errors(browser)
    form_keeps_place_on_late_answer(browser)
    form_in_closing_dialog(browser)
    form_field_errors_go_on_change(browser)
    form_follows_a_waiting_visitor(browser)
    form_field_errors_go_without_a_mouseup(browser)
    form_survives_a_redraw(browser)
    form_takes_names_not_ids(browser)
    form_field_errors_reach_every_kind(browser)
    form_docs_server_answer(browser)
    form_keeps_a_draft(browser)

    # A wrong field that can't be seen (a closed fold, a hidden panel) is skipped for focus
    page = open_page(browser, SHOP, 375)
    page.evaluate("document.getElementById('name').closest('.dp-field').hidden = true")
    page.click("#group-form [type=submit]")
    focused = page.evaluate("[document.activeElement.id, document.activeElement.closest('form')?.id]")
    check("form: focus skips a wrong field that is hidden", focused[0] not in ("name", "") and focused[1] == "group-form", focused)
    page.context.close()

    page = open_page(browser, SHOP, 375)
    page.click("#group-form [type=submit]")
    check("form: focus goes to the first problem", page.evaluate("document.activeElement.id") == "name")
    wrong = len([t for t in page.locator("#group-form .dp-field-error").all_inner_texts() if t])
    check("form: says how many answers need a look", page.locator("#group-form .dp-form-status").inner_text().startswith(f"{wrong} answers need a look: ") and wrong > 1,
          (wrong, page.locator("#group-form .dp-form-status").inner_text()))
    summary = page.locator("#group-form .dp-form-status").inner_text()
    labels = page.evaluate("[...document.querySelectorAll('#group-form .dp-field-label, #group-form legend')].map((e) => e.textContent.trim())")
    check("form: the summary names the questions", labels[0] in summary and summary.endswith("."), (summary, labels))
    check("form: problem is linked to the field", page.evaluate("""() => { const n = document.getElementById('name');
        return n.getAttribute('aria-invalid') === 'true' && document.getElementById(n.getAttribute('aria-describedby')).textContent }""") == "Tell us whose order it is.")
    check("form: keeps the hint too", "phone-hint" in page.get_attribute("#phone", "aria-describedby"))
    check("form: one message for the choices, in the shop's words", page.locator("fieldset .dp-field-error").all_inner_texts() == ["Pick the closest size."])
    found = Axe().run(page).response["violations"]
    check("axe: form with problems", not found, [(v["id"], [n["target"] for n in v["nodes"]]) for v in found])
    page.keyboard.type("Sample Person")
    check("form: message goes when the answer is right", page.locator("#name ~ .dp-field-error").inner_text() == "")
    after = page.locator("#group-form .dp-form-status").inner_text()
    check("form: the summary counts down as answers get fixed", after.startswith(f"{wrong - 1} answer") and "Your name" not in after, after)
    check("form: no doubled marks such as ?. in the summary", "?." not in summary and "?." not in after, (summary, after))
    page.fill("#phone", "555 0100")
    page.locator("input[name=people]").first.focus()
    page.keyboard.press("Space")
    check("form: the summary goes once everything is fixed", page.locator("#group-form .dp-form-status").inner_text() == "")
    page.click("#group-form [type=submit]")
    page.wait_for_selector("#group-form[data-dp-state=sent]")
    check("form: says what happened", "nothing was sent" in page.locator(".dp-form-status").inner_text())
    page.context.close()


def keyboard(browser):
    # Arrow keys move between choices, and the ring goes with them (WebKit drops :focus-visible there)
    page = open_page(browser, "docs/form.html")
    ring = "getComputedStyle(document.activeElement.nextElementSibling).outlineStyle"
    page.focus("#doc-note")
    page.keyboard.press("Shift+Tab")
    if ENGINE == "webkit":  # its Shift+Tab may pass over radios, so start on one by script
        page.locator("input[name=people]").first.focus()
    for key in ("ArrowRight", "ArrowDown", "ArrowLeft"):
        page.keyboard.press(key)
        state = page.evaluate(f"[document.activeElement.name, {ring}]")
        check(f"choices: the ring follows {key}", state == ["people", "solid"], state)
    page.locator("#doc-note").click()
    page.locator("input[name=people]").nth(1).click()
    if ENGINE == "webkit":
        # WebKit rings a focused radio, as its arrow keys give no :focus-visible. Safari doesn't
        # focus a radio on a click, so no ring shows; WebKit on Linux does, and the keyboard ring wins.
        ring = page.locator("input[name=people] + span").nth(1).evaluate("(e) => getComputedStyle(e).outlineStyle")
        if page.locator("input[name=people]").nth(1).evaluate("(e) => e === document.activeElement"):
            note("choices: a click focused the radio in this WebKit, so the keyboard ring shows (known: WebKit on Linux)", ring)
        else:
            check("choices: a click draws no ring", ring == "none", ring)
    page.context.close()

    page = open_page(browser, SHOP, 1280)
    page.wait_for_timeout(500)
    reached = False
    for _ in range(3):
        page.keyboard.press("Tab")
        reached = reached or "dp-panel-button" in page.evaluate("document.activeElement.className")
    check("keyboard: the panel button is within the first 3 Tabs", reached)
    page.context.close()

    page = open_page(browser, SHOP, 375)
    if ENGINE == "webkit":
        # Safari's Tab skips links unless the visitor turns on "Press Tab to
        # highlight each item", and Playwright's WebKit can't: start at Menu
        page.locator(".dp-nav-toggle").focus()
    else:
        page.keyboard.press("Tab")
        check("keyboard: skip link is first and visible", page.evaluate("document.activeElement.className") == "dp-skip" and page.locator(".dp-skip").bounding_box()["y"] >= 0)
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    check("keyboard: phone menu opens", page.locator(".dp-nav-menu").is_visible())
    page.keyboard.press("Tab")
    check("keyboard: next stop is in the menu", page.evaluate("document.querySelector('.dp-nav-menu').contains(document.activeElement)"))
    page.keyboard.press("Escape")
    check("keyboard: Escape closes it, focus returns", not page.locator(".dp-nav-menu").is_visible() and "toggle" in page.evaluate("document.activeElement.className"))

    page.keyboard.press("Enter")
    for _ in range(8):
        page.keyboard.press("Tab")
    check("keyboard: walking out of the menu closes it", not page.locator(".dp-nav-menu").is_visible())
    page.locator(".dp-nav-toggle").focus()
    page.keyboard.press("Enter")
    page.locator(".dp-panel-line").focus()
    page.keyboard.press("Enter")
    check("panel: opens from the phone menu, which closes", not page.locator(".dp-nav-menu").is_visible())
    check("panel: opens with focus on its title", page.evaluate("document.activeElement.id") == "dp-panel-title")
    page.locator("input[name=dp-text][value='150']").check(force=True)
    page.locator("input[name=dp-look][value=dark]").check(force=True)
    page.locator("input[name=dp-look][value=dark]").focus()  # where a keyboard user is; Safari doesn't focus a clicked radio
    page.keyboard.press("Escape")
    check("panel: Escape closes it, focus returns", "toggle" in page.evaluate("document.activeElement.className"))
    page.reload()
    check("panel: choices are kept", page.evaluate("[document.documentElement.dataset.dpText, document.documentElement.dataset.dpLook]") == ["150", "dark"])
    small = page.evaluate("""() => [...document.querySelectorAll('a, button, input, summary')].filter((e) => {
        const r = e.getBoundingClientRect(); return r.width && !e.closest('p, .dp-panel') && !e.matches('.dp-skip') && (r.height < 43.5 || r.width < 24) }).map((e) => e.outerHTML.slice(0, 80))""")
    check("touch targets are 44px high", not small, small)
    page.context.close()


    # A field just above the window: moving back to it must scroll it out from under the bar
    page = open_page(browser, SHOP, saved={"text": "150"})
    page.wait_for_timeout(400)
    page.locator("#phone").focus()
    # Instant: the page scrolls smoothly, and Shift+Tab landing mid-scroll would lose the focus scroll to it
    page.evaluate("scrollBy({ top: document.getElementById('name').getBoundingClientRect().top + 40, behavior: 'instant' })")
    page.wait_for_timeout(300)
    page.keyboard.press("Shift+Tab")
    page.wait_for_timeout(900)
    found = page.evaluate("""[document.activeElement.id, Math.round(document.activeElement.getBoundingClientRect().top),
        Math.round(document.querySelector('.dp-nav').getBoundingClientRect().bottom)]""")
    check("keyboard: the bar never covers the focused field", found[0] == "name" and found[1] >= found[2], found)
    page.context.close()

    page = open_page(browser, SHOP, 667, 375)
    page.click(".dp-nav-toggle")
    page.click(".dp-panel-line")
    page.evaluate("document.querySelector('.dp-panel').scrollTo({ top: 9999, behavior: 'instant' })")
    page.wait_for_timeout(300)
    check("panel: Close stays in view on a short screen", 0 <= page.locator(".dp-panel-head button").bounding_box()["y"] < 330)
    page.context.close()

    # A bar inside content is part of that content; the page's own bar keeps its job
    page = open_page(browser, SHOP, 375)
    page.wait_for_timeout(300)
    found = page.evaluate("""async () => {
        const dp = await import('../../dist/js/depth-ui.js');
        const space = getComputedStyle(document.documentElement).getPropertyValue('--dp-nav-space');
        const article = document.createElement('article');
        article.innerHTML = '<header class="dp-nav"><a class="dp-nav-brand" href="#">Inside</a></header><p>Text</p>';
        document.querySelector('main').prepend(article);
        dp.refresh(article);
        await new Promise((r) => setTimeout(r, 200));
        const inner = article.querySelector('.dp-nav');
        return [getComputedStyle(inner).position, inner.getBoundingClientRect().width <= article.getBoundingClientRect().width + 0.5,
                getComputedStyle(document.documentElement).getPropertyValue('--dp-nav-space') === space,
                !!document.querySelector('body > header.dp-nav .dp-panel-line')];
    }""")
    check("nav: a bar inside an article scrolls with it and leaves the page bar alone", found == ["relative", True, True, True], found)
    page.context.close()

    # Your own themes: names that settings would refuse are left out, and names show as text
    page = open_page(browser, SHOP)
    page.wait_for_timeout(300)
    offered = page.evaluate("""async () => {
        const dp = await import('../../dist/js/depth-ui.js');
        document.querySelectorAll('#dp-panel, .dp-panel-button, .dp-panel-line').forEach((e) => e.remove());
        const warn = console.warn;
        console.warn = () => {};
        dp.addSettingsPanel({ button: false, themes: { fig: 'Fig', 'night-sky': 'Salt & <b>pepper</b>', My_Theme: 'Mine', '3d': 'Odd' } });
        console.warn = warn;
        return [...document.querySelectorAll('#dp-panel input[name="dp-theme"]')].map((i) => [i.value, i.nextElementSibling.innerHTML]);
    }""")
    check("panel: only themes that can be saved are offered, names as text",
          offered == [["fig", "Fig"], ["night-sky", "Salt &amp; &lt;b&gt;pepper&lt;/b&gt;"]], offered)
    page.context.close()

    panel_choices(browser)
    panel_large_text(browser)


# Makes the panel again with other options and lists its controls, in the order they show
NEW_PANEL = """async (options) => {
    const dp = await import('../../dist/js/depth-ui.js');
    document.querySelectorAll('#dp-panel, .dp-panel-button, .dp-panel-line').forEach((e) => e.remove());
    dp.addSettingsPanel(options);
    return [...new Set([...document.querySelectorAll('#dp-panel input')].map((i) => i.name.slice(3)))];
}"""


def panel_choices(browser):
    """The panel holds the listed controls, and a saved choice keeps a way back"""
    listed = {"controls": ["motion", "text", "look"]}
    short = {"controls": ["look"]}
    page = open_page(browser, SHOP)
    page.wait_for_timeout(300)
    found = page.evaluate(NEW_PANEL, listed)
    check("panel: only the listed controls, in its own order", found == ["look", "text", "motion"], found)
    page.click(".dp-panel-button")
    page.check("input[name=dp-text][value='150']", force=True)
    page.reload()
    page.wait_for_timeout(300)
    found = page.evaluate(NEW_PANEL, short)
    check("panel: a saved choice brings its control", found == ["look", "text"], found)
    page.click(".dp-panel-button")
    page.check("input[name=dp-text][value='']", force=True)
    page.reload()
    page.wait_for_timeout(300)
    found = page.evaluate(NEW_PANEL, short)
    check("panel: set back, its control is gone", found == ["look"], found)
    page.evaluate(NEW_PANEL, {"controls": []})
    left = page.locator("#dp-panel, .dp-panel-button, .dp-panel-line").count()
    check("panel: an empty list makes no panel and no button", left == 0, left)
    check("panel: no errors with a list", not page.problems, page.problems[:2])
    page.context.close()


# What of the panel reaches past its sides or past the screen, and what is wider than its own box
PANEL_CUT = """() => {
    const panel = document.querySelector('.dp-panel'), box = panel.getBoundingClientRect();
    const name = (e) => `${e.tagName} ${e.textContent.trim().slice(0, 20)}`;
    const outside = (r) => r.width && (r.left < Math.max(0, box.left) - 0.5 || r.right > Math.min(innerWidth, box.right) + 0.5);
    const cut = [...panel.querySelectorAll('*')].filter((e) => outside(e.getBoundingClientRect()) || (e.clientWidth && e.scrollWidth > e.clientWidth + 1 && e.matches('label, h2, button')));
    return [panel.scrollWidth - panel.clientWidth, cut.map(name).slice(0, 4)];
}"""


def panel_large_text(browser):
    """On a narrow phone nothing in the panel is cut off, at every text size, with and without wider spacing"""
    for version in VERSIONS:
        for text in ("", "115", "130", "150"):
            for spacing in ("", "wide"):
                page = open_page(browser, SHOP, 320, 640, saved={"version": version, "text": text, "spacing": spacing}, reduced_motion="reduce")
                page.wait_for_timeout(300)
                page.evaluate("document.querySelector('.dp-panel').showPopover()")
                found = page.evaluate(PANEL_CUT)
                check(f"panel: nothing cut off at 320px, {version} {text or 100}% {spacing}", found == [0, []], found)
                page.context.close()


def fallbacks(browser):
    waits["menu.html"] = 1.2
    page = open_page(browser, SHOP, reduced_motion="reduce")
    page.wait_for_timeout(600)
    shape = page.evaluate("(() => { const s = getComputedStyle(document.querySelector('#food-region .dp-list-title'), '::after'); return [s.opacity, s.animationName] })()")
    check("reduced motion: shapes stay, light stops", shape[0] == "1" and "dp-shimmer" not in shape[1], shape)
    page.wait_for_timeout(2500)
    check("reduced motion: the object stays still", page.locator(".dp-object[data-dp-live]").count() == 0)
    running = page.evaluate("document.getAnimations().filter((a) => a.effect.getTiming().iterations === Infinity).length")
    check("reduced motion: nothing keeps moving", running == 0, running)
    page.context.close()

    # A tilt card's slots rise on hover only where motion is allowed (both gates)
    lift = "() => getComputedStyle(document.querySelector('.dp-cards .dp-card.dp-tilt .dp-card-title')).transform"
    for label, options in (("normal motion", {}), ("device reduced motion", {"reduced_motion": "reduce"}), ("panel Stop motion", {"saved": {"motion": "off"}})):
        page = open_page(browser, "examples/coffee-shop/about.html", saved=options.get("saved"), reduced_motion=options.get("reduced_motion", "no-preference"))
        page.wait_for_timeout(500)
        page.evaluate("document.querySelector('.dp-cards .dp-card').classList.add('dp-tilt')")
        page.hover(".dp-cards .dp-card.dp-tilt")
        page.wait_for_timeout(700)
        moved = page.evaluate(lift) != "none"
        check(f"tilt slots rise only with motion on: {label}", moved == (label == "normal motion"), page.evaluate(lift))
        page.context.close()

    # Behind an open modal dialog the loops rest, and go on when it closes
    page = open_page(browser, SHOP)
    page.wait_for_timeout(2500)  # the swaying picture's frames load when the browser is idle
    found = page.evaluate("""async () => {
        const frames = async () => {
            let count = 0;
            const real = window.requestAnimationFrame;
            window.requestAnimationFrame = (step) => { count += 1; return real(step); };
            await new Promise((done) => setTimeout(done, 600));
            window.requestAnimationFrame = real;
            return count;
        };
        const css = () => document.getAnimations().filter((a) => a.effect.getTiming().iterations === Infinity && a.playState === 'running').length;
        const sample = async () => ({ frames: await frames(), css: css() });
        const before = await sample();
        const dialog = document.createElement('dialog');
        dialog.innerHTML = '<button type="button">Close</button>';
        document.body.append(dialog);
        dialog.showModal();
        await new Promise((done) => setTimeout(done, 300));
        const open = await sample();
        dialog.close();
        await new Promise((done) => setTimeout(done, 300));
        return { before, open, after: await sample() };
    }""")
    check("loops run before a dialog opens (the test sees them)", found["before"]["frames"] > 5 and found["before"]["css"] > 0, found)
    check("loops rest behind an open modal dialog", found["open"]["frames"] == 0 and found["open"]["css"] == 0, found)
    check("loops go on when the dialog closes", found["after"]["frames"] > 5 and found["after"]["css"] > 0, found)
    page.context.close()

    # Switching light and dark while the picture sways swaps its frames without an error
    page = open_page(browser, SHOP)
    page.wait_for_selector("[data-dp-sway][data-dp-live]", timeout=10000)
    page.evaluate("""async () => {
        const { settings } = await import('/dist/js/depth-ui.js');
        for (const look of ['dark', 'light', 'dark', 'light']) {
            settings.set({ look });
            await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
        }
    }""")
    page.wait_for_selector("[data-dp-sway][data-dp-live]", timeout=10000)
    check("switching light and dark while the picture sways makes no error", not page.problems, page.problems[:2])
    page.context.close()

    # The lens glass is for mouse and trackpad only; phones keep the frosted glass
    page = open_page(browser, SHOP, 390, 844, is_mobile=True, has_touch=True)
    page.wait_for_timeout(800)
    check("touch: no lens glass", page.locator(".dp-bend").count() == 0, page.locator(".dp-bend").count())
    page.context.close()

    waits.clear()
    page = open_page(browser, SHOP, java_script_enabled=False)
    check("no JavaScript: a real link to the menu", page.locator("#food-region [data-dp-content] a").is_visible())
    check("no JavaScript: nothing is stuck loading", page.locator("[data-dp-state=loading]").count() == 0)
    page.set_viewport_size({"width": 375, "height": 812})
    page.click(".dp-nav-toggle")
    check("no JavaScript: the phone menu still opens", page.locator(".dp-nav-menu").is_visible())
    page.context.close()

    page = open_page(browser, SHOP, forced_colors="active")
    page.wait_for_timeout(500)
    check("high contrast: Rendered steps back to Basic", page.evaluate("getComputedStyle(document.querySelector('.dp-nav'), '::before').content") in ("none", "normal"))
    page.context.close()

    for key, value in (("contrast", "more"), ("spacing", "wide")):
        page = open_page(browser, SHOP, 375, saved={key: value}, reduced_motion="reduce")
        page.wait_for_timeout(500)
        check(f"{key} {value}: no sideways scroll", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        found = Axe().run(page).response["violations"]
        check(f"axe: {key} {value}", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
        page.context.close()


def columns(browser):
    """Tiles, a hero, a list and a card with the picture last answer to their column, not the screen"""
    # A hero with dp-wrap keeps the page's side margins (tiles share the rule, see tiles.css)
    for width, text in ((320, ""), (375, ""), (375, "150"), (1280, "")):
        page = open_page(browser, "index.html", width, saved={"version": "basic", "text": text})
        page.wait_for_timeout(300)
        found = page.evaluate("""() => {
            const hero = document.querySelector(".dp-hero.dp-wrap").getBoundingClientRect();
            const probe = document.body.appendChild(document.createElement("div"));
            probe.style.inlineSize = "var(--dp-gutter)";
            const gutter = probe.getBoundingClientRect().width;
            probe.remove();
            return [Math.round(hero.left), Math.round(innerWidth - hero.right), Math.round(gutter)];
        }""")
        check(f"page margins: the front page hero keeps its side space at {width}px, text {text or 'normal'}", found[0] >= found[2] - 1 and found[1] >= found[2] - 1, found)
        page.context.close()
    fixture = """
    <div id="col" style="inline-size: WIDTH; margin: 0 auto">
      <div class="dp-tiles"><article class="dp-card">One</article><article class="dp-card">Two</article>
        <article class="dp-card dp-tile--wide">Three</article><article class="dp-card dp-tile--half">Four</article></div>
      <section class="dp-hero"><div class="dp-hero-copy"><h1 class="dp-hero-title">A long headline for a narrow column</h1><p class="dp-hero-text">Some text.</p></div>
        <div class="dp-hero-stage"><div class="dp-object"></div><div class="dp-hero-note"><p class="dp-hero-note-title">Note</p></div></div></section>
      <ul class="dp-list dp-list--columns"><li class="dp-list-item"><span class="dp-list-title">Flat white</span><span class="dp-list-end">$4.50</span></li>
        <li class="dp-list-item"><span class="dp-list-title">Cortado</span><span class="dp-list-end">$4.00</span></li></ul>
      <article class="dp-card"><h3 class="dp-card-title">Media last</h3><p class="dp-card-text">Text.</p>
        <div class="dp-card-media"><img src="docs/img/sample-1.svg" width="640" height="480" alt=""></div></article>
      <div class="dp-gallery dp-gallery--natural"><figure class="dp-gallery-item"><img src="docs/img/sample-1.svg" width="640" height="480" alt=""></figure></div>
    </div>"""
    for width, wide in (("20rem", False), ("70rem", True)):
        page = open_page(browser, "index.html", 1280, saved={"version": "basic"})
        page.evaluate("(h) => { document.body.innerHTML = h }", fixture.replace("WIDTH", width))
        page.wait_for_timeout(300)
        name = f"column {width}"
        found = page.evaluate("""() => {
            const box = document.querySelector("#col").getBoundingClientRect();
            const wide = (sel) => [...document.querySelectorAll(sel)].map((e) => e.getBoundingClientRect());
            const tiles = wide(".dp-tiles > *"), end = document.querySelector(".dp-list-end").getBoundingClientRect();
            const title = document.querySelector(".dp-list-title").getBoundingClientRect();
            const hero = document.querySelector(".dp-hero-copy").getBoundingClientRect();
            const stage = document.querySelector(".dp-hero-stage").getBoundingClientRect();
            const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
            const media = document.querySelector(".dp-card-media"), card = media.parentElement.getBoundingClientRect();
            const mediaBox = media.getBoundingClientRect(), radius = getComputedStyle(media);
            const wider = [...document.querySelectorAll("#col *")].filter((e) => e.getBoundingClientRect().width > box.width + 1).length;
            return {
                wider, scroll: document.documentElement.scrollWidth - innerWidth,
                tileMin: Math.min(...tiles.map((t) => t.width)) / rem, tileTops: new Set(tiles.map((t) => Math.round(t.top))).size,
                endUnder: end.top >= title.bottom - 1, endBeside: end.left >= title.right - 1,
                heroSide: stage.left >= hero.right - 1,
                mediaFlush: Math.abs(mediaBox.left - card.left) < 1 && Math.abs(mediaBox.bottom - card.bottom) < 1,
                bottomRound: radius.borderBottomLeftRadius !== "0px", topRound: radius.borderTopLeftRadius !== "0px",
                galleryTall: document.querySelector(".dp-gallery-item").getBoundingClientRect().height,
                galleryWide: document.querySelector(".dp-gallery-item").getBoundingClientRect().width,
            };
        }""")
        check(f"{name}: nothing wider than its column", found["wider"] == 0, found["wider"])
        check(f"{name}: no sideways scroll", found["scroll"] <= 0, found["scroll"])
        check(f"{name}: tiles stay wide enough", found["tileMin"] > 8, found["tileMin"])
        check(f"{name}: tiles {'sit side by side' if wide else 'stack'}", (found["tileTops"] < 4) == wide, found["tileTops"])
        check(f"{name}: hero {'is side by side' if wide else 'stacks'}", found["heroSide"] == wide, found["heroSide"])
        check(f"{name}: list end value {'beside' if wide else 'under'} the title", (found["endBeside"] if wide else found["endUnder"]), found)
        check(f"{name}: picture last reaches the card's bottom corners", found["mediaFlush"] and found["bottomRound"] and not found["topRound"], found)
        check(f"{name}: natural gallery keeps the picture's shape", abs(found["galleryWide"] / found["galleryTall"] - 4 / 3) < 0.05, found)
        page.context.close()


# The sections of a part page, in the order they come in. A page may have others among them.
PART_SECTIONS = ["Quick reference", "Examples", "Versions", "Sizes", "States", "Do and don't", "Keyboard and screen readers", "JavaScript", "Restyle it", "Basic and Rendered"]
ALWAYS_THERE = {"Quick reference", "Examples", "Keyboard and screen readers", "JavaScript", "Restyle it"}
# A part page is one the page list gives an "about" line. These have one and are no part.
NOT_PART_PAGES = {"javascript.html", "words.html"}
# A page that is a playground: its examples come first, one at a time, and what you look up is folded
PLAYGROUND_PAGES = {f"{name}.html" for name in ("tiles", "alert", "states", "progress-ring", "meter", "chip", "avatar", "timeline",
                                              "description-list", "tabs", "pagination", "steps", "tooltip", "popover", "search")}


def docs_sections(browser, groups):
    """Every part page has the same sections in the same order, heading ids are used once and links with a # land"""
    parts = [entry["file"] for group in groups for entry in group["pages"] if "about" in entry and entry["file"] not in NOT_PART_PAGES]
    ids, links = {}, []
    for name in [entry["file"] for group in groups for entry in group["pages"]] + ["../index.html"]:
        path = name[3:] if name.startswith("../") else f"docs/{name}"
        page = open_page(browser, path)
        found = page.evaluate("""() => {
            const outside = (e) => !e.closest('[data-doc-preview], [data-dp-region]');
            const headings = [...document.querySelectorAll('.doc-main :is(h2, h3, h4)')].filter(outside);
            const all = [...document.querySelectorAll('[id]')].map((e) => e.id);
            return { ids: all, twice: headings.map((h) => h.id).filter((id) => id && all.filter((one) => one === id).length > 1),
                     titles: headings.filter((h) => h.localName === 'h2').map((h) => h.textContent.trim().replace('\u2019', "'")),
                     empty: headings.filter((h) => h.localName === 'h2').filter((h) => { const next = (h.closest('summary, .doc-stage-head') ?? h).nextElementSibling;
                         return !next || next.matches('h2, .doc-pager') || !(next.matches('[data-doc-topics]') ? next.querySelector('[data-doc-topic]') : next.textContent.trim()); }).map((h) => h.textContent),
                     links: [...document.querySelectorAll('a[href*="#"]')].filter(outside)
                         .map((a) => new URL(a.getAttribute('href'), location.href))
                         .filter((url) => url.origin === location.origin && url.hash.length > 1)
                         .map((url) => [url.pathname, decodeURIComponent(url.hash.slice(1))]) };
        }""")
        page.context.close()
        ids[path] = set(found["ids"])
        links += [(path, target, anchor) for target, anchor in found["links"]]
        check(f"docs sections: no heading id is used twice: {name}", not found["twice"], found["twice"])
        check(f"docs sections: no section is empty: {name}", not found["empty"], found["empty"])
        if name in parts:
            listed = [title for title in found["titles"] if title in PART_SECTIONS]
            play = name in PLAYGROUND_PAGES
            ordered = sorted(set(listed), key=lambda title: (play and title != "Examples", PART_SECTIONS.index(title)))
            needed = ALWAYS_THERE - {"JavaScript"} if play else ALWAYS_THERE
            check(f"docs sections: a part page has the listed sections once, in order: {name}", listed == ordered and needed <= set(listed), found["titles"])
    lost = []
    for source, target, anchor in links:
        path = next((known for known in ids if target.endswith(f"/{known}")), None)
        if path and anchor not in ids[path]:
            lost.append(f"{source} -> {path}#{anchor}")
    check("docs sections: every link with a # lands on the page it names", links and not lost, lost[:10])


def check_edit_links():
    """"Edit this page" opens the page it is on"""
    wrong = [name for name in (Path(path).name for path in DOCS)
             for link in re.findall(r'/edit/main/docs/([\w-]+\.html)', (ROOT / "docs" / name).read_text(encoding="utf-8")) if link != name]
    check("docs: every edit link opens its own page", not wrong, wrong)


def docs_usability(browser):
    """Docs: named copy buttons, labelled code regions, page list, state legends"""
    check_edit_links()
    page = open_page(browser, "docs/button.html")
    page.wait_for_timeout(500)
    names = page.evaluate("[...document.querySelectorAll('[data-doc-copy]')].map((b) => b.getAttribute('aria-label'))")
    check("docs: each copy button names its block", names and all(n and n.startswith("Copy ") and n != "Copy" for n in names) and len(set(names)) == len(names), names)
    check("docs: code blocks are labelled regions", page.evaluate("[...document.querySelectorAll('pre[data-doc-code]')].every((p) => p.getAttribute('role') === 'region' && p.getAttribute('aria-label'))"))
    legends = page.evaluate("[...document.querySelectorAll('.doc-states legend')].map((l) => l.textContent)")
    check("docs: each choice group says what it changes and for which example", legends and all(re.match(r"^[A-Z][^<>]* of .+", l) for l in legends) and len(set(legends)) == len(legends), legends)
    check("docs: page list links to every h2", page.evaluate("document.querySelectorAll('.doc-toc a').length === document.querySelectorAll('.doc-main h2[id]').length && !!document.querySelector('.doc-toc a')"))
    switches = page.locator("[data-doc-switches]")
    check("docs: the top bar switches say Basic and Rendered, and Auto, Light, Dark", switches.locator("option").all_inner_texts() == ["Basic", "Rendered", "Auto", "Light", "Dark"])
    switches.locator('[data-doc-setting="version"]').select_option("rendered")
    switches.locator('[data-doc-setting="look"]').select_option("dark")
    found = page.evaluate("[document.documentElement.dataset.dpVersion, document.documentElement.dataset.dpLook]")
    check("docs: the top bar switches change the version and light or dark", found == ["rendered", "dark"], found)
    check("docs: the bar on the page keeps the example colors only", page.locator("[data-doc-bar] legend").all_inner_texts() == ["Example colors"])
    version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
    link = page.locator("body > .dp-nav a.doc-bar-link").first
    check("docs: the version links to the changelog", version in link.inner_text() and link.get_attribute("href").endswith("/CHANGELOG.md"))
    page.context.close()

    page = open_page(browser, "docs/motion.html")
    page.wait_for_timeout(500)
    notice = page.locator('[data-doc-example="notice"] [data-doc-preview] .notice')
    notice.locator("button").focus()
    page.keyboard.press("Enter")
    notice.wait_for(state="hidden")
    check("docs: the motion example dismisses and keeps focus where it was", page.evaluate("document.activeElement.textContent") == "Notice dismissed")
    page.locator("[data-show-again]").click()
    check("docs: the motion example shows again", notice.is_visible())
    page.locator("[data-motion-switch] label", has_text="Stop motion").click()
    check("docs: the motion switch stops motion", page.evaluate("document.documentElement.dataset.dpMotion") == "off" and notice.evaluate("(n) => getComputedStyle(n).transitionDuration") == "0s")
    check("docs: no errors on the motion page", not page.problems, page.problems[:2])
    page.context.close()

    # The playground: a part's own control changes the preview and the code to copy together
    page = open_page(browser, "docs/card.html")
    page.wait_for_timeout(500)
    cards = page.locator('[data-doc-example="cards"]')
    check("playground: the part's own controls come first, the rest wait behind More options", cards.locator(".doc-states > .doc-tools legend").first.inner_text().startswith("First card") and cards.locator("details.doc-more summary").inner_text() == "More options")
    cards.locator(".doc-states > .doc-tools label", has_text="Deep").click()
    first = cards.locator("[data-doc-preview] li:first-child .dp-card").get_attribute("class")
    code = cards.locator("[data-doc-code] code").inner_text()
    check("playground: a control changes the preview and its code together", first == "dp-card dp-card--deep" and 'class="dp-card dp-card--deep"' in code, first)
    cards.locator("label", has_text="Very long text").click()
    check("playground: a chosen control stays when the content changes", cards.locator("[data-doc-preview] li:first-child .dp-card").get_attribute("class") == "dp-card dp-card--deep")
    cards.locator("details.doc-more summary").click()
    cards.locator("label", has_text="Right to left").click()
    check("playground: Direction turns only the preview, not the code", cards.locator("[data-doc-preview]").get_attribute("dir") == "rtl" and "dir=" not in cards.locator("[data-doc-code] code").inner_text())
    check("playground: no errors from the controls' data", not page.problems, page.problems[:2])
    page.context.close()
    # A control changes the live preview where it stands, so a Shuffle stays
    page = open_page(browser, "docs/card.html")
    page.wait_for_timeout(500)
    cards = page.locator('[data-doc-example="cards"]')
    titles = cards.locator("[data-doc-items] .dp-card-title")
    cards.locator("[data-doc-shuffle]").click()
    shuffled = titles.all_inner_texts()
    cards.locator(".doc-states > .doc-tools label", has_text="Deep").click()
    deep = cards.locator("[data-doc-preview] .dp-card--deep .dp-card-title").all_inner_texts()
    check("playground: a control keeps a Shuffle", titles.all_inner_texts() == shuffled, [shuffled, titles.all_inner_texts()])
    code = cards.locator("[data-doc-code] code").inner_text()
    check("playground: the control still changes the card its code shows, without docs helpers", deep and deep[0] in code.split("</li>")[0] and len(deep) == 1 and "data-doc-" not in code, deep)
    page.context.close()
    # Data written wrong shows in the console and builds no control
    source = (ROOT / "docs" / "card.html").read_text(encoding="utf-8")
    good = {"label": "Bad", "on": ".dp-card", "set": "class", "options": [["Plain", ""], ["Deep", "dp-card--deep"]]}
    bad = {
        "bad JSON": '{ "controls": [',
        'set "onclick"': json.dumps({"controls": [{**good, "set": "onclick"}]}),
        "a bad selector": json.dumps({"controls": [{**good, "on": "li["}]}),
        "one option": json.dumps({"controls": [{**good, "options": [["Plain", ""]]}]}),
        "a class value with markup": json.dumps({"controls": [{**good, "options": [["Plain", ""], ["Markup", '"><img src=x onerror=alert(1)>']]}]}),
        "a token name outside --dp-": json.dumps({"controls": [{**good, "set": "--other"}]}),
        "a token name with a space": json.dumps({"controls": [{**good, "set": "--dp-a b"}]}),
        "a token set to true": json.dumps({"controls": [{**good, "set": "--dp-mark", "options": [["Plain", ""], ["On", True]]}]}),
    }
    for value in ["a;color:red", "{", "}", "<b", "b>", "\\61", "url(x.png)", "URL(x)"]:
        bad[f"the token value {value}"] = json.dumps({"controls": [{**good, "set": "--dp-mark", "options": [["Plain", ""], ["Bad", value]]}]})

    def open_with(data):
        """docs/card.html with the first block of controls swapped for data; also gives the console errors."""
        body, found = re.subn(r"(<script type=\"application/json\" data-doc-play>).*?(</script>)", lambda m: m.group(1) + data + m.group(2), source, count=1, flags=re.S)
        errors = []

        def serve(page):
            page.on("console", lambda m: m.type == "error" and errors.append(m.text))
            page.route("**/docs/card.html", lambda route: route.fulfill(body=body, content_type="text/html; charset=utf-8"))

        page = open_page(browser, "docs/card.html", expect_errors=True, before=serve)
        page.wait_for_timeout(500)
        return page, found, errors

    for case, data in bad.items():
        page, found, errors = open_with(data)
        built = page.locator('[name^="doc-play-cards-"]').count()
        check(f"playground: {case} is reported and builds no control", found == 1 and built == 0 and any(e.startswith("playground cards") for e in errors), [built, errors[:2]])
        page.context.close()
    # A token is set in the style attribute of the preview and its code, and leaves with its empty choice
    page, found, errors = open_with(json.dumps({"controls": [{**good, "set": "--dp-mark", "options": [["Plain", ""], ["Slash", "'/'"]]}]}))
    cards = page.locator('[data-doc-example="cards"]')
    first = cards.locator("[data-doc-preview] .dp-card").first
    code = cards.locator("[data-doc-code] code")
    cards.locator(".doc-states > .doc-tools label", has_text="Slash").click()
    token = first.evaluate("(card) => card.style.getPropertyValue('--dp-mark').trim()")
    check("playground: a token control sets the preview and shows as a style attribute", token.strip("'\"") == "/" and """style="--dp-mark: '/';\"""" in code.inner_text() and not errors, [token, errors[:2]])
    cards.locator(".doc-states > .doc-tools label", has_text="Plain").click()
    check("playground: the empty choice takes the style attribute out again", first.get_attribute("style") is None and "style=" not in code.inner_text())
    page.context.close()
    # Every page's kicker, Previous/Next links and marked top link follow docs/pages.json
    nav = json.loads((ROOT / "docs" / "pages.json").read_text(encoding="utf-8"))
    pages = [{"kicker": group["name"], "group": group["name"], **entry} for group in nav["groups"] for entry in group["pages"]]
    for i, entry in enumerate(pages):
        page = open_page(browser, f"docs/{entry['file']}")
        found = page.evaluate("[document.querySelector('.doc-head-kicker').textContent, [...document.querySelectorAll('.doc-pager a')].map((a) => a.getAttribute('href')), [...document.querySelectorAll('body > .dp-nav .dp-nav-links a[aria-current]')].map((a) => a.textContent)]")
        links = [near["file"] for near in pages[max(i - 1, 0):i] + pages[i + 1:i + 2]]
        section = "Themes" if entry["file"] == "themes.html" else "Docs"
        check(f"docs: kicker, pager and top bar follow the page list: {entry['file']}", found == [entry["kicker"], links, [section]], found)
        page.context.close()
    # Every page stands under one heading, in the sidebar, the phone sheet and on the overview
    headings = ["Get started", "Lay out a page", "Show content", "Let people act", "Fill in a form", "Move around the site",
                "Say what's happening", "Show something on top", "Change the look", "Look something up"]
    listed = sorted(entry["file"] for entry in pages)
    check("docs: every page is in exactly one group", listed == sorted(path.name for path in (ROOT / "docs").glob("*.html") if path.name not in nav["unlisted"]), listed)
    for width, side in ((1280, ".doc-side"), (375, ".doc-menu-pages")):
        page = open_page(browser, "docs/index.html", width)
        shown = page.evaluate("(side) => [...document.querySelectorAll(`${side} .doc-side-group`)].map((name) => [name.textContent, [...name.nextElementSibling.querySelectorAll('a')].map((a) => a.getAttribute('href'))])", side)
        check(f"docs: the page list at {width}px names the groups in order", [name for name, _ in shown] == headings and sorted(file for _, files in shown for file in files) == listed, shown)
        overview = page.evaluate("[document.getElementById('components').textContent, [...document.querySelectorAll('.doc-group-title')].map((h) => h.textContent)]")
        check(f"docs: the overview lists the same groups at {width}px", overview == ["Every page, by what you want to do", headings[1:]], overview)
        page.context.close()
    # A bar inside the page keeps its glass in the bar; a static bar let it cover the first screen
    page = open_page(browser, "docs/navigation.html", 1600, saved={"version": "rendered"}, color_scheme="dark")
    page.wait_for_timeout(500)
    static = page.evaluate("[...document.querySelectorAll('.dp-nav, .dp-hero-note')].filter((part) => getComputedStyle(part).position === 'static').length")
    check("docs: every glass part holds its own glass (none is static)", static == 0, static)
    example = page.locator("[data-doc-preview] .dp-nav a:visible").first
    example.scroll_into_view_if_needed()
    before = page.evaluate("[location.href, scrollY]")
    example.click()
    page.wait_for_timeout(200)
    check("docs: a link in an example goes nowhere", page.evaluate("[location.href, scrollY]") == before, before)
    # The example bar's sheet works from the keyboard, like the page's own
    toggle = page.locator("[data-doc-preview] .dp-nav-toggle").first
    check("docs: the example bar shows its Menu button in the narrow box", toggle.is_visible())
    if toggle.is_visible():
        toggle.focus()
        page.keyboard.press("Enter")
        page.keyboard.press("Tab")
        inside = page.evaluate("document.activeElement.closest('[data-doc-preview] .dp-nav-menu:popover-open') !== null")
        check("docs keyboard: the example sheet opens and the next stop is inside it", inside)
        page.keyboard.press("Escape")
        back = page.evaluate("[document.querySelector('[data-doc-preview] .dp-nav-menu').matches(':popover-open'), document.activeElement.matches('.dp-nav-toggle')]")
        check("docs keyboard: Escape closes the example sheet, focus returns to Menu", back == [False, True], back)
    page.context.close()
    # The playground: a preset narrows the box, the readout says so, the parts follow, Shuffle reorders
    page = open_page(browser, "docs/card.html", 1280)
    page.wait_for_timeout(500)
    tiles = page.locator('[data-doc-example="tiles"]')
    tiles.locator('[value="sidebar"]').check(force=True)
    page.wait_for_timeout(200)
    found = page.evaluate("""() => {
        const example = document.querySelector('[data-doc-example="tiles"]');
        const preview = example.querySelector('[data-doc-preview]');
        const tops = [...example.querySelectorAll('[data-doc-items] > *')].map((tile) => tile.getBoundingClientRect().top);
        return { width: preview.getBoundingClientRect().width, readout: example.querySelector('[data-doc-readout]').textContent, stacked: new Set(tops).size === tops.length };
    }""")
    check("docs: the Sidebar width makes the preview 16rem", abs(found["width"] - 256) < 2, found)
    check("docs: the readout gives the box width", "256 px (16.0rem)" in found["readout"], found)
    check("docs: tiles in a sidebar-wide box stack", found["stacked"], found)
    # A drag gives the box a width of its own; a preset must replace it
    grip = tiles.locator('[role="separator"]')
    grip.scroll_into_view_if_needed()
    at = grip.bounding_box()
    page.mouse.move(at["x"] + at["width"] / 2, at["y"] + 8)
    page.mouse.down()
    page.mouse.move(at["x"] + at["width"] / 2 + 44, at["y"] + 8, steps=4)
    page.mouse.up()
    page.wait_for_timeout(100)
    unpicked = page.evaluate("![...document.querySelectorAll('[name=\"doc-width-tiles\"]')].some((input) => input.checked)")
    check("docs: after a drag no width preset stays picked", unpicked)
    tiles.locator('[value="full"]').check(force=True)
    page.wait_for_timeout(100)
    widths = page.evaluate("[document.querySelector('[data-doc-example=\"tiles\"] [data-doc-preview]').getBoundingClientRect().width, document.querySelector('[data-doc-example=\"tiles\"]').getBoundingClientRect().width]")
    check("docs: Full after a drag fills the example again", abs(widths[0] - widths[1]) < 2, widths)
    check("docs: tiles have no Shuffle until they can stack", tiles.locator("[data-doc-shuffle]").count() == 0)
    cards = page.locator('[data-doc-example="cards"]')
    cards.locator('[value="one"]').check(force=True)
    check("docs: Shuffle waits while there is only one item", cards.locator("[data-doc-shuffle]").is_disabled())
    cards.locator('[value="normal"]').check(force=True)
    names = lambda: page.evaluate("[...document.querySelectorAll('[data-doc-example=\"cards\"] [data-doc-items] > *')].map((t) => t.querySelector('.dp-card-title').textContent)")
    before = names()
    cards.locator("[data-doc-shuffle]").click()
    after = names()
    check("docs: Shuffle puts the same cards in a new order", sorted(before) == sorted(after) and before != after, [before, after])
    page.context.close()
    # A part's own options change the code, so no intro may say it never does
    # navigation.html belongs to the navbar work, which carries its own wording
    stale = [path for path in DOCS if path != "docs/navigation.html" and "code below does not change" in (ROOT / path).read_text(encoding="utf-8")]
    check("docs: no Examples intro says the code never changes", not stale, stale)
    # In a narrow box only the part's own row and Content stay out of More options
    page = open_page(browser, "docs/card.html", 375)
    page.wait_for_timeout(500)
    cards = page.locator('[data-doc-example="cards"]')
    width, shuffler = cards.locator('[value="sidebar"] + span'), cards.locator("[data-doc-shuffle]")
    own = cards.locator(".doc-states > .doc-tools legend").all_inner_texts()
    check("playground: a narrow box keeps only the part's own row and Content open", len(own) == 2 and not width.is_visible() and not shuffler.is_visible(), own)
    cards.locator("details.doc-more summary").click()
    check("playground: Box width and Order wait in More options", width.is_visible() and shuffler.is_visible())
    shuffler.focus()
    page.set_viewport_size({"width": 1280, "height": 800})
    page.wait_for_timeout(300)
    check("playground: a wide box shows them again, and focus stays", cards.locator(".doc-states > .doc-tools [data-doc-shuffle]").count() == 1 and shuffler.evaluate("(button) => button === document.activeElement"))
    page.context.close()
    page = open_page(browser, "docs/card.html")
    page.wait_for_timeout(500)
    sizes = page.evaluate("""['[data-doc-shuffle]', '.doc-states .dp-choice span'].map((selector) => {
        const part = document.querySelector('[data-doc-example="cards"] ' + selector);
        return [getComputedStyle(part).fontSize, Math.round(part.getBoundingClientRect().height)];
    })""")
    check("playground: Shuffle is the size of the choices beside it", sizes[0] == sizes[1], sizes)
    page.context.close()
    page = open_page(browser, "docs/card.html", 375)
    page.wait_for_timeout(500)
    page.locator("body > .dp-nav .dp-nav-toggle").click()
    menu = page.locator("body > .dp-nav .dp-nav-menu")
    shown = [line.strip() for line in menu.inner_text().splitlines()]
    check("docs: the phone menu names no page group twice and keeps Portfolio", shown[:4] == ["Close", "Docs", "Examples", "Portfolio"] and shown.count("Themes") == 1 and shown.count("Show content") == 1, shown)
    page.context.close()
    page = open_page(browser, "docs/card.html")
    page.wait_for_timeout(500)
    bar = page.locator("body > .dp-nav .dp-nav-links a:visible").all_inner_texts()
    check("docs: the wide top bar keeps all its links", bar == ["Docs", "Examples", "Themes", "Portfolio"], bar)
    page.context.close()
    for path in DOCS:
        page = open_page(browser, path)
        page.wait_for_timeout(300)
        labels = page.evaluate("[...document.querySelectorAll('pre[role=region]')].map((p) => p.getAttribute('aria-label'))")
        check(f"docs: code block names are unique: {path}", len(labels) == len(set(labels)), labels)
        page.context.close()
    docs_shell(browser, [entry["file"] for entry in pages])
    docs_sections(browser, nav["groups"])
    playgrounds(browser, {entry["file"]: entry["title"] for entry in pages if entry["file"] in PLAYGROUND_PAGES})


# The examples that show, of all the sets on the page, by name
SHOWING = "[...document.querySelectorAll('[data-doc-topic]')].filter((topic) => topic.checkVisibility()).map((topic) => topic.dataset.docExample)"
OPEN_FOLDS = "[...document.querySelectorAll('.doc-lookup[open] h2')].map((h) => h.id)"


def playgrounds(browser, pages):
    """Every page with the playground layout: one example shows, the choices and addresses open the others, and no script shows all"""
    check("playground: every listed page is in docs/pages.json", len(pages) == len(PLAYGROUND_PAGES), sorted(pages))
    for name, title in pages.items():
        path = f"docs/{name}"
        page = open_page(browser, path)
        page.wait_for_timeout(300)
        topics = page.evaluate("[...document.querySelectorAll('[data-doc-topic]')].map((t) => [t.dataset.docExample, t.querySelector('h3').id, t.querySelector('h3').textContent])")
        names = [topic[0] for topic in topics]
        picker = page.locator(".doc-picker input")
        found = [page.evaluate(SHOWING), picker.count(), page.evaluate("document.querySelectorAll('.doc-main [data-doc-example]').length")]
        check(f"playground: one example of all of them shows at first, with a choice for each: {name}", found == [names[:1], len(names), len(names)] and len(names) > 1, found)

        late = page.evaluate("""() => [...document.querySelectorAll('[data-doc-topic]')].filter((topic) => {
            const settings = topic.querySelector('.doc-states'), asked = topic.querySelector('[data-doc-play]');
            return settings ? settings.compareDocumentPosition(topic.querySelector('.doc-preview')) & Node.DOCUMENT_POSITION_FOLLOWING : asked;
        }).map((topic) => topic.dataset.docExample)""")
        check(f"playground: the example comes first, its settings under it: {name}", not late, late)
        touching = page.evaluate("""() => { const topics = [...document.querySelectorAll('[data-doc-topic]')], hidden = topics.map((topic) => topic.hidden);
            topics.forEach((topic) => (topic.hidden = false));
            const touch = (upper, lower) => { // under each other, with less than 6px between them
                const room = upper && lower?.getClientRects().length ? lower.getBoundingClientRect().top - upper.getBoundingClientRect().bottom : NaN;
                return room > -2 && room < 6;
            };
            const found = [...document.querySelectorAll('[data-doc-preview] :is(.dp-alert, .dp-state, .dp-card, .dp-meter, .dp-chips)')].filter((one) => {
                const sample = one.matches('.dp-meter') ? one.parentElement : one;
                return touch(sample, sample.nextElementSibling) || touch(sample.previousElementSibling, sample);
            }).map((one) => one.closest('[data-doc-topic]').dataset.docExample);
            topics.forEach((topic, at) => (topic.hidden = hidden[at]));
            return [...new Set(found)]; }""")
        check(f"playground: samples under each other have room between them: {name}", not touching, touching)

        page.locator(".doc-picker .dp-choice").last.click()
        found = [page.evaluate(SHOWING), page.evaluate("location.hash")]
        check(f"playground: a click on a choice opens that example and names it in the address: {name}", found == [names[-1:], f"#{topics[-1][1]}"], found)
        picker.last.focus()
        page.keyboard.press("ArrowLeft")  # not round the end: WebKit stops there
        found = [page.evaluate(SHOWING), page.evaluate("document.activeElement.value")]
        check(f"playground: an arrow key opens the example beside the chosen one: {name}", found == [names[-2:-1], names[-2]], found)

        for anchor, heading, expected in ((topics[-1][1], topics[-1][2], [names[-1:], []]), ("access", "Keyboard and screen readers", [None, ["access"]])):
            page.keyboard.press("Control+k")
            page.keyboard.type(f"{heading} {title}")
            page.get_by_role("option").filter(has_text=heading).filter(has_text=title).first.click()
            page.wait_for_timeout(300)
            found = [page.evaluate(SHOWING) if expected[0] else None, page.evaluate(OPEN_FOLDS)]
            focused = page.evaluate("document.activeElement.id")
            check(f"playground: a search result opens #{anchor}: {name}", found == expected and focused == anchor, (found, focused))
        check(f"playground: no errors: {name}", not page.problems, page.problems[:2])
        page.context.close()

        for anchor, expected in ((topics[1][1], [names[1:2], []]), ("access", [names[:1], ["access"]])):
            page = open_page(browser, f"{path}#{anchor}")
            page.wait_for_timeout(500)
            found = [page.evaluate(SHOWING), page.evaluate(OPEN_FOLDS)]
            top = page.evaluate("(id) => document.getElementById(id).getBoundingClientRect().top", anchor)
            check(f"playground: the address #{anchor} lands on its place: {name}", found == expected and 0 <= top < 800, (found, top))
            page.context.close()

        # Rows as even as the number of choices allows, inside the box. A narrow box swipes one row.
        for width in (1280, 390):
            page = open_page(browser, path, width)
            page.wait_for_timeout(300)
            found = page.evaluate("""() => {
                const row = document.querySelector('.doc-picker .dp-choices'), box = row.getBoundingClientRect();
                const lines = {};
                for (const choice of row.children) { const at = choice.getBoundingClientRect(); lines[Math.round(at.top)] = (lines[Math.round(at.top)] ?? 0) + 1; }
                return { rows: Object.values(lines), wide: box.width >= 36 * 16, spills: row.scrollWidth - row.clientWidth,
                         sideways: document.documentElement.scrollWidth - innerWidth, heading: document.querySelector('.doc-stage-head h2').getBoundingClientRect().width };
            }""")
            count, rows = len(names), found["rows"]
            even = max(rows) <= 5 and len(rows) <= 2 and rows[0] - rows[-1] <= 1 if found["wide"] else len(rows) == 1
            fits = found["sideways"] <= 0 and (found["spills"] <= 0 or not found["wide"])
            named = found["heading"] > 40 if width == 1280 else found["heading"] <= 1
            check(f"playground: {count} choices lie in even rows inside their box, and a phone leaves out the heading: {name} {width}px", even and fits and named, found)
            page.context.close()

        page = open_page(browser, path, java_script_enabled=False)
        found = [page.locator("[data-doc-topic]:visible").count(), page.locator(".doc-picker").count(), page.locator(".doc-lookup > summary:visible").count(), page.locator(".doc-lookup").count()]
        check(f"playground: without a script every example shows, and the folds are there: {name}", found[:2] == [len(names), 0] and found[2] == found[3] > 0, found)
        page.locator(".doc-lookup > summary").first.click()
        check(f"playground: without a script a fold opens by itself: {name}", page.locator(".doc-lookup[open]").count() == 1)
        page.context.close()
    playground_sets(browser)


def playground_sets(browser):
    """Two sets on one page keep their own choices, and a set of one has none"""
    source = (ROOT / "docs" / "meter.html").read_text(encoding="utf-8")
    topics = re.findall(r'<section class="doc-example"[^>]*data-doc-topic.*?</section>', source, re.S)
    sets = [topics[:2], topics[2:3]]
    sets.insert(1, [re.sub(r'(data-doc-example="|id="|aria-labelledby=")', r"\1second-", topic) for topic in sets[0]])
    body = "".join(f"<div data-doc-topics>{''.join(one)}</div>" for one in sets)
    html = re.sub(r"<div data-doc-topics>.*?(?=<div class=\"doc-lookups\">)", lambda m: body, source, count=1, flags=re.S)
    page = open_page(browser, "docs/meter.html", before=lambda page: page.route("**/docs/meter.html", lambda route: route.fulfill(body=html, content_type="text/html")))
    page.wait_for_timeout(300)
    names = page.evaluate("[...document.querySelectorAll('[data-doc-topic]')].map((t) => t.dataset.docExample)")
    page.locator(".doc-picker").nth(1).locator(".dp-choice").nth(1).click()
    found = [page.evaluate(SHOWING), page.locator(".doc-picker").count(), page.locator(".doc-picker input:checked").count()]
    check("playground: two sets choose apart, and a set of one shows as it is", found == [[names[0], names[3], names[4]], 2, 2] and not page.problems, (found, names, page.problems[:2]))
    page.context.close()


def docs_shell(browser, files):
    """Every listed page has the On this page lists and the search; both work by keyboard, at 320px too"""
    for name in files:
        page = open_page(browser, f"docs/{name}")
        page.wait_for_timeout(200)
        found = page.evaluate("""() => {
            const ids = [...document.querySelectorAll('.doc-main h2[id]')].filter((h) => !h.closest('[data-doc-preview], [data-dp-region]')).map((h) => `#${h.id}`);
            const links = (list) => JSON.stringify([...document.querySelectorAll(`${list} a`)].map((a) => a.getAttribute('href'))) === JSON.stringify(ids);
            const shows = (part) => !!part && part.getClientRects().length > 0;
            return { rail: ids.length > 0 && links('.doc-rail') && links('.doc-toc'),
                     wide: shows(document.querySelector('.doc-rail')) && !shows(document.querySelector('.doc-toc')),
                     search: shows(document.querySelector('[data-doc-search-open]')) };
        }""")
        check(f"docs shell: the page has the rail and the search: {name}", all(found.values()) and not page.problems, [found, page.problems[:2]])
        page.keyboard.press("Control+k")
        page.keyboard.type("browser support")
        first = page.locator('.doc-search [role="option"][aria-selected="true"]')
        check(f"docs shell: Ctrl K searches: {name}", first.count() == 1 and first.inner_text().startswith("Browser support"))
        page.context.close()

    page = open_page(browser, "docs/card.html")
    page.wait_for_timeout(400)
    button, dialog = page.locator("[data-doc-search-open]"), page.locator("dialog.doc-search")
    button.focus()
    page.keyboard.press("Enter")
    check("search: the button opens it with focus in the box", dialog.is_visible() and page.evaluate("document.activeElement.getAttribute('role')") == "combobox")
    found = Axe().run(page).response["violations"]
    check("search: axe finds nothing in the open search", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
    page.keyboard.press("Escape")
    check("search: Escape closes it, focus returns to the button", not dialog.is_visible() and button.evaluate("(b) => b === document.activeElement"))
    page.keyboard.press("Control+k")
    page.keyboard.type("zzqx")
    check("search: nothing found is said", dialog.locator(".doc-search-count").inner_text().startswith("No results") and dialog.locator("[role=option]").count() == 0)
    page.keyboard.press("Control+k")
    check("search: Ctrl K closes it again", not dialog.is_visible())
    page.keyboard.press("Control+k")
    page.keyboard.type("works in any column")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")  # from the first it wraps to the last
    wrapped = dialog.locator("[role=option]").evaluate_all("(all) => all.findIndex((o) => o.ariaSelected === 'true') === all.length - 1")
    page.keyboard.press("ArrowDown")
    check("search: the arrow keys move through the results and wrap", wrapped and dialog.locator("[role=option]").first.get_attribute("aria-selected") == "true")
    page.locator("dialog.doc-search input").fill("cards in a grid")
    page.keyboard.press("Enter")
    page.wait_for_timeout(900)
    found = page.evaluate("[location.hash, document.activeElement.id, !!document.querySelector('.doc-search[open]')]")
    check("search: Enter goes to a heading on this page and moves focus there", found == ["#cards-title", "cards-title", False], found)
    page.keyboard.press("Control+k")
    page.keyboard.type("link with an arrow")
    page.keyboard.press("Enter")
    page.wait_for_url("**/button.html#links-title")
    check("search: Enter goes to a heading on another page", True)
    # A result with markup in its words shows as text
    page.keyboard.press("Control+k")
    page.keyboard.type("<img")
    check("search: what you type is never markup", page.locator("dialog.doc-search img").count() == 0)
    page.context.close()

    page = open_page(browser, "docs/card.html", 1280, 700, reduced_motion="reduce")
    page.wait_for_timeout(400)
    marked = lambda: page.evaluate("[...document.querySelectorAll('.doc-rail a[aria-current=location]')].map((a) => a.getAttribute('href'))")
    check("rail: the first section is marked at the top", marked() == ["#slots"], marked())
    for anchor in ("#any-column", "#access"):
        page.locator(f'.doc-rail a[href="{anchor}"]').focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
        check(f"rail: after a jump by keyboard the rail marks {anchor}", marked() == [anchor], marked())
    page.evaluate("scrollTo(0, document.getElementById('any-column').getBoundingClientRect().top + scrollY - 100)")
    page.wait_for_timeout(300)
    check("rail: after a scroll it marks the section being read", marked() == ["#any-column"], marked())
    top = page.locator(".doc-rail").bounding_box()["y"]
    check("rail: it stays in view while the page scrolls", 0 <= top < 200, top)
    page.context.close()

    for text in ("", "150"):
        page = open_page(browser, "docs/card.html", 320, 640, saved={"text": text})
        page.wait_for_timeout(400)
        over = lambda: page.evaluate("document.documentElement.scrollWidth - innerWidth")
        shown = [page.locator(part).is_visible() for part in (".doc-toc", ".doc-rail", "[data-doc-search-open]")]
        check(f"docs shell: a phone has the inline list and the search button: text {text or 'normal'}", shown == [True, False, True] and over() <= 0, [shown, over()])
        page.locator("[data-doc-search-open]").click()
        box = page.locator("dialog.doc-search").bounding_box()
        inside = page.evaluate("[...document.querySelectorAll('.doc-search *')].every((e) => e.getBoundingClientRect().right <= innerWidth + 0.5)")
        check(f"docs shell: the search fits 320px: text {text or 'normal'}", box["x"] >= 0 and box["x"] + box["width"] <= 320 and inside and over() <= 0, box)
        page.keyboard.press("Escape")
        page.locator("body > .dp-nav .dp-nav-toggle").click()
        switches = page.locator("body > .dp-nav [data-doc-switches]")
        check(f"docs shell: the phone menu holds the switches: text {text or 'normal'}", switches.is_visible() and over() <= 0, over())
        page.context.close()


def usability_css(browser):
    """Panel button room, switch words, underlined links, error text size and contrast"""
    for width, height in ((375, 812), (1280, 800)):
        page = open_page(browser, SHOP, width, height, reduced_motion="reduce")
        page.wait_for_timeout(500)
        page.evaluate("scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' })")
        page.wait_for_timeout(200)
        hit = page.evaluate("""() => {
            const b = document.querySelector('.dp-panel-button');
            if (!b || getComputedStyle(b).display === 'none') return 'hidden';
            const o = b.getBoundingClientRect();
            return [...document.querySelectorAll('main a, main button, main input, main select, main textarea, footer a')].filter((e) => {
                const r = e.getBoundingClientRect();
                return r.width && r.left < o.right && r.right > o.left && r.top < o.bottom && r.bottom > o.top;
            }).map((e) => e.outerHTML.slice(0, 60));
        }""")
        check(f"panel button covers no control at {width}px", hit == "hidden" or hit == [], hit)
        page.context.close()

    page = open_page(browser, SHOP, 1280, saved={"links": "underline"}, reduced_motion="reduce")
    page.wait_for_timeout(500)
    bare = page.evaluate("""() => [...document.querySelectorAll('header a, footer a, .dp-nav-links a')]
        .filter((a) => !a.matches('.dp-button') && a.getBoundingClientRect().width && !getComputedStyle(a).textDecorationLine.includes('underline'))
        .map((a) => a.outerHTML.slice(0, 60))""")
    check("links=underline: every text link in header and footer", not bare, bare)
    page.click(".dp-panel-button")
    words = page.evaluate("[...document.querySelectorAll('.dp-switch')].map((s) => getComputedStyle(s, '::after').content)")
    check("panel switches say On or Off", words and all(w in ('"On"', '"Off"') for w in words), words)
    page.context.close()

    for theme in ("fig", "orchard", "harbor", None):
        for look in ("light", "dark"):
            page = open_page(browser, "docs/form.html", saved={"theme": theme} if theme else None, color_scheme=look, reduced_motion="reduce")
            page.wait_for_timeout(400)
            result = page.evaluate("""() => {
                const field = document.querySelector('.dp-field');
                const error = document.createElement('p');
                error.className = 'dp-field-error';
                error.textContent = 'Sample error';
                field.append(error);
                const hint = document.querySelector('.dp-field-hint');
                const probe = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
                const rgb = (c) => { probe.fillStyle = '#000'; probe.fillStyle = c; probe.fillRect(0, 0, 1, 1); return [...probe.getImageData(0, 0, 1, 1).data].slice(0, 3) };
                const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b) };
                const input = field.querySelector('.dp-input') || field;
                const fg = lum(rgb(getComputedStyle(error).color));
                const bg = lum(rgb(getComputedStyle(input).backgroundColor));
                const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
                return { ratio: (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05), errorRem: parseFloat(getComputedStyle(error).fontSize) / rem, hintRem: hint ? parseFloat(getComputedStyle(hint).fontSize) / rem : 1 };
            }""")
            name = f"{theme or 'default'} {look}"
            check(f"error contrast >= 4.5: {name}", result["ratio"] >= 4.5, result)
            check(f"error and hint text >= 1rem: {name}", result["errorRem"] >= 1 and result["hintRem"] >= 1, result)
            page.context.close()


    # Stronger contrast reaches parts with their own theme and the deep card's softer text
    page = open_page(browser, "docs/card.html", saved={"contrast": "more"}, color_scheme="light", reduced_motion="reduce")
    page.wait_for_timeout(500)
    found = page.evaluate("""() => {
        const preview = document.querySelector('[data-doc-preview][data-dp-theme]');
        const deep = document.querySelector('.dp-card--deep');
        return { themed: preview && getComputedStyle(preview).color,
                 deep: deep && [getComputedStyle(deep.querySelector('.dp-card-title')).color, getComputedStyle(deep.querySelector('.dp-card-text')).color] };
    }""")
    check("contrast more: a part with its own theme gets the strong colors", found["themed"] == "rgb(0, 0, 0)", found)
    check("contrast more: a deep card's text is as strong as its title", found["deep"] and found["deep"][0] == found["deep"][1], found)
    page.context.close()

    # The device's own "more contrast" works with nothing chosen in the panel
    page = open_page(browser, SHOP, contrast="more", reduced_motion="reduce")
    page.wait_for_timeout(500)
    found = page.evaluate("""() => ({ wash: getComputedStyle(document.body, '::before').content,
        glass: getComputedStyle(document.querySelector('.dp-nav'), '::before').backgroundColor,
        ink: getComputedStyle(document.body).color })""")
    check("device more contrast: no wash behind the page", found["wash"] in ("none", "normal"), found)
    check("device more contrast: the glass is solid", "/" not in found["glass"] and "rgba" not in found["glass"], found)
    check("device more contrast: text is black", found["ink"] == "rgb(0, 0, 0)", found)
    page.context.close()

    # Wide spacing reaches buttons and fields, which the browser resets; hidden always hides
    page = open_page(browser, "docs/form.html", saved={"spacing": "wide"}, reduced_motion="reduce")
    page.wait_for_timeout(400)
    found = page.evaluate("""() => {
        const ratio = (el) => parseFloat(getComputedStyle(el).letterSpacing) / parseFloat(getComputedStyle(el).fontSize);
        const button = document.querySelector('.dp-button'), input = document.querySelector('.dp-input');
        const hidden = ['<button class="dp-button" hidden>Hidden</button>', '<article class="dp-card" hidden></article>', '<div class="dp-nav" hidden></div>'].map((html) => {
            const box = document.createElement('div'); box.innerHTML = html; document.body.append(box);
            return getComputedStyle(box.firstElementChild).display;
        });
        const centered = ['dp-cards', 'dp-list', 'dp-gallery'].map((name) => {
            const list = document.createElement('ul'); list.className = `${name} dp-wrap`; document.body.append(list);
            const box = list.getBoundingClientRect();
            return box.left > 0 && Math.abs(box.left - (document.documentElement.clientWidth - box.right)) < 2; // the same room on both sides
        });
        return { button: ratio(button), input: ratio(input), hidden, centered };
    }""")
    check("spacing wide: buttons get the letter spacing", abs(found["button"] - 0.12) < 0.01, found)
    check("spacing wide: fields get the letter spacing", abs(found["input"] - 0.12) < 0.01, found)
    check("hidden hides a card, a button and a nav", found["hidden"] == ["none", "none", "none"], found)
    check("a card grid, list or gallery that is also .dp-wrap is centered", all(found["centered"]), found)
    page.context.close()


    # Every control is at least 24 x 24 px (WCAG 2.5.8), except links inside a sentence
    small_targets = """() => [...document.querySelectorAll('a[href], button, input:not([type=radio]):not([type=checkbox]), select, textarea, summary, label:has(> input)')]
        .filter((el) => {
            const box = el.getBoundingClientRect();
            if (!box.width || el.closest('[hidden], .dp-hidden')) return false;
            const holder = el.parentElement.closest('p, li, td, dd, figcaption');
            const inSentence = el.matches('a') && holder && holder.textContent.trim().length > el.textContent.trim().length;
            return !inSentence && (box.width < 24 || box.height < 24);
        })
        .map((el) => `${el.outerHTML.slice(0, 70)} ${Math.round(el.getBoundingClientRect().width)}x${Math.round(el.getBoundingClientRect().height)}`)"""
    for path, width in ((SHOP, 375), (SHOP, 1280), ("docs/card.html", 1280), ("docs/form.html", 375)):
        page = open_page(browser, path, width, reduced_motion="reduce")
        page.wait_for_timeout(500)
        if page.locator(".dp-panel-button").is_visible():
            page.click(".dp-panel-button")
            page.wait_for_timeout(200)
        small = page.evaluate(small_targets)
        check(f"targets are at least 24px: {path} {width}px with the panel open", not small, small)
        page.context.close()


READ_SCREENSHOT = """
    // Decoded in full before it is drawn: a very tall <img> could be drawn blank in places
    const image = await createImageBitmap(await (await fetch(`data:image/png;base64,${data}`)).blob());
    const canvas = Object.assign(document.createElement('canvas'), { width: image.width, height: image.height });
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.drawImage(image, 0, 0);
"""

# For scripts that measure contrast in the page: rgba(), over(), lum() and ratio()
COLOR_MATH = """
        const probe = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const rgba = (c) => { probe.clearRect(0, 0, 1, 1); probe.fillStyle = '#000'; probe.fillStyle = c; probe.fillRect(0, 0, 1, 1); return [...probe.getImageData(0, 0, 1, 1).data]; };
        const over = ([r, g, b, a], [R, G, B]) => [r, g, b].map((v, i) => Math.round(v * a / 255 + [R, G, B][i] * (1 - a / 255)));
        const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
        const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)]; return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
        const token = (name) => {
            const el = document.body.appendChild(document.createElement('i'));
            el.style.color = `var(${name})`;
            const color = rgba(getComputedStyle(el).color);
            el.remove();
            return color;
        };
        const eachSetting = (measure) => {
            const root = document.documentElement;
            for (const version of ['basic', 'rendered']) for (const theme of ['fig', 'orchard', 'harbor']) for (const look of ['light', 'dark']) for (const more of [false, true]) {
                Object.assign(root.dataset, { dpVersion: version, dpTheme: theme, dpLook: look });
                if (more) root.dataset.dpContrast = 'more'; else delete root.dataset.dpContrast;
                measure(version, `${version} ${theme} ${look}${more ? ' more contrast' : ''}`);
            }
        };
"""


def cards_in_color_blocks(browser):
    """A plain card inside a deep or spark card reads in every theme, look and version, also a card deeper"""
    words = """<h3 class="dp-card-title">Title</h3><p class="dp-card-text">Muted text</p><p class="dp-card-action"><a class="dp-link" href="#a">Link</a></p>"""
    inner = f"""<div class="dp-card">{words}<div class="dp-card">{words}</div></div>"""
    own = f"""<div class="dp-card" data-dp-theme="harbor">{words}</div><div data-dp-theme="orchard">{inner}</div>"""
    cards = "".join(f'<div class="dp-card{block}">{inner}{own}</div>' for block in (" dp-card--deep", " dp-card--spark"))
    page = open_page(browser, SHOP, reduced_motion="reduce")
    page.wait_for_timeout(500)
    found = page.evaluate("(html) => {" + COLOR_MATH + """
        document.body.innerHTML = `${html}<div class="dp-card"><div class="dp-card" id="plain"></div></div>`;
        const fails = new Set();
        let measured = 0;
        const within = (card, color) => { const probe = card.appendChild(document.createElement('i')); probe.style.color = color;
            const found = rgba(getComputedStyle(probe).color); probe.remove(); return found; };
        eachSetting((version, name) => {
            for (const card of document.querySelectorAll('.dp-card .dp-card:not(#plain)')) {
                const style = getComputedStyle(card);
                const surface = rgba(style.backgroundColor);
                // A dark well in a deep card and a light one in a spark card were readable: they stay
                const block = card.parentElement.closest('.dp-card--deep, .dp-card--spark');
                const kept = block.classList.contains('dp-card--deep') === (document.documentElement.dataset.dpLook === 'dark');
                if (kept && !card.closest('[data-dp-theme]:not(html)') && surface + '' !== within(card, 'var(--dp-sunken)') + '') fails.add(`${name} in ${block.className}: a readable well changed`);
                for (const text of card.querySelectorAll(':scope > :is(h3, p)')) {
                    const link = text.querySelector('a') || text;
                    const found = ratio(rgba(getComputedStyle(link).color), surface);
                    measured += 1;
                    if (surface[3] < 255 || found < 4.5) fails.add(`${name} in ${card.parentElement.closest('.dp-card').className}: ${text.className} ${found.toFixed(2)}`);
                }
            }
            const plain = document.getElementById('plain');
            if (rgba(getComputedStyle(plain).backgroundColor) + '' !== within(plain, 'var(--dp-sunken)') + '') fails.add(`${name}: a card in a plain card lost its well`);
        });
        return { measured, fails: [...fails] };
    }""", cards)
    check("contrast: a plain card inside a deep or spark card is readable", found["measured"] > 0 and not found["fails"], (found["measured"], found["fails"][:6]))
    page.context.close()


# What shows each state in forced colors: the part, and the colors that mark it
FORCED_MARKS = """<button class="dp-button" aria-pressed="true" data-mark="pressed toggle" data-paints="fill">On</button>
<button class="dp-button" data-dp-password-toggle aria-pressed="true" data-mark="password button" data-paints="fill">Show</button>
<button class="dp-button" data-dp-busy data-mark="busy button's focus ring" data-paints="outline" data-focus>Saving</button>
<button class="dp-button" aria-pressed="true" data-mark="pressed toggle's focus ring" data-paints="outline" data-focus>On</button>
<fieldset class="dp-choices"><label class="dp-choice"><input type="radio" checked><span data-mark="chosen choice" data-paints="outline">Yes</span></label></fieldset>
<div class="dp-menu" role="menu"><button type="button" class="dp-menu-item" data-mark="hovered menu item" data-paints="outline" data-hover>Rename</button></div>
<header class="dp-nav"><ul class="dp-nav-links"><li><a href="#a" aria-current="page" data-mark="current nav link" data-paints="outline">Home</a></li></ul></header>
<aside class="dp-sidebar"><a class="dp-sidebar-link" href="#a" aria-current="page" data-mark="current sidebar link" data-paints="outline bar">Home</a></aside>"""


def forced_marks(browser):
    """In forced colors the color that marks a state stands out from the page, and a filled part's words from its fill"""
    for look in ("light", "dark"):
        page = open_page(browser, SHOP, forced_colors="active", color_scheme=look, reduced_motion="reduce")
        page.wait_for_timeout(300)
        if not page.evaluate("matchMedia('(forced-colors: active)').matches"):
            note(f"contrast: {ENGINE} has no forced colors, so the state marks are not measured")
            page.context.close()
            return
        page.evaluate("(html) => { document.body.innerHTML = html; }", FORCED_MARKS)
        marks = page.locator("[data-mark]")
        found = []
        for i in range(marks.count()):
            mark = marks.nth(i)
            if mark.get_attribute("data-hover") is not None:
                mark.hover()
            if mark.get_attribute("data-focus") is not None:
                page.keyboard.press("Shift")  # so the focus that follows counts as the keyboard's
                mark.focus()
            found.append(mark.evaluate("(el) => {" + COLOR_MATH + """
                const style = getComputedStyle(el);
                const canvas = el.appendChild(document.createElement('i'));
                canvas.style.forcedColorAdjust = 'none';
                canvas.style.color = 'Canvas';
                const page = rgba(getComputedStyle(canvas).color);
                canvas.remove();
                const against = (color) => Math.round(ratio(over(rgba(color), page), page) * 100) / 100;
                const paints = {
                    fill: () => [against(style.backgroundColor), Math.round(ratio(rgba(style.color), rgba(style.backgroundColor)) * 100) / 100],
                    outline: () => [style.outlineStyle === 'none' ? 0 : against(style.outlineColor)],
                    bar: () => [against(getComputedStyle(el, '::before').backgroundColor)]
                };
                return [el.dataset.mark, el.dataset.paints.split(' ').flatMap((paint) => paints[paint]())];
            }"""))
        low = [(name, ratios) for name, ratios in found if ratios[0] < 3 or min(ratios[1:], default=3) < 3]
        check(f"contrast: forced colors, {look}: every state mark stands out from the page", len(found) == 8 and not low, low or found)
        # A code keeps its own colors there, so it needs the system's ground, not the theme's color for the card
        grounds = page.evaluate("""() => {
            document.body.innerHTML = ['deep', 'spark'].map((tone) => `<div class="dp-card dp-card--${tone}">`
                + '<div class="dp-one-time-code"><input class="dp-input dp-one-time-code-input"></div></div>').join('');
            const system = document.body.appendChild(document.createElement('i'));
            system.style.backgroundColor = 'Canvas';
            return [system, ...document.querySelectorAll('.dp-one-time-code-input')].map((el) => getComputedStyle(el).backgroundColor);
        }""")
        check(f"contrast: forced colors, {look}: a one-time code in a color block lies on the system's color", len(set(grounds)) == 1, grounds)
        page.context.close()


# Every part that writes or has an edge, in each state that changes a color. Left
# to other checks: forced colors (forced_marks), disabled controls, which WCAG
# exempts (a working button's ring is read all the same, to say it is working), and words drawn by CSS, which
# take the colors of real words measured here (a switch's On and Off) or are
# decoration (the breadcrumb's mark). In
# the fixture's copy of the CSS, [data-hover] and [data-focus] stand for :hover
# and :focus-visible, so all states are drawn at once.
DRAWN_BUTTONS = "".join(
    f'<button class="dp-button{kind}" {state} data-hover>Hovered</button><button class="dp-button{kind}" {state}>Button</button>'
    for kind, state in (("", ""), (" dp-button--plain", "data-edge"), (" dp-button--small", 'aria-pressed="false" data-edge'), ("", 'aria-pressed="true"')))
# Working buttons, as they are and as form.js leaves them while a form sends
DRAWN_BUSY = "".join(
    f'<button class="dp-button{kind}" {state} data-dp-busy data-spin>Saving</button>'
    for kind, state in (("", ""), (" dp-button--plain", ""), ("", 'aria-pressed="true"'), ("", 'aria-pressed="false"'))
    for state in (state, f'{state} aria-disabled="true"', f"{state} disabled"))
# The same in the bar, its wide menu and its sheet, where the bar picks the fill
DRAWN_BAR_BUSY = "".join(f'<button class="dp-button{kind}" data-dp-busy data-spin {state}>Saving</button>'
                         for kind in ("", " dp-button--plain") for state in ("", "disabled"))
DRAWN_BADGES = "".join(f'<span class="dp-badge {tone} {style}">{(tone or "neutral")[-3:]} 12</span>'
                       for tone in ("", "dp-badge--ok", "dp-badge--danger", "dp-badge--spark", "dp-badge--deep")
                       for style in ("", "dp-badge--subtle", "dp-badge--outline"))
DRAWN_FIELDS = """<div class="dp-field"><label class="dp-field-label">Label <span class="dp-field-hint">(optional)</span></label>
    <input class="dp-input" placeholder="Placeholder" data-edge><input class="dp-input" value="Typed words" data-edge>
    <p class="dp-field-hint">Hint</p><p class="dp-field-count">12 of 80</p><p class="dp-field-count" data-dp-over>90 of 80</p>
    <p class="dp-field-error">Wrong answer</p></div>
  <input class="dp-input" value="Read only" readonly data-edge><input class="dp-input" value="Wrong" aria-invalid="true" data-edge>
  <input class="dp-input" value="Hovered" data-hover data-edge><input class="dp-input" value="Focused" data-focus data-ring>
  <select class="dp-input" data-edge><option>Selected option</option></select>
  <div class="dp-input-group" data-edge><span class="dp-input-group-text">$</span><input class="dp-input" value="42.00"></div>
  <div class="dp-one-time-code"><input class="dp-input dp-one-time-code-input" value="123456" data-edge="top"></div>
  <div class="dp-choices"><label class="dp-choice"><input type="checkbox"><span data-edge>Off</span></label>
    <label class="dp-choice"><input type="checkbox" checked><span data-edge>Chosen</span></label>
    <label class="dp-choice"><input type="radio" data-hover><span data-edge>Hovered</span></label>
    <label class="dp-choice"><input type="radio" aria-invalid="true"><span data-edge>Wrong</span></label>
    <label class="dp-choice"><input type="checkbox" data-focus><span data-ring>Focused</span></label></div>
  <label class="dp-switch">Switch off<input type="checkbox" role="switch" data-edge data-knob></label>
  <label class="dp-switch">Switch on<input type="checkbox" role="switch" checked data-edge data-knob></label>
  <label class="dp-switch">Switch focused<input type="checkbox" role="switch" data-focus data-ring></label>"""
DRAWN_MARK = '<span class="dp-alert-icon" data-edge></span>'
DRAWN_KIT = f"""<h3 class="dp-card-title">Title 1,234</h3><p class="dp-card-text">Muted words with <a href="#a">a link</a> and <a href="#a" data-hover>a hovered one</a></p>
  <p>Plain words <span class="dp-sample">Sample</span></p><p class="dp-card-meta">$12.50</p>
  <p class="dp-actions"><a class="dp-link" href="#a">Card link</a><a class="dp-link" href="#a" data-focus data-ring>Focused link</a></p>
  <p class="dp-actions">{DRAWN_BUTTONS}<button class="dp-button" data-focus data-ring>Focused</button>
    <button class="dp-button dp-button--plain" data-focus data-ring>Focused plain</button></p>
  <p class="dp-actions">{DRAWN_BUSY}</p>
  <div class="dp-buttons" role="group" data-edge><button class="dp-button dp-button--plain">One</button><button class="dp-button dp-button--plain" data-focus data-ring>Ring</button>
    <button class="dp-button" aria-pressed="true">Two</button></div>
  <p class="dp-actions">{DRAWN_BADGES}</p>
  <div class="dp-table-scroll"><table class="dp-table dp-table--stripes dp-table--hover"><caption>Caption</caption>
    <thead><tr><th>Item</th><th class="dp-table-number" aria-sort="ascending"><button type="button" class="dp-table-sort">Price</button></th></tr></thead>
    <tbody><tr><th scope="row">Loaf</th><td class="dp-table-number">4.50</td></tr><tr><th scope="row">Roll</th><td class="dp-table-number">1.25</td></tr>
    <tr data-hover><th scope="row">Cake</th><td class="dp-table-number">9.00</td></tr></tbody></table></div>
  <ul class="dp-list"><li class="dp-list-item"><h4 class="dp-list-title">Row title</h4><p class="dp-list-text">Row words</p><span class="dp-list-end">3.20</span></li></ul>
  <details class="dp-fold"><summary>Closed question</summary></details><details class="dp-fold"><summary data-hover>Hovered question</summary></details>
  <details class="dp-fold" open><summary data-focus data-ring>Open question</summary><div class="dp-fold-body"><p>Answer</p></div></details>
  <nav class="dp-breadcrumb" aria-label="Path"><ol class="dp-breadcrumb-list"><li class="dp-breadcrumb-item"><a href="#a">Home</a></li>
    <li class="dp-breadcrumb-item"><a href="#a" data-hover>Hovered</a></li><li class="dp-breadcrumb-item"><a href="#a" aria-current="page">Here</a></li></ol></nav>
  <nav class="dp-pagination" aria-label="Pages" style="container-type: normal"><ul class="dp-pagination-list"><li><a class="dp-pagination-previous" role="link" aria-disabled="true" data-edge>Previous</a></li>
    <li><a href="#a" aria-current="page">1</a></li><li><a href="#a">2</a></li><li><a href="#a" data-hover>3</a></li><li><span class="dp-pagination-gap"></span></li>
    <li><a href="#a" data-focus data-ring>9</a></li><li><a class="dp-pagination-next" href="#a" data-edge>Next</a></li></ul></nav>
  <ol class="dp-steps" style="container-type: normal"><li class="dp-steps-item">Done step</li><li class="dp-steps-item" data-dp-state="error">Wrong step</li>
    <li class="dp-steps-item" aria-current="step">This step</li><li class="dp-steps-item"><a href="#a">Linked step</a></li></ol>
  <div class="dp-tabs"><div class="dp-tabs-list" style="flex-wrap: wrap"><a class="dp-tabs-tab" href="#a" aria-selected="true">Chosen</a><a class="dp-tabs-tab" href="#a">Other</a>
    <a class="dp-tabs-tab" href="#a" data-hover>Hovered</a><a class="dp-tabs-tab" href="#a" data-focus data-ring>Focused</a></div></div>
  <div class="dp-menu" role="menu" style="position: static"><span class="dp-menu-label">Label</span><button class="dp-menu-item">Item <span class="dp-menu-key">Ctrl K</span></button>
    <button class="dp-menu-item" data-hover>Hovered <span class="dp-menu-key">Ctrl H</span></button><button class="dp-menu-item dp-menu-item--danger">Delete</button>
    <button class="dp-menu-item dp-menu-item--danger" data-hover>Delete hovered</button><button class="dp-menu-item" role="menuitemradio" aria-checked="true" data-focus data-ring>Chosen</button></div>
  <aside class="dp-sidebar"><p class="dp-sidebar-title">Group</p><a class="dp-sidebar-link" href="#a"><span class="dp-sidebar-label">Link</span><span class="dp-badge">4</span></a>
    <a class="dp-sidebar-link" href="#a" data-hover><span class="dp-sidebar-label">Hovered</span></a><a class="dp-sidebar-link" href="#a" aria-current="page"><span class="dp-sidebar-label">Current</span></a>
    <a class="dp-sidebar-link" href="#a" data-focus data-ring><span class="dp-sidebar-label">Focused</span></a></aside>
  <header class="dp-nav"><a class="dp-nav-brand" href="#a">Brand</a><div class="dp-nav-menu"><ul class="dp-nav-links"><li><a href="#a">Link</a></li>
    <li><a href="#a" data-hover>Hovered</a></li><li><a href="#a" aria-current="page">Current</a></li><li><a href="#a" data-focus data-ring>Ring</a></li></ul></div>
    <div class="dp-nav-actions"><a class="dp-button" href="#a">Order</a><a class="dp-button" href="#a" data-hover>Hovered</a></div></header>
  <div class="dp-hero-note"><p class="dp-hero-note-title">Note</p><p class="dp-hero-note-text">Note words with <a href="#a">a link</a></p></div>
  <button class="dp-panel-button" style="position: relative; inset: auto" aria-label="Accessibility"></button>
  <dialog class="dp-dialog" open style="position: static; margin: 0"><div class="dp-dialog-head"><h3 class="dp-dialog-title">Dialog</h3></div>
    <div class="dp-dialog-body"><p>Dialog words</p></div></dialog>
  {"".join(f'<div class="dp-toast{tone}"><span class="dp-toast-icon"></span><p class="dp-toast-text">Toast message</p><button class="dp-button dp-button--small dp-button--plain dp-toast-action" data-edge>Undo</button></div>'
           for tone in ("", " dp-toast--ok", " dp-toast--danger"))}
  {"".join(f'<div class="dp-alert{tone}">{DRAWN_MARK if "--ok" in tone or "--danger" in tone else ""}<p class="dp-alert-title">Alert title</p><p class="dp-alert-text">Alert words with <a href="#a">a link</a></p><button class="dp-close" aria-label="Dismiss"></button></div>'
           for tone in ("", " dp-alert--ok", " dp-alert--danger", " dp-alert--banner", " dp-alert--banner dp-alert--danger"))}
  <search class="dp-search"><label class="dp-hidden" for="drawn-search">Search</label><div class="dp-input-group"><span class="dp-input-group-icon">Q</span><input class="dp-input" type="search" id="drawn-search" value="Words"><button type="button" class="dp-close dp-close--small" aria-label="Clear"></button></div></search>
  <div class="dp-state"><h3 class="dp-state-title">Nothing yet</h3><p class="dp-state-text">State words</p></div>
  <div class="dp-progress-dial"><progress class="dp-progress dp-progress--ring" max="100" value="40" style="--dp-progress-percent: 40"></progress><span>40%</span></div>
  <div class="dp-meter-label"><label>Meter name</label><span>Low</span></div><meter class="dp-meter" value="0.2"></meter>
  <p class="dp-form-status">Status</p><div data-dp-state="error"><p class="dp-form-status">Not sent</p></div><div data-dp-state="sent"><p class="dp-form-status">Sent</p></div>
  {DRAWN_FIELDS}
  <dl class="dp-description-list"><div><dt>Term</dt><dd>Value with <a href="#a">a link</a></dd></div></dl>
  <ol class="dp-timeline"><li class="dp-timeline-item"><span class="dp-timeline-mark" data-edge>1</span><time datetime="2030-01-01">Jan 1</time><p>Words</p></li>
    <li class="dp-timeline-item dp-timeline-item--ok"><span class="dp-timeline-mark" data-edge>2</span></li><li class="dp-timeline-item dp-timeline-item--danger"><span class="dp-timeline-mark" data-edge>3</span></li>
    <li class="dp-timeline-item dp-timeline-item--spark"><span class="dp-timeline-mark" data-edge>4</span></li><li class="dp-timeline-item dp-timeline-item--deep"><span class="dp-timeline-mark" data-edge>5</span></li>
    <li class="dp-timeline-item" aria-current="step"><span class="dp-timeline-mark">6</span><p class="dp-timeline-title">Now</p></li>
    <li class="dp-timeline-item" data-dp-coming><span class="dp-timeline-mark" data-edge>7</span><time datetime="2030-01-02">Jan 2</time></li></ol>
  <ul class="dp-avatars"><li><a class="dp-avatar" href="#a">SP</a></li><li><span class="dp-avatar">+3</span></li></ul>
  <!-- the hovered and the focused one alone: the fixture holds both states at once, and a ring lies over a neighbor -->
  <ul class="dp-avatars"><li><a class="dp-avatar" href="#a" data-hover>HO</a></li></ul><ul class="dp-avatars"><li><a class="dp-avatar" href="#a" data-focus data-ring>FO</a></li></ul>
  <p><span class="dp-avatar dp-avatar--square">SQ</span></p>
  <p class="dp-actions"><span class="dp-chip" data-edge>Tag</span><a class="dp-chip" href="#a" data-edge>Link</a><a class="dp-chip" href="#a" data-hover data-edge>Hovered</a>
    <a class="dp-chip" href="#a" data-focus data-ring>Focused</a><span class="dp-chip" data-edge><a href="#a">Named</a><button class="dp-close dp-close--small" aria-label="Remove"></button></span></p>"""


# What fills its own background with its card's color, and the badges on it
DRAWN_HEAD = '<table class="dp-table dp-table--sticky"><thead><tr><th>Sticky head</th></tr></thead></table>'
DRAWN_MENU = """<div class="dp-menu" role="menu" style="position: static"><button class="dp-menu-item">Item</button><button class="dp-menu-item dp-menu-item--danger">Delete</button></div>
  <dialog class="dp-dialog" open style="position: static; margin: 0"><div class="dp-dialog-body"><p>Dialog words</p></div></dialog>"""
DRAWN_FILLED = f"""{DRAWN_MENU}{DRAWN_HEAD}
  <p class="dp-actions"><span class="dp-badge">4</span><span class="dp-badge dp-badge--subtle">9</span></p>"""


# A themed box in a color block, with the theme's own words and ground: every part must
# take the box's colors, and a color block in it its own
DRAWN_THEMED = f"""<div data-dp-theme="harbor" style="color: var(--dp-ink); background: var(--dp-ground); padding: 1rem"><div class="dp-state"><p class="dp-state-text">State words</p></div>
  <p class="dp-form-status">Status</p><div class="dp-hero-note"><p class="dp-hero-note-text">Note words</p></div>
  <button class="dp-panel-button" style="position: relative; inset: auto" aria-label="Accessibility"></button>
  <div class="dp-card"><p class="dp-card-text">Card words</p></div>
  <p class="dp-actions"><button class="dp-button">Filled</button><button class="dp-button dp-button--plain" data-edge>Plain</button></p>
  <input class="dp-input" placeholder="Field words" data-edge><label class="dp-choice"><input type="checkbox" checked><span data-edge>Chosen</span></label>
  <label class="dp-switch">Switch on<input type="checkbox" role="switch" checked data-edge data-knob></label>
  <input class="dp-input" placeholder="Wrong words" aria-invalid="true" data-edge>{DRAWN_FILLED}
  <div class="dp-card dp-card--deep"><button class="dp-button">Filled in deep</button><input class="dp-input" placeholder="Field in deep" data-edge></div></div>
  <div data-dp-theme="harbor"><button class="dp-button">No ground</button><input class="dp-input" placeholder="No ground either">
  <label class="dp-choice"><input type="checkbox"><span>Not chosen, no ground</span></label>{DRAWN_HEAD}{DRAWN_MENU}</div>"""


def drawn_glass(tone, behind, theme=""):
    """The glass parts of a color block, or of one with a theme of its own, over the hardest backdrop for its words"""
    own = f' data-dp-theme="{theme}"' if theme else ""
    return f"""<div data-surface="glass in {tone}{' with its own theme' if theme else ''}" class="dp-card dp-card--{tone}"{own}><div data-hard style="background: {behind}; padding: 1rem">
      <header class="dp-nav"><a class="dp-nav-brand" href="#a">Brand</a><div class="dp-nav-menu"><ul class="dp-nav-links"><li><a href="#a">Link</a></li>
        <li><a href="#a" aria-current="page" data-pill="{tone}">Current</a></li></ul></div></header>
      <div class="dp-hero-note"><p class="dp-hero-note-title">Note</p><p class="dp-hero-note-text">Note words with <a href="#a">a link</a></p></div>
      <button class="dp-panel-button" style="position: relative; inset: auto" aria-label="Accessibility" data-edge></button></div></div>"""


DRAWN_GLASS = "".join(drawn_glass(tone, behind, theme) for theme in ("", "harbor") for tone, behind in (("deep", "#fff"), ("spark", "#000")))


# The boxes that open over the page, on surfaces of their own: in the kit they would
# make the page too tall to draw
DRAWN_BOXES = """<div class="dp-popover" style="position: static; display: block"><h4 class="dp-popover-title">Popover title</h4><p>Words with <a href="#a">a link</a></p></div>
  <span class="dp-tooltip" style="position: static; display: block">Tooltip words</span>"""


def drawn_fixtures():
    """The kit on the page, on each surface and nested, then at each depth level:
    two pages, because Chrome leaves parts of one very tall screenshot unpainted.
    The page's own color comes first and last, where the color wash is at its ends."""
    words = """<h3 class="dp-card-title">Nested</h3><p class="dp-card-text">Muted <a href="#a">link</a></p><p class="dp-field-error">Wrong</p>
        <input class="dp-input" placeholder="Nested" data-edge><button class="dp-button dp-button--plain" data-edge>Plain</button><span class="dp-badge dp-badge--subtle">9</span>"""
    def surface(name, attributes, inner=DRAWN_KIT):
        return f'<div data-surface="{name}" {attributes}>{inner}</div>'
    surfaces = [surface("page", ""), surface("card", 'class="dp-card"'),
                surface("sunken", 'class="dp-card"', f'<div class="dp-card">{DRAWN_KIT}</div>')]
    for tone in ("deep", "spark"):
        surfaces.append(surface(tone, f'class="dp-card dp-card--{tone}"'))
        surfaces.append(surface(f"card in {tone}", f'class="dp-card dp-card--{tone}"', f'<div class="dp-card">{DRAWN_KIT}</div>'))
    for name, attributes in (("boxes", ""), ("boxes in deep", 'class="dp-card dp-card--deep"'), ("boxes in spark", 'class="dp-card dp-card--spark"')):
        surfaces.append(surface(name, attributes, DRAWN_BOXES))
    nested = f'<p class="dp-card-text">Muted <a href="#a">link</a></p><p class="dp-actions">{DRAWN_BUTTONS}</p>{DRAWN_FILLED}{DRAWN_FIELDS}'
    for tone, other in (("deep", "spark"), ("spark", "deep")):
        surfaces.append(surface(f"themed box in {tone}", f'class="dp-card dp-card--{tone}"', DRAWN_THEMED))
        surfaces.append(surface(f"{tone} in {other}", f'class="dp-card dp-card--{other}"',
                                f'<div class="dp-card dp-card--{tone}" data-dp-depth="0">{nested}</div>'))
    # The bar's working buttons in its wide menu and beside it, then in its sheet
    bar = (f'<header class="dp-nav"><div class="dp-nav-menu">{DRAWN_BAR_BUSY}</div>'
           f'<div class="dp-nav-actions">{DRAWN_BAR_BUSY}</div></header>')
    for name, attributes in (("bar", ""), ("bar in deep", 'class="dp-card dp-card--deep"'), ("bar in spark", 'class="dp-card dp-card--spark"')):
        surfaces.append(surface(name, f"data-bar {attributes}", bar))
    def sheet(current):
        return ('<header class="dp-nav"><div class="dp-nav-menu" popover data-open><ul class="dp-nav-links"><li><a href="#a">Link</a></li>'
                f'<li><a href="#a" aria-current="page" {current}>Current</a></li></ul>{DRAWN_BAR_BUSY}<a class="dp-button" href="#a">Order</a></div></header>')
    surfaces.append(surface("sheet", "data-sheet", sheet("")))
    for tone in ("deep", "spark"):
        surfaces.append(surface(f"sheet in {tone}", f'data-sheet class="dp-card dp-card--{tone}"', sheet("data-edge")))
    surfaces.append(DRAWN_GLASS)
    flat, surfaces = surfaces, []
    for level in range(6):
        for tone in ("", " dp-card--deep", " dp-card--spark"):
            surfaces.append(surface(f"depth {level}{tone.replace(' dp-card--', ' ')}", f'class="dp-card{tone}" data-dp-depth="{level}"',
                                    f'{DRAWN_KIT if level in (0, 5) else words}<div class="dp-card">{words}</div>'))
    surfaces.append(surface("box at depth 0 in depth 5", 'data-dp-depth="5"', f'<div data-dp-depth="0" style="padding: 1rem">{words}</div>'))
    end = surface("page", "", DRAWN_FIELDS + words)
    return "".join(flat + [end]), "".join([surface("page", "")] + surfaces + [end])


# Reads a screenshot taken with the words see-through: for each piece of text the
# worst pixel behind it, for each edge and focus ring the pixels it touches.
DRAWN_MEASURE = "async ([data, unread]) => {" + READ_SCREENSHOT + COLOR_MATH + """
    const found = new Map(), counted = { text: 0, edge: 0, ring: 0, knob: 0 };
    const pixel = (x, y) => [...context.getImageData(Math.round(x), Math.round(y), 1, 1).data.slice(0, 3)];
    const record = (kind, el, value, need) => {
        counted[kind] += 1;
        if (value >= need) return;
        const part = `${kind} ${el.tagName.toLowerCase()}${el.className ? '.' + String(el.className).trim().replaceAll(/ +/g, '.') : ''}`
            + `${el.closest('[data-hover]') ? ' hovered' : ''} "${(el.textContent || el.value || '').trim().slice(0, 18)}"`;
        const key = `${part} | ${el.closest('[data-surface]').dataset.surface}`;
        if (!found.has(key) || value < found.get(key)[0]) found.set(key, [value, need]);
    };
    // Left out: disabled controls, which WCAG exempts, and what is only for screen readers or decoration
    const exempt = (el) => el.closest(':disabled, [aria-disabled="true"], .dp-hidden, [aria-hidden="true"]') || el.matches('input:disabled + *');
    const opacity = (el) => el ? Number(getComputedStyle(el).opacity) * opacity(el.parentElement) : 1;

    const readText = (el, color, boxes) => {
        const style = getComputedStyle(el);
        const ink = rgba(color);
        // A working button hides its own label; any other words with no color are a fault
        if (exempt(el) || el.closest('[data-dp-busy]') || !el.checkVisibility({ visibilityProperty: true })) return;
        ink[3] *= opacity(el);
        const size = parseFloat(style.fontSize);
        const need = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700) ? 3 : 4.5;
        let worst = 99;
        for (const box of boxes) {
            const x = Math.ceil(box.left) + 1, y = Math.ceil(box.top) + 1, width = Math.floor(box.right) - 1 - x, height = Math.floor(box.bottom) - 1 - y;
            if (width < 1 || height < 1) continue;
            const bytes = context.getImageData(x, y, width, height).data;
            const colors = new Set();
            for (let i = 0; i < bytes.length; i += 4) colors.add((bytes[i] << 16) | (bytes[i + 1] << 8) | bytes[i + 2]);
            for (const c of colors) {
                const under = [c >> 16, (c >> 8) & 255, c & 255];
                worst = Math.min(worst, ratio(over(ink, under), under));
            }
        }
        if (worst < 99) record('text', el, worst, need);
    };

    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        if (!node.data.trim() || node.parentElement.closest('option, style, script')) continue;
        const range = document.createRange();
        range.selectNodeContents(node);
        readText(node.parentElement, getComputedStyle(node.parentElement).color, range.getClientRects());
    }
    // A control's value or placeholder is no text node: its content box is read instead
    for (const el of document.querySelectorAll('input:not([type="checkbox"], [type="radio"]), select')) {
        if (unread && el.matches(unread)) continue;
        const style = getComputedStyle(el), box = el.getBoundingClientRect(), side = (name) => parseFloat(style[name]);
        const left = box.left + side('borderLeftWidth') + side('paddingLeft');
        let right = box.right - side('borderRightWidth') - side('paddingRight');
        if (el.tagName === 'SELECT') right = left + (right - left) / 2; // short of the browser's arrow
        if (el.matches('.dp-one-time-code-input')) right = left + side('fontSize') / 2; // inside the first digit's box
        const middle = box.top + box.height / 2, half = side('fontSize') / 2;
        readText(el, el.value ? style.color : getComputedStyle(el, '::placeholder').color, [{ left, right, top: middle - half, bottom: middle + half }]);
    }

    // Points on each side of a box, as [x, y, outward x, outward y], on its straight part where it has one
    const sides = (el, which) => {
        const box = el.getBoundingClientRect(), corner = Math.min(parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0, box.width / 2, box.height / 2);
        return [
            ...[0.2, 0.5, 0.8].flatMap((at) => [['top', box.left + corner + (box.width - 2 * corner) * at, box.top, 0, -1],
                ['bottom', box.left + corner + (box.width - 2 * corner) * at, box.bottom - 1, 0, 1]]),
            // A pill's ends are all curve, where smoothing thins a line, so it is read above and below only
            ...(2 * corner >= box.height ? [] : [['left', box.left, box.top + box.height / 2, -1, 0], ['right', box.right - 1, box.top + box.height / 2, 1, 0]])
        ].filter(([side]) => !which || which === side).map(([, ...point]) => point);
    };
    // An edge: something drawn across a control's boundary stands out from what is just outside it.
    // data-edge="top" reads one side only, for a one-time code, whose boxes have gaps down the others.
    for (const el of document.querySelectorAll('[data-edge]')) {
        if (exempt(el)) continue;
        let worst = 99;
        for (const [x, y, dx, dy] of sides(el, el.dataset.edge)) {
            const outside = pixel(x + 3 * dx, y + 3 * dy);
            let best = 1;
            for (let step = 1; step >= -2; step -= 1) best = Math.max(best, ratio(pixel(x + step * dx, y + step * dy), outside));
            worst = Math.min(worst, best);
        }
        record('edge', el, worst, 3);
    }
    // A switch's knob stands out from its track, read where the knob sits when turned the other way
    for (const el of document.querySelectorAll('[data-knob]')) {
        const box = el.getBoundingClientRect(), y = box.top + box.height / 2;
        const [start, end] = [pixel(box.left + box.height / 2, y), pixel(box.right - box.height / 2, y)];
        record('knob', el, ratio(start, end), 3);
    }
    // The current page's pill stands out from glass that is toned like its card
    const toned = document.documentElement.dataset.dpLook === 'dark' || 'dpContrast' in document.documentElement.dataset;
    for (const el of document.querySelectorAll('[data-pill="spark"]')) {
        if (!toned || document.documentElement.dataset.dpVersion !== 'rendered') continue;
        const box = el.getBoundingClientRect(), x = box.left + box.width / 2;
        record('edge', el, ratio(pixel(x, box.top + 2), pixel(x, box.top - 3)), 3);
    }
    // A working button's ring stands out from the button: read at its top, against its middle
    for (const el of document.querySelectorAll('[data-spin]')) {
        const box = el.getBoundingClientRect(), x = box.left + box.width / 2, y = box.top + box.height / 2;
        const spinner = getComputedStyle(el, '::before');
        const top = y - parseFloat(spinner.height) / 2 - parseFloat(spinner.borderTopWidth);
        record('ring', el, Math.max(...[0, 1, 2].map((step) => ratio(pixel(x, top + step), pixel(x, y)))), 3);
    }
    // A focus ring: it stands out from what it touches, on both sides
    for (const el of document.querySelectorAll('[data-ring]')) {
        const style = getComputedStyle(el), width = parseFloat(style.outlineWidth), offset = parseFloat(style.outlineOffset);
        if (style.outlineStyle === 'none' || !width) { record('ring', el, 0, 3); continue; }
        let worst = 99;
        // Above and below: in a row of links the ring lies over its neighbors at the sides
        for (const [x, y, dx, dy] of sides(el).filter(([, , , up]) => up)) {
            const at = (step) => pixel(x + step * dx, y + step * dy);
            const start = offset + 1; // the first pixel of the ring, counted outward from the box's last one
            const ring = at(start + Math.floor(width / 2));
            worst = Math.min(worst, ratio(ring, at(start + width + 1)), ratio(ring, at(start - 2)));
        }
        record('ring', el, worst, 3);
    }
    return { fails: [...found].map(([key, [value, need]]) => [key, value, need]), counted };
}"""

DRAWN_WIDTH = 2800  # seven columns, which keeps the page short enough for one screenshot

# The same words, with nothing to see of them; currentColor stays what it was
DRAWN_UNSEEN = """*, *::before, *::after, ::placeholder { -webkit-text-fill-color: transparent !important; text-shadow: none !important;
    text-decoration-color: transparent !important; caret-color: transparent !important; }
/* The browser's own clear mark in a search field is a picture of its own, not the background of the words */
::-webkit-search-cancel-button { visibility: hidden !important; }
/* A grid, not CSS columns: with glass on the page, WebKit on Linux leaves most of the later columns undrawn */
body { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 24px; align-items: start; padding: 24px; }
body > :last-child { grid-column-end: -1; align-self: end; }
[data-bar] :is(.dp-nav, .dp-nav-menu, .dp-nav-actions) { display: grid; gap: 16px; }
/* The sheet where it would lie in the page: opened for real, it would dim everything else */
[data-sheet] .dp-nav-menu[popover] { position: static !important; }
[data-hard] { display: grid; gap: 16px; }
/* The shine at its strongest over all of the glass */
[data-hard] :is(.dp-nav, .dp-hero-note, .dp-panel-button)::before {
    background: linear-gradient(var(--dp-glass-shine, transparent), var(--dp-glass-shine, transparent)), var(--dp-glass) !important; }
[data-surface], [data-surface] .dp-card { display: grid; gap: 16px; }
[data-surface] .dp-actions { row-gap: 24px; }"""


def steady_screenshot(page, tries=5):
    """A screenshot, as base64. Chrome now and then hands back a very tall one with
    parts not yet painted, so there two takes in a row have to agree."""
    if ENGINE != "chrome":
        return base64.b64encode(page.screenshot()).decode()
    session = page.context.new_cdp_session(page)

    def take():  # the same pixels as page.screenshot(), far sooner
        return session.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})["data"]
    last = take()
    for _ in range(tries):
        last, before = take(), last
        if last == before:
            break
    session.detach()
    return last


def drawn_page(browser, body, reduced_transparency=False):
    """The drawn fixture with :hover, :focus-visible and :popover-open turned into attributes"""
    def fixture(page):
        def with_states(route):
            css = (ROOT / "dist" / route.request.url.rsplit("/", 1)[1]).read_text(encoding="utf-8")
            css = css.replace(":hover", "[data-hover]").replace(":focus-visible", "[data-focus]").replace(":popover-open", "[data-open]")
            if reduced_transparency:  # Playwright cannot ask for it, so the rules are made to apply
                css = css.replace("(prefers-reduced-transparency: reduce)", "all")
            route.fulfill(content_type="text/css", body=css)
        page.route("**/dist/depth-ui*.css", with_states)
        page.route("**/drawn-fixture.html", lambda route: route.fulfill(content_type="text/html", body=
            '<!DOCTYPE html><html lang="en" data-dp-theme="fig"><link rel="stylesheet" href="dist/depth-ui.css">'
            f'<link rel="stylesheet" href="dist/depth-ui-rendered.css"><style>{DRAWN_UNSEEN}</style><body>{body}'))
    return open_page(browser, "drawn-fixture.html", DRAWN_WIDTH, 1000, before=fixture, reduced_motion="reduce")


def measure_drawn(page, theme, look, version, more):
    """One setting: what fell short, how many of each kind were read, and two of the colors on screen"""
    palette, height = page.evaluate("""async ([theme, look, version, more]) => {
        const root = document.documentElement;
        Object.assign(root.dataset, { dpTheme: theme, dpLook: look, dpVersion: version });
        if (more) root.dataset.dpContrast = 'more'; else delete root.dataset.dpContrast;
        const card = document.querySelector('.dp-card--deep');
        root.scrollHeight;              // lays the page out, which asks for the theme's fonts
        await document.fonts.ready;     // so nothing moves between the picture and the measuring
        return [`${getComputedStyle(document.body).backgroundColor} ${getComputedStyle(card).backgroundColor}`, root.scrollHeight];
    }""", [theme, look, version, more])
    assert height <= 16384, f"the drawn fixture is {height}px tall, past what one screenshot can hold"
    page.set_viewport_size({"width": DRAWN_WIDTH, "height": height})
    page.evaluate("new Promise((drawn) => requestAnimationFrame(() => requestAnimationFrame(() => document.fonts.ready.then(drawn))))")
    # WebKit's box for a select is its own light gray whatever the page asks, and
    # it draws the words there itself, so they cannot be made see-through
    unread = "select" if ENGINE == "webkit" else ""
    found = page.evaluate(DRAWN_MEASURE, [steady_screenshot(page), unread])
    return found["fails"], found["counted"], palette


def drawn_contrast(browser):
    """Text, edges and focus rings as the browser draws them: every part on every surface, in every theme and look"""
    if ENGINE == "webkit":
        note("contrast: webkit draws a select's box and words itself, so its words are not measured")
    settings = [(theme, look, version, more) for theme in ("fig", "orchard", "harbor") for look in ("light", "dark")
                for version in ("basic", "rendered") for more in (False, True)]
    # The fewest of each kind a setting has to read for its result to mean anything
    flat, depths = drawn_fixtures()
    for name, body, chosen, least, solid in (
            ("flat and nested surfaces", flat, settings, {"text": 500, "edge": 150, "ring": 150, "knob": 20}, False),
            ("depth levels", depths, settings, {"text": 500, "edge": 150, "ring": 100, "knob": 10}, False),
            ("glass with reduced transparency", DRAWN_GLASS, [s for s in settings if s[2] == "rendered" and not s[3]],
             {"text": 8, "edge": 2}, True)):
        page = drawn_page(browser, body, reduced_transparency=solid)
        fails, palettes, thin = [], {}, {}
        for theme, look, version, more in chosen:
            setting = f"{theme} {look} {version}{' more contrast' if more else ''}"
            short, counted, palette = measure_drawn(page, theme, look, version, more)
            if not more:  # the device's own black and white are the same in every theme
                palettes[theme, look] = palette
            if any(counted[kind] < count for kind, count in least.items()):
                thin[setting] = counted
            fails += [(f"{setting}: {what}", value, need) for what, value, need in short]
        check(f"contrast: {name}: the drawn fixture really changes with theme and look",
              len(set(palettes.values())) == len(palettes), palettes)
        fails.sort(key=lambda fail: fail[1] / fail[2])
        check(f"contrast: {name}: drawn text, edges and focus rings pass, in {len(chosen)} settings",
              not thin and not fails,
              (len(fails), thin, [f"{what} {value:.2f} < {need}" for what, value, need in fails[:12]]))
        page.context.close()


def contrast(browser):
    """Every text and surface pair, computed by the browser itself (light-dark, color-mix and all)"""
    page = open_page(browser, SHOP, reduced_motion="reduce")
    page.wait_for_timeout(500)
    fails = page.evaluate("() => {" + COLOR_MATH + """
        const text = ['--dp-ink', '--dp-muted', '--dp-link', '--dp-danger', '--dp-ok'];
        const fails = [];
        eachSetting((version, name) => {
            const pairs = [];
            for (const t of text) for (const s of ['--dp-ground', '--dp-raised', '--dp-sunken']) pairs.push([token(t), token(s), 4.5, `${t} on ${s}`]);
            for (const s of ['--dp-ground', '--dp-raised']) pairs.push([token('--dp-line'), token(s), 3, `--dp-line on ${s}`]);
            for (const [ink, surface] of [['--dp-on-deep', '--dp-deep'], ['--dp-on-deep-muted', '--dp-deep'], ['--dp-on-spark', '--dp-spark'], ['--dp-on-action', '--dp-action']]) {
                pairs.push([token(ink), token(surface), 4.5, `${ink} on ${surface}`]);
            }
            if (version === 'rendered') {
                // The glass on the bar, the sidebar, the hero note and the panel button, over either end of the
                // color wash, plain and under the brightest point of its shine
                const shine = document.documentElement.dataset.dpLook === 'dark' ? [255, 255, 255, 23] : [255, 255, 255, 128];
                for (const wash of ['--dp-wash-from', '--dp-wash-to']) for (const t of ['--dp-ink', '--dp-muted', '--dp-link']) {
                    const glass = over(token('--dp-glass'), token(wash));
                    pairs.push([token(t), glass, 4.5, `${t} on glass over ${wash}`], [token(t), over(shine, glass), 4.5, `${t} on the shine of glass over ${wash}`]);
                }
            }
            for (const [a, b, need, what] of pairs) {
                const found = ratio(a, b);
                if (found < need) fails.push(`${name}: ${what} ${found.toFixed(2)} < ${need}`);
            }
        });
        return fails;
    }""")
    check("contrast: every text and surface pair passes (3 themes x 2 looks x 2 versions x 2 contrast settings)", not fails, fails)
    page.context.close()
    cards_in_color_blocks(browser)
    forced_marks(browser)
    drawn_contrast(browser)


SHOTS = ROOT / "tests" / "shots"


def shots(browser):
    """Pictures to look at by eye, with no pass or fail. CI keeps them as an artifact.
    Chrome's forced-colors emulation flips the media query (so Rendered steps back
    to Basic) but doesn't repaint in system colors: check those on a real device."""
    if ENGINE != "chrome":
        return  # one engine for the pictures, so they compare from run to run
    SHOTS.mkdir(exist_ok=True)
    for old in SHOTS.glob("*.png"):
        old.unlink()
    wanted = []
    for version in ("basic", "rendered"):
        for look in ("light", "dark"):
            wanted.append((f"front-{version}-{look}", "index.html", 1280, {"version": version}, {"color_scheme": look}))
            wanted.append((f"cards-{version}-{look}", "docs/card.html", 1280, {"version": version}, {"color_scheme": look}))
    wanted.append(("shop-forced-colors", SHOP, 1280, None, {"forced_colors": "active"}))
    wanted.append(("shop-320px", SHOP, 320, {"version": "rendered"}, {}))
    wanted.append(("shop-more-contrast-dark", SHOP, 1280, {"version": "rendered", "contrast": "more"}, {"color_scheme": "dark"}))
    for name, path, width, saved, options in wanted:
        page = open_page(browser, path, width, 900, saved=saved, reduced_motion="reduce", **options)
        page.wait_for_timeout(800)
        page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)
        page.context.close()
    missing = [name for name, *_ in wanted if not (SHOTS / f"{name}.png").exists()]
    check(f"shots: {len(wanted)} pictures saved in tests/shots", not missing, missing)


def breadcrumb(browser):
    """The trail wraps, mirrors, keeps its marks out of the spoken text and marks the current page"""
    path = "docs/breadcrumb.html"
    fixture = """
    <div id="box" style="inline-size: WIDTH">
      <nav class="dp-breadcrumb" aria-label="Breadcrumb"><ol class="dp-breadcrumb-list">
        <li class="dp-breadcrumb-item"><a href="#home">Home</a></li>
        <li class="dp-breadcrumb-item"><a href="#kitchen">Kitchen and dining</a></li>
        <li class="dp-breadcrumb-item"><a href="#word">Reclaimedoakwithahandrubbedfinishandaverylongname</a></li>
        <li class="dp-breadcrumb-item"><a href="#a">A</a></li>
        <li class="dp-breadcrumb-item"><a href="#oval" aria-current="page">Oval table</a></li>
      </ol></nav>
    </div>"""
    measure = """() => {
        const box = document.querySelector('#box').getBoundingClientRect();
        const items = [...document.querySelectorAll('#box .dp-breadcrumb-item')];
        const links = items.map((item) => item.querySelector('a').getBoundingClientRect());
        const list = document.querySelector('#box .dp-breadcrumb-list');
        return {
            out: links.filter((r) => r.left < box.left - 1 || r.right > box.right + 1).length,
            small: links.filter((r) => r.width < 23.5 || r.height < 23.5).length,
            scroll: Math.max(list.scrollWidth - list.clientWidth, document.documentElement.scrollWidth - innerWidth),
            lines: new Set(links.map((r) => Math.round(r.top))).size,
            lefts: links.slice(0, 2).map((r) => r.left),
            flips: items.map((item) => getComputedStyle(item, '::before').scale),
            marks: items.map((item) => getComputedStyle(item, '::before').content),
            weights: items.map((item) => getComputedStyle(item.querySelector('a')).fontWeight),
        };
    }"""

    def show(width, window=1280, saved=None, rtl=False, **options):
        page = open_page(browser, path, window, saved=saved, reduced_motion="reduce", **options)
        page.wait_for_timeout(300)
        page.evaluate("([html, rtl]) => { document.body.innerHTML = html; if (rtl) document.documentElement.dir = 'rtl'; }",
                      [fixture.replace("WIDTH", width), rtl])
        return page

    for width, rtl in (("20rem", False), ("70rem", False), ("20rem", True), ("70rem", True)):
        page = show(width, rtl=rtl)
        name = f"breadcrumb {width}{' rtl' if rtl else ''}"
        found = page.evaluate(measure)
        check(f"{name}: links stay in the box, no scroll", found["out"] == 0 and found["scroll"] <= 0, found)
        check(f"{name}: {'wraps onto lines' if width == '20rem' else 'sits on one line'}", (found["lines"] > 1) == (width == "20rem"), found["lines"])
        check(f"{name}: links are at least 24px", found["small"] == 0, found)
        check(f"{name}: no mark before the first place", found["marks"][0] == "none" and "none" not in found["marks"][1:], found["marks"])
        check(f"{name}: marks {'mirror' if rtl else 'point forward'}", set(found["flips"][1:]) == {"-1 1" if rtl else "none"}, found["flips"])
        if width == "70rem":
            check(f"{name}: order follows the reading direction", (found["lefts"][0] > found["lefts"][1]) == rtl, found["lefts"])
        page.context.close()

    for version in ("basic", "rendered"):
        page = show("auto", 320, saved={"version": version, "text": "150"})
        found = page.evaluate(measure)
        check(f"breadcrumb 320px at 150% text, {version}: wraps and never scrolls", found["out"] == 0 and found["scroll"] <= 0 and found["lines"] > 1, found)
        page.context.close()

    page = show("70rem")
    spoken = page.locator("#box nav").aria_snapshot()
    check("breadcrumb: a named landmark with an ordered list of five links",
          'navigation "Breadcrumb"' in spoken and spoken.count("- listitem") == 5 and spoken.count("- link ") == 5, spoken)
    check("breadcrumb: the marks are not in the accessible text", "\u203a" not in spoken, spoken)
    check("breadcrumb: only the last link is the current page", page.evaluate(
        "[...document.querySelectorAll('#box a')].map((a) => a.getAttribute('aria-current')).join()") == ",,,,page")
    weights = page.evaluate(measure)["weights"]
    check("breadcrumb: the current page looks different by weight, not only color", weights[-1] == "600" and set(weights[:-1]) == {"400"}, weights)
    page.evaluate("document.querySelector('#box nav').style.setProperty('--dp-breadcrumb-mark', \"'/'\")")
    marks = page.evaluate(measure)["marks"]
    check("breadcrumb: the mark token changes the mark", all("/" in mark for mark in marks[1:]), marks)
    # Safari's Tab skips links by default, so there the first link is focused by script
    if ENGINE == "webkit":
        page.locator("#box a").first.focus()
    else:
        page.keyboard.press("Tab")
    reached = []
    for step in range(5):
        if step:
            if ENGINE == "webkit":
                page.locator("#box a").nth(step).focus()
            else:
                page.keyboard.press("Tab")
        reached.append(page.evaluate("[document.activeElement.textContent[0], getComputedStyle(document.activeElement).outlineStyle]"))
    check("breadcrumb keyboard: every place takes focus with a visible ring", [r[0] for r in reached] == list("HKRAO") and {r[1] for r in reached} == {"solid"}, reached)
    page.context.close()

    page = show("20rem")
    looks = page.evaluate("""() => [...document.querySelectorAll('#box .dp-breadcrumb-item')].map((item) => {
        const link = item.querySelector('a'), style = getComputedStyle(link);
        return [getComputedStyle(item).alignItems, style.backgroundColor !== 'rgba(0, 0, 0, 0)', parseFloat(style.paddingInlineStart)];
    })""")
    check("breadcrumb: the marks sit on the first line, and only the current page has a pill",
          {l[0] for l in looks} == {"baseline"} and [l[1] for l in looks] == [False] * 4 + [True] and looks[-1][2] > 0, looks)
    page.context.close()

    page = show("20rem", forced_colors="active")
    found = page.evaluate(measure)
    check("breadcrumb forced colors: marks and the current page remain", "none" not in found["marks"][1:] and found["weights"][-1] == "600", found)
    page.context.close()

    page = open_page(browser, path)
    missing = page.evaluate("""() => [...document.querySelectorAll('script[data-doc-play]')].flatMap((block) => {
        const preview = block.closest('[data-doc-example]').querySelector('[data-doc-preview]');
        return JSON.parse(block.textContent).controls.map((control) => control.on).filter((on) => on && !preview.querySelector(on));
    })""")
    check("breadcrumb docs: every playground control finds its element", not missing, missing)
    page.context.close()

    folder = SHOTS / "breadcrumb"
    folder.mkdir(parents=True, exist_ok=True)
    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                name = f"{version}-{theme}-{look}"
                page = open_page(browser, path, 900, saved={"version": version, "theme": theme, "look": look}, reduced_motion="reduce")
                page.wait_for_timeout(450)
                found = Axe().run(page).response["violations"]
                check(f"axe: breadcrumb {name}", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
                page.locator("#examples ~ section").first.scroll_into_view_if_needed()
                page.screenshot(path=str(folder / f"{name}.png"), full_page=True)
                page.context.close()


def luminance(color):
    """How bright an [r, g, b] color is, as WCAG counts it"""
    linear = [v / 12.92 if v <= 10.31475 else ((v / 255 + 0.055) / 1.055) ** 2.4 * 255 for v in color]
    return (0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]) / 255


def contrast_ratio(a, b):
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def paint_over(top, under):
    """An [r, g, b, a] color laid over an [r, g, b] one"""
    return [value * top[3] / 255 + below * (1 - top[3] / 255) for value, below in zip(top, under)]


BADGE_TONES = ("", "ok", "danger", "spark", "deep")
BADGE_STYLES = ("", "subtle", "outline")


def badge_fixture(width):
    """Every tone and style on each surface a badge can sit on, then badges inside other parts"""
    rows = "".join(
        "<p class='dp-actions'>" + "".join(
            f"<span class='dp-badge{f' dp-badge--{tone}' if tone else ''}{f' dp-badge--{style}' if style else ''}'>{tone or 'neutral'} {style}</span>"
            for tone in BADGE_TONES) + "</p>"
        for style in BADGE_STYLES)
    nested = f"<div class='dp-card'><div class='dp-card' data-surface='sunken'>{rows}</div></div>"
    cards = "".join(f"<div class='dp-card{extra}' data-surface='{name}'><h3 class='dp-card-title'>{name} card</h3>{rows}</div>"
                    for name, extra in (("raised", ""), ("deep", " dp-card--deep"), ("spark", " dp-card--spark")))
    return f"""<main id="box" style="inline-size: {width}; margin-inline: auto; display: grid; gap: 1rem; padding-block: 1rem">
        <h2>Heading <span class="dp-badge dp-badge--spark">New</span></h2>
        <div data-surface="ground">{rows}</div>{cards}{nested}
        <p class="dp-actions">
            <button type="button" class="dp-button">Inbox <span class="dp-badge dp-badge--spark dp-badge--round">3<span class="dp-hidden"> unread</span></span></button>
            <button type="button" class="dp-button dp-button--plain">Messages <span class="dp-badge dp-badge--dot dp-badge--danger"><span class="dp-hidden">unread</span></span></button>
            <button type="button" class="dp-button">Orders <span class="dp-badge" data-on-button>12</span></button>
            <button type="button" class="dp-button">Sample <span class="dp-badge" data-long>a very long badge label that cannot fit inside a narrow button</span></button>
        </p>
        <p><span class="dp-badge dp-badge--subtle" data-long>A sample label that is much too long to be a label at all</span></p>
    </main>"""


# The colors of each badge: its text, its own fill, and what may be behind it
BADGE_COLORS = """() => {
    const canvas = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    const rgba = (color) => { canvas.clearRect(0, 0, 1, 1); canvas.fillStyle = color; canvas.fillRect(0, 0, 1, 1); return [...canvas.getImageData(0, 0, 1, 1).data]; };
    const rendered = document.documentElement.dataset.dpVersion === 'rendered';
    const behind = {
        ground: ['--dp-ground', ...(rendered ? ['--dp-wash-from', '--dp-wash-to'] : [])].map((name) => `var(${name})`),
        raised: ['var(--dp-raised)'], sunken: ['var(--dp-sunken)'], spark: ['var(--dp-spark)'],
        deep: ['var(--dp-deep)', ...(rendered ? ['color-mix(in oklab, var(--dp-deep) 88%, #fff)'] : [])],
    };
    return [...document.querySelectorAll('[data-surface]')].flatMap((surface) => {
        const probe = surface.appendChild(document.createElement('i'));
        const under = behind[surface.dataset.surface].map((color) => { probe.style.color = color; return rgba(getComputedStyle(probe).color); });
        probe.remove();
        return [...surface.querySelectorAll('.dp-badge')].map((badge) => {
            const style = getComputedStyle(badge);
            return { name: `${badge.className} on ${surface.dataset.surface}`, text: rgba(style.color), fill: rgba(style.backgroundColor), under };
        });
    });
}"""

# The fill of a neutral badge, and of the filled button under it
BADGE_ON_BUTTON = """() => {
    const canvas = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    const badge = document.querySelector('[data-on-button]');
    return [badge, badge.parentElement].map((el) => { canvas.clearRect(0, 0, 1, 1); canvas.fillStyle = getComputedStyle(el).backgroundColor; canvas.fillRect(0, 0, 1, 1); return [...canvas.getImageData(0, 0, 1, 1).data]; });
}"""

# Badges that stick out of their box or their button
BADGES_OUTSIDE = """() => [...document.querySelectorAll('.dp-badge')].filter((badge) => {
    const own = badge.getBoundingClientRect(), holder = (badge.closest('button, a, .dp-card, main') || document.body).getBoundingClientRect();
    return own.left < holder.left - 0.5 || own.right > holder.right + 0.5;
}).map((badge) => { const h = badge.closest('button, a, .dp-card, main'), a = badge.getBoundingClientRect(), b = h.getBoundingClientRect(); return `${badge.className} ${h.tagName}.${h.className} ${a.left.toFixed(0)}-${a.right.toFixed(0)} in ${b.left.toFixed(0)}-${b.right.toFixed(0)}`; })"""


def badge_page(browser, width="100%", window=1280, theme="fig", look="light", version="basic", saved=None, **context):
    page = open_page(browser, f"docs/sample.html?theme={theme}&look={look}&version={version}", window, saved=saved, reduced_motion="reduce", **context)
    page.wait_for_timeout(300)
    page.evaluate("(html) => { document.body.innerHTML = html }", badge_fixture(width))
    page.wait_for_timeout(200)
    return page


def badge(browser):
    """Badges: contrast on every tone and surface, fit inside other parts, high contrast and names"""
    shots = SHOTS / "badge"
    shots.mkdir(parents=True, exist_ok=True)
    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                name = f"{version}-{theme}-{look}"
                page = badge_page(browser, theme=theme, look=look, version=version)
                for contrast in ("", "more"):
                    page.evaluate("(more) => more ? document.documentElement.dataset.dpContrast = more : delete document.documentElement.dataset.dpContrast", contrast)
                    weak = [(found["name"], round(ratio, 2)) for found in page.evaluate(BADGE_COLORS) for under in found["under"]
                            for ratio in [contrast_ratio(found["text"][:3], paint_over(found["fill"], under[:3]))] if ratio < 4.5]
                    check(f"badge contrast >= 4.5: {name} {contrast}", not weak, weak[:4])
                page.evaluate("delete document.documentElement.dataset.dpContrast")
                faint = [(found["name"], round(ratio, 2)) for found in page.evaluate(BADGE_COLORS)
                         if found["name"] in ("dp-badge dp-badge--spark on spark", "dp-badge dp-badge--deep on deep")
                         for under in found["under"] for ratio in [contrast_ratio(found["fill"][:3], under[:3])] if ratio < 3]
                check(f"badge: solid on a card of its own color stays solid: {name}", not faint, faint)
                pill = page.evaluate(BADGE_ON_BUTTON)
                ratio = contrast_ratio(pill[0][:3], pill[1][:3])
                check(f"badge: a neutral count stands out on a filled button: {name}", ratio >= 3, (round(ratio, 2), pill))
                page.screenshot(path=str(shots / f"{name}.png"), full_page=True)
                page.context.close()

    for width in ("20rem", "70rem"):
        page = badge_page(browser, width)
        outside = page.evaluate(BADGES_OUTSIDE)
        check(f"badge: stays inside its box and button at {width}", not outside, outside)
        cut = page.evaluate("[...document.querySelectorAll('[data-long]')].map((b) => [b.scrollWidth > b.clientWidth, b.getClientRects().length])")
        check(f"badge: long text is one line with an ellipsis at {width}", all(clipped and lines == 1 for clipped, lines in cut), cut)
        heights = page.evaluate("[...document.querySelectorAll('.dp-badge--dot, p:first-of-type .dp-badge')].map((b) => [b.offsetWidth, b.offsetHeight])")
        check(f"badge: a dot is round at {width}", any(w == h < 16 for w, h in heights), heights[:6])
        page.context.close()

    page = badge_page(browser, "20rem")
    page.evaluate("document.documentElement.dir = 'rtl'")
    outside = page.evaluate(BADGES_OUTSIDE)
    check("badge: right to left stays inside, with no sideways scroll", not outside and page.evaluate("document.documentElement.scrollWidth <= innerWidth"), outside)
    check("badge: in right to left a count sits at the button's left", page.evaluate("""(() => { const badge = document.querySelector('button .dp-badge');
        return badge.getBoundingClientRect().left - badge.parentElement.getBoundingClientRect().left < badge.parentElement.getBoundingClientRect().width / 2; })()"""))
    check("badge: a button's name holds the hidden words", page.get_by_role("button", name="Inbox 3 unread", exact=True).count() == 1
          and page.get_by_role("button", name="Messages unread", exact=True).count() == 1)
    check("badge: never a tab stop", page.evaluate("[...document.querySelectorAll('.dp-badge')].every((b) => b.tabIndex === -1 && !b.getAttribute('role'))"))
    found = Axe().run(page).response["violations"]
    check("badge: axe", not [v for v in found if v["id"] not in ("region", "page-has-heading-one")], [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
    page.evaluate("document.querySelector('button').setAttribute('data-dp-busy', '')")
    check("badge: a busy button hides its badge", page.locator("button .dp-badge").first.is_hidden())
    page.context.close()

    page = badge_page(browser, window=320, saved={"text": "150"})
    outside = page.evaluate(BADGES_OUTSIDE)
    check("badge: 320px at 150% text", not outside and page.evaluate("document.documentElement.scrollWidth <= innerWidth"), outside)
    page.context.close()

    page = open_page(browser, "docs/badge.html", 320, saved={"version": "basic", "text": "150"}, reduced_motion="reduce")
    page.wait_for_timeout(300)
    cut = page.evaluate("[...document.querySelectorAll('[data-doc-preview] .dp-badge--round')].filter((b) => b.scrollWidth > b.clientWidth).map((b) => b.textContent)")
    check("badge: no count is cut in a button at 320px and 150% text", not cut, cut)
    page.context.close()

    page = badge_page(browser, forced_colors="active")
    edges = page.evaluate("""[...document.querySelectorAll('.dp-badge')].map((b) => { const s = getComputedStyle(b); return [s.borderTopStyle, parseFloat(s.borderTopWidth)]; })""")
    check("badge: high contrast mode has a border to draw, on a dot too", all(style == "solid" and width >= 0.9 for style, width in edges), edges[:4])
    page.screenshot(path=str(shots / "forced-colors.png"), full_page=True)
    page.context.close()


def spinner(browser):
    """The spinner: its name, its motion and still form, its fit, and pictures of every theme"""
    path = "docs/spinner.html"
    running = "() => [...document.querySelectorAll('[data-doc-preview] .dp-spinner')].map((s) => getComputedStyle(s).animationName)"
    for label, expected, options in (("motion on", {"dp-turn", "dp-grow"}, {}),
                                     ("reduced motion", {"none"}, {"reduced_motion": "reduce"}),
                                     ("motion off", {"none"}, {"saved": {"motion": "off"}})):
        page = open_page(browser, path, **options)
        page.wait_for_timeout(400)
        found = set(page.evaluate(running))
        check(f"spinner: {label} runs {sorted(expected)}", found == expected, found)
        page.context.close()

    page = open_page(browser, path, reduced_motion="reduce")
    page.wait_for_timeout(400)
    statuses = page.locator("[data-doc-preview] .dp-spinner[role=status]")
    names = statuses.all_text_contents()
    check("spinner: every status is named Loading", names and set(names) == {"Loading"}, names)
    hidden_name = statuses.first.locator(".dp-hidden").bounding_box()
    check("spinner: the name is not on screen", hidden_name["width"] <= 1 and hidden_name["height"] <= 1, hidden_name)
    button = page.get_by_role("button", name="Saving order", exact=True)
    check("spinner: a button with a spinner is named by its own text", button.count() == 1)
    found = page.evaluate("""() => {
        const inside = (el, box) => { const a = el.getBoundingClientRect(), b = box.getBoundingClientRect();
            return a.left >= b.left && a.right <= b.right && a.top >= b.top && a.bottom <= b.bottom; };
        const inButtons = [...document.querySelectorAll('[data-doc-preview] .dp-button .dp-spinner')];
        const ring = document.querySelector('[data-doc-preview] .dp-button .dp-spinner');
        const busy = ring.parentElement.cloneNode(true);
        busy.setAttribute('data-dp-busy', '');
        ring.parentElement.after(busy);
        const [own, other] = [getComputedStyle(ring), getComputedStyle(busy, '::before')];
        const width = (selector) => parseFloat(getComputedStyle(document.querySelector(`[data-doc-preview] ${selector}`)).width);
        const result = {
            inButtons: inButtons.every((s) => inside(s, s.parentElement)),
            likeBusy: [own.width, own.borderTopWidth] + '' === [other.width, other.borderTopWidth] + '',
            followsText: width('h3 .dp-spinner') !== width('p .dp-spinner'),
            small: width('.dp-spinner--small') < width('.dp-spinner')
        };
        busy.remove();
        return result;
    }""")
    check("spinner: it stays inside its button", found["inButtons"], found)
    check("spinner: it matches the busy button's ring", found["likeBusy"], found)
    check("spinner: it takes its size from the text, and small is smaller", found["followsText"] and found["small"], found)
    page.context.close()

    # A narrow box, a wide one, right to left, and large text on a small screen
    fits = """(width) => [...document.querySelectorAll('[data-doc-preview]')].every((box) => {
        box.style.width = width;
        return box.scrollWidth <= box.clientWidth;
    })"""
    gap = "() => { const s = getComputedStyle(document.querySelector('[data-doc-preview] .dp-spinner')); return [s.borderLeftColor, s.borderRightColor].map((c) => c !== s.color && c !== 'rgba(0, 0, 0, 0)') }"
    page = open_page(browser, path, reduced_motion="reduce")
    page.wait_for_timeout(400)
    for width in ("20rem", "100%"):
        check(f"spinner: nothing overflows a {width} box", page.evaluate(fits, width))
    check("spinner: the faint track is at the end side", page.evaluate(gap) == [False, True], page.evaluate(gap))
    page.evaluate("document.documentElement.dir = 'rtl'")
    check("spinner: the faint track mirrors right to left", page.evaluate(gap) == [True, False], page.evaluate(gap))
    page.context.close()
    page = open_page(browser, path, 320, saved={"text": "150"}, reduced_motion="reduce")
    page.wait_for_timeout(400)
    over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    check("spinner: no sideways scroll at 320px with 150% text", over <= 0, over)
    page.context.close()

    page = open_page(browser, path, forced_colors="active", reduced_motion="reduce")
    page.wait_for_timeout(400)
    if page.evaluate("matchMedia('(forced-colors: active)').matches"):
        check("spinner: forced colors keep the faint track in the ring", page.evaluate(gap) == [False, True], page.evaluate(gap))
        found = page.evaluate("""() => [...document.querySelectorAll('[data-doc-preview] .dp-spinner')].every((s) => {
            const style = getComputedStyle(s), color = getComputedStyle(s.parentElement).color;
            return s.matches('.dp-spinner--grow') ? style.backgroundColor === color : style.borderTopColor === color;
        })""")
        check("spinner: forced colors draw it in the color of the text around it", found)
    page.context.close()

    if ENGINE != "chrome":
        return  # one engine for the pictures, as in shots
    folder = SHOTS / "spinner"
    folder.mkdir(parents=True, exist_ok=True)
    for version in VERSIONS:
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, path, 800, saved={"version": version, "theme": theme}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(500)
                page.add_style_tag(content=".doc-code, .doc-states, .dp-nav, .dp-panel-button { display: none !important; }")
                page.locator("#examples ~ .doc-example").first.scroll_into_view_if_needed()
                top = page.locator("#spinners-title").bounding_box()
                bottom = page.locator("#when").bounding_box()
                scrolled = page.evaluate("scrollY")
                page.screenshot(path=str(folder / f"{version}-{theme}-{look}.png"), full_page=True,
                                clip={"x": 0, "y": top["y"] + scrolled, "width": 800, "height": bottom["y"] - top["y"]})
                page.context.close()


# Counts the listeners on the page itself, also those taken off by an AbortSignal
# Counts what waits for something on the page: listeners on any element, and observers
COUNT_WAITING = """
    window.waiting = new Set();
    const { addEventListener, removeEventListener } = EventTarget.prototype;
    const ids = new WeakMap();
    let given = 0;
    const idOf = (thing) => {
        if (!ids.has(thing)) ids.set(thing, given += 1);
        return ids.get(thing);
    };
    const keyOf = (target, type, listener, options) =>
        [idOf(target ?? window), type, idOf(listener), Boolean(options?.capture ?? options === true)].join();
    EventTarget.prototype.addEventListener = function (type, listener, options) {
        if (listener && !options?.once && !options?.signal?.aborted) {
            const key = keyOf(this, type, listener, options);
            waiting.add(key);
            if (options?.signal) addEventListener.call(options.signal, 'abort', () => waiting.delete(key));
        }
        return addEventListener.call(this, type, listener, options);
    };
    EventTarget.prototype.removeEventListener = function (type, listener, options) {
        if (listener) waiting.delete(keyOf(this, type, listener, options));
        return removeEventListener.call(this, type, listener, options);
    };
    for (const name of ['MutationObserver', 'ResizeObserver', 'IntersectionObserver']) {
        window[name] = class extends window[name] {
            observe(...target) { waiting.add(this); super.observe(...target); }
            disconnect() { waiting.delete(this); super.disconnect(); }
        };
    }
"""

# What the effects put on the page: all 0 in Basic, and the same after every switch back
EFFECT_MARKS = """() => {
    const count = (selector) => document.querySelectorAll(selector).length;
    const styled = (name) => [...document.querySelectorAll('[style]')].filter((part) => part.style.getPropertyValue(name)).length;
    return {
        canvases: count('.dp-object canvas'), live: count('.dp-object[data-dp-live]'), tilting: count('.dp-tilt'),
        bent: count('.dp-bend'), bends: styled('--dp-bend'), leans: styled('--dp-tilt-x'), lenses: count('body > svg[aria-hidden]'),
    };
}"""


def effects_stop(browser):
    """Rendered gives back everything it changed, also when it is switched off or stilled halfway"""
    page = open_page(browser, "examples/coffee-shop/about.html", reduced_motion="no-preference",
                     before=lambda p: p.add_init_script(COUNT_WAITING))
    switch = """async (version) => {
        const { settings } = await import('/dist/js/depth-ui.js');
        settings.set({ version });
    }"""
    frames = """async () => {
        let count = 0;
        const real = window.requestAnimationFrame;
        window.requestAnimationFrame = (step) => { count += 1; return real(step); };
        await new Promise((done) => setTimeout(done, 300));
        window.requestAnimationFrame = real;
        return count;
    }"""
    waiting = "waiting.size"
    seen = []
    for _ in range(10):
        page.evaluate(switch, "rendered")
        page.wait_for_selector("[data-dp-sway][data-dp-live]", timeout=10000)
        page.wait_for_selector(".dp-tilt")
        on = (page.evaluate(EFFECT_MARKS), page.evaluate(waiting))
        page.hover(".dp-cards .dp-card.dp-tilt")  # a card and the object are moving as it goes off
        page.evaluate(switch, "basic")
        off = (page.evaluate(EFFECT_MARKS), page.evaluate(waiting))
        seen.append((on, off, page.evaluate(frames)))
        page.mouse.move(0, 0)
    first_on, first_off, _ = seen[0]
    check("motion: Basic keeps nothing of the effects", not any(first_off[0].values()) and all(s[2] == 0 for s in seen), seen[0])
    check("motion: ten switches leave one of each", all(s[0] == first_on and s[1] == first_off for s in seen), [seen[0], seen[-1]])

    page.evaluate(switch, "rendered")
    page.wait_for_selector(".dp-tilt")
    card = page.locator(".dp-cards .dp-card.dp-tilt").first
    card.scroll_into_view_if_needed()
    box = card.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.move(box["x"] + box["width"] - 4, box["y"] + 4)
    page.wait_for_function("document.querySelector('.dp-tilt').style.getPropertyValue('--dp-tilt-y')")
    page.evaluate("""async () => {
        const { settings } = await import('/dist/js/depth-ui.js');
        settings.set({ motion: 'off' });
    }""")
    still = (page.evaluate(frames), page.evaluate(EFFECT_MARKS))
    check("motion: Stop motion halfway stills the card and the object", still[0] == 0 and not still[1]["leans"] and not still[1]["live"], still)
    check("motion: no errors while switching effects", not page.problems, page.problems[:2])
    page.context.close()

    # One effect file is slow: the others must still stop when Basic is chosen meanwhile
    held = []
    page = open_page(browser, "examples/coffee-shop/about.html", saved={"version": "basic"}, reduced_motion="no-preference",
                     before=lambda p: p.route("**/js/effects/glass.js", held.append))
    page.evaluate(switch, "rendered")
    page.wait_for_selector("[data-dp-sway][data-dp-live]", timeout=10000)
    page.evaluate(switch, "basic")
    left = page.evaluate(EFFECT_MARKS)
    check("motion: switching off stops effects while another still downloads", held and not any(left.values()), (len(held), left))
    for route in held:
        route.continue_()
    page.wait_for_timeout(300)
    left = page.evaluate(EFFECT_MARKS)
    check("motion: a late file starts nothing in Basic", not any(left.values()), left)
    page.context.close()


def motion(browser):
    """settled() waits for a real transition only where motion is allowed; hide() keeps focus where the part was"""
    for name, reduce, saved in (("motion on", "no-preference", None), ("reduced motion", "reduce", None), ("Stop motion", "no-preference", {"motion": "off"})):
        page = open_page(browser, "docs/button.html", saved=saved, reduced_motion=reduce)
        page.wait_for_timeout(300)
        running, left = page.evaluate("""async () => {
            const dp = await import(new URL('../dist/js/depth-ui.js', location.href).href);
            const button = document.querySelector('.doc-main .dp-button:not(.dp-button--plain)');
            button.style.backgroundColor = 'rgb(200, 0, 0)';
            const running = button.getAnimations().length;
            await dp.settled(button);
            return [running, button.getAnimations().length];
        }""")
        expected = 1 if name == "motion on" else 0
        check(f"motion: {name} gives {expected} transition to wait for", running == expected and left == 0, (running, left))
        page.context.close()

    page = open_page(browser, "docs/button.html", reduced_motion="reduce")
    gone = page.evaluate("""async () => {
        const dp = await import(new URL('../dist/js/depth-ui.js', location.href).href);
        const notice = document.createElement('div');
        notice.innerHTML = '<p>Saved.</p><button type="button">Close</button>';
        document.querySelector('.doc-main').prepend(notice);
        notice.querySelector('button').focus();
        await dp.hide(notice, { said: 'Message dismissed' });
        const spot = document.activeElement;
        return { hidden: notice.hidden, said: spot.textContent, after: notice.nextElementSibling === spot, leaving: notice.hasAttribute('data-dp-leaving') };
    }""")
    check("motion: hide() hides the part and keeps focus where it was", gone == {"hidden": True, "said": "Message dismissed", "after": True, "leaving": False}, gone)
    page.keyboard.press("Tab")
    check("motion: the focus spot goes once focus moves on", page.evaluate("!document.querySelector('.doc-main > span.dp-hidden[tabindex]')"))
    page.context.close()
    hidden_focus(browser)
    hide_click_stays(browser)

    page = open_page(browser, "docs/button.html", reduced_motion="no-preference")
    page.wait_for_timeout(300)
    found = page.evaluate("""async () => {
        const dp = await import(new URL('../dist/js/depth-ui.js', location.href).href);
        const style = document.createElement('style');
        style.textContent = `
            .t-part { transition: opacity 0.2s; }
            .t-part[data-dp-leaving] { opacity: 0; }
            .t-toast { animation: t-count 8s; }
            @keyframes t-count { from { translate: 0 1px; } }`;
        document.head.append(style);
        const main = document.querySelector('.doc-main');
        const found = {};
        const make = (tag, attributes) => {
            const part = document.createElement(tag);
            for (const [name, value] of Object.entries(attributes)) part.setAttribute(name, value);
            part.innerHTML = '<p>Saved.</p><button type="button">Close</button>';
            main.prepend(part);
            return part;
        };

        const toast = make('div', { class: 't-part t-toast' });
        toast.getAnimations()[0].pause();
        const started = performance.now();
        const done = dp.hide(toast);
        await done;
        found.toast = toast.hidden && performance.now() - started < 2000;

        for (const [name, tag, attributes, show, isOpen] of [
            ['dialog', 'dialog', { class: 't-part' }, (part) => part.showModal(), (part) => part.open],
            ['popover', 'div', { class: 't-part', popover: 'auto' }, (part) => part.showPopover(), (part) => part.matches(':popover-open')],
            ['manual popover', 'div', { class: 't-part', popover: 'manual' }, (part) => part.showPopover(), (part) => part.matches(':popover-open')],
        ]) {
            const opener = make('div', {}).querySelector('button');
            const part = make(tag, attributes);
            opener.focus();
            show(part);
            part.querySelector('button').focus();
            const hiding = dp.hide(part, { said: 'Closed' });
            const moving = part.getAnimations().length;
            await hiding;
            const active = document.activeElement;
            found[name] = { moving, open: isOpen(part), hidden: part.hidden,
                focus: active === opener ? 'opener' : active.textContent === 'Closed' ? 'spot' : active.localName };
            part.remove();
        }

        const section = make('div', {});
        const inner = document.createElement('dialog');
        inner.innerHTML = '<button type="button">Close</button>';
        section.append(inner);
        inner.showModal();
        inner.querySelector('button').focus();
        await dp.hide(section, { said: 'Closed' });
        found.inside = { open: inner.open, hidden: section.hidden, modal: !!document.querySelector('dialog:modal'),
            focused: !section.contains(document.activeElement) && document.activeElement !== document.body };
        return found;
    }""")
    check("motion: hide() does not wait for a paused countdown", found["toast"], found)
    for name, focus in (("dialog", "opener"), ("popover", "opener"), ("manual popover", "spot")):
        expected = {"moving": 1, "open": False, "hidden": False, "focus": focus}
        check(f"motion: hide() closes a {name} after its motion and keeps focus", found[name] == expected, found[name])
    check("motion: hide() closes a modal inside the part and keeps focus", found["inside"] == {"open": False, "hidden": True, "modal": False, "focused": True}, found["inside"])
    check("motion: no errors from hide()", not page.problems, page.problems[:2])
    page.context.close()
    effects_stop(browser)


# One list, table or grid at a time; the button named "go" holds focus, and [data-x] is hidden
HIDE_ITEMS = [
    ("the next item's same button", '<ul><li><button>a</button></li><li data-x><button>b</button><button id="go">b2</button></li><li><button>c</button><button>c2</button></li></ul>', "c2"),
    ("the previous item after the last", '<ul><li><button>a</button></li><li data-x><button id="go">b</button></li></ul>', "a"),
    ("past an item hidden by CSS", '<ul><li data-x><button id="go">a</button></li><li style="display: none"><button>b</button></li><li><button>c</button></li></ul>', "c"),
    ("past a disabled button", '<ul><li data-x><button id="go">a</button></li><li><button disabled>b</button><button>b2</button></li></ul>', "b2"),
    ("the next table row", '<table><thead><tr><th>Name</th></tr></thead><tbody><tr data-x><td><button id="go">a</button></td></tr><tr><td><button>b</button></td></tr></tbody></table>', "b"),
    ("the next card in a grid", '<div class="dp-grid"><div class="dp-card" data-x><button id="go">a</button></div><div class="dp-card"><button>b</button></div></div>', "b"),
    ("the next tile", '<div class="dp-tiles"><div data-x><button id="go">a</button></div><div><a href="#main">b</a></div></div>', "b"),
    ("the heading after the last item", '<section><h3>Order</h3><ul><li data-x><button id="go">a</button></li></ul></section>', "Order"),
    ("the heading after the last row", '<section><h3>Visits</h3><div class="dp-table-scroll"><table><tbody><tr data-x><td><button id="go">a</button></td></tr></tbody></table></div></section>', "Visits"),
    ("the list itself with no heading", '<section><ul aria-label="Empty now"><li data-x><button id="go">a</button></li></ul></section>', "Empty now"),
    ("the next item past a dialog it holds", '<ul><li data-x><button id="go">a</button><dialog open><button>in</button></dialog></li><li><button>b</button></li></ul>', "b"),
    ("the same button, not counting tabindex -1", '<ul><li data-x><span tabindex="-1">s</span><button id="go">a</button><button>a2</button></li><li><button>b</button><button>b2</button></li></ul>', "b"),
    ("the heading over a section that is the grid", '<section><h3>Cards</h3><section class="dp-grid" aria-label="Grid"><div data-x><button id="go">a</button></div></section></section>', "Cards"),
    ("the next item after a modal it holds closes", '<ul><li data-x><dialog data-modal><button id="go">in</button></dialog></li><li><button>b</button></li></ul>', "b"),
]


def hidden_focus(browser):
    """Where focus goes when dp.hide() takes away one of a list, table or grid"""
    for name, html, wanted in HIDE_ITEMS:
        page = open_page(browser, "docs/motion.html", reduced_motion="reduce")
        page.wait_for_timeout(200)
        found = page.evaluate("""async (html) => {
            const dp = await import('/dist/js/depth-ui.js');
            const box = document.createElement('div');
            box.innerHTML = html;
            document.querySelector('.doc-main').append(box);
            box.querySelector('[data-modal]')?.showModal();
            box.querySelector('#go').focus();
            await dp.hide(box.querySelector('[data-x]'), { said: 'Removed' });
            const now = document.activeElement;
            return { now: now.getAttribute('aria-label') || now.textContent.trim(), body: now === document.body,
                     lent: now.matches('h3, ul') ? now.getAttribute('tabindex') : '-1' };
        }""", html)
        check(f"hide: focus goes to {name}", found == {"now": wanted, "body": False, "lent": "-1"}, found)
        page.wait_for_timeout(200)
        said = page.evaluate("[...document.querySelectorAll('[role=status]')].map((e) => e.textContent).join()")
        check(f"hide: {name} is said aloud", "Removed" in said, said)
        if wanted in ("Order", "Visits", "Empty now", "Cards"):
            page.keyboard.press("Tab")
            left = page.evaluate("document.querySelectorAll('.doc-main :is(h3, ul)[tabindex]').length")
            check(f"hide: {name} gives the tab stop back", left == 0, left)
        check(f"hide: {name} has no errors", not page.problems, page.problems[:2])
        page.context.close()

    page = open_page(browser, "docs/motion.html", reduced_motion="reduce")
    page.wait_for_timeout(300)
    heard = []
    for name in ("flat white", "oat cookie", "cheese toast"):
        page.get_by_role("button", name=f"Remove sample {name}").focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(100)
        heard.append(page.evaluate("document.activeElement.getAttribute('aria-label') || document.activeElement.textContent"))
    check("hide: the docs list moves on, back, then to its heading", heard == ["Remove sample cheese toast", "Remove sample cheese toast", "Your sample order"], heard)
    page.context.close()

    page = open_page(browser, "docs/motion.html", reduced_motion="reduce")
    page.wait_for_timeout(300)
    page.evaluate("""() => {
        const card = (name, links) => `<article class="dp-card" id="news-${name}"><h3 class="dp-card-title">Sample ${name}</h3>
            <p class="dp-cluster">${links.map((link) => `<a class="dp-link" href="#main">${link} ${name}</a>`).join('')}</p>
            <button type="button" class="dp-button" data-dp-dismiss="news-${name}">Dismiss ${name}</button></article>`;
        document.querySelector('.doc-main').insertAdjacentHTML('beforeend',
            `<div class="dp-tiles">${card('one', ['Read'])}${card('two', ['Read', 'Share'])}${card('three', [])}</div>`);
    }""")
    heard = []
    for closed in ("one", "two"):
        page.get_by_role("button", name=f"Dismiss {closed}").focus()
        page.keyboard.press("Enter")
        page.locator(f"#news-{closed}").wait_for(state="hidden")
        heard.append(page.evaluate("document.activeElement.textContent"))
    check("hide: between tiles with different numbers of links, focus stays on the dismiss buttons", heard == ["Dismiss two", "Dismiss three"], heard)
    page.context.close()


def hide_click_stays(browser):
    """A mouse click that hides an item moves focus on without scrolling; the keyboard still brings the new spot into view"""
    items = "".join(f'<li><button type="button" id="b{n}">Remove {n}</button></li>' for n in range(1, 31))
    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Remove</title><link rel="stylesheet" href="dist/depth-ui.css"><style>body {{ overflow-anchor: none; }}</style></head>
    <body><main><div style="block-size: 100vh"></div><h2>List</h2><ul>{items}</ul><div style="block-size: 200vh"></div></main>
    <script type="module">import * as dp from './dist/js/depth-ui.js';
    addEventListener('click', (e) => e.target.matches('li button') && dp.hide(e.target.closest('li'))); window.ready = true;</script></body></html>"""
    place = """([id, where]) => { const box = document.getElementById(id).getBoundingClientRect();
        const top = { top: 2, middle: (innerHeight - box.height) / 2, bottom: innerHeight - box.height - 2 }[where];
        scrollBy({ top: box.top - top, behavior: 'instant' }) }"""
    for button, where, how in (("b30", "top", "click"), ("b15", "middle", "click"), ("b15", "bottom", "click"), ("b15", "bottom", "Enter")):
        page = open_page(browser, "hide-click.html", 800, 600, reduced_motion="reduce",
                         before=lambda p: p.route("**/hide-click.html", lambda route: route.fulfill(body=html, content_type="text/html")))
        page.wait_for_function("window.ready")
        page.evaluate(place, [button, where])
        before = page.evaluate("scrollY")
        if how == "click":
            box = page.locator(f"#{button}").bounding_box()
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        else:
            page.locator(f"#{button}").evaluate("(b) => b.focus({ preventScroll: true })")
            page.keyboard.press(how)
        page.wait_for_timeout(300)
        found = page.evaluate("""() => { const at = document.activeElement.getBoundingClientRect();
            return { scrollY, id: document.activeElement.id, inView: at.top >= 0 && at.bottom <= innerHeight } }""")
        moved = found["id"] in ("b16", "b29")
        # WebKit doesn't focus a clicked button, so there a click has no focus to move on
        if how == "click":
            check(f"hide: a click near the {where} does not scroll", (moved or ENGINE == "webkit") and found["scrollY"] == before, (before, found))
        else:
            check("hide: from the keyboard the new spot scrolls into view", moved and found["inView"], (before, found))
        page.context.close()


def accordion(browser):
    """Folds: one open at a time, keyboard, narrow and wide boxes, right to left, large text, forced colors, motion and no script"""
    path, scene = "docs/accordion.html", '[data-doc-example="fold-shop"] [data-doc-preview]'
    open_ones = f"[...document.querySelectorAll('{scene} .dp-fold')].map((f) => f.open)"

    page = open_page(browser, path, reduced_motion="reduce")
    page.wait_for_timeout(500)
    folds = page.locator(f"{scene} .dp-fold")
    summaries = page.locator(f"{scene} summary")
    summaries.nth(1).click()
    check("fold: folds with one name open one at a time", page.evaluate(open_ones) == [False, True, False, False], page.evaluate(open_ones))
    check("fold: every group on the page has its own name", page.evaluate("new Set([...document.querySelectorAll('[data-doc-preview] .dp-fold')].map((f) => f.name)).size === 4"))
    check("fold: a heading comes before the group, and none sits in a summary", page.evaluate("""[...document.querySelectorAll('[data-doc-preview] .dp-fold')].every((f) => {
        const card = f.closest('.dp-card');
        return card.querySelector('h4').compareDocumentPosition(f) & Node.DOCUMENT_POSITION_FOLLOWING;
    }) && !document.querySelector('summary :is(h1, h2, h3, h4, h5, h6)')"""))
    # Reached with Tab, as a keyboard user does: after the mouse click above,
    # Firefox rightly shows no ring on focus that a script moved
    summaries.nth(2).focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    reached = summaries.nth(2).evaluate("(s) => s === document.activeElement")
    page.keyboard.press("Enter")
    by_enter = page.evaluate(open_ones)
    page.keyboard.press("Space")
    check("fold: Enter opens a focused summary and Space closes it", by_enter == [False, False, True, False] and not any(page.evaluate(open_ones)), [by_enter, page.evaluate(open_ones)])
    ring = summaries.nth(2).evaluate("(s) => [getComputedStyle(s).outlineStyle, parseFloat(getComputedStyle(s).outlineWidth)]")
    check("fold: the focused summary shows a ring", reached and ring[0] == "solid" and ring[1] >= 2, [reached, *ring])
    closed_link = folds.nth(3).locator("a")
    closed_link.evaluate("(a) => a.focus()")
    check("fold: a link in a closed fold can't take focus", not closed_link.evaluate("(a) => a === document.activeElement"))
    marker = lambda i: summaries.nth(i).evaluate("(s) => getComputedStyle(s, '::after').rotate")
    summaries.nth(0).click()
    check("fold: the chevron points the other way when open", marker(0) == "225deg" and marker(1) == "45deg", [marker(0), marker(1)])
    still = folds.nth(0).evaluate("(f) => [getComputedStyle(f.querySelector('summary'), '::after').transitionDuration, getComputedStyle(f, '::details-content').overflow]")
    check("fold: with less motion nothing eases and nothing is clipped", still[0] == "0s" and still[1] in ("visible", ""), still)

    wide = page.locator(scene)
    for width in ("", "20rem"):
        wide.evaluate("(box, width) => box.style.inlineSize = width", width)
        small = summaries.evaluate_all("(all) => all.map((s) => Math.round(s.getBoundingClientRect().height)).filter((h) => h < 44)")
        over = wide.evaluate("(box) => box.scrollWidth - box.clientWidth")
        check(f"fold: summaries are 44px or taller and fit a {width or 'wide'} box", not small and over <= 0, [small, over])
    page.evaluate("document.documentElement.dir = 'rtl'")
    side = summaries.nth(0).evaluate("(s) => [parseFloat(getComputedStyle(s, '::after').left), parseFloat(getComputedStyle(s, '::after').right), parseFloat(getComputedStyle(s).paddingLeft), parseFloat(getComputedStyle(s).paddingRight)]")
    check("fold: right to left, the chevron and its room move to the left", side[0] < side[1] and side[2] > side[3], side)
    check("fold: no errors", not page.problems, page.problems[:2])
    page.context.close()

    page = open_page(browser, path, 320, saved={"text": "150"}, reduced_motion="reduce")
    page.wait_for_timeout(500)
    page.evaluate(f"""document.querySelector('{scene} summary').append(' Averyveryveryverylongunbrokensampleword')""")
    over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    inside = page.locator(f"{scene} summary").first.evaluate("(s) => s.scrollWidth - s.clientWidth")
    check("fold: at 320px and 150% text a long word wraps inside its summary", over <= 0 and inside <= 0, [over, inside])
    page.context.close()

    page = open_page(browser, path, forced_colors="active", reduced_motion="reduce")
    page.wait_for_timeout(500)
    lines = page.locator(f"{scene} .dp-fold").first.evaluate("""(f) => {
        const probe = (el, pseudo, side) => getComputedStyle(el, pseudo)[side];
        return [probe(f, null, 'borderBottomColor'), probe(f.querySelector('summary'), '::after', 'borderBottomColor'), probe(document.body, null, 'backgroundColor')];
    }""")
    check("fold: in forced colors the line and chevron stand out from the page", ENGINE != "chrome" or (lines[0] != lines[2] and lines[1] != lines[2] and "rgba(0, 0, 0, 0)" not in lines[:2]), lines)
    page.context.close()

    # Motion allowed: the height eases where the browser can, a focus ring fits in the clip, and Stop motion stills it
    for motion in ("", "off"):
        page = open_page(browser, path, saved={"motion": motion}, reduced_motion="no-preference")
        page.wait_for_timeout(500)
        fold = page.locator(f"{scene} .dp-fold").nth(1)
        smooth = page.evaluate("CSS.supports('interpolate-size: allow-keywords') && CSS.supports('selector(::details-content)')")
        heights = fold.evaluate("""async (f) => {
            const seen = [];
            f.querySelector('summary').click();
            for (const start = performance.now(); performance.now() - start < 600;) {
                await new Promise(requestAnimationFrame);
                seen.push(Math.round(f.getBoundingClientRect().height));
            }
            return seen;
        }""")
        between = [h for h in heights if h < heights[-1] - 1 and h > heights[-1] / 2]
        check(f"fold: {'Stop motion opens it at once' if motion else 'the answer slides open where the browser can'}", not between if motion or not smooth else bool(between), heights[:8])
        if not motion and smooth:
            link = page.locator(f"{scene} .dp-fold").nth(3)
            link.locator("summary").click()
            link.locator("a").focus()
            page.wait_for_timeout(400)
            fits = link.evaluate("""(f) => {
                const a = f.querySelector('a'), style = getComputedStyle(a), box = getComputedStyle(f, '::details-content');
                const body = getComputedStyle(f.querySelector('.dp-fold-body'));
                const ring = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset);
                const padding = Math.min(...['Top', 'Right', 'Bottom', 'Left'].map((side) => parseFloat(body[`padding${side}`])));
                return [ring, padding, box.overflowClipMargin || ''];
            }""")
            # WebKit has no overflow-clip-margin, so the padding has to do it alone
            margin = not page.evaluate("CSS.supports('overflow-clip-margin: 1px')") or fits[2] == "8px"
            check("fold: a focus ring fits inside the answer's padding and the clip has a margin", fits[0] <= fits[1] and margin, fits)
        page.context.close()

    page = open_page(browser, path, java_script_enabled=False)
    summaries = page.locator(f"{scene} summary")
    summaries.nth(1).click()
    page.wait_for_timeout(500)  # the height is still easing right after the click
    opened = page.locator(f"{scene} .dp-fold[open]").count()
    answer = page.locator(f"{scene} .dp-fold").nth(1).locator(".dp-fold-body").is_visible()
    check("fold: with no script it opens, one at a time", opened == 1 and answer, [opened, answer])
    page.context.close()

    folder = SHOTS / "accordion"
    folder.mkdir(parents=True, exist_ok=True)
    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, path, 900, saved={"version": version, "theme": theme}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(500)
                for example in ("fold-tones", "fold-shop"):
                    page.locator(f'[data-doc-example="{example}"] [data-doc-preview]').screenshot(path=str(folder / f"{example}-{version}-{theme}-{look}.png"))
                page.context.close()


BAR_BOXES = """(names) => names.map((name) => {
    const bar = document.querySelector(`[data-doc-example="${name}"] .dp-nav`);
    const box = bar.getBoundingClientRect();
    const out = [...bar.querySelectorAll('a, button, input')].filter((e) => e.getClientRects().length && !e.closest('[popover]:not(:popover-open)'))
        .filter((e) => { const r = e.getBoundingClientRect(); return r.left < box.left - 0.5 || r.right > box.right + 0.5 || r.height < 43.5; });
    return [name, bar.scrollWidth - bar.clientWidth, out.map((e) => e.textContent.trim() || e.type)];
}).filter(([, over, out]) => over > 0 || out.length)"""


def navbar_marks_later_sections(browser):
    """A section that arrives after the start is marked once refresh() has run"""
    page = open_page(browser, SHOP, reduced_motion="reduce")
    page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        document.body.innerHTML = `<nav class="dp-nav" aria-label="Sample"><div class="dp-nav-menu"><ul class="dp-nav-links"><li><a href="#later">Later</a></li></ul></div></nav>
            <main><div style="block-size: 150vh"></div></main>`;
        dp.refresh();
        document.querySelector('main').insertAdjacentHTML('beforeend', '<section id="later" style="block-size: 150vh"><h2>Later</h2></section>');
        dp.refresh(document.getElementById('later'));
    }""")
    link = page.locator(".dp-nav-links a")
    for name, step, marked in (("in view", "document.getElementById('later').scrollIntoView()", "location"),
                               ("scrolled away", "scrollTo(0, 0)", None)):
        page.evaluate(step)
        page.wait_for_timeout(500)
        check(f"navbar: a section added later is marked while {name}", link.get_attribute("aria-current") == marked, link.get_attribute("aria-current"))
    page.context.close()


# What is special about a section's id, and the link to it. One that can't be read must not stop the ones after it.
NAMED_SECTIONS = (("an accent", "#caf\u00e9"), ("a space", "#opening%20hours"), ("a lone percent sign", "#50%"), ("a percent sign before other letters", "#100%-wool"),
                  ("a percent sign and an accent", "#100%-caf\u00e9"), ("a written %20", "#a%20b"), ("plain letters", "#plain"))


# A button that names nothing to open. Firefox itself warns about the empty name when it is pressed.
OPENS_NOTHING = '<button type="button" popovertarget="">Nothing to open</button>'


def browser_says_of_empty_name(browser):
    """What the browser writes in the console for that button on a page without the library, at the same address as the shop"""
    plain = f'<!doctype html><html lang="en"><title>Sample</title>{OPENS_NOTHING}'
    page = open_page(browser, SHOP, expect_errors=True,
                     before=lambda p: p.route("**/" + SHOP, lambda route: route.fulfill(content_type="text/html", body=plain)))
    said = []
    page.on("console", lambda message: said.append(message.text))
    page.get_by_role("button", name="Nothing to open").click()
    page.evaluate("new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve)))")  # a warning comes after the click
    page.context.close()
    return said


def navbar_marks_sections_of_any_name(browser):
    """An id with an accent, a space or a percent sign, as the address has it or as it is written; and a link that only says #"""
    page = open_page(browser, SHOP, reduced_motion="reduce", expect_errors=True)
    said = []
    page.on("console", lambda message: said.append(message.text))
    page.evaluate("""async (button) => {
        const dp = await import('/dist/js/depth-ui.js');
        const ids = ['caf\u00e9', 'opening hours', '50%', '100%-wool', '100%-caf\u00e9', 'a%20b', 'plain'];
        const links = ['#', '#nowhere%', '#caf\u00e9', '#opening%20hours', '#50%', '#100%-wool', '#100%-caf\u00e9', '#a%20b', '#plain'].map((href) => `<li><a href="${href}">${href}</a></li>`).join('');
        document.body.innerHTML = `<nav class="dp-nav" aria-label="Sample"><div class="dp-nav-menu"><ul class="dp-nav-links">${links}</ul></div></nav>
            <main>${ids.map((id) => `<section id="${id}" style="block-size: 150vh"><h2>${id}</h2></section>`).join('')}</main>
            ${button}`;
        window.emptyIds = 0; const find = document.getElementById;
        document.getElementById = function (id) { if (!id) window.emptyIds += 1; return find.call(this, id); };
        dp.refresh();
    }""", OPENS_NOTHING)
    for at, (name, href) in enumerate(NAMED_SECTIONS):
        page.evaluate("(at) => document.querySelectorAll('section')[at].scrollIntoView()", at)
        # the mark comes when the browser gets to it: waited for, and 3 seconds without one is a failure
        page.evaluate("""async (href) => { const until = performance.now() + 3000;
            while (performance.now() < until && document.querySelector('.dp-nav-links [aria-current]')?.getAttribute('href') !== href) {
                await new Promise(requestAnimationFrame);
            } }""", href)
        found = page.evaluate("[...document.querySelectorAll('.dp-nav-links [aria-current]')].map((link) => link.getAttribute('href'))")
        check(f"navbar: the link to the section in view is marked, with {name} in its id", found == [href], found)
    page.get_by_role("button", name="Nothing to open").click()
    page.evaluate("new Promise((resolve) => requestAnimationFrame(() => setTimeout(resolve)))")
    empty, without_us = page.evaluate("window.emptyIds"), browser_says_of_empty_name(browser)
    check("navbar: a link to # and a button that opens nothing ask for no element without an id", not empty and said == without_us, (empty, said[:3], without_us[:3]))
    page.context.close()


def navbar(browser):
    """The navigation bar's versions: narrow and wide, right to left, large text, forced colors, the tab bar"""
    navbar_marks_later_sections(browser)
    navbar_marks_sections_of_any_name(browser)
    names = ["nav", "nav-full", "nav-center", "nav-plain", "nav-bottom", "nav-shop", "nav-app"]
    for width, text, direction in ((1280, "", "ltr"), (1280, "", "rtl"), (375, "", "ltr"), (320, "150", "ltr"), (320, "150", "rtl")):
        page = open_page(browser, "docs/navigation.html", width, saved={"text": text}, reduced_motion="reduce")
        page.wait_for_timeout(400)
        page.evaluate("(d) => document.querySelectorAll('[data-doc-preview]').forEach((box) => { box.dir = d; })", direction)
        wrong = page.evaluate(BAR_BOXES, names)
        check(f"navbar: every control stays inside its bar, 44px high: {width}px {text} {direction}", not wrong, wrong)
        page.context.close()

    page = open_page(browser, "docs/navigation.html", 1600)  # wide enough that the menu stays in the bar
    page.wait_for_timeout(400)
    # The docs column is narrower than a wide bar, so give the preview the room
    page.add_style_tag(content="[data-doc-example=nav-center] [data-doc-preview] { inline-size: 70rem; max-inline-size: none }")
    page.wait_for_timeout(200)
    boxes = """(name) => { const q = (s) => document.querySelector(`[data-doc-example="${name}"] ${s}`)?.getBoundingClientRect();
        return { bar: q('.dp-nav'), brand: q('.dp-nav-brand'), menu: q('.dp-nav-menu'), actions: q('.dp-nav-actions'), box: q('[data-doc-preview]') }; }"""
    wide = page.evaluate(boxes, "nav-center")
    middle = lambda r: r["x"] + r["width"] / 2
    check("navbar: center has the name in the middle, menu before it, actions after", abs(middle(wide["brand"]) - middle(wide["bar"])) < 2 and 0 < wide["menu"]["right"] <= wide["brand"]["left"] < wide["actions"]["left"], wide)
    page.evaluate("document.querySelector('[data-doc-example=nav-center] [data-doc-preview]').dir = 'rtl'")
    found = page.evaluate(boxes, "nav-center")
    check("navbar: center mirrors right to left", found["actions"]["right"] <= found["brand"]["left"] < found["menu"]["left"], found)
    full = page.evaluate("""() => { const bar = document.querySelector('[data-doc-example=nav-full] .dp-nav'); const style = getComputedStyle(bar);
        return [bar.offsetWidth === bar.parentElement.clientWidth - parseFloat(getComputedStyle(bar.parentElement).paddingLeft) * 2, style.borderTopLeftRadius, style.marginTop]; }""")
    check("navbar: full fills its box with square corners and no gap", full == [True, "0px", "0px"], full)
    plain = page.evaluate("""() => { const bar = document.querySelector('[data-doc-example=nav-plain] .dp-nav'); const style = getComputedStyle(bar);
        return [style.backgroundColor, getComputedStyle(bar, '::before').display, style.color === getComputedStyle(bar.parentElement).color]; }""")
    check("navbar: plain has no surface and takes the text color", plain[0] == "rgba(0, 0, 0, 0)" and plain[1] == "none" and plain[2], plain)
    tabs = page.locator("[data-doc-example=nav-bottom] nav.dp-nav")
    check("navbar: the tab bar is a named navigation with labeled links and hidden icons",
          tabs.get_attribute("aria-label") and tabs.locator("a[aria-current=page]").count() == 1
          and all(link.inner_text().strip() and link.locator("svg[aria-hidden=true]").count() == 1 for link in tabs.locator("a").all()))
    stacked = page.evaluate("[...document.querySelectorAll('[data-doc-example=nav-bottom] a')].every((a) => a.querySelector('svg').getBoundingClientRect().bottom < a.getBoundingClientRect().bottom - 12)")
    check("navbar: each tab has its icon above its label", stacked)
    rows = page.evaluate("new Set([...document.querySelectorAll('[data-doc-example=nav-app] .dp-nav--bottom a')].map((a) => Math.round(a.getBoundingClientRect().top))).size")
    check("navbar: four tabs share one row on a small phone", rows == 1, rows)
    check("navbar: no errors", not page.problems, page.problems[:2])
    page.context.close()

    # A tab bar of its own page: it sticks to the bottom and takes no room from the top
    page = open_page(browser, "docs/sample.html", 375, 640)
    page.wait_for_timeout(300)
    found = page.evaluate("""async () => {
        const dp = await import('../dist/js/depth-ui.js');
        document.body.innerHTML = '<main style="block-size: 200rem">Text</main><nav class="dp-nav dp-nav--bottom" aria-label="Main"><ul class="dp-nav-links"><li><a href="#a">Home</a></li></ul></nav>';
        dp.refresh(document.body);
        await new Promise((done) => setTimeout(done, 200));
        const bar = document.querySelector('.dp-nav').getBoundingClientRect();
        const root = document.documentElement;
        return { gap: Math.round(innerHeight - bar.bottom), top: root.style.getPropertyValue('--dp-nav-space'), bottom: getComputedStyle(root).scrollPaddingBottom };
    }""")
    check("navbar: the tab bar stays at the bottom of the window", 0 <= found["gap"] <= 20, found)
    check("navbar: a tab bar leaves room at the bottom, not the top", found["top"] in ("", "1rem") and found["bottom"] != "auto", found)
    page.context.close()

    page = open_page(browser, "docs/navigation.html", 375, forced_colors="active")
    page.wait_for_timeout(400)
    found = page.evaluate("""[getComputedStyle(document.querySelector('[data-doc-example=nav-bottom] a[aria-current]')).outlineStyle,
        getComputedStyle(document.querySelector('[data-doc-example=nav-plain] .dp-nav')).borderTopWidth]""")
    check("navbar: forced colors mark the current tab and keep plain bare", found == ["solid", "0px"], found)
    page.context.close()

    page = open_page(browser, "docs/navigation.html", saved={"version": "rendered"})
    page.wait_for_timeout(400)
    edge = page.evaluate("getComputedStyle(document.querySelector('[data-doc-example=nav-full] ~ [data-doc-example=nav-center] .dp-nav-actions .dp-button')).borderTopColor")
    check("navbar: in Rendered, an action button has an edge on the glass", edge != "rgba(0, 0, 0, 0)", edge)
    page.context.close()

    if ENGINE != "chrome":
        return
    folder = SHOTS / "navbar"
    folder.mkdir(parents=True, exist_ok=True)
    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, "docs/navigation.html", 1100, saved={"version": version}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(400)
                page.check(f"input[name=doc-theme][value={theme}]", force=True)
                page.add_style_tag(content=".doc-code, .doc-states, .doc-side, .dp-panel-button, body > .dp-nav { display: none !important } .doc-layout { display: block }")
                page.wait_for_timeout(200)
                examples = page.locator("[data-doc-preview]")
                first, last = examples.first.bounding_box(), examples.last.bounding_box()
                page.screenshot(path=str(folder / f"{version}-{theme}-{look}.png"), full_page=True,
                                clip={"x": first["x"], "y": first["y"], "width": first["width"], "height": last["y"] + last["height"] - first["y"]})
                page.context.close()


# One of each layout in a box of a set width, with the cases that break layouts:
# a layout inside a layout, a layout on a part, and things that must stay hidden
LAYOUT_FIXTURE = """
<div id="box" style="inline-size: WIDTH">
  <div class="dp-stack" id="stack" style="--dp-gap: 40px">
    <div class="dp-stack" id="inner"><p>One</p><p>Two</p></div>
    <div class="dp-split" id="split" style="--dp-side-width: 12rem"><div>Side</div><div>Main</div></div>
    <div class="dp-split dp-split--end" id="end" style="--dp-side-width: 12rem"><div>Main</div><div>Side</div></div>
    <div class="dp-split" id="outer" style="--dp-side-width: 12rem"><div>Side</div><div><div class="dp-split" style="--dp-side-width: 5rem"><div>Inner side</div><div>Inner main</div></div></div></div>
    <div class="dp-split" id="lone"><div>Alone</div></div>
    <ul class="dp-grid" id="grid" style="--dp-grid-min: 12rem"><li>One</li><li>Two</li><li>Three</li></ul>
    <ul class="dp-cluster" id="cluster"><li><button type="button" class="dp-button">A button</button></li><li>Anextremelylongwordthatcannotfitonanarrowlineatallandmustbreaksomewhere</li></ul>
    <article class="dp-card dp-cluster" id="card"><span>One</span><span>Two</span></article>
    <div class="dp-stack" id="hidden" hidden>Hidden</div>
    <dialog class="dp-stack" id="dialog">Closed</dialog>
    <div class="dp-grid" id="popover" popover>Closed</div>
  </div>
</div>"""


def check_controls(browser, name, path, count):
    """Every playground control on a docs page changes the code beside it, with no errors"""
    page = open_page(browser, path, saved={"version": "basic"})
    page.evaluate("""() => document.querySelectorAll("details.doc-more").forEach((d) => (d.open = true))""")
    groups = page.evaluate("""() => [...new Set([...document.querySelectorAll('input[name^="doc-play-"]')].map((i) => i.name))]""")
    check(f"{name} docs: the examples have their controls", len(groups) == count, groups)
    for group in groups:
        example = group.removeprefix("doc-play-").rsplit("-", 1)[0]
        pick = page.locator(f'.doc-picker [value="{example}"]')
        if pick.count():  # a page that shows one example at a time
            pick.check(force=True)
        code = page.locator(f'[data-doc-example="{example}"] [data-doc-code]')
        before = code.inner_text()
        page.locator(f'input[name="{group}"]').nth(1).check(force=True)
        check(f"{name} docs: {group} changes the code", code.inner_text() != before)
    check(f"{name} docs: no errors from the controls", not page.problems, page.problems[:2])
    page.context.close()


def layouts(browser):
    """Stack, cluster, split and grid in narrow and wide boxes, both directions, and on the docs page"""
    for width, wide in (("20rem", False), ("60rem", True)):
        for direction in ("ltr", "rtl"):
            page = open_page(browser, "docs/layout.html", saved={"version": "basic"})
            page.evaluate("([h, d]) => { document.documentElement.dir = d; document.body.innerHTML = h }", [LAYOUT_FIXTURE.replace("WIDTH", width), direction])
            found = page.evaluate("""() => {
                const box = (e) => e.getBoundingClientRect();
                const at = (id) => [...document.querySelector(`#${id}`).children].map(box);
                const style = (id) => getComputedStyle(document.querySelector(`#${id}`));
                const whole = box(document.querySelector("#box"));
                const [side, main] = at("split"), [endMain, endSide] = at("end"), [outerSide] = at("outer");
                return {
                    wider: [...document.querySelectorAll("#box *")].filter((e) => box(e).width > whole.width + 1).length,
                    outside: [...document.querySelectorAll("#box *")].filter((e) => box(e).width && (box(e).left < whole.left - 1 || box(e).right > whole.right + 1)).length,
                    sideBeside: side.top === main.top, endBeside: endMain.top === endSide.top,
                    outerSideWidth: outerSide.width, sideWidth: side.width, mainWidth: main.width, endSideWidth: endSide.width,
                    sideFirst: side.left < main.left, endSideLast: endSide.left > endMain.left,
                    lone: at("lone")[0].width / whole.width,
                    columns: new Set(at("grid").map((c) => Math.round(c.left))).size,
                    outerGap: style("stack").rowGap, innerGap: style("inner").rowGap,
                    card: [style("card").flexDirection, at("card")[0].top === at("card")[1].top],
                    closed: ["hidden", "dialog", "popover"].map((id) => style(id).display),
                    listStyle: style("grid").listStyleType,
                };
            }""")
            name = f"layouts {width} {direction}"
            check(f"{name}: nothing wider than or outside its box", found["wider"] == 0 and found["outside"] == 0, (found["wider"], found["outside"]))
            check(f"{name}: splits {'share a row' if wide else 'stack'}", found["sideBeside"] == wide and found["endBeside"] == wide, found)
            if wide:
                check(f"{name}: the side keeps its width and the main part takes the rest", abs(found["sideWidth"] - 192) < 2 and abs(found["endSideWidth"] - 192) < 2 and found["mainWidth"] > 500, found)
                check(f"{name}: a split inside a part leaves the outer side as set", abs(found["outerSideWidth"] - 192) < 2, found["outerSideWidth"])
                check(f"{name}: the sides follow the reading direction", found["sideFirst"] == (direction == "ltr") and found["endSideLast"] == (direction == "ltr"), found)
            check(f"{name}: a lone child of a split fills it", found["lone"] > 0.99, found["lone"])
            check(f"{name}: grid has {'several columns' if wide else 'one column'}", (found["columns"] > 1) == wide, found["columns"])
            check(f"{name}: an inner stack keeps its own space", found["outerGap"] == "40px" and found["innerGap"] == "16px", (found["outerGap"], found["innerGap"]))
            check(f"{name}: a cluster on a card is a row", found["card"] == ["row", True], found["card"])
            check(f"{name}: hidden, a closed dialog and a closed popover stay hidden", found["closed"] == ["none"] * 3, found["closed"])
            check(f"{name}: a list used as a layout has no bullets", found["listStyle"] == "none", found["listStyle"])
            check(f"{name}: no errors", not page.problems, page.problems[:2])
            page.context.close()

    # The docs page: the whole layouts fit a 320px screen at large text and a 20rem box, also in forced colors
    overflowing = """() => [...document.querySelectorAll("[data-doc-preview]")].filter((p) => p.scrollWidth > p.clientWidth + 1)
        .map((p) => p.closest("[data-doc-example]").dataset.docExample)"""
    for label, width, text, direction, options in (("320px 150% text", 320, "150", "", {}), ("20rem box", 1280, "", "", {}),
                                                  ("20rem box RTL", 1280, "", "rtl", {}), ("320px forced colors", 320, "", "", {"forced_colors": "active"})):
        page = open_page(browser, "docs/layout.html", width, saved={"version": "basic", "text": text}, **options)
        if width > 320:
            page.evaluate("""(dir) => document.querySelectorAll("[data-doc-preview]").forEach((p) => { p.style.inlineSize = "20rem"; p.dir = dir })""", direction)
        page.wait_for_timeout(300)
        found = page.evaluate(overflowing)
        check(f"layouts docs: every example fits, {label}", not found, found)
        check(f"layouts docs: no sideways scroll, {label}", page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0)
        page.context.close()

    # Each control changes its layout and the code to copy
    check_controls(browser, "layouts", "docs/layout.html", 12)

    if ENGINE != "chrome":
        return  # one engine for the pictures
    folder = SHOTS / "layouts"
    folder.mkdir(parents=True, exist_ok=True)
    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, "docs/layout.html", saved={"version": version, "theme": theme}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(500)
                page.screenshot(path=str(folder / f"{version}-{theme}-{look}.png"), full_page=True)
                page.context.close()


# The colors along the middle of a screenshot: at these fractions of the bar's width
SAMPLE = "async ([data, at]) => {" + READ_SCREENSHOT + """
    return at.map((x) => [...context.getImageData(Math.floor(x * (image.width - 1)), Math.floor(image.height / 2), 1, 1).data].slice(0, 3));
}"""


def compare_pictures(page, before, after):
    """How far two screenshots of one size are apart: how many pixels differ, the biggest step in one color, and the first few places"""
    return page.evaluate("async (pictures) => { const read = async (data) => {" + READ_SCREENSHOT + """
        return context.getImageData(0, 0, image.width, image.height); };
        const [one, two] = [await read(pictures[0]), await read(pictures[1])], places = [];
        let most = 0;
        for (let i = 0; i < one.data.length; i += 4) {
            const step = Math.max(...[0, 1, 2].map((c) => Math.abs(one.data[i + c] - two.data[i + c])));
            most = Math.max(most, step);
            if (step) { places.push([(i / 4) % one.width, Math.floor(i / 4 / one.width), step]); }
        }
        return { size: [one.width, one.height, two.width, two.height], pixels: places.length, most, places: places.slice(0, 12) };
    }""", [base64.b64encode(picture).decode() for picture in (before, after)])


def bar_colors(page, bar, at):
    bar.scroll_into_view_if_needed()
    return page.evaluate(SAMPLE, [base64.b64encode(bar.screenshot()).decode(), at])


def ratio(a, b):
    """WCAG contrast between two colors"""
    def light(color):
        r, g, b = [v / 255 / 12.92 if v / 255 <= 0.03928 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in color]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    high, low = sorted([light(a), light(b)], reverse=True)
    return (high + 0.05) / (low + 0.05)


# Every tone and style on a page card, a deep card and a spark card, all half full
PROGRESS_MATRIX = """() => {
    const tones = ['', 'ok', 'danger', 'spark', 'striped', 'striped dp-progress--spark', 'thin'];
    document.querySelector('main').innerHTML = ['', 'dp-card--deep', 'dp-card--spark'].map((card) =>
        `<div class="dp-card ${card}" style="inline-size: 24rem">` + tones.map((tone, i) =>
            `<progress class="dp-progress ${tone ? `dp-progress--${tone}` : ''}" aria-label="Bar ${i}" max="100" value="50"></progress>`).join('') + '</div>').join('');
}"""


def progress(browser):
    """Progress bars: names and values, contrast, right to left, the busy form, narrow boxes"""
    page = open_page(browser, "docs/progress.html", reduced_motion="reduce")
    page.wait_for_timeout(500)
    bar = page.get_by_role("progressbar", name="Uploading sample photos")
    check("progress: the label names the bar", bar.count() == 1)
    check("progress: the value is on the element", bar.evaluate("(b) => [b.value, b.max, b.position]") == [40, 100, 0.4])
    unnamed = page.evaluate("[...document.querySelectorAll('progress')].filter((b) => !b.labels.length).length")
    check("progress: every bar on the page has a label", unnamed == 0, unnamed)
    start, end = bar_colors(page, bar, [0.2, 0.8])
    check("progress: it fills from the start side", ratio(start, end) >= 3, [start, end])
    bar.evaluate("(b) => (b.closest('[data-doc-preview]').dir = 'rtl')")
    mirrored = bar_colors(page, bar, [0.2, 0.8])
    check("progress: right to left it fills from the right", mirrored == [end, start], [mirrored, start, end])

    busy = page.get_by_role("progressbar", name="Preparing your sample order")
    check("progress: a busy bar has no value", busy.evaluate("(b) => !b.hasAttribute('value') && b.matches(':indeterminate')"))
    still = busy.evaluate("(b) => [b.getAnimations().length, getComputedStyle(b).backgroundImage]")
    check("progress: with reduced motion the busy bar is still stripes", still[0] == 0 and still[1].startswith("repeating-linear-gradient"), still)
    first = bar_colors(page, busy, [x / 40 for x in range(41)])
    page.wait_for_timeout(300)
    check("progress: the still stripes show and do not move", len({tuple(c) for c in first}) > 1 and first == bar_colors(page, busy, [x / 40 for x in range(41)]))
    page.context.close()

    for name, saved, moves in (("motion allowed", None, True), ("Stop motion", {"motion": "off"}, False)):
        page = open_page(browser, "docs/progress.html", saved=saved, reduced_motion="no-preference")
        page.wait_for_timeout(500)
        running = page.locator("#busy").evaluate("(b) => b.getAnimations().map((a) => a.animationName)")
        check(f"progress: {name}: the busy band {'moves' if moves else 'holds still'}", running == (["dp-progress-band"] if moves else []), running)
        if moves:
            busy = page.locator("#busy")
            busy.scroll_into_view_if_needed()
            seen = set()
            for moment in (300, 750, 1200):
                busy.evaluate("(b, t) => b.getAnimations().forEach((a) => { a.pause(); a.currentTime = t; })", moment)
                seen.add(str(bar_colors(page, busy, [x / 20 for x in range(21)])))
            check("progress: the band is in a new place as time passes", len(seen) == 3, len(seen))
        page.context.close()

    page = open_page(browser, "docs/progress.html", reduced_motion="reduce")
    page.wait_for_timeout(500)
    page.evaluate(PROGRESS_MATRIX)
    bars = page.locator("main progress")
    low = []
    for theme in ("fig", "orchard", "harbor"):
        for version in ("basic", "rendered"):
            for look in ("light", "dark"):
                page.evaluate("([theme, version, look]) => Object.assign(document.documentElement.dataset, { dpTheme: theme, dpVersion: version, dpLook: look })", [theme, version, look])
                for i in range(bars.count()):
                    # seven points on each half, so both colors of a stripe are met
                    colors = bar_colors(page, bars.nth(i), [0.08 + x * 0.05 for x in range(7)] + [0.75])
                    worst = min(ratio(c, colors[-1]) for c in colors[:-1])
                    if worst < 3:
                        low.append(f"{theme} {version} {look} bar {i}: {worst:.2f}")
    check("progress: the fill has 3:1 against its track, every tone, theme, look and card", not low, low[:8])
    # A fill in the block's own color would read as a hole in the card, so the track rings it
    rings = page.evaluate("[...document.querySelectorAll('main .dp-card')].map((card) => getComputedStyle(card.querySelector('progress')).boxShadow !== 'none')")
    check("progress: on a deep or spark card the track rings the fill", rings == [False, True, True], rings)
    page.context.close()

    for width, saved, label in ((1280, None, "wide"), (320, {"text": "150"}, "320px at 150% text")):
        page = open_page(browser, "docs/progress.html", width, saved=saved, reduced_motion="reduce")
        page.wait_for_timeout(500)
        for box in (["20rem", "100%"] if width == 1280 else ["100%"]):
            over = page.evaluate("""(box) => [...document.querySelectorAll('[data-doc-preview]')].flatMap((preview) => {
                preview.style.width = box;
                return [...preview.querySelectorAll('.dp-progress, .dp-progress-label')].filter((el) => el.getBoundingClientRect().width > preview.clientWidth || el.scrollWidth > el.clientWidth + 1).map((el) => el.outerHTML.slice(0, 60));
            })""", box)
            check(f"progress: nothing spills in a {box} box, {label}", not over, over[:3])
        check(f"progress: no sideways scroll, {label}", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        check(f"progress: no errors, {label}", not page.problems, page.problems[:2])
        page.context.close()

    page = open_page(browser, "docs/progress.html", forced_colors="active", reduced_motion="reduce")
    page.wait_for_timeout(500)
    edge = page.locator("#upload").evaluate("(b) => [getComputedStyle(b).borderTopWidth, getComputedStyle(b).forcedColorAdjust]")
    check("progress: forced colors give the track an outline and keep the system colors", edge[0] == "1px" and edge[1] in ("none", None), edge)  # WebKit has no forced-color-adjust
    start, end = bar_colors(page, page.locator("#upload"), [0.2, 0.8])
    check("progress: forced colors keep the filled part apart from the track", ratio(start, end) >= 3, [start, end])
    page.context.close()

    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, "docs/progress.html", saved={"version": version, "theme": theme}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(400)
                folder = SHOTS / "progress"
                folder.mkdir(parents=True, exist_ok=True)
                page.locator(".doc-main").screenshot(path=str(folder / f"{version}-{theme}-{look}.png"))
                page.context.close()


def fields(browser):
    """docs/fields.html: input groups, the one-time code field, the password button and the count"""
    path = "docs/fields.html"
    fits = """(box) => [...document.querySelectorAll('.doc-preview .dp-input-group, .doc-preview .dp-one-time-code-input')]
        .filter((e) => { const outer = e.closest('.dp-field').getBoundingClientRect(), r = e.getBoundingClientRect();
            return r.left < outer.left - 0.5 || r.right > outer.right + 0.5 || e.scrollWidth > e.clientWidth }).map((e) => e.outerHTML.slice(0, 80))"""
    # Full codes must not scroll, and the input must be exactly as wide as its boxes plus the room at the end
    lined_up = """() => [...document.querySelectorAll('.dp-one-time-code-input')].map((input) => {
        const length = Number(input.dataset.dpCodeLength);
        input.value = '0'.repeat(length);
        input.focus(); input.setSelectionRange(length, length);
        const style = getComputedStyle(input), em = parseFloat(style.fontSize), space = parseFloat(style.letterSpacing);
        const pen = document.createElement('canvas').getContext('2d');
        pen.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
        const off = input.offsetWidth - (length * (pen.measureText('0').width + space) + space / 2 + em / 2);
        return { id: input.id, scrolled: input.scrollLeft, off: Math.round(off * 10) / 10 };
    }).filter((one) => one.scrolled || Math.abs(one.off) > 2)"""
    spaced = lambda page: page.evaluate("document.documentElement.setAttribute('data-dp-spacing', 'wide')")
    for name, width, saved, prepare in (
        ("wide", 1280, None, None),
        ("a 20rem box", 1280, None, "document.querySelectorAll('.doc-preview').forEach((e) => e.style.inlineSize = '20rem')"),
        ("320px at 150% text", 320, {"text": "150"}, None),
        ("320px at 150% text, wide spacing", 320, {"text": "150", "spacing": "wide"}, None),
        ("right to left", 375, None, "document.documentElement.dir = 'rtl'"),
    ):
        page = open_page(browser, path, width, saved=saved)
        if prepare:
            page.evaluate(prepare)
        page.wait_for_timeout(300)
        check(f"fields: everything stays in its field, {name}", not page.evaluate(fits), page.evaluate(fits))
        narrow = page.evaluate("""[...document.querySelectorAll('.dp-input-group:has(> .dp-button:not([hidden])) > .dp-input')]
            .map((e) => e.clientWidth / parseFloat(getComputedStyle(document.documentElement).fontSize)).filter((rem) => rem < 5.9)""")
        check(f"fields: an input beside a button keeps room to read it, {name}", not narrow, narrow)
        check(f"fields: code boxes follow the digits, {name}", not page.evaluate(lined_up), page.evaluate(lined_up))
        over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        check(f"fields: no sideways scroll, {name}", over <= 0, over)
        check(f"fields: no errors, {name}", not page.problems, page.problems[:2])
        page.context.close()

    page = open_page(browser, path)
    spaced(page)
    check("fields: wide spacing turns the boxes into lines", page.evaluate(
        "getComputedStyle(document.getElementById('doc-code')).getPropertyValue('--dp-code-space').trim()") == "0.12em")
    page.context.close()

    page = open_page(browser, path)
    page.locator("[data-doc-example=groups] details").evaluate("(e) => e.open = true")
    for choice in page.locator("[data-doc-example=groups] [name^=doc-play-groups]").all():
        choice.evaluate("(e) => e.click()")
    check("fields: the playground has its controls", page.locator("[data-doc-example=groups] [name^=doc-play-groups]").count() == 10)
    check("fields: no errors from the playground", not page.problems, page.problems[:2])
    page.reload()
    check("fields: the unit is read with the field", page.evaluate(
        "document.getElementById('doc-weight').getAttribute('aria-describedby').split(' ').map((id) => document.getElementById(id).textContent).join()") == "kg")
    code = page.locator("#doc-code")
    # Attributes, as written in the page: Firefox's autocomplete property is empty for a token it doesn't fill itself
    said = page.evaluate("""() => { const c = document.getElementById('doc-code');
        return [c.dir, c.getAttribute('inputmode'), c.getAttribute('autocomplete'), c.dataset.dpCodeLength, c.getAttribute('maxlength')].join() }""")
    check("fields: the code field says what it takes", said == "ltr,numeric,one-time-code,6,", said)
    # A real paste: put the text on the clipboard from a field, then paste it into the code
    for pasted, kept in (("123-456", "123456"), (" 123 456 ", "123456"), ("abc", "")):
        page.evaluate("""(text) => { const from = document.createElement('textarea'); from.value = text;
            document.body.append(from); from.select(); document.execCommand('copy'); from.remove() }""", pasted)
        code.fill("")
        code.click()
        page.keyboard.press("ControlOrMeta+V")
        check(f"fields: pasting {pasted!r} into the code leaves {kept!r}", code.input_value() == kept, code.input_value())
    code.fill("")
    code.press_sequentially("12a345678")
    check("fields: typing past the end of the code adds nothing", code.input_value() == "123456", code.input_value())
    code.press("Home")
    code.press("ArrowRight")
    code.press("Delete")
    code.press_sequentially("x")
    where = code.evaluate("(e) => [e.value, e.selectionStart]")
    check("fields: a letter typed inside a code leaves the caret in place", where == ["13456", 1], where)

    button = page.get_by_role("button", name="Show password", exact=True)
    page.fill("#doc-password", "sample-pass")
    page.focus("#doc-password")
    page.keyboard.press("Tab")
    if ENGINE != "webkit":  # Tab skips buttons in Safari by default
        check("fields: Tab goes from the password to its button", button.evaluate("(e) => e === document.activeElement"))
    button.focus()
    for pressed, kind in (("true", "text"), ("false", "password")):
        page.keyboard.press("Space")
        state = (button.get_attribute("aria-pressed"), page.get_attribute("#doc-password", "type"))
        check(f"fields: Space sets the password button to {pressed}", state == (pressed, kind), state)
    box = button.bounding_box()
    check("fields: the password button is at least 44px high", box["height"] >= 43.5 and box["width"] >= 44, box)

    count = page.locator("#doc-bio-count")
    check("fields: the count starts from the text", count.inner_text() == "26 / 60", count.inner_text())
    said = "() => document.getElementById('dp-status').textContent"
    page.fill("#doc-bio", "x" * 30)
    page.wait_for_timeout(200)
    check("fields: nothing is said far from the limit", "character" not in page.evaluate(said), page.evaluate(said))
    page.fill("#doc-bio", "x" * 52)
    page.wait_for_timeout(200)
    check("fields: said close to the limit", page.evaluate(said) == "8 characters left", page.evaluate(said))
    page.evaluate("(() => { const b = document.getElementById('doc-bio'); b.value = 'x'.repeat(72); b.dispatchEvent(new Event('input', { bubbles: true })) })()")
    page.wait_for_timeout(200)
    check("fields: said over the limit", page.evaluate(said) == "12 characters over the limit" and count.get_attribute("data-dp-over") == "", page.evaluate(said))

    page.click("form[data-dp-form] [type=submit]")
    edge = "getComputedStyle(document.getElementById('{}').parentElement).borderTopWidth + getComputedStyle(document.getElementById('{}').parentElement).borderTopColor"
    check("fields: a wrong answer marks the whole box", page.evaluate(edge.format("doc-weight", "doc-weight")) != page.evaluate(edge.format("doc-promo", "doc-promo")))
    check("fields: a wrong code is marked on the boxes", page.evaluate(
        "getComputedStyle(document.getElementById('doc-confirm').parentElement).getPropertyValue('--dp-code-edge').trim()") == "3px")
    check("fields: focus goes into the first wrong box", page.evaluate("document.activeElement.id") == "doc-weight")
    ring = "getComputedStyle(document.getElementById('doc-weight').parentElement).outlineStyle"
    page.keyboard.press("Shift")
    check("fields: the focus ring goes around the box", page.evaluate(ring) == "solid", page.evaluate(ring))
    found = Axe().run(page).response["violations"]
    check("axe: fields with problems", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
    page.context.close()

    page = open_page(browser, path, reduced_motion="reduce")
    for tone in ("deep", "spark"):
        marks = page.evaluate("""(tone) => { const code = document.getElementById(`doc-${tone}-code`), input = document.getElementById(`doc-${tone}-amount`);
            code.setAttribute('aria-invalid', 'true'); input.setAttribute('aria-invalid', 'true');
            return [getComputedStyle(input.parentElement).borderTopColor, getComputedStyle(code.parentElement).getPropertyValue('--dp-code-line').trim(),
                getComputedStyle(code).color, getComputedStyle(code.parentElement).getPropertyValue('--dp-ink').trim()] }""", tone)
        check(f"fields: a wrong box on a {tone} card takes the text color", marks[0] == marks[2] and marks[1] == marks[3], marks)
    page.context.close()

    page = open_page(browser, path, java_script_enabled=False)
    check("fields: no password button without the script", not page.locator("[data-dp-password-toggle]").first.is_visible())
    check("fields: the count keeps its own words without the script", page.locator("#doc-bio-count").inner_text() == "Up to 60 characters")
    page.locator("#doc-code").press_sequentially("12345678")
    check("fields: the code keeps its length without the script", page.locator("#doc-code").input_value() == "123456", page.locator("#doc-code").input_value())
    page.context.close()

    if ENGINE == "chrome":  # WebKit has no forced colors
        page = open_page(browser, path, forced_colors="active")
        page.get_by_role("button", name="Show password", exact=True).click()
        check("fields: the pressed password button shows in forced colors", page.evaluate("""() => { const b = document.querySelector('[data-dp-password-toggle]');
            return getComputedStyle(b).backgroundColor !== getComputedStyle(document.body).backgroundColor }"""))
        # The boxes are a background picture, which forced colors can drop: look at the pixels
        empty = page.locator("#doc-code")
        boxed = empty.screenshot()
        empty.evaluate("(e) => e.style.background = 'none'")
        check("fields: the code boxes are drawn in forced colors", boxed != empty.screenshot())
        page.locator(".doc-main").screenshot(path=str(SHOTS / "fields" / "forced-colors.png"))
        page.context.close()

    for version in VERSIONS:
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, path, saved={"version": version, "theme": theme, "look": look}, reduced_motion="reduce")
                page.wait_for_timeout(300)
                page.locator(".doc-main").screenshot(path=str(SHOTS / "fields" / f"{version}-{theme}-{look}.png"))
                page.context.close()


# The WCAG contrast ratio of two CSS colors, to one decimal
CONTRAST = """(one, two) => {
    const paint = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    const light = (color) => {
        paint.clearRect(0, 0, 1, 1);
        paint.fillStyle = color;
        paint.fillRect(0, 0, 1, 1);
        const [r, g, b] = [...paint.getImageData(0, 0, 1, 1).data].map((v) => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const [low, high] = [light(one), light(two)].sort((a, b) => a - b);
    return Math.round(((high + 0.05) / (low + 0.05)) * 10) / 10;
}"""

# Each filled button on a colored card against the card, and a disabled one's label against its fill
FILLED_ON_CARDS = """() => {
    const ratio = """ + CONTRAST + """;
    return [...document.querySelectorAll('.dp-card .dp-button')].map((button) => {
        const card = button.closest('.dp-card');
        const own = getComputedStyle(button);
        const against = button.disabled ? own.color : getComputedStyle(card).backgroundColor;
        return [card.classList[1], button.textContent, ratio(own.backgroundColor, against)];
    });
}"""


def button_on_cards(browser):
    """On a deep or spark card, filled buttons stand apart and a disabled label stays readable"""
    cards = "".join(f"""<div class="dp-card dp-card--{kind}"><a class="dp-button" href="#order">Link</a><button class="dp-button">Solid</button>
        <button class="dp-button" aria-pressed="true">On</button><button class="dp-button" disabled>Disabled</button></div>""" for kind in ("deep", "spark"))
    for version in VERSIONS:
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, SHOP, saved={"version": version, "theme": theme}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(300)
                page.evaluate("(html) => { document.body.innerHTML = html; }", cards)
                found = page.evaluate(FILLED_ON_CARDS)
                check(f"button: filled buttons stand apart on deep and spark cards, {theme} {version} {look}",
                      len(found) == 8 and all(ratio >= 3 for *_, ratio in found), [f for f in found if f[2] < 3])
                page.context.close()


# What a busy button shows: its label's color, and the two colors of its ring
BUSY_LOOK = """(button) => {
    const ring = getComputedStyle(button, '::before');
    const own = getComputedStyle(button);
    return { label: own.color, fill: own.backgroundColor, ring: ring.borderTopColor, gap: ring.borderInlineEndColor, turns: ring.content };
}"""


def button_fixture():
    """Icons sized each way, and icon-only buttons in several layouts"""
    drawn = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/></svg>'
    sized = drawn.replace("<svg ", '<svg width="20" height="20" ')
    mark = drawn.replace("0 0 24 24", "0 0 128 32")
    # What each icon is given, and the width and height it should be drawn at (None: the text's height, 1.25em)
    sizes = [(drawn, None, None), (mark, "wordmark", None), (mark.replace("<svg ", '<svg class="tall" '), 128, 32),
             (drawn.replace("<svg ", '<svg style="inline-size:40px" '), 40, 40),
             (drawn.replace("<svg ", '<svg class="chevron" '), 12, 12), (sized, 20, 20)]
    icons = "".join(f'<button class="dp-button sizes" data-width="{w or ""}" data-height="{h or ""}">{svg} Save</button>' for svg, w, h in sizes)
    icon = '<button class="dp-button dp-button--icon {size}" aria-label="Search">' + drawn + "</button>"
    pair = icon.format(size="") + icon.format(size="dp-button--small")
    squares = "".join(f'<div class="{name}">{pair}</div>' for name in ("", "dp-stack", "dp-card", "dp-grid", "dp-cluster"))
    groups = "".join(f'<div class="dp-buttons {kind}" role="group" aria-label="Group"><button class="dp-button">A longer label</button>{icon.format(size="")}</div>'
                     for kind in ("dp-buttons--vertical", ""))
    return f"""<style>.tall {{ height: 32px; }} .chevron {{ width: 12px; height: 12px; }}</style>
        {icons}<div class="squares">{squares}</div>{groups}
        <div data-dp-state="loading">{icon.format(size="")}</div>
        <div style="width:14rem"><button class="dp-button icons">{sized} Order a sample box of coffee and have it sent</button>
        <button class="dp-button icons">Order a sample box of coffee and have it sent {sized}</button></div>
        <button class="dp-button icons">{drawn} Save</button><a class="dp-link icons" href="#a">{drawn} Read</a>
        <button class="dp-button mirrored">{sized} Save</button><button class="dp-button" data-dp-busy>{sized} Saving</button>"""


ICON_FACTS = """() => {
    const box = (node) => node.getBoundingClientRect();
    const words = (element) => { const range = document.createRange();
        range.selectNodeContents([...element.childNodes].find((n) => n.nodeType === 3 && n.textContent.trim())); return box(range); };
    const icon = (element) => box(element.querySelector('svg'));
    return {
        sizes: [...document.querySelectorAll('.sizes')].map((b) => {
            const text = 1.25 * parseFloat(getComputedStyle(b).fontSize), { width, height } = icon(b), asked = b.dataset;
            const tall = Number(asked.height) || text;
            const wide = asked.width === 'wordmark' ? 4 * tall : Number(asked.width) || tall;
            return [width, height, wide, tall]; }),
        icons: [...document.querySelectorAll('.icons')].map((b) => [icon(b).width, icon(b).height,
            Math.abs((icon(b).top + icon(b).bottom) - (words(b).top + words(b).bottom)) / 2]),
        squares: [...document.querySelectorAll('.squares .dp-button--icon, [data-dp-state] .dp-button--icon')].map((b) => [box(b).width, box(b).height]),
        groups: [...document.querySelectorAll('.dp-buttons')].map((g) => [...g.children].map((b) => [box(b).width, box(b).height])),
        busy: getComputedStyle(document.querySelector('[data-dp-busy] svg')).visibility,
    };
}"""

# Buttons with ordinary words, each in a part a neighbour squeezes: a table cell and a row that doesn't wrap
WORD_FIXTURE = "".join(f"""<table style="width:14rem"><tr><td>{"sample text " * 20}</td><td><div class="{part}"><button class="dp-button">Subscribe</button></div></td></tr></table>
    <div style="display:flex;width:20rem"><div class="{part}"><button class="dp-button">Subscribe</button></div><p>{"sample text " * 40}</p></div>
    <div class="{part}" style="width:9rem"><button class="dp-button">Subscribe</button></div>""" for part in ("dp-stack", "dp-card", "dp-actions"))

# The buttons with a word drawn on more than one line
SPLIT_WORDS = r"""() => [...document.querySelectorAll('.dp-button')].filter((button) => {
    const text = button.firstChild, range = document.createRange();
    return [...text.textContent.matchAll(/\S+/g)].some((word) => {
        range.setStart(text, word.index);
        range.setEnd(text, word.index + word[0].length);
        return range.getClientRects().length > 1; });
}).map((button) => button.parentElement.className)"""


def button_layout(browser):
    """Widths and icons: the layout classes' widths, whole words, icon size and place, and the square icon-only button"""
    page = open_page(browser, "docs/button.html", saved={"version": "basic"}, reduced_motion="reduce")
    page.wait_for_timeout(300)
    widths = page.evaluate("""() => [...document.querySelectorAll('[data-doc-example="width"] [data-doc-preview] .dp-button')].map((b) => {
        const card = b.closest('.dp-card'), style = getComputedStyle(card);
        return b.getBoundingClientRect().width / (card.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight)); })""")
    check("button: a card's own button fills it, one in a cluster is as wide as its words",
          len(widths) == 2 and widths[0] > 0.99 and widths[1] < 0.9, widths)
    pair = """() => [...document.querySelectorAll('[data-doc-example="same-width"] [data-doc-preview] .dp-button')]
        .map((b) => { const box = b.getBoundingClientRect(); return [Math.round(box.width), Math.round(box.top)]; })"""
    wide = page.evaluate(pair)
    check("button: two in the grid are the same width, side by side", len(wide) == 2 and wide[0] == wide[1], wide)
    page.evaluate("""document.querySelector('[data-doc-example="same-width"] [data-doc-preview]').style.width = '15rem'""")
    narrow = page.evaluate(pair)
    check("button: in a narrow box the two stack, still the same width",
          len(narrow) == 2 and narrow[0][0] == narrow[1][0] and narrow[0][1] < narrow[1][1], narrow)

    page.evaluate("(html) => { document.body.innerHTML = html; }", button_fixture())
    found = page.evaluate(ICON_FACTS)
    check("button: an svg with no size is as tall as the text at its own shape, and a size you set wins",
          len(found["sizes"]) == 6 and all(abs(w - wide) < 0.5 and abs(h - tall) < 0.5 for w, h, wide, tall in found["sizes"]), found["sizes"])
    check("button: icons keep their size beside wrapped words",
          len(found["icons"]) == 4 and all(abs(w - h) < 0.5 and w >= 16 for w, h, _ in found["icons"]), found["icons"])
    check("button: icons are level with the middle of the words", all(off <= 1.5 for *_, off in found["icons"]), found["icons"])
    check("button: an icon-only button is a square of 48px, or 44px when small, in any layout and while loading",
          len(found["squares"]) == 11 and all(abs(w - h) < 0.5 and abs(h - (48, 44)[i % 2]) < 0.5 for i, (w, h) in enumerate(found["squares"])),
          found["squares"])
    stacked, row = found["groups"]
    check("button: in a group the icon-only one is as tall as the rest, and as wide when stacked",
          stacked[0][0] == stacked[1][0] and row[0][1] == row[1][1] and row[1][0] >= 48, found["groups"])
    check("button: a busy button hides its icon", found["busy"] == "hidden", found["busy"])
    start = "(b) => b.querySelector('svg').getBoundingClientRect().left - b.getBoundingClientRect().left < b.clientWidth / 2"
    sides = []
    for direction in ("ltr", "rtl"):
        page.evaluate("(dir) => { document.documentElement.dir = dir; }", direction)
        sides.append(page.locator(".mirrored").evaluate(start))
    check("button: an icon changes sides right to left", sides == [True, False], sides)
    page.context.close()

    page = open_page(browser, "docs/button.html", 320, saved={"text": "150"}, reduced_motion="reduce")
    page.wait_for_timeout(400)
    over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    check("button: no sideways scroll at 320px and 150% text", over <= 0, f"{over}px")
    check("button: the icon-only example has a name", page.locator("[data-doc-preview] .dp-button--icon").get_attribute("aria-label") == "Search")
    page.context.close()


def button_words(browser):
    """An ordinary word stays on one line, however tight the room"""
    for width, root in ((1280, "100%"), (320, "200%")):
        page = open_page(browser, "docs/button.html", width, reduced_motion="reduce")
        page.wait_for_timeout(300)
        page.evaluate("([html, size]) => { document.body.innerHTML = html; document.documentElement.style.fontSize = size; }", [WORD_FIXTURE, root])
        split = page.evaluate(SPLIT_WORDS)
        check(f"button: a tight table or row keeps an ordinary word whole at {width}px and {root} text", not split, split)
        page.context.close()


def button(browser):
    """A busy button hides its label under a ring with a visible gap, in forced colors too"""
    button_on_cards(browser)
    button_layout(browser)
    button_words(browser)
    markup = """<button class="dp-button">Solid</button><button class="dp-button dp-button--plain">Plain</button>
        <button class="dp-button" aria-pressed="true">On</button><button class="dp-button" aria-pressed="false">Off</button>
        <button class="dp-button" aria-pressed="false" disabled>Unavailable</button>
        <div class="dp-buttons" role="group" aria-label="Joined"><button class="dp-button">Joined</button>
        <button class="dp-button" aria-pressed="false">Joined off</button><button class="dp-button" aria-pressed="true">Joined on</button></div>"""
    for forced in ("none", "active"):
        for look in ("light", "dark"):
            page = open_page(browser, "docs/button.html", forced_colors=forced, color_scheme=look, reduced_motion="reduce")
            page.wait_for_timeout(300)
            page.evaluate("(html) => { document.body.innerHTML = html; document.querySelectorAll('.dp-button').forEach((b) => b.setAttribute('data-dp-busy', '')); }", markup)
            buttons = page.locator(".dp-button")
            for i in range(buttons.count()):
                found = buttons.nth(i).evaluate(BUSY_LOOK)
                name = f"button {buttons.nth(i).text_content()}, {look}{', forced colors' if forced == 'active' else ''}"
                check(f"{name}: busy hides the label and leaves a gap in the ring",
                      found["label"] == "rgba(0, 0, 0, 0)" and found["turns"] != "none" and found["ring"] not in (found["gap"], found["fill"]), found)
            # A disabled button takes no focus, so only the joined, usable ones are tried
            joined = page.locator(".dp-buttons .dp-button")
            for i in range(joined.count()):
                joined.nth(i).focus()
                ring, fill = joined.nth(i).evaluate("(b) => [getComputedStyle(b).outlineColor, getComputedStyle(b).backgroundColor]")
                check(f"button {joined.nth(i).text_content()}, {look}, forced colors {forced}: a busy button in a group keeps a focus ring",
                      ring not in ("rgba(0, 0, 0, 0)", fill), (ring, fill))
            page.context.close()


# The contrast between a chosen toggle's fill and what surrounds its group
CHOSEN_CONTRAST = """() => {
    const ratio = """ + CONTRAST + """;
    return [...document.querySelectorAll('.doc-main .dp-buttons')].flatMap((group) => {
        const chosen = group.querySelector('[aria-pressed="true"], label:has(input:checked)');
        if (!chosen) return [];
        let around = group.parentElement;
        while (getComputedStyle(around).backgroundColor === 'rgba(0, 0, 0, 0)') around = around.parentElement;
        return [[group.getAttribute('aria-label'), ratio(getComputedStyle(chosen).backgroundColor, getComputedStyle(around).backgroundColor)]];
    });
}"""

GROUP_BOXES = """() => [...document.querySelectorAll('#col .dp-buttons')].map((group) => {
    const box = group.getBoundingClientRect(), items = [...group.children].map((item) => item.getBoundingClientRect());
    return {
        rows: new Set(items.map((r) => Math.round(r.top))).size,
        outside: items.filter((r) => r.left < box.left - 0.5 || r.right > box.right + 0.5).length,
        small: items.filter((r) => r.height < 43.5 || r.width < 43.5).length,
        firstIsRight: items[0].left > items[items.length - 1].left,
        radius: getComputedStyle(group).borderTopLeftRadius,
        clip: getComputedStyle(group).overflow,
    };
})"""


def button_group(browser):
    """Joined buttons and toggles: wrapping, right to left, keyboard, names, chosen state and forced colors"""
    path = "docs/button-group.html"
    fixture = """<div id="col" style="inline-size: WIDTH">
      <div class="dp-buttons" role="group" aria-label="Actions"><button class="dp-button">Save the draft</button>
        <button class="dp-button">Duplicate</button><button class="dp-button">Move to the archive</button></div>
      <div class="dp-buttons dp-buttons--vertical" role="group" aria-label="Stacked"><button class="dp-button">One</button><button class="dp-button">Two</button></div>
    </div>"""
    for width, direction in (("20rem", "ltr"), ("60rem", "ltr"), ("60rem", "rtl")):
        page = open_page(browser, path, saved={"version": "basic"}, reduced_motion="reduce")
        page.wait_for_timeout(300)
        page.evaluate("([html, dir]) => { document.body.innerHTML = html; document.documentElement.dir = dir; }", [fixture.replace("WIDTH", width), direction])
        row, stack = page.evaluate(GROUP_BOXES)
        name = f"button group {width} {direction}"
        check(f"{name}: buttons stay inside the frame and keep 44px", not any((row["outside"], row["small"], stack["outside"], stack["small"])), (row, stack))
        check(f"{name}: a narrow box wraps, a wide one is one row", (row["rows"] > 1) == (width == "20rem"), row)
        check(f"{name}: vertical stacks the buttons", stack["rows"] == 2, stack)
        check(f"{name}: the first button is at the reading start", row["rows"] > 1 or row["firstIsRight"] == (direction == "rtl"), row)
        check(f"{name}: the frame rounds and clips the outer corners", row["radius"] != "0px" and row["clip"] == "clip", row)
        page.context.close()

    page = open_page(browser, path, 320, saved={"text": "150"}, reduced_motion="reduce")
    page.wait_for_timeout(400)
    over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    check("button group: no sideways scroll at 320px and 150% text", over <= 0, f"{over}px")
    page.context.close()

    for theme in ("fig", "orchard", "harbor"):
        for look in ("light", "dark"):
            page = open_page(browser, path, color_scheme=look, reduced_motion="reduce")
            page.wait_for_timeout(300)
            page.check(f"input[name=doc-theme][value={theme}]", force=True)
            page.wait_for_timeout(100)
            found = page.evaluate(CHOSEN_CONTRAST)
            check(f"button group: the chosen fill stands out, {theme} {look}", found and all(ratio >= 3 for _, ratio in found), found)
            page.context.close()

    page = open_page(browser, path, reduced_motion="reduce")
    page.wait_for_timeout(400)
    sizes = page.locator('[data-doc-example="choose-one"] [data-doc-preview] [role=radiogroup]')
    check("button group: the group and its choices have names",
          sizes.get_attribute("aria-label") == "Size" and page.get_by_role("radio", name="Large", exact=True).count() == 1)
    page.get_by_role("radio", name="Medium", exact=True).focus()
    page.keyboard.press("ArrowRight")
    found = page.evaluate("""() => { const label = document.activeElement.parentElement;
        return [document.activeElement.value, document.activeElement.checked, getComputedStyle(label).outlineStyle]; }""")
    check("button group: arrows move the choice and the label shows the focus ring", found == ["large", True, "solid"], found)
    bold = page.get_by_role("button", name="Bold", exact=True)
    bold.focus()
    page.keyboard.press("Space")
    check("button group: Space flips a toggle, with a focus ring",
          bold.get_attribute("aria-pressed") == "false" and bold.evaluate("(e) => getComputedStyle(e).outlineStyle") == "solid")
    page.context.close()

    page = open_page(browser, path, java_script_enabled=False)
    small = page.locator('[data-doc-preview] label:has(input[value="small"])')
    small.click()
    check("button group: a choice works without JavaScript", page.locator('[data-doc-preview] input[value="small"]').is_checked())
    ring = small.evaluate("(e) => getComputedStyle(e).outlineStyle")
    if ENGINE == "webkit" and small.locator("input").evaluate("(e) => e === document.activeElement"):  # as for choices
        note("button group: a click focused the choice in this WebKit, so the keyboard ring shows (known: WebKit on Linux)", ring)
    else:
        check("button group: a click draws no focus ring", ring == "none", ring)
    page.locator('[data-doc-preview] label:has(input[value="family"])').click(force=True)
    check("button group: a disabled choice cannot be chosen", not page.locator('[data-doc-preview] input[value="family"]').is_checked())
    page.context.close()

    page = open_page(browser, path, 320, saved={"version": "basic"}, reduced_motion="reduce")
    page.wait_for_timeout(300)
    found = page.evaluate("""() => {
        document.body.innerHTML = `<div class="dp-buttons" role="group" aria-label="One"><button class="dp-button">Alone</button></div>
            <div class="dp-buttons" role="radiogroup" aria-label="Long"><label class="dp-button"><input type="radio" name="x" checked disabled> ${'Unbroken'.repeat(12)}</label>
            <label class="dp-button"><input type="radio" name="x"> No</label></div>`;
        const chosen = document.querySelector('label:has(:checked)');
        return [document.documentElement.scrollWidth - innerWidth, getComputedStyle(chosen).textDecorationLine,
                document.querySelector('.dp-buttons').getBoundingClientRect().width > 0];
    }""")
    check("button group: one button, a long word and a disabled chosen option hold up", found[0] <= 0 and found[1:] == ["underline", True], found)
    page.context.close()

    page = open_page(browser, path, forced_colors="active", reduced_motion="reduce")
    page.wait_for_timeout(300)
    fill = "(e) => getComputedStyle(e).backgroundColor"
    on, off = (page.locator(f'[data-doc-preview] label:has(input[value="{value}"])').evaluate(fill) for value in ("medium", "small"))
    pressed = page.get_by_role("button", name="Bold", exact=True).evaluate(fill), page.get_by_role("button", name="Italic", exact=True).evaluate(fill)
    check("button group: chosen and pressed survive forced colors", on != off and pressed[0] != pressed[1], (on, off, pressed))
    page.context.close()

    folder = SHOTS / "button_group"
    folder.mkdir(parents=True, exist_ok=True)
    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, path, saved={"version": version}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(300)
                page.check(f"input[name=doc-theme][value={theme}]", force=True)
                page.locator(".doc-main").screenshot(path=str(folder / f"{version}-{theme}-{look}.png"))
                page.context.close()


def close(browser):
    """The close button: its name, tap areas, ring, colors, narrow and right-to-left boxes, and closing without scripts"""
    page = open_page(browser, "docs/close.html", saved={"version": "basic"}, reduced_motion="reduce")
    page.wait_for_timeout(300)
    names = page.evaluate("[...document.querySelectorAll('.dp-close')].map((b) => [b.getAttribute('aria-label'), b.textContent, b.type])")
    check("close: every button has a name, no text and a type", names and all(n and not text.strip() and kind == "button" for n, text, kind in names), names)
    colors = page.evaluate("""[...document.querySelectorAll('[data-doc-preview] :is(.dp-card--deep, .dp-card--spark)')].map((card) =>
        [getComputedStyle(card.querySelector('.dp-close')).color, getComputedStyle(card.querySelector('.dp-card-title')).color])""")
    check("close: on deep and spark cards the x has the card's text color", len(colors) == 2 and all(a == b for a, b in colors), colors)
    rings = []
    for selector in (".dp-button[popovertarget=close-note]", "[data-doc-preview] .dp-close"):
        target = page.locator(selector).first
        target.focus()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Tab")
        rings.append(target.evaluate("(e) => { const s = getComputedStyle(e); return [e === document.activeElement, s.outlineStyle, s.outlineWidth, s.outlineOffset, s.outlineColor] }"))
    check("close: the focus ring is the button's", rings[0] == rings[1] and rings[1][:2] == [True, "solid"], rings)
    page.locator(".dp-button[popovertarget=close-note]").focus()
    page.keyboard.press("Enter")
    for key in ("Enter", "Space"):
        if not page.locator("#close-note").is_visible():
            page.keyboard.press("Enter")
        page.keyboard.press("Tab")
        check(f"close: Tab from the opener reaches the x ({key})", page.evaluate("document.activeElement.matches('#close-note .dp-close')"))
        page.keyboard.press(key)
        check(f"close: {key} closes the note and focus returns to the opener",
              not page.locator("#close-note").is_visible() and page.evaluate("document.activeElement.matches('[popovertarget=close-note].dp-button')"))
    page.context.close()

    fixture = """<div style="inline-size: WIDTH; margin-inline: auto" dir="DIR"><div class="dp-card">
        <div class="dp-actions" style="justify-content: space-between; flex-wrap: nowrap">
        <h3 class="dp-card-title">Averyveryveryverylongunbrokensampleword</h3><button type="button" class="dp-close" aria-label="Close"></button></div>
        <p>Text <button type="button" class="dp-close dp-close--small" aria-label="Close"></button></p></div></div>"""
    for width, box, direction, text in ((1280, "20rem", "ltr", ""), (1280, "70rem", "ltr", ""), (1280, "20rem", "rtl", ""), (320, "auto", "ltr", "150")):
        name = f"close: {box} box, {direction}, {width}px {text}"
        page = open_page(browser, "docs/close.html", width, saved={"version": "basic", "text": text})
        page.wait_for_timeout(300)
        page.evaluate("(h) => { document.body.innerHTML = h }", fixture.replace("WIDTH", box).replace("DIR", direction))
        found = page.evaluate("""() => {
            const card = document.querySelector('.dp-card').getBoundingClientRect();
            const title = document.querySelector('.dp-card-title').getBoundingClientRect();
            const buttons = [...document.querySelectorAll('.dp-close')].map((b) => {
                const r = b.getBoundingClientRect();
                return { width: r.width, height: r.height, left: r.left, right: r.right, mark: parseFloat(getComputedStyle(b, '::before').width) };
            });
            return { card: [card.left, card.right], title: [title.left, title.right], buttons, scroll: document.documentElement.scrollWidth - innerWidth };
        }""")
        big, small = found["buttons"]
        check(f"{name}: tap areas are 44px and 24px", min(big["width"], big["height"]) >= 43.9 and min(small["width"], small["height"]) >= 23.9, found["buttons"])
        check(f"{name}: the tap area is larger than the x", all(b["mark"] < b["width"] for b in found["buttons"]), found["buttons"])
        check(f"{name}: stays inside its card, no sideways scroll", found["scroll"] <= 0 and all(b["left"] >= found["card"][0] and b["right"] <= found["card"][1] for b in found["buttons"]), found)
        ahead = big["left"] >= found["title"][1] - 1 if direction == "ltr" else big["right"] <= found["title"][0] + 1
        check(f"{name}: the button ends the head row", ahead, found)
        page.context.close()

    # The strokes turn on hover and shrink on press only when motion is welcome
    turn = """(b) => ['::before', '::after'].map((p) => { const s = getComputedStyle(b, p); return [s.rotate, s.scale, s.transitionProperty] })"""
    for reduced, saved_motion, moves in (("no-preference", "", True), ("reduce", "", False), ("no-preference", "off", False)):
        page = open_page(browser, "docs/close.html", saved={"version": "basic", "motion": saved_motion}, reduced_motion=reduced)
        button = page.locator("[data-doc-preview] .dp-close").first
        button.hover()
        page.mouse.down()
        page.wait_for_timeout(500)
        found = button.evaluate(turn)
        page.mouse.up()
        wanted = [["135deg", "0.92", "rotate, scale"], ["45deg", "0.92", "rotate, scale"]] if moves else [["45deg", "none", "all"], ["-45deg", "none", "all"]]
        check(f"close: hover and press with motion {reduced} {saved_motion}", found == wanted, found)
        page.context.close()

    # A row's x stays beside its name on a narrow screen
    page = open_page(browser, "docs/close.html", 320, saved={"version": "basic"}, reduced_motion="reduce")
    page.wait_for_timeout(300)
    rows = page.evaluate("""[...document.querySelectorAll('[data-doc-preview] .dp-list-item')].map((row) => {
        const name = row.querySelector('.dp-list-title').getBoundingClientRect();
        const price = row.querySelector('.dp-list-text').getBoundingClientRect();
        const x = row.querySelector('.dp-close').getBoundingClientRect();
        return [x.left >= name.right - 1, x.top < price.bottom && x.bottom > name.top, price.top >= name.bottom - 1];
    })""")
    check("close: in a narrow list the x ends the row and the price sits under the name", len(rows) == 2 and all(all(r) for r in rows), rows)
    page.context.close()

    page = open_page(browser, "docs/close.html", forced_colors="active")
    page.wait_for_timeout(300)
    found = page.evaluate("""() => {
        const button = document.querySelector('[data-doc-preview] .dp-close');
        const probe = document.body.appendChild(document.createElement('i'));
        probe.style.color = 'ButtonText';
        const line = getComputedStyle(button, '::before');
        return [getComputedStyle(button).color, getComputedStyle(probe).color, line.borderTopColor, line.borderTopStyle, parseFloat(line.borderTopWidth)];
    }""")
    check("close: in forced colors the x is drawn in ButtonText", found[0] == found[1] == found[2] and found[3] == "solid" and found[4] >= 1, found)
    page.context.close()

    page = open_page(browser, "docs/close.html", java_script_enabled=False)
    page.click(".dp-button[popovertarget=close-note]")
    opened = page.locator("#close-note").is_visible()
    page.click("#close-note .dp-close")
    check("close: closes a popover with scripts off", opened and not page.locator("#close-note").is_visible(), opened)
    page.context.close()

    folder = SHOTS / "close"
    folder.mkdir(parents=True, exist_ok=True)
    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, "docs/close.html", saved={"version": version, "theme": theme}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(500)
                page.locator(".doc-main").screenshot(path=str(folder / f"{version}-{theme}-{look}.png"))
                page.context.close()


def open_sample(browser, docs_page, sample, before=None, added="", **options):
    """A docs example copied into an empty page: its markup and its script, with our stylesheet. added goes
    to the end of the script, for a check to reach what is in it."""
    source = (ROOT / "docs" / docs_page).read_text(encoding="utf-8")
    found = re.search(rf'data-doc-tested="{sample}"[^>]*><code>(.*?)</code>', source, re.DOTALL)
    code = unescape(found[1]).replace("./depth-ui/js/", "/dist/js/").replace("</script>", f"{added}</script>")
    body = ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>Sample</title><link rel="icon" href="data:,"><link rel="stylesheet" href="/dist/depth-ui.css"></head><body>{code}</body></html>')
    def serve(page):
        page.route("**/sample-copy.html", lambda route: route.fulfill(body=body, content_type="text/html; charset=utf-8"))
        if before:
            before(page)

    page = open_page(browser, "sample-copy.html", before=serve, **options)
    page.wait_for_timeout(300)
    return page


def toast_reasons(ready, browser):
    """onClose: when each reason comes, and what is not a reason to run it"""
    page = ready(before=lambda page: page.clock.install(), reduced_motion="no-preference")
    page.evaluate("""() => {
        window.told = [];
        window.show = (name, options) => dp.toast(name, { ...options, onClose: (reason) => {
            const item = [...document.querySelectorAll('.dp-toast')].find((one) => one.textContent.includes(name));
            told.push([name, reason, item ? item.hasAttribute('data-dp-leaving') : 'gone']);
        } });
        show('Sample timed', { timed: 2000 });
        show('Sample closed');
        window.taken = show('Sample taken out');
        window.hidden_ = show('Sample hidden');
    }""")
    page.clock.run_for(2100)
    page.locator(".dp-toast", has_text="Sample closed").get_by_role("button", name="Close").click()
    page.evaluate("() => { taken.remove(); hidden_.getAnimations(); window.done = dp.hide(hidden_); dp.hide(hidden_); }")
    page.clock.run_for(2000)
    page.wait_for_timeout(500)
    found = page.evaluate("told")
    check("toast: onClose gets time and close as the message starts to leave, code once it is gone",
          sorted(found) == [["Sample closed", "close", True], ["Sample hidden", "code", "gone"], ["Sample taken out", "code", "gone"], ["Sample timed", "time", True]], found)
    page.context.close()

    page = ready()
    found = page.evaluate("""async () => {
        const told = [];
        const show = (name) => dp.toast(name, { onClose: (reason) => told.push(`${name} ${reason}`) });
        const frame = () => new Promise((resolve) => setTimeout(resolve, 60));
        const inDialog = show('dialog');
        const dialog = document.body.appendChild(document.createElement('dialog'));
        dialog.innerHTML = '<button type="button">OK</button>';
        dialog.showModal();
        await frame();
        const moved = dialog.contains(inDialog);
        dialog.close();
        await frame();
        const elsewhere = show('elsewhere');
        document.querySelector('.doc-main').append(elsewhere);
        await frame();
        const before = [...told];
        elsewhere.remove();
        await frame();
        return [moved, before, told];
    }""")
    check("toast: a message that moves into a dialog, out again or elsewhere is not gone, until it is taken out", found == [True, [], ["elsewhere code"]], found)
    page.context.close()

    toast_focus(browser)
    toast_kept(browser)
    toast_cleared(browser)

    page = open_sample(browser, "toast.html", "toast-close")
    remove = page.get_by_role("button", name="Remove order 1042")
    remove.focus()
    page.keyboard.press("Enter")
    page.wait_for_timeout(400)
    found = page.evaluate("[document.activeElement.tagName, document.activeElement.textContent]")
    check("toast: after the last order, the sample's focus is on the heading over the list", found == ["H2", "Your orders"], found)
    said = page.locator("#dp-status").inner_text()
    page.get_by_role("button", name="Undo").focus()
    page.keyboard.press("Enter")
    page.wait_for_timeout(600)
    undone = [remove.is_visible(), page.locator("#server").inner_text()]
    remove.click()
    page.get_by_role("button", name="Close").click()
    page.wait_for_timeout(600)
    found = [said, undone, remove.is_visible(), page.locator("#server").inner_text()]
    check("toast: the docs example for onClose works on an empty page: Undo keeps the order, closing deletes it",
          found == ["Order 1042 removed", [True, ""], False, "The server was told to delete order 1042."] and not page.problems, (found, page.problems[:2]))
    page.context.close()


def toast_focus(browser):
    """Where focus goes when the message holding it closes: back where it was, as near as can be"""
    body = """<main><h2>Sample orders</h2><ul id="list" class="dp-list">
        <li class="dp-list-item"><button type="button" class="dp-button">Remove 1042</button></li>
        <li class="dp-list-item"><button type="button" class="dp-button">Remove 1043</button></li></ul></main>"""
    set_up = """(last) => {
        const list = document.querySelector('#list');
        if (last) list.lastElementChild.remove();
        list.addEventListener('click', ({ target }) => {
            const row = target.closest('li');
            dp.hide(row);
            dp.toast(`${target.textContent} done`, { action: { label: 'Undo', onClick: () => (row.hidden = false) } });
        });
        dp.toast('An older sample message');
    }"""
    where = "() => { const at = document.activeElement; return at.closest('.dp-toasts') ? 'messages' : at.tagName + ' ' + at.textContent.trim().split(/\\s+/).join(' ').slice(0, 40) }"

    def run(last, press):
        page = part_page(browser, body, start=True)
        page.emulate_media(reduced_motion="no-preference")
        page.wait_for_timeout(300)
        page.evaluate("async () => { window.dp = await import('/dist/js/depth-ui.js') }")
        page.evaluate(set_up, last)
        page.get_by_role("button", name="Remove 1042").focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        before = page.evaluate(where)
        # the visitor goes to the newest message and presses one of its buttons
        page.locator(".dp-toast").last.locator(press).focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(600)
        found = (before, page.evaluate(where))
        page.context.close()
        return found

    for press, name in ((".dp-toast-action", "Undo"), (".dp-close", "the close button")):
        before, after = run(False, press)
        check(f"toast focus: after {name}, focus is on the next row's button again", before == after == "BUTTON Remove 1043", (before, after))
        before, after = run(True, press)
        check(f"toast focus: after {name}, focus is on the list's heading again when the last row went", before == after == "H2 Sample orders", (before, after))

    # the place it was is a spot that goes away once focus leaves it
    page = part_page(browser, '<main id="box"><div class="dp-alert" id="note"><p>Sample note</p><button type="button" class="dp-close" aria-label="Dismiss" data-dp-dismiss="" hidden></button></div><p>After it</p></main>', start=True)
    page.wait_for_timeout(300)
    page.evaluate("""async () => { const dp = await import('/dist/js/depth-ui.js');
        document.addEventListener('dp:close', ({ target }) => target.id === 'note' && dp.toast('Note dismissed', { action: { label: 'Undo', onClick() {} } }), { once: true }); }""")
    page.get_by_role("button", name="Dismiss").focus()
    page.keyboard.press("Enter")
    page.wait_for_timeout(500)
    page.get_by_role("button", name="Undo").focus()
    page.keyboard.press("Enter")
    page.wait_for_timeout(600)
    found = page.evaluate("[document.activeElement.id, !!document.activeElement.closest('.dp-toasts'), document.querySelector('.dp-toasts .dp-hidden')]")
    check("toast focus: when the place it was is gone, focus goes to what held it, never a hidden word among the messages", found == ["box", False, None], found)
    page.context.close()

    # another message's time runs out: someone typing is not moved; dp.hide() on the focused one gives focus back
    page = part_page(browser, '<main><label>Sample name <input id="name"></label></main>', start=True)
    page.wait_for_timeout(300)
    found = page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
        const input = document.querySelector('#name');
        dp.toast('Timed sample', { timed: 200 });
        const held = dp.toast('Held sample');
        input.focus();
        await wait(700);
        const typing = [document.activeElement.id, document.querySelectorAll('.dp-toast').length];
        held.querySelector('.dp-close').focus();
        await dp.hide(held);
        await wait(300);
        return [typing, document.activeElement.id, document.querySelector('.dp-toasts .dp-hidden')];
    }""")
    check("toast focus: a message timing out leaves a typing visitor alone, and dp.hide() of the focused one gives focus back",
          found == [["name", 1], "name", None], found)
    page.context.close()

    # a mouse or a finger can press a message's button far from where focus was: the page must not jump back there
    for press, name in ((".dp-toast-action", "Undo"), (".dp-close", "the close button")):
        page = part_page(browser, '<main><button type="button" id="start">Remove sample</button><div id="tall"></div><p>The end</p></main>', start=True, has_touch=True)
        page.wait_for_timeout(300)
        page.evaluate("""async () => { const dp = await import('/dist/js/depth-ui.js');
            document.querySelector('#tall').style.height = '3000px';
            document.querySelector('#start').onclick = () => dp.toast('Sample removed', { action: { label: 'Undo', onClick() {} } }); }""")
        button = page.locator(".dp-toast").last.locator(press)

        def press_key():
            # by Tab, as a visitor gets there: after a tap, Firefox doesn't count a script's focus() as the keyboard's
            for _ in range(1 if press == ".dp-toast-action" else 2):
                page.keyboard.press("Tab")
            keys.append(button.evaluate("(one) => one.matches(':focus-visible')"))
            page.keyboard.press("Enter")

        # Safari gives a button pressed by mouse or finger no focus, so there it may stay with the page
        anywhere = ["start", ""] if browser.browser_type.name == "webkit" else ["start"]
        keys = []
        for way, go, focused, stays in (("a mouse", button.click, anywhere, True), ("a finger", button.tap, anywhere, True), ("a keyboard", press_key, ["start"], False)):
            page.locator("#start").focus()
            page.keyboard.press("Enter")
            page.evaluate("scrollTo({ top: 1500, behavior: 'instant' })")
            go()
            page.wait_for_timeout(600)
            found = page.evaluate("[document.activeElement.id, Math.round(scrollY), document.querySelectorAll('.dp-toast').length]")
            check(f"toast focus: after {name} by {way}, the page {'stays where it is' if stays else 'goes back to what had focus'}",
                  found[0] in focused and (found[1] == 1500 if stays else found[1] < 100) and not found[2], found + keys)
        page.context.close()


def toast_kept(browser):
    """A message stays, and its call hears once, when the page takes away the dialog or the body around it"""
    set_up = """async () => {
        window.dp = await import('/dist/js/depth-ui.js');
        window.told = []; window.written = [];
        new MutationObserver((changes) => changes.forEach((change) => {
            const line = change.target.nodeType === 1 ? change.target : change.target.parentElement;
            if (line?.getAttribute('role') === 'status' && line.textContent) window.written.push(line.textContent);
        })).observe(document, { childList: true, characterData: true, subtree: true });
        window.dialog = (id) => {
            const made = document.body.appendChild(document.createElement('dialog'));
            made.id = id; made.innerHTML = '<p>Sample dialog</p><button type="button">OK</button>';
            made.showModal();
            return made;
        };
        window.say = (text, options) => dp.toast(text, { ...options, onClose: (reason) => told.push(`${text} ${reason}`) });
    }"""
    now = """() => [[...document.querySelectorAll('.dp-toast-text')].map((text) => text.textContent),
        document.querySelector('.dp-toasts')?.parentNode.id || document.querySelector('.dp-toasts')?.parentNode.localName || null,
        !!document.querySelector('.dp-toasts:popover-open'), told.slice(), written.filter((text) => text.includes('Timed')).length,
        [...document.querySelectorAll('.dp-toast')].every((item) => item.hasAttribute('data-dp-shown'))]"""

    def ready():
        page = part_page(browser, "<main><p>Sample page</p></main>", start=True)
        page.emulate_media(reduced_motion="no-preference")
        page.wait_for_timeout(300)
        page.evaluate(set_up)
        return page

    page = ready()
    page.evaluate("() => { window.below = dialog('below'); window.above = dialog('above'); say('Timed sample', { timed: 2000 }); say('Kept sample'); }")
    page.wait_for_timeout(1200)
    page.evaluate("above.remove()")
    page.wait_for_timeout(300)
    found = page.evaluate(now)
    check("toast kept: with its dialog gone, a message moves to the dialog under it, silently and without entering again",
          found == [["Timed sample", "Kept sample"], "below", True, [], 1, True], found)
    page.wait_for_timeout(900)
    found = page.evaluate("told")
    check("toast kept: its time goes on instead of starting over, and onClose runs once", found == ["Timed sample time"], found)
    page.locator(".dp-toasts .dp-close").click()
    page.wait_for_timeout(600)
    found = page.evaluate("told")
    check("toast kept: the close button tells once after the move", found == ["Timed sample time", "Kept sample close"], found)
    page.context.close()

    # the browser doesn't always say that focus or the mouse left a message that was taken away
    for what, go in (("focus", lambda page: page.locator(".dp-toasts .dp-close").focus()), ("the mouse", lambda page: page.locator(".dp-toast").hover())):
        page = ready()
        page.evaluate("() => { window.above = dialog('above'); say('Timed sample', { timed: 900 }); }")
        page.wait_for_timeout(200)
        go(page)
        page.wait_for_timeout(1100)
        waited = page.evaluate("told.length")
        page.evaluate("above.remove()")
        page.wait_for_timeout(300)
        page.mouse.move(5, 5)
        page.evaluate("document.activeElement.blur()")
        page.wait_for_timeout(1500)
        found = [waited, page.evaluate("told")]
        check(f"toast kept: with its dialog gone while {what} was in it, its time still ends", found == [0, ["Timed sample time"]], found)
        page.context.close()

    for what, take in (("the body is replaced", "document.body.replaceWith(document.createElement('body'))"),
                       ("a framework swaps the whole page content", "document.body.replaceChildren(document.createElement('main'))")):
        page = ready()
        page.evaluate("() => { window.undone = 0; say('Undo sample', { action: { label: 'Undo', onClick: () => undone++ } }); say('Timed sample', { timed: 1500 }); }")
        page.wait_for_timeout(300)
        page.evaluate(take)
        page.wait_for_timeout(300)
        found = page.evaluate(now)
        page.get_by_role("button", name="Undo").focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
        # where the visitor was is gone with the old body, so the next message has focus and waits
        held = page.evaluate("!!document.activeElement.closest('.dp-toasts')")
        page.evaluate("document.activeElement.blur()")
        page.wait_for_timeout(1500)
        after = page.evaluate("[told, undone, document.querySelectorAll('.dp-toast').length]")
        check(f"toast kept: the messages stay when {what}, Undo still works and each call hears once",
              found == [["Undo sample", "Timed sample"], "body", True, [], 1, True]
              and held and after == [["Undo sample action", "Timed sample time"], 1, 0], (found, held, after))
        page.context.close()


def toast_cleared(browser):
    """A site that closes all messages itself, and one whose own code takes the region away again and again"""
    set_up = """async () => {
        window.dp = await import('/dist/js/depth-ui.js');
        window.told = []; window.taken = 0;
        window.say = (text) => dp.toast(text, { onClose: (reason) => told.push(`${text} ${reason}`) });
        window.now = () => [document.querySelectorAll('.dp-toast').length, Boolean(document.querySelector('.dp-toasts')), told.slice().sort()];
    }"""
    page = part_page(browser, "<main><p>Sample page</p></main>", start=True)
    page.evaluate(set_up)
    page.evaluate("() => { say('One'); say('Two'); say('Three'); }")
    page.wait_for_timeout(300)
    page.evaluate("() => { for (const toast of document.querySelectorAll('.dp-toasts .dp-toast')) dp.hide(toast); }")
    page.wait_for_timeout(700)
    found = page.evaluate("now()")
    check("toast cleared: the docs' line closes every message, and each call hears once", [found[0], found[2]] == [0, ["One code", "Three code", "Two code"]], found)
    page.context.close()

    take = "const region = document.querySelector('.dp-toasts'); if (region && watching) { region.remove(); taken++; }"
    for when, watch in (("at once", f"new MutationObserver(() => {{ {take} }}).observe(document.documentElement, {{ childList: true, subtree: true }})"),
                        ("a moment later", f"setInterval(() => {{ {take} }}, 50)"),
                        ("before each frame", f"(function look() {{ {take} requestAnimationFrame(look); }})()")):
        page = part_page(browser, "<main><p>Sample page</p></main>", start=True)
        warned = []
        page.on("console", lambda message: warned.append(message.text) if message.type == "warning" else None)
        page.evaluate(set_up)
        page.evaluate(f"() => {{ window.watching = true; {watch}; say('One'); say('Two'); }}")
        page.wait_for_timeout(1500)
        taken = page.evaluate("taken")
        page.wait_for_timeout(800)
        found = [page.evaluate("taken") == taken <= 6, page.evaluate("now()"), len(warned)]
        check(f"toast cleared: a page that takes the region away {when} wins after a few tries, and each call hears once",
              found == [True, [0, False, ["One code", "Two code"]], 1], (taken, found, warned[:2]))
        page.evaluate("() => { window.watching = false; say('Later'); }")
        page.wait_for_timeout(400)
        found = page.evaluate("now()")
        check(f"toast cleared: after that, a new message shows on its own ({when})", found == [1, True, ["One code", "Two code"]], found)
        page.context.close()


def dismiss_close(browser):
    """dp:close: what a hidden element says, and the chip page's sample on an empty page"""
    page = part_page(browser, """<main id="box"><h2>Sample cart</h2><ul id="row" class="dp-chips">
        <li class="dp-chip">Oat <button type="button" class="dp-close dp-close--small" data-dp-dismiss="" aria-label="Remove Oat" hidden></button></li></ul>
        <div class="dp-alert" id="note"><p>Sample note</p></div><div id="pop" popover>Sample</div>
        <dialog id="ask"><p>Sample question</p></dialog></main>""", start=True)
    page.evaluate("""() => {
        window.heard = [];
        document.addEventListener('dp:close', ({ target, detail }) => heard.push([target.id || target.className, detail.reason, target.hidden,
            target.hasAttribute('data-dp-leaving'), document.activeElement.textContent.trim()]));
    }""")
    page.get_by_role("button", name="Remove Oat").press("Enter")
    page.wait_for_timeout(700)
    page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        const note = document.querySelector('#note'), pop = document.querySelector('#pop'), ask = document.querySelector('#ask');
        await Promise.all([dp.hide(note), dp.hide(note)]);
        await dp.hide(note);
        pop.showPopover();
        await dp.hide(pop);
        ask.showModal();
        await dp.hide(ask);
        await dp.hide(dp.toast('Sample'));
    }""")
    found = page.evaluate("heard")
    check("close event: a chip and an alert say so once, hidden and with focus moved on; dialogs, popovers and toasts don't",
          [one[:4] for one in found] == [["dp-chip", "close", True, False], ["note", "code", True, False]] and found[0][4] == "Sample cart", found)
    page.context.close()

    for motion in ("no-preference", "reduce"):
        page = open_sample(browser, "chip.html", "chip-close", reduced_motion=motion)
        page.wait_for_timeout(300)
        page.evaluate("""() => {
            window.written = [];
            new MutationObserver(() => {
                const text = document.querySelector('#dp-status').textContent;
                if (text && text !== written.at(-1)) written.push(text);
            }).observe(document.querySelector('#dp-status'), { childList: true, characterData: true, subtree: true });
        }""")
        for name in ("Oat cookie", "Sample roll"):
            page.get_by_role("button", name=f"Remove {name}").press("Enter")
            page.wait_for_timeout(600)
        found = [page.locator(".dp-state-title").is_visible(), page.evaluate("document.activeElement.textContent.trim()"), page.evaluate("written")]
        check(f"close event: the chip page's sample shows the empty cart, says it in one message, and focus is on its heading ({motion})",
              found == [True, "Your cart", ["Oat cookie removed.", "Sample roll removed. Your cart is empty."]] and not page.problems, (found, page.problems[:2]))
        found = page.locator(".dp-toast").count()
        check(f"close event: nothing stays on screen that could be out of date ({motion})", found == 0, found)
        page.context.close()

    page = open_sample(browser, "alert.html", "alert-close")
    page.get_by_role("button", name="Dismiss").click()
    page.wait_for_timeout(600)
    page.reload()
    page.wait_for_timeout(300)
    found = [page.locator("#hours-notice").is_visible(), page.evaluate("localStorage.getItem('hours-notice')")]
    check("close event: the alert page's sample stays closed after a new page", found == [False, "seen"] and not page.problems, (found, page.problems[:2]))
    source = (ROOT / "docs" / "alert.html").read_text(encoding="utf-8")
    check("close event: the alert page's sample is hidden until the script has looked, so a closed one never flashes",
          'id="hours-notice" hidden&gt;' in source, "")
    page.context.close()


def dialog_answers(browser):
    """The dialog page's sample on an empty page: the answer is the pressed button's value, and never a stale one"""
    page = open_sample(browser, "dialog.html", "dialog-answer", reduced_motion="no-preference")
    opener = page.get_by_role("button", name="Delete order 1042")

    def answer(leave):
        opener.click()
        page.wait_for_timeout(400)
        leave()
        page.wait_for_timeout(600)
        return page.evaluate("[document.querySelector('#ask').open, document.querySelector('#ask').returnValue, document.querySelector('#result').textContent]")

    press = lambda name: lambda: page.get_by_role("button", name=name, exact=True).press("Enter")
    escape = lambda: page.keyboard.press("Escape")
    found = [answer(press("Delete")), answer(escape), answer(press("Keep")), answer(press("Delete")), answer(escape)]
    check("dialog: the pressed button's value is the answer, and Escape after Delete gives an empty one",
          found == [[False, "delete", "Order 1042 deleted."], [False, "", "Order 1042 kept."], [False, "keep", "Order 1042 kept."],
                    [False, "delete", "Order 1042 deleted."], [False, "", "Order 1042 kept."]] and not page.problems, (found, page.problems[:2]))
    page.evaluate("document.querySelector('#ask').addEventListener('cancel', (event) => event.preventDefault())")
    page.evaluate("document.querySelector('#ask').addEventListener('close', () => { window.closes = (window.closes || 0) + 1 })")
    opener.click()
    page.evaluate("document.querySelector('#ask').returnValue = 'draft'")
    escape()
    page.wait_for_timeout(300)
    found = page.evaluate("[document.querySelector('#ask').open, document.querySelector('#ask').returnValue]")
    check("dialog: one kept open in cancel keeps its answer too", found == [True, "draft"], found)
    press("Delete")()
    page.wait_for_timeout(600)
    found = page.evaluate("[document.activeElement.textContent, window.closes]")
    check("dialog: after an answer, focus is back on the opener and close came once", found == ["Delete order 1042", 1], found)
    page.context.close()


def dialog_second_press(browser):
    """A dialog already leaving with an answer keeps it, whatever is pressed next"""
    page = part_page(browser, """<main><button type="button" data-dp-dialog="ask">Delete order</button>
        <dialog id="ask" class="dp-dialog" closedby="any" aria-label="Delete sample order">
        <button type="button" class="dp-button" data-dp-dialog="ask" value="delete">Delete</button></dialog></main>""", start=True)
    page.emulate_media(reduced_motion="no-preference")  # the answer is at risk while the dialog leaves
    page.wait_for_timeout(300)
    page.evaluate("document.querySelector('#ask').addEventListener('close', (event) => (window.said = event.target.returnValue))")

    def answer(press):
        page.evaluate("window.said = undefined")
        page.get_by_role("button", name="Delete order").click()
        page.wait_for_timeout(400)
        box = page.get_by_role("button", name="Delete", exact=True).bounding_box()
        press(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.wait_for_timeout(700)
        return page.evaluate("[document.querySelector('#ask').open, window.said]")

    def then_escape(x, y):
        page.mouse.click(x, y)
        page.keyboard.press("Escape")

    def then_outside(x, y):
        page.mouse.click(x, y)
        page.wait_for_timeout(30)
        page.mouse.click(1200, 700)

    found = [answer(page.mouse.dblclick), answer(then_escape), answer(then_outside)]
    check("dialog: a double click, Escape or a click outside right after the answer leaves the answer",
          found == [[False, "delete"]] * 3 and not page.problems, (found, page.problems[:2]))
    page.context.close()


def region_states(browser):
    """dp:state from a loading region: the sample on an empty page, and a retry that keeps the keyboard"""
    page = open_sample(browser, "loading.html", "loading-state")
    found = [page.get_by_role("heading", name="12 orders").is_visible(), page.locator("#orders li").count()]
    check("state event: the loading page's sample names the count above the list", found == [True, 12] and not page.problems, (found, page.problems[:2]))
    found = page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        const orders = document.querySelector('#orders'), title = document.querySelector('#title');
        await dp.fill(orders, { source: async () => ['Sample'], render: () => null });
        const one = title.textContent;
        dp.showState(orders, 'loading');
        dp.showState(orders, 'ready');
        return [one, title.textContent];
    }""")
    check("state event: the loading page's sample says 1 order, and only Orders without a count", found == ["1 order", "Orders"], found)
    page.context.close()

    page = part_page(browser, """<main id="box"><section data-dp-region id="orders"><div data-dp-content></div>
        <div class="dp-state" data-dp-when="error" hidden><button type="button" class="dp-button" data-dp-retry>Try again</button></div></section></main>""",
        expect_errors=True)
    page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        const orders = document.querySelector('#orders');
        window.heard = [];
        let tries = 0;
        document.addEventListener('dp:state', ({ target, detail }) => heard.push([target.id, detail.state, detail.count ?? null, detail.error?.message ?? null,
            target.dataset.dpRegion, target.querySelector('[data-dp-content]').textContent, document.activeElement.textContent.trim()]));
        await dp.fill(orders, { source: async () => { if (!tries++) throw new Error('Sample failure'); return ['Sample'] } });
    }""")
    page.get_by_role("button", name="Try again").press("Enter")
    page.wait_for_timeout(300)
    found = page.evaluate("heard")
    check("state event: each state once it shows, with count and error, also after Try again",
          [one[:5] for one in found] == [["orders", "loading", None, None, "loading"], ["orders", "error", None, "Sample failure", "error"],
                                          ["orders", "loading", None, None, "loading"], ["orders", "ready", 1, None, "ready"]] and found[-1][5] == "Sample", found)
    page.context.close()


def toast_id(ready, browser):
    """One message that changes: focus, no second entrance, what is read out, a pointer on it, and the docs sample"""
    page = ready(reduced_motion="no-preference", before=lambda page: page.clock.install())
    page.evaluate("""() => {
        window.item = dp.toast('Sample order removed', { id: 'removed', action: { label: 'Undo', onClick() {} } });
    }""")
    page.clock.run_for(1000)
    page.wait_for_timeout(500)
    page.locator(".dp-toasts .dp-toast-action").focus()
    found = page.evaluate("""() => {
        const button = document.activeElement;
        const same = dp.toast('Two sample orders removed', { id: 'removed', tone: 'ok', action: { label: 'Undo both', onClick() {} } });
        return [same === item, document.activeElement === button, button.textContent, document.querySelectorAll('.dp-toasts .dp-toast').length,
                item.getAnimations({ subtree: true }).filter((one) => ['opacity', 'translate'].includes(one.transitionProperty)).length,
                getComputedStyle(item).opacity];
    }""")
    check("toast id: the message changes in its place, focus stays on its button, and it doesn't enter again",
          found == [True, True, "Undo both", 1, 0, "1"], found)
    found = page.evaluate("""() => {
        dp.toast('Sample order put back', { id: 'removed' });
        return [document.activeElement === item.querySelector('.dp-close'), item.querySelector('.dp-toast-action'), item.getAttribute('class')];
    }""")
    check("toast id: with no button in the new call, focus goes to the close button", found == [True, None, "dp-toast"], found)
    page.evaluate("document.activeElement.blur()")
    page.locator(".dp-toasts .dp-toast-text").hover()
    page.evaluate("dp.toast('Saved', { id: 'removed', timed: 2000 })")
    page.clock.run_for(5000)
    stayed = page.locator(".dp-toasts .dp-toast").count()
    page.mouse.move(900, 100)
    page.clock.run_for(2100)
    page.wait_for_timeout(600)
    found = [stayed, page.locator(".dp-toasts .dp-toast").count()]
    check("toast id: its time stays stopped while the pointer is on it, and runs once it leaves", found == [1, 0], found)
    page.context.close()

    page = ready(before=lambda page: page.clock.install(time=0))
    page.clock.pause_at(60_000)  # only run_for() moves it, so the ten seconds are ten seconds
    page.evaluate("""() => {
        dp.announce('ready');
        window.written = [];
        const line = document.querySelector('#dp-status');
        new MutationObserver(() => line.textContent && written.push(line.textContent)).observe(line, { childList: true, characterData: true, subtree: true });
    }""")
    page.clock.run_for(200)
    page.evaluate("written.length = 0")
    for file in range(1, 100):
        page.evaluate("(file) => { dp.toast(`Uploading ${file} of 100`, { id: 'upload' }) }", file)
        page.clock.run_for(100)
    page.evaluate("dp.toast('Uploaded', { id: 'upload', tone: 'ok' })")
    page.clock.run_for(20000)
    found = page.evaluate("written")
    check("toast id: 100 calls in 10 seconds are read three times at most, and the last words are read",
          2 <= len(found) <= 3 and found[0] == "Uploading 1 of 100" and found[-1] == "Done: Uploaded", found)
    page.context.close()

    page = open_sample(browser, "toast.html", "toast-id", reduced_motion="no-preference")
    page.get_by_role("button", name="Upload 3 sample files").click()
    page.wait_for_selector(".dp-toasts .dp-toast--ok", timeout=8000)
    found = [page.locator(".dp-toasts .dp-toast").count(), page.locator(".dp-toasts .dp-toast-text").text_content()]
    check("toast id: the docs sample ends with one message that says Uploaded", found == [1, "Done: Uploaded"] and not page.problems, (found, page.problems[:2]))
    page.context.close()


def toast(browser):
    """Toasts: the region and its names, narrow and right-to-left screens, keyboard, modal dialogs, motion, time and colors"""
    load = "async () => { window.dp = await import('/dist/js/depth-ui.js') }"

    def ready(width=1280, height=800, **options):
        options.setdefault("saved", {"version": "basic"})
        options.setdefault("reduced_motion", "reduce")
        page = open_page(browser, "docs/toast.html", width, height, **options)
        page.wait_for_timeout(300)
        page.evaluate(load)
        return page

    boxes = """() => [...document.querySelectorAll('.dp-toasts .dp-toast')].map((item) => {
        const r = item.getBoundingClientRect(), text = item.querySelector('.dp-toast-text').getBoundingClientRect();
        const x = item.querySelector('.dp-close').getBoundingClientRect();
        return { left: r.left, right: r.right, bottom: r.bottom, text: text.width, x: [x.width, x.height, x.left, x.right],
                 inside: item.scrollWidth <= item.clientWidth };
    })"""
    fill = """() => {
        dp.toast('Your sample booking is saved.', { tone: 'ok' });
        dp.toast('Averyveryveryverylongunbrokensampleword'.repeat(3), { tone: 'danger', action: { label: 'Try again', onClick() {} } });
    }"""

    page = ready()
    page.evaluate(fill)
    page.wait_for_timeout(300)
    found = page.evaluate("""() => {
        const region = document.querySelector('.dp-toasts');
        return [region.matches(':popover-open'), region.getAttribute('role'), region.getAttribute('aria-label'),
                region.querySelectorAll('[aria-live], [role=status], [role=alert]').length,
                [...region.querySelectorAll('.dp-close')].map((x) => x.getAttribute('aria-label')),
                document.querySelector('#dp-status').textContent];
    }""")
    check("toast: an open, named region with named close buttons and no live region of its own", found[:5] == [True, "region", "Messages", 0, ["Close", "Close"]], found)
    check("toast: the status line reads both messages", found[5].startswith("Done: Your sample booking is saved.") and "Error: Avery" in found[5], found[5][:80])
    violations = Axe().run(page).response["violations"]
    check("toast: axe with toasts open", not violations, [v["id"] for v in violations])
    check("toast: no errors", not page.problems, page.problems[:2])
    page.context.close()

    for width, height, direction, text in ((1280, 800, "ltr", ""), (1280, 800, "rtl", ""), (320, 700, "ltr", ""), (320, 700, "ltr", "150"), (320, 700, "rtl", "150")):
        name = f"toast: {width}px {direction} {text}"
        page = ready(width, height, saved={"version": "basic", "text": text})
        page.evaluate("(d) => { document.documentElement.dir = d }", direction)
        page.evaluate(fill)
        page.wait_for_timeout(300)
        found = page.evaluate(boxes)
        check(f"{name}: inside the screen, nothing cut off", all(t["left"] >= 0 and t["right"] <= width and t["bottom"] <= height and t["inside"] for t in found), found)
        check(f"{name}: the message has room and the x is 44px", all(t["text"] >= min(150, width / 2) and min(t["x"][:2]) >= 43.9 for t in found), found)
        start = all(t["left"] < width - t["right"] + 1 for t in found) if direction == "ltr" else all(width - t["right"] < t["left"] + 1 for t in found)
        check(f"{name}: sits at the start side", start or width < 500, found)
        ends = all((t["x"][2] > (t["left"] + t["right"]) / 2) if direction == "ltr" else (t["x"][3] < (t["left"] + t["right"]) / 2) for t in found)
        check(f"{name}: the x is at the end", ends, found)
        over = page.evaluate("""() => {
            const button = document.querySelector('.dp-panel-button');
            if (!button || !button.getClientRects().length) return false;
            const b = button.getBoundingClientRect();
            return [...document.querySelectorAll('.dp-toasts .dp-toast')].some((t) => { const r = t.getBoundingClientRect(); return r.left < b.right && r.right > b.left && r.top < b.bottom && r.bottom > b.top });
        }""")
        check(f"{name}: clear of the panel button", not over)
        page.context.close()

    page = ready(height=400)
    page.evaluate("() => { for (let i = 1; i <= 12; i++) dp.toast('Sample message ' + i) }")
    found = page.evaluate("""() => { const r = document.querySelector('.dp-toasts'), box = r.getBoundingClientRect(), last = r.lastElementChild.getBoundingClientRect();
        return [box.top >= 0 && box.bottom <= innerHeight, r.scrollHeight > r.clientHeight, last.bottom <= box.bottom + 1] }""")
    check("toast: many at once scroll inside the screen, the newest in view", found == [True, True, True], found)
    page.context.close()

    page = ready()
    page.get_by_role("button", name="Remove sample oat cookie").focus()
    page.keyboard.press("Enter")
    page.evaluate("() => dp.toast('Second sample message')")
    for _ in range(80):
        page.keyboard.press("Tab")
        # the last place outside the messages is where the visitor was
        page.evaluate("document.activeElement.closest('.dp-toasts') || (window.was = document.activeElement)")
        if page.evaluate("document.activeElement.matches('.dp-toast-action')"):
            break
    ring = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    check("toast: Tab reaches the action, with a focus ring", ring == "solid", ring)
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    page.wait_for_timeout(100)
    check("toast: closing gives focus back to where it was, also with another message showing",
          page.evaluate("document.activeElement === window.was"), page.evaluate("document.activeElement.outerHTML"))
    for _ in range(80):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.matches('.dp-toasts .dp-close')"):
            break
    page.keyboard.press("Space")
    page.wait_for_timeout(100)
    found = page.evaluate("[document.querySelectorAll('.dp-toasts .dp-toast').length, document.activeElement.tagName, document.querySelector('.dp-toasts').matches(':popover-open')]")
    check("toast: after the last one, focus is not lost on <body>", found[0] == 0 and found[1] != "BODY", found)
    page.context.close()

    page = ready()
    page.evaluate("""() => {
        dp.toast('Before the dialog');
        const dialog = document.body.appendChild(document.createElement('dialog'));
        dialog.innerHTML = '<p>Sample dialog</p><button type="button">OK</button>';
        dialog.showModal();
    }""")
    page.wait_for_timeout(200)
    page.evaluate("() => dp.toast('Inside the dialog')")
    found = page.evaluate("""() => [document.querySelector('.dp-toasts').closest('dialog') !== null,
        [...document.querySelectorAll('.dp-toasts .dp-close')].map((x) => { const r = x.getBoundingClientRect(); return document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === x })]""")
    check("toast: under a modal dialog both toasts are on top and can be pressed", found == [True, [True, True]], found)
    page.locator(".dp-toasts .dp-close").first.click()
    check("toast: closing one keeps the dialog open", page.evaluate("document.querySelector('dialog').open && document.querySelectorAll('.dp-toasts .dp-toast').length === 1"))
    page.evaluate("document.querySelector('dialog').close()")
    page.wait_for_timeout(200)
    found = page.evaluate("[document.querySelector('.dp-toasts').parentNode === document.body, document.querySelector('.dp-toasts .dp-toast').getClientRects().length]")
    check("toast: the toast stays on screen after the dialog closes", found == [True, 1], found)
    page.context.close()

    for reduced, saved_motion, moves in (("no-preference", "", True), ("reduce", "", False), ("no-preference", "off", False)):
        name = f"toast: motion {reduced} {saved_motion}"
        page = ready(reduced_motion=reduced, saved={"version": "basic", "motion": saved_motion})
        found = page.evaluate("""async () => {
            const item = dp.toast('Sample');
            await new Promise(requestAnimationFrame);
            const entering = item.getAnimations().map((a) => a.transitionProperty).sort();
            const gone = dp.hide(item);   // closed while still entering
            const leaving = item.getAnimations().length;
            await gone;
            item.remove();
            const next = dp.toast('Sample');
            await dp.settled(next);
            next.querySelector('.dp-close').click();
            const started = performance.now();
            while (next.isConnected && performance.now() - started < 2000) await new Promise(requestAnimationFrame);
            return [entering, leaving > 0, next.isConnected, item.hidden];
        }""")
        wanted = [["opacity", "translate"] if moves else [], moves, False, True]
        check(f"{name}: enters, leaves and can be closed while entering", found == wanted, found)
        page.context.close()

    page = ready(before=lambda page: page.clock.install())
    page.evaluate("() => { dp.toast('Timed sample', { timed: true }); dp.toast('Sample that stays') }")
    page.locator(".dp-toasts .dp-toast").first.hover()
    page.clock.run_for(60000)
    held = page.locator(".dp-toasts .dp-toast").count()
    page.mouse.move(1270, 10)
    page.clock.run_for(60000)
    left = page.locator(".dp-toasts .dp-toast-text").all_inner_texts()
    check("toast: a timed one waits under the pointer, then closes; the other stays", held == 2 and left == ["Sample that stays"], (held, left))
    page.context.close()

    page = ready(before=lambda page: page.clock.install())
    page.evaluate("""async () => {
        window.moved = dp.toast('Sample the page moves', { timed: true });
        await 0;
        const box = document.body.appendChild(document.createElement('div'));
        box.append(window.moved);
    }""")
    page.clock.run_for(60000)
    check("toast: a timed one that the page moves still closes", page.evaluate("window.moved.hidden || !window.moved.isConnected"))
    page.evaluate("""() => {
        window.kept = dp.toast('Sample kept', { timed: true });
        document.documentElement.setAttribute('data-dp-toasts', 'stay');
    }""")
    page.clock.run_for(60000)
    check("toast: stay written by hand keeps one that was counting down", page.evaluate("window.kept.isConnected && !window.kept.hidden"))
    page.context.close()

    # The Messages choice in the panel: saved, applied before the first toast, and kept to
    page = ready()
    page.locator(".dp-panel-button").click()
    chosen = lambda: page.evaluate("[...document.querySelectorAll('input[name=dp-toasts]')].map((i) => i.checked)")
    check("toast: neither choice is made until someone makes it", chosen() == [False, False]
          and page.evaluate("!document.documentElement.hasAttribute('data-dp-toasts')"), chosen())
    page.get_by_role("radio", name="Close by themselves").check(force=True)
    page.reload()
    page.wait_for_timeout(300)
    page.evaluate(load)
    found = page.evaluate("[document.documentElement.getAttribute('data-dp-toasts'), dp.settings.get('toasts')]")
    check("toast: the choice is saved and on the page after a reload", found == ["timed", "timed"] and chosen() == [False, True], (found, chosen()))
    page.context.close()

    for choice, gone in (("timed", True), ("stay", False), ("", False)):
        page = ready(saved={"version": "basic", "toasts": choice} if choice else {"version": "basic"}, before=lambda page: page.clock.install())
        page.evaluate("""() => {
            dp.toast('Plain sample');
            dp.toast('Failed sample', { tone: 'danger' });
            dp.toast('Removed sample', { action: { label: 'Undo', onClick() {} } });
        }""")
        page.clock.run_for(60000)
        left = page.locator(".dp-toasts .dp-toast-text").all_inner_texts()
        expected = 2 if gone else 3
        check(f"toast: chosen {choice or 'nothing'}: {expected} of 3 are left, errors and actions among them", len(left) == expected and "Plain sample" not in left[:1] if gone else len(left) == 3, left)
        if gone:
            said = page.locator("#dp-status").text_content()
            check("toast: the text of a closed message can still be read", "Plain sample" in said, said)
        page.context.close()

    page = ready(saved={"version": "basic", "toasts": "stay"}, before=lambda page: page.clock.install())
    page.evaluate("() => dp.toast('Asked for time', { timed: true })")
    page.clock.run_for(60000)
    check("toast: a choice of stay beats timed: true", page.locator(".dp-toasts .dp-toast").count() == 1)
    page.context.close()

    page = ready(before=lambda page: page.clock.install())
    page.evaluate("() => { dp.toast('Counting down', { timed: true }); dp.settings.set({ toasts: 'stay' }) }")
    page.clock.run_for(60000)
    check("toast: choosing stay keeps one that was counting down", page.locator(".dp-toasts .dp-toast").count() == 1)
    page.context.close()

    page = ready(before=lambda page: page.clock.install())
    page.evaluate("() => { window.taken = dp.toast('Taken away', { timed: 2000 }); taken.remove(); }")
    page.clock.run_for(5000)
    check("toast: one your own code takes away stops counting", not page.evaluate("taken.hasAttribute('hidden') || taken.hasAttribute('data-dp-leaving')"))
    page.context.close()

    # A time of your own: on the message, the default, from setToastTime(), too long for the browser's timer, and wrong
    everything = ["Plain", "Eight seconds", "Site time", "Too long", "Wrong time"]
    lasting = ["Plain", "Too long", "Wrong time"]
    for attribute, early, late in (("", lasting, lasting), ("timed", lasting, ["Too long", "Wrong time"]), ("stay", everything, everything)):
        page = ready(before=lambda page: page.clock.install())
        page.evaluate("""(choice) => {
            if (choice) document.documentElement.setAttribute('data-dp-toasts', choice);
            dp.toast('Plain');
            dp.toast('Eight seconds', { timed: 8000 });
            dp.setToastTime(() => 20000);
            dp.toast('Site time', { timed: true });
            dp.toast('Too long', { timed: 2147483648 });
            dp.toast('Wrong time', { timed: '8000' });
        }""", attribute)
        texts = page.locator(".dp-toasts .dp-toast-text")
        page.clock.run_for(25000)
        found = [texts.all_inner_texts()]
        page.clock.run_for(10000)
        found.append(texts.all_inner_texts())
        check(f"toast: times of your own, data-dp-toasts {attribute or 'not set'}", found == [early, late] and not page.problems, (found, page.problems[:2]))
        page.context.close()

    page = ready(before=lambda page: page.clock.install(), whole=True)
    example = page.locator('[data-doc-example="toast-time"]')
    left = page.locator(".dp-toasts .dp-toast")

    def show_for(choice):
        example.get_by_label("Time it stays").select_option(label=choice)
        example.get_by_role("button", name="Show a message").click()
        page.mouse.move(1270, 10)

    show_for("3 seconds")
    page.clock.run_for(2000)
    found = [left.count()]
    page.clock.run_for(2000)
    found.append(left.count())
    show_for("8 seconds")
    page.clock.run_for(7000)
    found.append(left.count())
    page.clock.run_for(2000)
    found.append(left.count())
    show_for("Default, 30 seconds")
    page.clock.run_for(28000)
    found.append(left.count())
    page.clock.run_for(3000)
    found.append(left.count())
    show_for("Until it is closed")
    page.clock.run_for(60000)
    found.append(left.count())
    check("toast: the docs example really uses the chosen time", found == [1, 0, 1, 0, 1, 0, 1] and not page.problems, (found, page.problems[:2]))
    page.context.close()

    page = ready()
    example = page.locator('[data-doc-example="toast-main"]')
    for choice in ("Error", "Hidden"):
        example.locator(".doc-states label", has_text=choice).click()
    code = example.locator("[data-doc-code]").inner_text()
    check("toast: the playground changes the example and its code", "dp-toast--danger" in code and "dp-toast-action" in code and "hidden" in code
          and example.locator(".dp-toast--danger").count() == 1 and not example.locator(".dp-toast-action").is_visible(), code[:300])
    page.context.close()

    page = ready()
    found = page.evaluate("""async () => {
        const region = () => document.querySelector('.dp-toasts').matches(':popover-open');
        const next = () => new Promise(requestAnimationFrame);
        await dp.hide(dp.toast('Hidden by its owner'));
        await next();
        const afterHide = [region(), document.querySelectorAll('.dp-toasts .dp-toast').length];
        const item = dp.toast('Removed by its owner');
        item.remove();
        await next();
        return [...afterHide, region()];
    }""")
    check("toast: the region closes when its last toast is hidden or removed by your own code", found == [False, 0, False], found)
    page.context.close()

    page = ready(forced_colors="active")
    page.evaluate(fill)
    found = page.evaluate("""() => [...document.querySelectorAll('.dp-toasts .dp-toast')].map((t) => {
        const icon = getComputedStyle(t.querySelector('.dp-toast-icon'));
        const mark = getComputedStyle(t.querySelector('.dp-toast-icon'), '::before');
        return [getComputedStyle(t).borderTopStyle, icon.display, icon.borderTopStyle, Math.max(...['Top', 'Right', 'Left'].map((side) => parseFloat(mark['border' + side + 'Width'])))];
    })""")
    check("toast: in forced colors the edge, the ring and the mark are drawn", len(found) == 2 and all(f[:3] == ["solid", "block", "solid"] and f[3] >= 1 for f in found), found)
    page.context.close()

    page = open_page(browser, "docs/toast.html", java_script_enabled=False)
    check("toast: the hand-written examples show without scripts", page.locator("[data-doc-preview] .dp-toast").first.is_visible())
    page.context.close()

    # A message too tall for the corner opens at its first words; short ones keep showing the newest
    for width, height in ((1280, 800), (320, 568)):
        page = ready(width, height)
        found = page.evaluate("""async () => {
            const shown = (item) => {
                const region = document.querySelector('.dp-toasts').getBoundingClientRect();
                const box = item.getBoundingClientRect(), x = item.querySelector('.dp-close').getBoundingClientRect();
                return [box.top >= region.top - 1, x.top >= region.top - 1 && x.bottom <= region.bottom + 1, box.bottom <= region.bottom + 1];
            };
            dp.toast('A first short message');
            const long = dp.toast('A sample word. '.repeat(270));
            const first = shown(long);
            let newest;
            for (let i = 0; i < 12; i++) newest = dp.toast(`Short message ${i}`);
            return [first, shown(newest)];
        }""")
        check(f"toast: a very long message opens at its first words, with its close button: {width}px", found[0][:2] == [True, True], found)
        check(f"toast: after several short ones the newest is in view: {width}px", found[1] == [True, True, True], found)
        page.context.close()

    toast_reasons(ready, browser)
    toast_id(ready, browser)

    folder = SHOTS / "toast"
    folder.mkdir(parents=True, exist_ok=True)
    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = ready(saved={"version": version, "theme": theme}, color_scheme=look)
                page.evaluate(fill)
                page.wait_for_timeout(300)
                page.screenshot(path=str(folder / f"{version}-{theme}-{look}.png"))
                page.context.close()


def dialog(browser):
    """The dialog: its name, where focus starts and returns, closing, the versions, dismiss, narrow, right-to-left and forced colors"""
    opener = "[data-doc-preview] [data-dp-dialog={0}].dp-button:not(dialog *)"
    state = """() => {
        const d = document.querySelector('dialog[open]');
        const at = document.activeElement;
        if (!d) return { open: false, focus: at.getAttribute('data-dp-dialog'), scroll: getComputedStyle(document.documentElement).overflow };
        const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom, r.width, r.height]; };
        const body = d.querySelector('.dp-dialog-body');
        // The room the top layer has: the window, less any gutter kept for a scrollbar
        const room = document.body.appendChild(document.createElement('i'));
        room.style.cssText = 'position: fixed; inset: 0; pointer-events: none';
        const view = [room.getBoundingClientRect().width, innerHeight];
        room.remove();
        return { open: true, modal: d.matches(':modal'), inside: d.contains(at), tag: at.localName,
                 name: at.getAttribute('aria-label') || at.textContent.trim(), scroll: getComputedStyle(document.documentElement).overflow,
                 box: box(d), view, head: box(d.querySelector('.dp-dialog-head')),
                 foot: d.querySelector('.dp-dialog-foot') && box(d.querySelector('.dp-dialog-foot')),
                 scrolls: body.scrollHeight > body.clientHeight, over: d.scrollWidth - d.clientWidth };
    }"""

    def show(page, name):
        page.locator(opener.format(name)).click()
        page.wait_for_timeout(350)
        return page.evaluate(state)

    def is_inside_window(found):
        left, top, right, bottom = found["box"][:4]
        return left >= -0.5 and top >= -0.5 and right <= found["view"][0] + 0.5 and bottom <= found["view"][1] + 0.5

    page = open_page(browser, "docs/dialog.html", saved={"version": "basic"}, reduced_motion="reduce")
    page.wait_for_timeout(400)
    names = page.evaluate("""[...document.querySelectorAll('dialog.dp-dialog')].map((d) =>
        document.getElementById(d.getAttribute('aria-labelledby'))?.textContent.trim())""")
    check("dialog: every dialog is named by its title", len(names) == 4 and all(names), names)
    for name, starts in (("cancel-order", "Keep order"), ("booking", "Book a sample table"), ("filters", "Close"), ("hours", "Close")):
        found = show(page, name)
        check(f"dialog {name}: opens as a modal with focus on {starts}", found["open"] and found["modal"] and found["inside"] and found["name"] == starts, found)
        check(f"dialog {name}: the page behind doesn't scroll", found["scroll"] == "hidden", found["scroll"])
        check(f"dialog {name}: the backdrop reaches the whole window", abs(found["view"][0] - page.evaluate("innerWidth")) < 1, found["view"])
        check(f"dialog {name}: fits the window", is_inside_window(found) and found["over"] <= 0, found)
        stayed = []
        for _ in range(8):
            page.keyboard.press("Tab")
            stayed.append(page.evaluate("document.activeElement === document.body || !!document.activeElement.closest('dialog[open]')"))
        check(f"dialog {name}: Tab never reaches the page behind", all(stayed), stayed)
        found = Axe().run(page).response["violations"]
        check(f"axe: dialog {name} open", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
        page.keyboard.press("Escape")
        page.wait_for_timeout(100)
        found = page.evaluate(state)
        check(f"dialog {name}: Escape closes it and focus returns to the opener", not found["open"] and found["focus"] == name and found["scroll"] != "hidden", found)
    # Every way of closing gives focus back, by mouse and by keyboard
    for name, button in (("cancel-order", ".dp-close"), ("cancel-order", ".dp-dialog-foot .dp-button--plain"), ("filters", ".dp-dialog-foot .dp-button")):
        for way in ("click", "Enter"):
            show(page, name)
            control = page.locator(f"dialog#{name} {button}")
            control.click() if way == "click" else control.press(way)
            page.wait_for_timeout(100)
            found = page.evaluate(state)
            check(f"dialog {name}: {button} closes it by {way}, focus back on the opener", not found["open"] and found["focus"] == name, found)
    check("dialog: no errors", not page.problems, page.problems[:2])

    # The dismiss button shows once the script runs, and hides what it names
    note = page.locator("#sample-notice")
    x = note.locator("[data-dp-dismiss]")
    check("dismiss: the button that ships hidden is shown", x.is_visible())
    page.evaluate("document.addEventListener('dp:dismiss', (e) => e.preventDefault(), { once: true })")
    x.click()
    page.wait_for_timeout(100)
    check("dismiss: preventDefault keeps the message", note.is_visible())
    x.press("Enter")
    page.wait_for_timeout(100)
    spot = page.evaluate("[document.activeElement.textContent, document.activeElement.previousElementSibling?.id]")
    check("dismiss: hides it and leaves focus where it was, with words", not note.is_visible() and spot == ["Message dismissed", "sample-notice"], spot)
    page.context.close()

    # A button and Escape leave the same way: moving where motion is welcome, at once elsewhere
    for reduced, saved_motion, moves in (("no-preference", "", True), ("reduce", "", False), ("no-preference", "off", False)):
        page = open_page(browser, "docs/dialog.html", saved={"version": "basic", "motion": saved_motion}, reduced_motion=reduced)
        page.wait_for_timeout(400)
        for way in ("button", "Escape"):
            show(page, "cancel-order")
            page.evaluate("""() => {
                const d = document.querySelector('dialog[open]');
                window.movedOut = false;
                new MutationObserver(() => d.hasAttribute('data-dp-leaving') && d.getAnimations().length && (window.movedOut = true))
                    .observe(d, { attributeFilter: ['data-dp-leaving'] });
            }""")
            page.locator("#cancel-order .dp-close").click() if way == "button" else page.keyboard.press("Escape")
            page.wait_for_timeout(500)
            found = page.evaluate("""() => {
                const d = document.getElementById('cancel-order');
                return [window.movedOut, d.open, d.hasAttribute('data-dp-leaving'), d.inert, document.activeElement.getAttribute('data-dp-dialog')];
            }""")
            check(f"dialog: {way} closes with motion {reduced} {saved_motion}, focus back on the opener", found == [moves, False, False, False, "cancel-order"], found)
        page.context.close()

    for width, height, text, direction, what in ((1280, 800, "", "ltr", "wide"), (320, 640, "150", "ltr", "150% text"),
                                                 (320, 640, "150", "rtl", "150% text, right to left"), (640, 300, "", "ltr", "short window")):
        page = open_page(browser, "docs/dialog.html", width, height, saved={"version": "basic", "text": text}, reduced_motion="reduce")
        page.wait_for_timeout(400)
        page.evaluate(f"document.documentElement.dir = '{direction}'")
        for name in ("cancel-order", "booking", "filters", "hours"):
            found = show(page, name)
            label = f"dialog {name}, {what}"
            check(f"{label}: fits the window, nothing cut sideways", is_inside_window(found) and found["over"] <= 0, found)
            if name == "booking" and height > 600:
                page.locator("#booking-note").focus()
                after = page.evaluate(state)
                note = page.locator("#booking-note").bounding_box()
                check(f"{label}: the head and foot stay, and don't cover the focused field",
                      after["head"] == found["head"] and after["foot"] == found["foot"] and note["y"] >= after["head"][3] - 1 and note["y"] < after["foot"][1], (found, after, note))
            if name == "filters":
                edge = found["box"][2] - found["view"][0] if direction == "ltr" else found["box"][0]
                gap = found["view"][0] - found["box"][2] if direction == "rtl" else found["box"][0]
                check(f"{label}: a full-height panel at the end edge", abs(edge) < 1 and gap > 20 and found["box"][5] >= height - 1, found)
            if name == "hours":
                full = found["box"][4] >= found["view"][0] - 1 and found["box"][5] >= height - 1
                check(f"{label}: the whole screen only in a narrow window", full == (width <= 640), found)
            page.keyboard.press("Escape")
            page.wait_for_timeout(80)
        # A 20rem dialog on any screen
        page.evaluate("document.getElementById('cancel-order').style.setProperty('--dp-dialog-width', '20rem')")
        found = show(page, "cancel-order")
        check(f"dialog at 20rem, {what}: nothing cut sideways", is_inside_window(found) and found["over"] <= 0, found)
        page.context.close()

    page = open_page(browser, "docs/dialog.html", forced_colors="active", reduced_motion="reduce")
    page.wait_for_timeout(400)
    show(page, "cancel-order")
    edges = page.evaluate("['.dp-dialog[open]', 'dialog[open] .dp-dialog-head'].map((q) => { const s = getComputedStyle(document.querySelector(q)); return [s.borderBottomStyle, parseFloat(s.borderBottomWidth)] })")
    check("dialog: in forced colors it keeps its border", all(style == "solid" and width >= 1 for style, width in edges), edges)
    page.context.close()

    # Without scripts the buttons close it; they open it where the browser has commands
    page = open_page(browser, "docs/dialog.html", java_script_enabled=False)
    if page.evaluate("'command' in HTMLButtonElement.prototype"):
        page.locator(opener.format("cancel-order")).click()
        check("dialog without scripts: command opens it", page.locator("#cancel-order").is_visible())
        page.locator("#cancel-order .dp-close").click()
        check("dialog without scripts: the form closes it", not page.locator("#cancel-order").is_visible())
    check("dismiss without scripts: no button that does nothing", not page.locator("#sample-notice [data-dp-dismiss]").is_visible())
    page.context.close()

    dialog_answers(browser)
    dialog_second_press(browser)

    out = ROOT / "tests" / "shots" / "dialog"
    out.mkdir(parents=True, exist_ok=True)
    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, "docs/dialog.html", saved={"version": version, "theme": theme}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(400)
                for surface in ("", "dp-card--deep", "dp-card--spark"):
                    page.evaluate("(c) => { const card = document.getElementById('cancel-order').closest('.dp-card'); card.className = `dp-card ${c}` }", surface)
                    show(page, "cancel-order")
                    page.screenshot(path=str(out / f"{version}-{theme}-{look}{surface.replace('dp-card-', '')}.png"))
                    found = Axe().run(page, "dialog[open]").response["violations"]
                    check(f"axe: dialog {version} {theme} {look} {surface}", not found, [v["id"] for v in found])
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(80)
                page.context.close()


def table_keeps_sort(browser):
    """New rows are sorted as the visitor chose, and the row they are in keeps focus and stays chosen"""
    page = open_page(browser, SHOP, reduced_motion="reduce")
    found = page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        document.body.insertAdjacentHTML('afterbegin', `<table class="dp-table" id="sorted"><thead><tr><th scope="col" data-dp-sort>Number</th></tr></thead>
            <tbody></tbody></table>`);
        const table = document.getElementById('sorted'), body = table.tBodies[0];
        const row = (n) => `<tr><td><input type="checkbox" aria-label="Row ${n}" value="${n}"> ${n}</td></tr>`;
        body.innerHTML = [2, 3, 1].map(row).join('');
        dp.refresh(table);
        table.querySelector('.dp-table-sort').click();
        body.insertAdjacentHTML('beforeend', row(0));
        const box = body.querySelector('[value="3"]');
        box.checked = true;
        box.focus();
        let left = 0; // a site may save an answer as focus leaves its field
        box.addEventListener('blur', () => { left += 1; });
        dp.refresh();
        return [[...body.rows].map((one) => one.textContent.trim()), document.activeElement === box, box.checked, left];
    }""")
    check("table: new rows are sorted again, and focus never leaves the chosen row", found == [["0", "1", "2", "3"], True, True, 0], found)
    page.context.close()


def table(browser):
    """Data tables: aligned numbers, width and spacing, sorting, the sticky header, stacking, right to left and no script"""
    page = open_page(browser, "docs/list.html", reduced_motion="reduce")
    page.wait_for_timeout(400)
    plain = page.evaluate("""(() => {
        const t = document.querySelector('[data-doc-example="table"] table');
        const cell = getComputedStyle(t.querySelector('td'));
        return [cell.padding, cell.textAlign, getComputedStyle(t).display, t.offsetWidth === t.parentElement.clientWidth, !!t.querySelector('button')];
    })()""")
    check("table: a table that asks for nothing looks as before", plain == ["12px 16px 12px 0px", "start", "table", True, False], plain)
    page.context.close()

    page = open_page(browser, "docs/table.html", saved={"version": "basic"}, reduced_motion="reduce")
    page.wait_for_timeout(500)
    main = page.locator('[data-doc-example="data-table"] [data-doc-preview] table')
    ends = main.evaluate("""(t) => [...t.rows].map((row) => {
        const cell = row.cells[1];
        const text = document.createRange();
        text.selectNodeContents(cell.querySelector('button') ?? cell);
        return [Math.round(text.getBoundingClientRect().right), getComputedStyle(cell).fontVariantNumeric];
    })""")
    check("table: numbers and their header end on one line, in digits of one width", len({right for right, _ in ends}) == 1 and all(n == "tabular-nums" for _, n in ends), ends)

    column = "(t, i) => [...t.tBodies[0].rows].map((r) => r.cells[i].textContent.replace(/\\s/g, ' '))"
    header = main.get_by_role("button", name="Amount")
    check("table: sortable headers are buttons at least 24px tall", main.locator("thead button").count() == 4 and header.bounding_box()["height"] >= 24)
    for key, direction, expected in (
        ("Enter", "ascending", ["-$320.00", "$840.50", "$2,450.00", "$1,248,300.00"]),
        ("Space", "descending", ["$1,248,300.00", "$2,450.00", "$840.50", "-$320.00"]),
    ):
        header.focus()
        page.keyboard.press(key)
        page.wait_for_timeout(200)
        found = [main.evaluate(column, 1), main.locator("th[aria-sort]").evaluate_all("(h) => h.map((x) => x.getAttribute('aria-sort'))")]
        check(f"table: {key} sorts {direction}, and one header says so", found == [expected, [direction]], found)
        said = page.evaluate("document.getElementById('dp-status').textContent")
        check(f"table: {direction} is read out", said == f"Sorted by Amount, {direction}", said)
        check(f"table: focus stays on the header after {key}", header.evaluate("(b) => b === document.activeElement"))
    main.get_by_role("button", name="Due").click()
    found = main.evaluate(column, 3)
    check("table: a date column sorts by data-dp-value", found == ["Dec 18", "Jan 8", "Jan 12", "Jan 15"], found)
    main.get_by_role("button", name="Customer").click()
    found = main.evaluate("(t) => [t.querySelectorAll('th[aria-sort]').length, t.tBodies[0].rows[0].cells[0].textContent]")
    check("table: a new column takes over the sort", found == [1, "Sample Cooperative of Fieldwork and Partners"], found)
    again = page.evaluate("""async () => {
        const dp = await import('../dist/js/depth-ui.js');
        const part = document.createElement('div');
        part.innerHTML = '<table class="dp-table"><thead><tr><th data-dp-sort><a href="#x">Linked</a></th><th data-dp-sort>Plain</th></tr></thead></table>';
        dp.refresh(part);
        dp.refresh(part);
        return [...part.querySelectorAll('th')].map((th) => [th.querySelectorAll('button').length, th.textContent]);
    }""")
    check("table: refresh adds one button, and none around a header's own link", again == [[0, "Linked"], [1, "Plain"]], again)

    widths = page.evaluate("""(() => {
        const t = document.querySelector('[data-doc-example="fit-table"] [data-doc-preview] table');
        const name = document.createRange();
        const price = document.createRange();
        const row = t.tBodies[0].rows[3];
        name.selectNodeContents(row.cells[0]);
        price.selectNodeContents(row.cells[1]);
        return [t.offsetWidth, t.parentElement.clientWidth, price.getBoundingClientRect().left - name.getBoundingClientRect().right];
    })()""")
    check("table: fit is as wide as its content, with the price close to its name", widths[0] < widths[1] - 100 and widths[2] < 40, widths)
    spacing = main.evaluate("""(t) => ['', 'dp-table--compact-rows', 'dp-table--roomy-rows', 'dp-table--tight-columns', 'dp-table--wide-columns'].map((version) => {
        t.className = `dp-table ${version}`;
        const s = getComputedStyle(t.rows[1].cells[0]);
        return [parseFloat(s.paddingBlockStart), parseFloat(s.paddingInlineEnd)];
    })""")
    check("table: row and column space change apart", spacing == [[12, 16], [4, 16], [24, 16], [12, 8], [12, 36]], spacing)

    fails = page.evaluate("() => {" + COLOR_MATH + """
        const fails = [];
        eachSetting((version, name) => {
            for (const [ink, surface] of [['--dp-ink', '--dp-ground'], ['--dp-muted', '--dp-ground'], ['--dp-ink', '--dp-raised'], ['--dp-muted', '--dp-raised'], ['--dp-on-deep', '--dp-deep']]) {
                const tint = [...token(ink === '--dp-on-deep' ? ink : '--dp-ink').slice(0, 3), 0.1];
                const found = ratio(token(ink), over(tint, token(surface)));
                if (found < 4.5) fails.push(`${name}: ${ink} on a filled row over ${surface} ${found.toFixed(2)}`);
            }
        });
        return fails;
    }""")
    check("table: text passes on a striped or hovered row, every theme, look and version", not fails, fails[:6])

    sticky = page.locator('[data-doc-example="sticky-table"] [data-doc-preview] .dp-table-scroll')
    found = sticky.evaluate("""(box) => {
        box.scrollTop = 200;
        const head = box.querySelector('thead th').getBoundingClientRect();
        return [box.scrollHeight > box.clientHeight, Math.abs(head.top - box.getBoundingClientRect().top), getComputedStyle(box.querySelector('thead th')).backgroundColor];
    }""")
    check("table: the sticky header stays at the top, on a filled cell", found[0] and found[1] <= 1 and found[2] != "rgba(0, 0, 0, 0)", found)
    page.context.close()

    stacked = """() => {
        const t = document.querySelector('[data-doc-example="stack-table"] [data-doc-preview] table');
        const row = t.tBodies[0].rows[0];
        const value = document.createRange();
        value.selectNodeContents(row.cells[2]);
        return {
            display: getComputedStyle(t).display,
            label: getComputedStyle(row.cells[1], '::before').content,
            under: row.cells[1].getBoundingClientRect().top >= row.cells[0].getBoundingClientRect().bottom,
            quiet: t.tHead.rows[0].cells[1].getBoundingClientRect().width <= 1,
            sorts: [...t.tHead.querySelectorAll('button')].filter((b) => b.getBoundingClientRect().height >= 24).length,
            over: t.parentElement.scrollWidth - t.parentElement.clientWidth,
            page: document.documentElement.scrollWidth - innerWidth,
            roles: [t.getAttribute('role'), row.getAttribute('role'), row.cells[0].getAttribute('role'), row.cells[1].getAttribute('role')],
            end: Math.round(row.cells[2].getBoundingClientRect().right - value.getBoundingClientRect().right),
        };
    }"""
    for width, text, direction in ((1280, "", "ltr"), (320, "", "ltr"), (320, "150", "rtl")):
        name = f"table: {width}px {text} {direction}"
        page = open_page(browser, "docs/table.html", width, saved={"version": "basic", "text": text}, reduced_motion="reduce")
        page.wait_for_timeout(500)
        page.evaluate("(d) => (document.documentElement.dir = d)", direction)
        found = page.evaluate(stacked)
        if width == 1280:
            check(f"{name}: a wide box keeps a table", found["display"] == "table" and not found["quiet"] and found["sorts"] == 3, found)
        else:
            check(f"{name}: a narrow box stacks the rows under their headings", found["display"] == "block" and found["under"] and "Role" in found["label"], found)
            check(f"{name}: the sort buttons stay, the other headers are only read", found["sorts"] == 3 and found["quiet"], found)
            check(f"{name}: nothing scrolls sideways", found["over"] <= 0 and found["page"] <= 0, found)
        check(f"{name}: a stacking table names its own roles", found["roles"] == ["table", "row", "rowheader", "cell"], found["roles"])
        if direction == "rtl":
            check(f"{name}: a stacked number starts at the right", abs(found["end"]) <= 1, found["end"])
            signs = page.evaluate("""() => {
                const cell = document.querySelector('[data-doc-example="data-table"] [data-doc-preview] tbody tr:nth-child(3) td');
                const at = (i) => { const r = document.createRange(); r.setStart(cell.firstChild, i); r.setEnd(cell.firstChild, i + 1); return r.getBoundingClientRect().left; };
                return [cell.textContent, at(0), at(1)];
            }""")
            check(f"{name}: a minus stays before its amount", signs[0].startswith("-$") and signs[1] < signs[2], signs)
        page.context.close()

    page = open_page(browser, "docs/table.html", forced_colors="active", reduced_motion="reduce")
    page.wait_for_timeout(500)
    head = page.locator('[data-doc-example="data-table"] [data-doc-preview] th').nth(1)
    arrows = []
    for _ in range(3):
        arrows.append(head.evaluate("(h) => getComputedStyle(h.querySelector('button'), '::after').content"))
        head.locator("button").click()
    check("table: in forced colors the arrow still shows the direction", len(set(arrows)) == 3, arrows)
    page.context.close()

    page = open_page(browser, "docs/table.html", java_script_enabled=False)
    found = page.evaluate("[document.querySelectorAll('.dp-table-sort').length, document.querySelector('th[data-dp-sort]').textContent]")
    check("table: without script the headers are plain text, with no dead buttons", found == [0, "Customer"], found)
    page.context.close()
    table_keeps_sort(browser)


# What each frame shows, from the first one the sidebar is in: its width, and where the content beside it starts
WATCH_SIDEBAR = """window.widths = []; window.moved = []; window.shift = 0;
try { new PerformanceObserver((list) => { for (const entry of list.getEntries()) window.shift += entry.value; }).observe({ type: 'layout-shift', buffered: true }); } catch {}
addEventListener('transitionrun', (event) => { if (event.target.closest?.('.dp-sidebar')) window.moved.push(event.propertyName); }, true);
const look = () => {
    const side = document.querySelector('.dp-sidebar'), card = document.querySelector('.dp-sidebar ~ *');
    const sheet = side && getComputedStyle(side).display === 'flex';
    if (sheet && card) window.widths.push(`${Math.round(side.getBoundingClientRect().width)} ${Math.round(card.getBoundingClientRect().left)}`);
    requestAnimationFrame(look);
};
requestAnimationFrame(look);"""


def sidebar_memory(browser):
    """data-dp-remember: the sample on an empty page, the first paint with and without head.js, and one added later"""
    page = open_sample(browser, "sidebar.html", "sidebar-remember")
    side, button = page.locator(".dp-sidebar"), page.get_by_role("button", name="Sidebar")
    button.press("Enter")
    said = [page.locator("#said").inner_text()]
    kept = page.evaluate("localStorage.getItem('depth-ui-sidebar:main')")
    page.reload()
    page.wait_for_timeout(500)
    found = [said, kept, side.evaluate("(el) => el.hasAttribute('data-dp-collapsed')"), button.get_attribute("aria-expanded"),
             page.locator("#said").inner_text().startswith("Collapse")]
    check("sidebar: the sample keeps the choice over a new page, the button matches, and putting it back says nothing",
          found == [["The sidebar is collapsed."], "collapsed", True, "false", True] and not page.problems, (found, page.problems[:2]))
    button.press("Enter")
    page.reload()
    page.wait_for_timeout(500)
    found = [page.evaluate("localStorage.getItem('depth-ui-sidebar:main')"), button.get_attribute("aria-expanded"), side.bounding_box()["width"] > 150]
    check("sidebar: open is kept too", found == ["open", "true", True], found)
    page.context.close()

    # The sidebar is painted while the rest of the page is still on its way: a script after it answers late
    source = (ROOT / "docs" / "sidebar.html").read_text(encoding="utf-8")
    sample = unescape(re.search(r'data-doc-tested="sidebar-remember"[^>]*><code>(.*?)</code>', source, re.DOTALL)[1])
    sample = sample.replace("./depth-ui/js/", "/dist/js/")
    markup = sample[sample.index("<div"):].replace("</aside>", '</aside>\n    <script src="/slow.js"></script>')

    def visit(head):
        body = ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                f'<title>Sample</title><link rel="icon" href="data:,">{head}<link rel="stylesheet" href="/dist/depth-ui.css"></head><body>{markup}</body></html>')

        def slow(route):
            time.sleep(0.6)
            route.fulfill(body="", content_type="text/javascript")

        def serve(page):
            page.add_init_script("localStorage.setItem('depth-ui-sidebar:main', 'collapsed');" + WATCH_SIDEBAR)
            page.route("**/sample-copy.html", lambda route: route.fulfill(body=body, content_type="text/html; charset=utf-8"))
            page.route("**/slow.js", slow)
            page.route("**/*.woff2", lambda route: route.abort())  # a late font would shift the words by itself

        page = open_page(browser, "sample-copy.html", before=serve)
        page.wait_for_timeout(600)
        found = page.evaluate("[[...new Set(widths)], widths.length, shift, moved, document.querySelector('[data-dp-sidebar-toggle]').getAttribute('aria-expanded')]")
        page.context.close()
        return found

    looks, frames, shift, moved, expanded = visit('<script src="/dist/js/head.js"></script>')
    check("sidebar: with head.js it is collapsed from the first frame, nothing shifts and nothing moves",
          len(looks) == 1 and int(looks[0].split()[0]) < 80 and frames > 5 and shift == 0 and not moved and expanded == "false", (looks, frames, shift, moved, expanded))
    looks, frames, shift, moved, expanded = visit("")
    check("sidebar: without head.js dp.start() puts it back with no motion",
          len(looks) == 2 and int(looks[-1].split()[0]) < 80 and not moved and expanded == "false", (looks, frames, shift, moved, expanded))

    page = open_sample(browser, "sidebar.html", "sidebar-remember", reduced_motion="no-preference")
    page.wait_for_timeout(300)
    found = page.evaluate("""() => {
        const side = document.querySelector('.dp-sidebar'), heard = [], moved = [];
        side.addEventListener('dp:state', () => heard.push(1));
        addEventListener('transitionrun', (event) => side.contains(event.target) && moved.push(event.propertyName), true);
        localStorage.setItem('depth-ui-sidebar:main', 'collapsed'); // chosen on the next page
        dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
        return new Promise((done) => setTimeout(() => done([side.hasAttribute('data-dp-collapsed'), side.querySelector('button').getAttribute('aria-expanded'), heard.length, moved]), 300));
    }""")
    check("sidebar: a page the Back button brings back takes the choice made since, with no motion and no word", found == [True, "false", 0, []], found)
    page.context.close()

    page = open_sample(browser, "sidebar.html", "sidebar-remember")
    page.get_by_role("button", name="Sidebar").click()
    found = page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        const later = document.querySelector('.dp-sidebar-layout').cloneNode(true);
        const side = later.querySelector('.dp-sidebar');
        side.removeAttribute('data-dp-collapsed');
        later.querySelector('button').setAttribute('aria-expanded', 'true');
        later.querySelector('#said').removeAttribute('id');
        document.body.append(later);
        dp.refresh(later);
        const heard = [];
        document.addEventListener('dp:state', ({ target, detail }) => heard.push([target === side, detail.state]));
        const put = [side.hasAttribute('data-dp-collapsed'), later.querySelector('button').getAttribute('aria-expanded'), heard.length];
        later.querySelector('button').click();
        return [put, heard];
    }""")
    check("sidebar: dp.refresh() puts back one that came later, and only its own button's click is news",
          found == [[True, "false", 0], [[True, "open"]]], found)
    page.context.close()


def sidebar(browser):
    """Beside or above its content, collapsing, the rail, sticky, RTL, big text, forced colors and no script"""
    page_path = "docs/sidebar.html"
    box = """(width) => { const layout = document.querySelector('[data-doc-example="collapsible"] .dp-sidebar-layout');
        layout.style.inlineSize = width;
        const side = layout.querySelector('.dp-sidebar').getBoundingClientRect();
        const main = layout.querySelector('.dp-sidebar ~ *').getBoundingClientRect();
        const nav = layout.querySelector('.dp-sidebar-nav');
        const edge = nav.getBoundingClientRect().right;
        return { beside: side.right <= main.left, after: side.left >= main.right, above: side.bottom <= main.top,
            scrolls: nav.scrollWidth > nav.clientWidth,
            peeks: [...nav.querySelectorAll('a')].some((a) => a.getBoundingClientRect().left < edge && a.getBoundingClientRect().right > edge),
            small: [...nav.querySelectorAll('a')].filter((a) => a.offsetHeight < 44 || a.offsetWidth < 44).length }; }"""

    page = open_page(browser, page_path, reduced_motion="reduce")
    wide, narrow = page.evaluate(box, "56rem"), page.evaluate(box, "20rem")
    check("sidebar: beside the content in a wide box", wide["beside"] and not wide["small"], wide)
    check("sidebar: a row above the content in a 20rem box, the next link peeking", narrow["above"] and narrow["scrolls"] and narrow["peeks"] and not narrow["small"], narrow)
    page.evaluate(box, "")

    fits = page.evaluate(box, "")
    check("sidebar: the docs column at 1280px shows it beside the content", fits["beside"], fits)
    headings = page.locator(".doc-main h2").evaluate_all("(all) => all.map((h) => h.id)")
    order = ["reference", "examples", "versions", "sizes", "states", "rules", "access", "javascript", "restyle", "looks"]
    check("sidebar: the page follows the component template", headings == order, headings)

    playground = page.locator('[data-doc-example="basic"]')
    for choice in ("Rail", "Yes", "End"):
        playground.get_by_role("radio", name=choice, exact=True).check()
    tried = playground.locator(".dp-sidebar")
    check("sidebar: the playground changes the preview and its code",
          "dp-sidebar--rail dp-sidebar--end" in tried.get_attribute("class") and tried.get_attribute("data-dp-collapsed") == ""
          and "data-dp-collapsed" in playground.locator("[data-doc-code]").inner_text(), tried.get_attribute("class"))

    example = page.locator('[data-doc-example="collapsible"]')
    side, button = example.locator(".dp-sidebar"), example.get_by_role("button", name="Sidebar", exact=True)
    check("sidebar: the nav has a name and the current page is marked",
          example.get_by_role("navigation", name="Project pages").count() == 1 and example.locator('[aria-current="page"]').count() == 1)
    full = side.bounding_box()["width"]
    button.press("Enter")
    rail = side.bounding_box()["width"]
    check("sidebar: the button collapses it and says so", button.get_attribute("aria-expanded") == "false" and rail < 80 < full, (full, rail))
    check("sidebar: a collapsed link keeps its name", example.get_by_role("link", name="Calendar", exact=True).count() == 1)
    check("sidebar: a count keeps what it counts", example.get_by_role("link", name="Inbox 3 unread").count() == 1)
    chevron = "(el) => getComputedStyle(el, '::before').rotate"
    folded = button.evaluate(chevron)
    page.evaluate("document.documentElement.dir = 'rtl'")
    check("sidebar: the chevron points to the end when folded, mirrored in RTL", (folded, button.evaluate(chevron)) == ("135deg", "-135deg"), (folded, button.evaluate(chevron)))
    page.evaluate("document.documentElement.dir = 'ltr'")
    button.press("Enter")
    check("sidebar: the button expands it again", button.get_attribute("aria-expanded") == "true" and side.bounding_box()["width"] == full)

    duration = "(el) => getComputedStyle(el).transitionDuration"
    check("sidebar: no width motion when the device asks for less", side.evaluate(duration) == "0s", side.evaluate(duration))
    page.context.close()

    page = open_page(browser, page_path)
    side = page.locator('[data-doc-example="collapsible"] .dp-sidebar')
    check("sidebar: the width moves when motion is allowed", side.evaluate("(el) => getComputedStyle(el).transitionProperty") == "inline-size")
    heights = "(el) => [...el.querySelectorAll('a')].map((a) => a.offsetHeight).join()"
    before = side.evaluate(heights)
    side.locator(".dp-sidebar-toggle").click()
    side.locator(".dp-sidebar-toggle").click()
    during = side.evaluate(heights)
    check("sidebar: no row changes height while it expands", before == during, (before, during))
    cut = """(width) => { const layout = document.querySelector('[data-doc-example="collapsible"] .dp-sidebar-layout');
        layout.style.inlineSize = width;
        const edge = layout.querySelector('.dp-sidebar').getBoundingClientRect().right;
        return [...layout.querySelectorAll('.dp-sidebar > *')].filter((part) => part.getBoundingClientRect().right > edge).length; }"""
    spilled = page.evaluate(cut, "14rem")
    check("sidebar: with motion allowed, nothing is cut off in a box narrower than the sidebar", not spilled, spilled)
    page.evaluate(cut, "")
    alone = page.evaluate("""() => { const side = document.querySelector('[data-doc-example="collapsible"] .dp-sidebar').cloneNode(true);
        const box = document.createElement('div');
        box.style.inlineSize = '12rem';
        box.append(side);
        document.querySelector('.doc-main').prepend(box);
        const edge = side.getBoundingClientRect().right;
        const cut = [...side.children].filter((part) => part.getBoundingClientRect().right > edge).length;
        box.remove();
        return cut; }""")
    check("sidebar: on its own in a narrow box, nothing is cut off", not alone, alone)
    page.evaluate("document.documentElement.dataset.dpMotion = 'off'")
    check("sidebar: no width motion with motion turned off", side.evaluate("(el) => getComputedStyle(el).transitionDuration") == "0s")

    page.evaluate("""() => { const example = document.querySelector('[data-doc-example="scene"]');
        example.querySelector('.dp-sidebar').classList.add('dp-sidebar--sticky');
        example.querySelector('.dp-sidebar ~ *').style.minBlockSize = '200vh';
        const layout = example.querySelector('.dp-sidebar-layout');
        document.querySelector('.doc-main').append(layout); // a preview scrolls by itself, a page does not
        layout.scrollIntoView();
        scrollBy(0, 400); }""")
    page.wait_for_timeout(900)
    top, bar = page.evaluate("""[document.querySelector('.dp-sidebar--sticky').getBoundingClientRect().top,
        document.querySelector('body > .dp-nav').getBoundingClientRect().bottom]""")
    check("sidebar: sticky stays in view, clear of the navigation bar", bar <= top < bar + 60, (bar, top))
    page.context.close()

    page = open_page(browser, page_path, reduced_motion="reduce")
    page.evaluate("document.documentElement.dir = 'rtl'")
    mirrored = page.evaluate(box, "56rem")
    page.evaluate("""document.querySelector('[data-doc-example="collapsible"] .dp-sidebar').classList.add('dp-sidebar--end')""")
    ended = page.evaluate(box, "56rem")
    check("sidebar: right to left puts it on the right, and --end on the left", mirrored["after"] and ended["beside"], (mirrored, ended))
    page.context.close()

    page = open_page(browser, page_path, 320, saved={"text": "150"}, reduced_motion="reduce")
    over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    check("sidebar: 320px at 150% text has no sideways scroll", over <= 0, f"{over}px")
    small = page.evaluate(box, "")
    row = page.locator('[data-doc-example="collapsible"] .dp-sidebar')
    row.evaluate("(el) => el.toggleAttribute('data-dp-collapsed')")
    label = row.locator(".dp-sidebar-link .dp-sidebar-label").first.bounding_box()["width"]
    check("sidebar: in a row a collapsed sidebar still shows its words, with no button", label > 20 and not row.locator(".dp-sidebar-toggle").is_visible(), label)
    check("sidebar: 320px at 150% text keeps the row and its targets", small["above"] and not small["small"], small)
    page.context.close()

    page = open_page(browser, page_path, 320, reduced_motion="reduce")
    long = page.evaluate("""() => { const links = [...document.querySelectorAll('[data-doc-example="collapsible"] .dp-sidebar-link')];
        links[3].querySelector('.dp-sidebar-label').textContent = 'Every long running project of the whole sample studio';
        const badge = links[1].querySelector('.dp-badge').getBoundingClientRect(), icon = links[1].querySelector('svg').getBoundingClientRect();
        return { height: links[3].offsetHeight, wide: links[3].offsetWidth > 1.5 * links[0].offsetWidth, badge: Math.abs(badge.top - icon.top) }; }""")
    check("sidebar: a long name widens its link in the row, and a count stays by its icon",
          long["wide"] and long["height"] < 180 and long["badge"] < 16, long)
    page.context.close()

    glass = """() => { const s = getComputedStyle(document.querySelector('[data-doc-example="basic"] .dp-sidebar'));
        return [s.backdropFilter || s.webkitBackdropFilter, s.backgroundImage.startsWith('radial-gradient')]; }"""
    for version, expected in (("rendered", True), ("basic", False)):
        page = open_page(browser, page_path, saved={"version": version}, reduced_motion="reduce")
        page.wait_for_timeout(500)
        blur, shine = page.evaluate(glass)
        check(f"sidebar: {'glass in Rendered' if expected else 'no glass in Basic'}", (blur not in (None, "", "none"), shine) == (expected, expected), (blur, shine))
        page.context.close()

    page = open_page(browser, page_path, forced_colors="active", reduced_motion="reduce")
    current = page.locator('[data-doc-example="basic"] [aria-current="page"]')
    outline = "(el) => [getComputedStyle(el).outlineStyle, getComputedStyle(el).outlineWidth]"
    at_rest = current.evaluate(outline)
    page.keyboard.press("Shift")  # so the focus that follows counts as the keyboard's
    current.focus()
    check("sidebar: in forced colors focus on the current page looks different", current.evaluate(outline) != at_rest, (at_rest, current.evaluate(outline)))
    current.blur()
    ring = page.locator('[data-doc-example="basic"] [aria-current="page"]').evaluate("(el) => getComputedStyle(el).outlineStyle")
    check("sidebar: the current page has an outline in forced colors", ring == "solid", ring)
    page.context.close()

    page = open_page(browser, page_path, java_script_enabled=False)
    example = page.locator('[data-doc-example="collapsible"]')
    check("sidebar: without scripts the links show and the button does not",
          example.locator(".dp-sidebar-link").first.is_visible() and not example.locator(".dp-sidebar-toggle").is_visible())
    page.context.close()

    sidebar_memory(browser)

    folder = SHOTS / "sidebar"
    folder.mkdir(parents=True, exist_ok=True)
    for version in VERSIONS:
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, page_path, saved={"version": version, "theme": theme}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(500)
                page.locator('[data-doc-example="scene"] [data-doc-preview]').screenshot(path=str(folder / f"{version}-{theme}-{look}.png"))
                page.context.close()


def menu(browser):
    """Dropdown menu: keyboard, closing, choices, placement, forced colors, motion, contrast"""
    opened = lambda page, ident: page.evaluate(f"document.getElementById('{ident}').matches(':popover-open')")
    words = lambda page: page.evaluate("document.activeElement.firstChild?.textContent.trim()")
    expanded = lambda button: button.get_attribute("aria-expanded")

    page = open_page(browser, "docs/menu.html", reduced_motion="reduce")
    page.wait_for_timeout(500)
    button = page.locator("[popovertarget=menu-actions]")
    check("menu: the button says collapsed before its menu first opens", expanded(button) == "false", expanded(button))
    page.evaluate("""() => document.body.insertAdjacentHTML('beforeend',
        '<button popovertarget="menu-later">Later</button><div class="dp-menu" id="menu-later" popover role="menu"></div>')""")
    page.evaluate("async () => (await import('../dist/js/depth-ui.js')).refresh(document.body)")
    later = page.locator("[popovertarget=menu-later]")
    check("menu: so does a button added later, after dp.refresh()", expanded(later) == "false", expanded(later))
    page.evaluate("() => document.querySelectorAll('[popovertarget=menu-later], #menu-later').forEach((el) => el.remove())")
    button.focus()
    page.keyboard.press("Enter")
    page.wait_for_timeout(100)
    check("menu: Enter opens at the first item and says expanded", opened(page, "menu-actions") and words(page) == "Rename" and expanded(button) == "true", words(page))
    steps = []
    for key in ("ArrowUp", "ArrowDown", "End", "Home", "v", "ArrowDown", "ArrowDown"):
        page.keyboard.press(key)
        steps.append(words(page))
    check("menu: arrows, Home, End and typing move focus", steps == ["Delete file", "Rename", "Delete file", "Rename", "Version history", "Move to a folder", "Delete file"], steps)
    check("menu: a focused item shows its ring", page.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid")
    names = page.locator("#menu-actions").aria_snapshot()
    check("menu: named menu and items, shortcut hints not read", 'menu "Actions for this file"' in names and 'menuitem "Rename"' in names and "F2" not in names, names)
    page.keyboard.press("Escape")
    page.wait_for_timeout(100)
    check("menu: Escape closes and focus returns", not opened(page, "menu-actions") and button.evaluate("(b) => b === document.activeElement") and expanded(button) == "false")
    page.keyboard.press("ArrowUp")
    page.wait_for_timeout(100)
    check("menu: Arrow Up opens at the last item", words(page) == "Delete file", words(page))
    page.locator("#menu-actions [aria-disabled]").click(force=True)
    check("menu: a disabled item keeps the menu open", opened(page, "menu-actions"))
    page.keyboard.press("Tab")
    page.wait_for_timeout(100)
    check("menu: Tab closes it and leaves", not opened(page, "menu-actions") and not page.evaluate("!!document.activeElement.closest('.dp-menu')") and expanded(button) == "false")
    button.click()
    page.mouse.click(2, 400)
    page.wait_for_timeout(100)
    check("menu: a click outside closes it, focus returns", not opened(page, "menu-actions") and button.evaluate("(b) => b === document.activeElement"))
    button.click()
    button.click()
    page.wait_for_timeout(100)
    check("menu: the button closes it again", not opened(page, "menu-actions") and expanded(button) == "false")

    view = page.locator("[popovertarget=menu-view]")
    view.click()
    page.locator("#menu-view [role=menuitemradio]", has_text="Name").click()
    page.wait_for_timeout(100)
    check("menu: choosing closes it, focus returns", not opened(page, "menu-view") and view.evaluate("(b) => b === document.activeElement"))
    view.click()
    page.wait_for_timeout(100)
    page.keyboard.press("End")
    page.keyboard.press("Space")
    states = page.evaluate("[...document.querySelectorAll('#menu-view [aria-checked]')].map((i) => i.ariaChecked)")
    check("menu: radios keep one choice, checkboxes flip", states == ["false", "false", "true", "false", "false"], states)
    check("menu: no errors", not page.problems, page.problems[:2])
    page.context.close()

    place = """([ident]) => {
        const menu = document.getElementById(ident).getBoundingClientRect();
        const button = document.querySelector(`[popovertarget="${ident}"]`).getBoundingClientRect();
        const items = [...document.querySelectorAll(`#${ident} .dp-menu-item`)].map((i) => i.getBoundingClientRect().height);
        return { box: [menu.left, menu.top, menu.right, menu.bottom], screen: [innerWidth, innerHeight], inside: menu.left >= 0 && menu.right <= innerWidth + 0.5 && menu.top >= -0.5 && menu.bottom <= innerHeight + 0.5,
                 start: Math.abs(menu.left - button.left), end: Math.abs(menu.right - button.right),
                 gap: Math.min(Math.abs(menu.top - button.bottom), Math.abs(button.top - menu.bottom)),
                 short: Math.min(...items), over: document.documentElement.scrollWidth - innerWidth,
                 // What the engine computed, so a failure says why
                 engine: (() => { const m = getComputedStyle(document.getElementById(ident)), b = getComputedStyle(document.querySelector(`[popovertarget="${ident}"]`));
                     return { position: m.position, anchor: m.positionAnchor, area: m.positionArea, inset: m.inset, margin: m.margin, buttonName: b.anchorName,
                              supportsArea: CSS.supports('position-area: block-end'), supportsAuto: CSS.supports('position-anchor: auto'), supportsName: CSS.supports('anchor-name: --x'),
                              supportsSelf: CSS.supports('position-area: self-block-end span-self-inline-end'), dir: m.direction }; })() };
    }"""
    for name, width, saved, side, box in (("wide box", 1280, None, "start", ""), ("20rem box", 1280, None, "start", "20rem"),
                                          ("right to left", 1280, None, "end", ""), ("320px at 150% text", 320, {"text": "150"}, "", "")):
        page = open_page(browser, "docs/menu.html", width, 800, saved=saved, reduced_motion="reduce")
        page.wait_for_timeout(500)
        page.evaluate(f"""() => {{ const preview = document.querySelector('[data-doc-example="menu-actions"] [data-doc-preview]');
            preview.style.inlineSize = '{box}'; if ('{name}' === 'right to left') preview.dir = 'rtl'; }}""")
        opener = page.locator("[popovertarget=menu-actions]")
        opener.evaluate("(b) => b.scrollIntoView({ block: 'center', behavior: 'instant' })")
        before = page.evaluate("scrollY")
        opener.click()
        page.wait_for_timeout(150)
        found = page.evaluate(place, ["menu-actions"])
        check(f"menu: opening leaves the page where it was, {name}", page.evaluate("scrollY") == before, (before, page.evaluate("scrollY")))
        page.keyboard.press("Escape")
        opener.focus()
        page.keyboard.press("ArrowUp")
        page.wait_for_timeout(150)
        shown = page.evaluate("() => { const item = document.activeElement.getBoundingClientRect(); return [scrollY, item.top >= 0 && item.bottom <= innerHeight + 0.5]; }")
        check(f"menu: Arrow Up shows the last item without moving the page, {name}", shown == [before, True], (before, shown))
        check(f"menu: stays on screen by its button, {name}", found["inside"] and found["over"] <= 0 and (not side or (found[side] < 1 and found["gap"] < 8)), found)
        check(f"menu: items are 44px targets, {name}", found["short"] >= 43.5, found)
        page.context.close()

    for direction in ("ltr", "rtl"):
        page = open_page(browser, "docs/menu.html", 320, 700, saved={"text": "150"}, reduced_motion="reduce")
        page.wait_for_timeout(500)
        page.evaluate(f"document.documentElement.dir = '{direction}'")
        for ident in ("menu-actions", "menu-view", "menu-order", "menu-sort", "menu-deep", "menu-spark"):
            opener = page.locator(f"[popovertarget={ident}]")
            opener.evaluate("(b) => b.scrollIntoView({ block: 'center', behavior: 'instant' })")
            opener.click()
            page.wait_for_timeout(150)
            found = page.evaluate("""(ident) => { const menu = document.getElementById(ident), box = menu.getBoundingClientRect();
                return [box.left >= -0.5 && box.right <= innerWidth + 0.5, menu.scrollWidth - menu.clientWidth, box.left, box.right]; }""", ident)
            check(f"menu: whole on a 320px screen at 150% text, {ident} {direction}", found[0] and found[1] <= 0, found)
            page.keyboard.press("Escape")
        page.context.close()

    page = open_page(browser, "docs/menu.html", 320, reduced_motion="reduce")
    page.wait_for_timeout(500)
    page.evaluate("document.querySelector('#menu-actions .dp-menu-item').firstChild.textContent = 'sample_file_name_'.repeat(9)")
    page.locator("[popovertarget=menu-actions]").click()
    over = page.evaluate("document.getElementById('menu-actions').scrollWidth - document.getElementById('menu-actions').clientWidth")
    check("menu: a long unbroken name wraps inside the menu", over <= 0, over)
    page.context.close()

    page = open_page(browser, "docs/menu.html", 375, has_touch=True, reduced_motion="reduce")
    page.wait_for_timeout(500)
    button = page.locator("[popovertarget=menu-actions]")
    button.evaluate("(b) => b.scrollIntoView({ block: 'center', behavior: 'instant' })")
    for name, tap, stays in (("a tap opens it", button.tap, True), ("a tap on a disabled item keeps it open", lambda: page.locator("#menu-actions [aria-disabled]").tap(force=True), True),
                             ("a tap on an item closes it", lambda: page.locator("#menu-actions .dp-menu-item").first.tap(), False),
                             ("it opens again", button.tap, True), ("a tap outside closes it", lambda: page.touchscreen.tap(2, 100), False)):
        tap()
        page.wait_for_timeout(100)
        check(f"menu: touch, {name}", opened(page, "menu-actions") == stays)
    page.context.close()

    page = open_page(browser, "docs/menu.html", forced_colors="active", reduced_motion="reduce")
    page.wait_for_timeout(500)
    page.locator("[popovertarget=menu-view]").click()
    marks = page.evaluate("[...document.querySelectorAll('#menu-view [aria-checked]')].map((i) => [i.ariaChecked, getComputedStyle(i, '::before').visibility, getComputedStyle(i, '::before').borderBottomStyle])")
    check("menu: forced colors keep the chosen mark, drawn as a border", all((on == "true") == (seen == "visible") and line == "solid" for on, seen, line in marks), marks)
    page.context.close()

    for label, options, wanted in (("motion on", {}, "0.14s"), ("device reduced motion", {"reduced_motion": "reduce"}, "0s"), ("panel Stop motion", {"saved": {"motion": "off"}}, "0s")):
        page = open_page(browser, "docs/menu.html", **options)
        page.wait_for_timeout(500)
        page.locator("[popovertarget=menu-actions]").click()
        found = page.evaluate("getComputedStyle(document.getElementById('menu-actions')).transitionDuration.split(',')[0]")
        check(f"menu: opening takes {wanted} with {label}", found == wanted, found)
        page.context.close()

    shots = SHOTS / "menu"
    shots.mkdir(parents=True, exist_ok=True)
    for version in VERSIONS:
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                setting = f"{version} {theme} {look}"
                page = open_page(browser, "docs/menu.html", saved={"version": version, "theme": theme}, color_scheme=look, reduced_motion="reduce")
                page.wait_for_timeout(500)
                for ident in ("menu-actions", "menu-view", "menu-deep", "menu-spark"):
                    opener = page.locator(f"[popovertarget={ident}]")
                    opener.evaluate("(b) => b.scrollIntoView({ block: 'center', behavior: 'instant' })")
                    opener.click()
                    page.wait_for_timeout(100)
                    found = Axe().run(page, context=f"#{ident}").response["violations"]
                    check(f"menu: axe on the open {ident}, {setting}", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
                    if ENGINE == "chrome":
                        page.screenshot(path=str(shots / f"{ident}-{version}-{theme}-{look}.png"))
                    page.keyboard.press("Escape")
                page.context.close()


def tiles_fixture(width, direction):
    """One grid of each kind in a box of the given width."""
    long_word = "Averyveryveryveryveryveryverylongunbrokensampleword" * 2

    def grid(name, classes, tiles, style=""):
        cells = "".join(f'<div class="dp-card {kinds}"><p style="block-size:{height}px;margin:0">{i + 1}</p></div>' for i, (kinds, height) in enumerate(tiles))
        return f'<div id="{name}" class="dp-tiles {classes}" style="{style}">{cells}</div>'

    half = "dp-tile--half"
    two_rows, three_rows = f"{half} dp-tile--rows-2", f"{half} dp-tile--rows-3"
    words = "".join(f'<div class="dp-card {kinds}"><h3 class="dp-card-title">{long_word}</h3><p class="dp-card-text">{"many sample words " * 12}</p></div>'
                    for kinds in ("", "dp-tile--rows-2", "dp-tile--wide", "", "dp-tile--rows-3", "dp-tile--fit", "dp-tile--fill"))
    many = "".join(grid(f"n{count}", "dp-tiles--dense", [("", 20)] * count) for count in (1, 2, 5, 13))
    return f'<div id="box" dir="{direction}" style="inline-size:{width};margin:0 auto">' + "".join([
        grid("tall", "", [(two_rows, 20), (half, 120), (half, 30)]),
        grid("long", "", [(two_rows, 500), (half, 40), (half, 40)]),
        grid("taller", "", [(three_rows, 20), (half, 60), (half, 60), (half, 60)]),
        grid("second", "", [(half, 40), (two_rows, 20), (half, 40), (half, 40)]),
        grid("plain", "", [("", 20), ("", 200), ("dp-tile--fit", 20)]),
        grid("natural", "dp-tiles--natural", [("", 20), ("", 200), ("dp-tile--fill", 20)]),
        grid("sparse", "", [("dp-tile--wide", 20), ("dp-tile--wide", 20), ("", 20)]),
        grid("dense", "dp-tiles--dense", [("dp-tile--wide", 20), ("dp-tile--wide", 20), ("", 20)]),
        grid("gaps", "", [("", 20)] * 6, "--dp-tiles-row-gap:40px;--dp-tiles-column-gap:8px"),
        grid("huge", "", [("", 20)] * 4, "--dp-tiles-column-gap:40rem"),
        many,
        f'<div id="words" class="dp-tiles">{words}</div>',
        '<div id="prices" class="dp-tiles"><div class="dp-card dp-tile--half"><table class="dp-table"><thead><tr><th>Order</th><th>Customer</th><th>Status</th><th>Total</th></tr></thead>'
        '<tbody><tr><td>1048/2</td><td>Sample customer</td><td>Delivered</td><td>$1,240.00</td></tr></tbody></table></div><div class="dp-card dp-tile--half">Other</div></div>',
    ]) + "</div>"


def tiles(browser):
    """Tiles: tall ones, stretching only where asked, page order, spaces and any content in any column"""
    for width, text, direction in (("60rem", "", "ltr"), ("60rem", "", "rtl"), ("48rem", "", "ltr"), ("32rem", "", "ltr"), ("20rem", "", "ltr"), ("20rem", "200%", "rtl")):
        page = open_page(browser, "index.html", 1280, saved={"version": "basic"})
        page.evaluate("([h, size]) => { document.documentElement.style.fontSize = size; document.body.innerHTML = h }", [tiles_fixture(width, direction), text])
        page.wait_for_timeout(300)
        found = page.evaluate("""() => {
            const rtl = document.querySelector("#box").dir === "rtl", box = document.querySelector("#box").getBoundingClientRect();
            const grids = {};
            for (const grid of document.querySelectorAll("#box > .dp-tiles")) {
                const style = getComputedStyle(grid), origin = grid.getBoundingClientRect();
                grids[grid.id] = {
                    gaps: [parseFloat(style.rowGap)],
                    tiles: [...grid.children].map((tile) => {
                        const at = tile.getBoundingClientRect();
                        return { top: at.top - origin.top, height: at.height, width: at.width, start: rtl ? origin.right - at.right : at.left - origin.left };
                    }),
                };
            }
            // A table too wide for a narrow tile spills as in any card, so it is left to the split check
            const outside = [...document.querySelectorAll("#box > :not(#prices) *")].filter((e) => {
                const at = e.getBoundingClientRect();
                return at.left < box.left - 1 || at.right > box.right + 1;
            }).length;
            const spills = [...document.querySelectorAll("#box > :not(#prices) .dp-card")].filter((e) => e.scrollWidth > e.clientWidth + 1).length;
            // A word, a number or a price that sits on two lines was split inside itself
            const split = [...document.querySelectorAll("#prices :is(th, td)")].flatMap((cell) => [...cell.textContent.matchAll(/\\S+/g)].filter((word) => {
                const range = document.createRange();
                range.setStart(cell.firstChild, word.index);
                range.setEnd(cell.firstChild, word.index + word[0].length);
                return new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size > 1;
            }).map((word) => word[0]));
            return { grids, outside, spills, split };
        }""")
        grids = {name: grid["tiles"] for name, grid in found["grids"].items()}
        name = f"tiles {width} {direction}{' 200% text' if text else ''}"
        check(f"{name}: a table in a half tile keeps its words and prices whole", not found["split"], found["split"])
        check(f"{name}: nothing outside its column", found["outside"] == 0 and found["spills"] == 0, (found["outside"], found["spills"]))
        in_order = [key for key, cells in grids.items() if key not in ("dense", "n1", "n2", "n5", "n13") and any(
            b["top"] < a["top"] - 1 or (abs(b["top"] - a["top"]) < 1 and b["start"] <= a["start"]) for a, b in zip(cells, cells[1:]))]
        check(f"{name}: every grid without dense packing shows the page's order", not in_order, in_order)
        if width == "20rem":
            stacked = [key for key, cells in grids.items() if any(b["top"] < a["top"] + a["height"] for a, b in zip(cells, cells[1:]))]
            check(f"{name}: one column", not stacked, stacked)
            for key in ("tall", "taller"):
                spaces = [round(b["top"] - a["top"] - a["height"]) for a, b in zip(grids[key], grids[key][1:])]
                check(f"{name}: a {key} tile leaves no extra space in one column", len(set(spaces)) == 1, spaces)
        else:
            bottom = lambda tile: tile["top"] + tile["height"]
            for key, last in (("tall", 2), ("long", 2), ("taller", 3)):
                cells = grids[key]
                beside = all(cell["start"] > cells[0]["start"] for cell in cells[1:last + 1])
                check(f"{name}: the {key} tile spans the {last} beside it", beside and abs(cells[0]["top"] - cells[1]["top"]) < 1 and bottom(cells[0]) >= bottom(cells[last]) - 1, cells)
            check(f"{name}: a tall tile fills the rows of the short ones", abs(bottom(grids["tall"][0]) - bottom(grids["tall"][2])) < 1, grids["tall"])
            check(f"{name}: short tiles beside a long tall one keep their height", grids["long"][1]["height"] < 150 and grids["long"][2]["height"] < 150, grids["long"])
            plain, natural = grids["plain"], grids["natural"]
            check(f"{name}: a grid without tall tiles stretches its rows, as before", abs(plain[0]["height"] - plain[1]["height"]) < 1, plain)
            check(f"{name}: natural keeps each height, and --fill stretches", natural[0]["height"] < 100 and natural[1]["height"] > 200, natural)
            if width == "60rem":
                check(f"{name}: --fit and --fill in the same row", plain[2]["height"] < 100 and abs(natural[2]["height"] - natural[1]["height"]) < 1, (plain, natural))
                check(f"{name}: dense packing moves a later tile up, and only then", grids["dense"][2]["top"] < grids["dense"][1]["top"] and grids["sparse"][2]["top"] >= grids["sparse"][1]["top"], (grids["dense"], grids["sparse"]))
            cells = grids["gaps"]
            across = cells[1]["start"] - cells[0]["start"] - cells[0]["width"]
            below = next(cell for cell in cells if cell["top"] > 1)["top"] - cells[0]["height"]
            check(f"{name}: row and column space are set apart", abs(across - 8) < 1 and abs(below - 40) < 1, (across, below))
        check(f"{name}: no errors", not page.problems, page.problems[:2])
        page.context.close()
    check_controls(browser, "tiles", "docs/tiles.html", 7)
    tiles_page(browser)


def tiles_page(browser):
    """The tiles page: the code in the file is the preview's, each size example has the columns its text promises, and one example shows at a time"""
    for width, half, thirds in ((380, 1, 1), (820, 2, 2), (1440, 2, 3)):
        page = open_page(browser, "docs/tiles.html", width)
        page.wait_for_timeout(300)
        found = page.evaluate("""async () => {
            // docs.js writes the code from the preview, so the file's own copy is read: it shows where no script runs
            const file = new DOMParser().parseFromString(await (await fetch(location.pathname)).text(), 'text/html');
            const examples = (root) => [...root.querySelectorAll('[data-doc-example]')];
            const code = (example) => example.querySelector('[data-doc-code]').textContent.trim();
            const shown = new Map(examples(document).map((example) => [example.dataset.docExample, code(example)]));
            const columns = {};
            for (const example of examples(document).filter((one) => one.dataset.docExample.startsWith('rows-'))) {
                document.querySelector(`.doc-picker [value="${example.dataset.docExample}"]`).click(); // only the chosen one shows
                const lefts = [...example.querySelectorAll('.dp-tiles > *')].map((tile) => Math.round(tile.getBoundingClientRect().left));
                columns[example.dataset.docExample] = new Set(lefts).size;
            }
            return { columns, differ: examples(file).map((example) => example.dataset.docExample).filter((name, i) => shown.get(name) !== code(examples(file)[i])) };
        }""")
        page.context.close()
        check(f"tiles page: the code in the file is the preview's, {width}px", not found["differ"], found["differ"])
        expected = {name: thirds if name == "rows-thirds" else half for name in found["columns"]}
        check(f"tiles page: each size example has its columns, {width}px", len(expected) == 6 and found["columns"] == expected, found["columns"])


    page = open_page(browser, "docs/tiles.html", 1280)
    page.wait_for_timeout(300)
    names = page.evaluate("[...document.querySelectorAll('[data-doc-topic]')].map((topic) => topic.dataset.docExample)")
    showing = "[...document.querySelectorAll('[data-doc-topic]')].filter((topic) => topic.checkVisibility()).map((topic) => topic.dataset.docExample)"
    check("tiles page: one example shows at first, the first one", page.evaluate(showing) == names[:1] and len(names) == 10, page.evaluate(showing))
    page.locator(".doc-picker input").first.focus()
    page.keyboard.press("ArrowRight")
    found = [page.evaluate(showing), page.evaluate("location.hash"), page.evaluate("document.querySelector('.doc-picker input:checked').value")]
    check("tiles page: an arrow key opens the next example and puts it in the address", found == [["rows-2"], "#rows-2-title", "rows-2"], found)
    page.locator('.doc-rail a[href="#restyle"]').click()
    page.wait_for_timeout(300)
    folds = "[...document.querySelectorAll('.doc-lookup[open] h2')].map((h) => h.id)"
    check("tiles page: a link to a folded section opens it", page.evaluate(folds) == ["restyle"], page.evaluate(folds))
    page.evaluate("document.querySelector('.doc-lookup[open]').open = false")
    page.locator('.doc-rail a[href="#restyle"]').click()
    check("tiles page: the same link opens it again after it was closed", page.evaluate(folds) == ["restyle"], page.evaluate(folds))
    page.keyboard.press("Control+k")
    page.keyboard.type("tighter packing")
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    found = [page.evaluate(showing), page.evaluate("document.activeElement.id")]
    check("tiles page: the search opens the example it found", found == [["dense"], "dense-title"], found)
    page.evaluate("document.querySelector('.doc-lookup[open]').open = false")
    page.go_back()
    page.wait_for_timeout(300)
    check("tiles page: Back opens the section it goes back to", page.evaluate(folds) == ["restyle"], page.evaluate(folds))
    page.context.close()

    page = open_page(browser, "docs/tiles.html", 1280)
    page.wait_for_timeout(300)
    page.evaluate("location.hash = 'stacked-title'")
    page.wait_for_timeout(300)
    page.go_back()
    page.wait_for_timeout(300)
    check("tiles page: Back to the page as it opened shows the first example", page.evaluate(showing) == names[:1], page.evaluate(showing))
    page.context.close()

    # An address lands on its place, whether the page opens with it or it is typed later. #javascript and #versions are from the older page.
    for anchor, expected in (("stacked-title", ["stacked"]), ("versions", ["natural"]), ("javascript", ["mix"]), ("restyle", ["mix"])):
        for way in ("opened", "typed"):
            page = open_page(browser, f"docs/tiles.html{'#' + anchor if way == 'opened' else ''}", 1280)
            page.wait_for_timeout(500)
            if way == "typed":
                page.evaluate("(anchor) => { location.hash = anchor }", anchor)
                page.wait_for_timeout(500)
            found = [page.evaluate(showing), page.evaluate("(anchor) => document.getElementById(anchor).getBoundingClientRect().top", anchor), page.evaluate("scrollY")]
            check(f"tiles page: #{anchor} shows its place, {way}", found[0] == expected and 0 <= found[1] < 800 and found[2] > 0, found)
            page.context.close()

    page = open_page(browser, "docs/tiles.html#stacked-title", 390)
    page.wait_for_timeout(500)
    found = page.evaluate("""() => {
        const [row, chosen] = ['.doc-picker .dp-choices', '.doc-picker .dp-choice:has(:checked)'].map((at) => document.querySelector(at).getBoundingClientRect());
        return { inside: chosen.left >= row.left && chosen.right <= row.right, sideways: document.documentElement.scrollWidth - innerWidth };
    }""")
    check("tiles page: on a phone the row of choices moves to the chosen one, and the page doesn't", found == {"inside": True, "sideways": 0}, found)
    page.context.close()

    page = open_page(browser, "docs/tiles.html", 1280, java_script_enabled=False)
    found = [page.locator("[data-doc-topic]:visible").count(), page.locator(".doc-lookup > summary:visible").count(), page.locator(".doc-picker").count()]
    check("tiles page: without a script every example shows, and the folds still open", found == [10, 6, 0], found)
    page.context.close()


CARD_PICTURE = '<div class="dp-card-media"><img src="docs/img/sample-1.svg" width="640" height="480" alt=""></div>'
CARD_WORDS = ('<h3 class="dp-card-title">Title</h3><p class="dp-card-text">Muted text</p><p class="dp-card-meta">$12.50</p>'
              '<p class="dp-card-action"><a class="dp-link" href="#a">Link</a></p>')


def cards_fixture(width, direction):
    """One card of each kind in a box of the given width, and two rows whose feet should line up."""
    def card(name, classes, html):
        return f'<article id="{name}" class="dp-card {classes}">{html}</article>'

    body = f'<div class="dp-card-body">{CARD_WORDS}</div>'
    long_body = f'<div class="dp-card-body"><p class="dp-card-text">{"many sample words " * 30}{"unbroken" * 20}</p></div>'
    foot = '<p class="dp-card-action dp-actions"><a class="dp-button" href="#a">Open</a><a class="dp-link" href="#b">Copy</a></p>'
    row = lambda name, extra: f'<ul id="{name}" class="dp-cards">' + "".join(
        f'<li><article class="dp-card {extra}"><h3 class="dp-card-title">T</h3><p class="dp-card-text">{words}</p>{foot}</article></li>'
        for words in ("Short.", "Longer sample words. " * 12)) + "</ul>"
    return f'<div id="box" dir="{direction}" style="inline-size:{width};margin:0 auto;display:grid;gap:1rem">' + "".join([
        card("side", "dp-card--side", CARD_PICTURE + body),
        card("end", "dp-card--side", body + CARD_PICTURE),
        card("flush", "dp-card--side dp-card--flush", CARD_PICTURE + body),
        card("tall", "dp-card--side", CARD_PICTURE + long_body),
        card("bare", "dp-card--side", CARD_WORDS),
        card("headed", "dp-card--side", '<div class="dp-card-head"><h3 class="dp-card-title">Head</h3></div>' + CARD_PICTURE + body + foot),
        '<div style="inline-size:18rem;max-inline-size:100%">' + card("column", "dp-card--side", CARD_PICTURE + body) + "</div>",
        card("cover", "dp-card--cover", CARD_PICTURE + body),
        card("cover-long", "dp-card--cover dp-card--deep", CARD_PICTURE + long_body),
        card("cover-loose", "dp-card--cover dp-card--flush", CARD_PICTURE + CARD_WORDS),
        card("compact", "dp-card--compact", CARD_WORDS),
        card("normal", "", CARD_WORDS),
        card("roomy", "dp-card--roomy", CARD_WORDS),
        card("tight", "dp-card--flush dp-card--compact", CARD_WORDS + card("inside", "dp-card--flush", CARD_WORDS)),
        row("plain-row", ""), row("flush-row", "dp-card--flush"), row("body-row", "dp-card--roomy"),
        card("two-feet", "", '<p class="dp-card-text">One</p><p class="dp-card-action">First</p><p class="dp-card-action">Second</p>')
        .replace('<article id="two-feet"', '<article style="block-size:20rem" id="two-feet"'),
    ]) + "</div>"


CARD_BOXES = """() => {
    const rtl = document.querySelector('#box').dir === 'rtl', box = document.querySelector('#box').getBoundingClientRect();
    const rect = (el) => { const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, width: r.width, height: r.height,
        start: rtl ? box.right - r.right : r.left, end: rtl ? box.right - r.left : r.right }; };
    const cards = {};
    for (const id of ['side', 'end', 'flush', 'tall', 'headed', 'column', 'cover', 'cover-long', 'cover-loose']) {
        const card = document.getElementById(id), media = card.querySelector('.dp-card-media'), body = card.querySelector('.dp-card-body') || card.querySelector('.dp-card-title');
        cards[id] = { card: rect(card), media: rect(media), body: rect(body), picture: rect(media.querySelector('img')),
            fit: getComputedStyle(media.querySelector('img')).objectFit };
    }
    const pad = (id) => parseFloat(getComputedStyle(document.querySelector(`#${id} > .dp-card-title`)).paddingInlineStart) || parseFloat(getComputedStyle(document.getElementById(id)).paddingInlineStart);
    const feet = [...document.querySelectorAll('.dp-cards')].map((row) => [row.id, [...row.querySelectorAll('.dp-card-action')].map((foot) => {
        const card = foot.closest('.dp-card'), box = card.getBoundingClientRect(); return [Math.round(box.bottom - foot.getBoundingClientRect().bottom - parseFloat(getComputedStyle(card).paddingBottom)), Math.round(box.top)]; })]);
    const two = [...document.querySelectorAll('#two-feet > .dp-card-action')].map(rect);
    const [title, words] = document.querySelectorAll('#bare > *');
    const air = words.getBoundingClientRect().top - title.getBoundingClientRect().bottom;
    const spills = [...document.querySelectorAll('#box .dp-card')].filter((card) => card.scrollWidth > card.clientWidth + 1).map((card) => card.id || card.textContent.slice(0, 20));
    return { cards, feet: Object.fromEntries(feet), two, air, pads: ['compact', 'normal', 'roomy', 'tight', 'inside'].map(pad), spills };
}"""


# Things a card can hold that aren't its own parts, or that bring a box of their own
CARD_CHILDREN = "".join([
    '<p>Plain sample words.</p>',
    '<ul class="dp-list"><li class="dp-list-item"><span class="dp-list-title">Sample row</span></li></ul>',
    '<table class="dp-table"><tbody><tr><td>Sample</td><td>12</td></tr></tbody></table>',
    '<div class="dp-field"><label class="dp-field-label">Label <input class="dp-input"></label></div>',
    '<button type="button" class="dp-button">Sample</button>',
    '<div class="dp-card"><p class="dp-card-text">Inner sample.</p></div>',
    '<div class="dp-card-head"><h3 class="dp-card-title">Sample head</h3><span class="dp-badge">New</span></div>',
    '<div class="dp-card-action dp-actions"><a class="dp-link" href="#a">One</a><a class="dp-link" href="#b">Two</a></div>',
])
# A picture of one loud color, so a screenshot tells where it shows
LOUD_PICTURE = ('<div class="dp-card-media"><img src="data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'4\' height=\'3\'%3E'
                '%3Crect width=\'4\' height=\'3\' fill=\'%23f0f\'/%3E%3C/svg%3E" width="4" height="3" alt=""></div>')


def cards_children(browser):
    """Anything put straight into a flush, side or cover card keeps clear of the picture and the edges"""
    for width in ("20rem", "40rem"):
        page = open_page(browser, "index.html", 1100, saved={"version": "basic"}, reduced_motion="reduce")
        cards = []
        for kind in ("dp-card--flush", "dp-card--side", "dp-card--cover"):
            for body in (False, True):
                for picture_first in (True, False):
                    words = f'<div class="dp-card-body">{CARD_CHILDREN}</div>' if body else CARD_CHILDREN
                    inner = LOUD_PICTURE + words if picture_first else words + LOUD_PICTURE
                    cards.append(f'<article class="dp-card {kind}" data-k="{kind} body={body} picture-first={picture_first}">{inner}</article>')
        page.evaluate("([h, w]) => { document.body.innerHTML = `<div style='inline-size:${w};margin:16px;display:grid;gap:16px'>${h}</div>` }", ["".join(cards), width])
        page.wait_for_timeout(500)
        fails = page.evaluate("""() => {
            const fails = [];
            for (const card of document.querySelectorAll('[data-k]')) {
                const c = card.getBoundingClientRect(), media = card.querySelector(':scope > .dp-card-media').getBoundingClientRect();
                const flush = card.matches('.dp-card--flush'), cover = card.matches('.dp-card--cover'), side = card.matches('.dp-card--side');
                const beside = side && media.width < c.width - 2;
                const note = (what) => fails.push(`${card.dataset.k}: ${what}`);
                if (side && (c.width > 500) !== beside) note(`beside is ${beside}`);
                // A flush card's boxes run to its edges, so there it is the words that keep clear
                const boxes = [];
                if (flush) {
                    const walker = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
                    for (let text; (text = walker.nextNode());) {
                        if (!text.textContent.trim() || text.parentElement.closest('table')) continue;
                        const range = document.createRange();
                        range.selectNodeContents(text);
                        boxes.push([text.textContent.trim(), range.getBoundingClientRect(), 8]);
                    }
                } else {
                    const pad = parseFloat(getComputedStyle(card).paddingInlineStart);
                    for (const kid of card.querySelectorAll(':scope > :not(.dp-card-media)')) boxes.push([kid.className || kid.tagName, kid.getBoundingClientRect(), pad - 1]);
                }
                for (const [what, r, room] of boxes) {
                    if (r.left < c.left + room || r.right > c.right - room || r.top < c.top + room || r.bottom > c.bottom - room) note(`${what} touches an edge`);
                    if (!cover && !(r.right <= media.left - 4 || r.left >= media.right + 4 || r.bottom <= media.top - 4 || r.top >= media.bottom + 4)) note(`${what} touches the picture`);
                    if (cover && r.top - c.top < 150) note(`${what} is up on the picture`);
                }
                const kids = [...card.querySelectorAll(':scope > :not(.dp-card-media), :scope > .dp-card-body > *')].filter((kid) => !kid.matches('.dp-card-body'));
                for (let i = 1; i < kids.length; i++) {
                    // A foot keeps its air inside itself, as padding
                    if (kids[i].getBoundingClientRect().top + parseFloat(getComputedStyle(kids[i]).paddingTop) < kids[i - 1].getBoundingClientRect().bottom + 6) note(`no air before ${kids[i].className || kids[i].tagName}`);
                }
            }
            return fails;
        }""")
        check(f"cards {width}: any child of a flush, side or cover card keeps clear of the picture and edges", not fails, fails[:8])
        # On a cover card the words have the card's own surface behind them, all round
        shown = []
        for card in page.locator(".dp-card--cover").all():
            shot = base64.b64encode(card.screenshot()).decode()
            shown.append(card.evaluate("""async (card, shot) => {
                const image = new Image();
                image.src = 'data:image/png;base64,' + shot;
                await image.decode();
                const canvas = Object.assign(document.createElement('canvas'), { width: image.width, height: image.height }).getContext('2d', { willReadFrequently: true });
                canvas.drawImage(image, 0, 0);
                const c = card.getBoundingClientRect(), tops = [...card.querySelectorAll(':scope > :not(.dp-card-media)')].map((kid) => kid.getBoundingClientRect().top);
                const loud = (x, y) => { const [r, g, b] = canvas.getImageData(x, y, 1, 1).data; return r > 200 && g < 60 && b > 200; };
                let found = 0;
                // Down both margins and the middle, from just above the first word to the foot
                for (const x of [6, Math.round(c.width / 2), Math.round(c.width) - 7]) {
                    for (let y = Math.round(Math.min(...tops) - c.top) - 4; y < c.height - 30; y += 3) if (loud(x, y)) found += 1;
                }
                return [found, loud(Math.round(c.width / 2), 40)];
            }""", shot))
        check(f"cards {width}: a cover card shows its picture above the words and its surface behind them", shown and all(found == 0 and above for found, above in shown), shown)
        check(f"cards {width}: no errors with any child", not page.problems, page.problems[:2])
        page.context.close()


# Waits until the title of a focused card has risen all the way, for ten seconds at most. A fixed wait is
# too short when a busy machine draws no frames: the rise only starts with the next frame.
RISEN = """async (name) => {
    const card = document.getElementById(name), title = card.querySelector('.dp-card-title');
    const risen = () => getComputedStyle(title).transform.startsWith('matrix3d') && !title.getAnimations().length;
    const end = performance.now() + 10000;
    while (!risen() && performance.now() < end) await new Promise((done) => setTimeout(done, 50));
    const { overflow, transformStyle: style } = getComputedStyle(card);
    return { overflow, style, focus: card.matches(':has(:focus-visible)'), risen: risen() };
}"""


def cards_extras(browser):
    """A tilted side or cover card's words still rise, a loading one keeps its picture's place, and odd contents behave"""
    words = f'<div class="dp-card-body">{CARD_WORDS}</div>'
    kinds = ("dp-card--side", "dp-card--cover")
    page = open_page(browser, "index.html", 1100, saved={"version": "rendered"}, reduced_motion="no-preference")
    html = "".join(f'<ul class="dp-cards" style="--dp-card-lone-max:none;inline-size:{width}"><li><article id="{name}" class="dp-card {kind} dp-tilt">{CARD_PICTURE}{words}</article></li></ul>'
                   for name, kind, width in (("beside", kinds[0], "40rem"), ("cover", kinds[1], "20rem")))
    page.evaluate("(h) => { document.body.innerHTML = h }", html)
    page.wait_for_timeout(500)
    for name in ("beside", "cover"):
        title = page.locator(f"#{name} .dp-card-title")
        before = title.bounding_box()["width"]
        page.locator(f"#{name} .dp-link").focus()
        page.keyboard.press("Shift")
        found = page.evaluate(RISEN, name)
        after = title.bounding_box()["width"]
        # WebKit's boxes leave the perspective out, so only the other engines can measure the rise
        check(f"cards: a tilted {name} card's words rise", found == {"overflow": "visible", "style": "preserve-3d", "focus": True, "risen": True}
              and (ENGINE == "webkit" or after > before * 1.01), (found, before, after))
    page.context.close()

    page = open_page(browser, "index.html", 1100, saved={"version": "basic"}, reduced_motion="reduce")
    html = "".join(f'<div style="inline-size:{width}" data-dp-state="loading"><article class="dp-card {kind}">{CARD_PICTURE}{words}</article></div>'
                   for width, kind in (("40rem", kinds[0]), ("20rem", kinds[0]), ("20rem", kinds[1])))
    html += (f'<article id="bare" class="dp-card dp-card--cover">{CARD_WORDS}</article>'
             f'<div style="inline-size:40rem"><article id="stretched" class="dp-card dp-card--side" style="block-size:30rem">{CARD_PICTURE}{CARD_WORDS}</article></div>'
             f'<article id="pop" class="dp-card dp-card--side" popover>{CARD_PICTURE}<p class="dp-card-text">Short.</p></article>')
    page.evaluate("(h) => { document.body.innerHTML = h }", html)
    page.wait_for_timeout(500)
    found = page.evaluate("""() => {
        const rect = (el) => el.getBoundingClientRect();
        const places = [...document.querySelectorAll('[data-dp-state] .dp-card-media')].map((media) => [rect(media).height, parseFloat(getComputedStyle(media, '::before').height)]);
        const bare = document.getElementById('bare'), stretched = document.getElementById('stretched'), pop = document.getElementById('pop');
        const closed = getComputedStyle(pop).display;
        pop.showPopover();
        return {
            places, closed,
            bare: rect(bare.firstElementChild).top - rect(bare).top,
            foot: rect(stretched).bottom - rect(stretched.querySelector('.dp-card-action')).bottom,
            pop: [rect(pop).width, rect(pop.querySelector('.dp-card-media')).width],
        };
    }""")
    check("cards: a loading side or cover card keeps a place for its picture", len(found["places"]) == 3 and all(box > 100 and shape > 100 for box, shape in found["places"]), found["places"])
    check("cards: a cover card without a picture keeps no blank space", found["bare"] < 40, found["bare"])
    check("cards: the foot of a tall side card stays at the bottom", found["foot"] < 30, found["foot"])
    check("cards: a side popover is closed until opened, then wide enough for the picture beside", found["closed"] == "none" and found["pop"][1] < found["pop"][0] / 2, (found["closed"], found["pop"]))
    page.context.close()


def cards_around(browser):
    """What a card's layout must leave alone: closed popovers, narrow columns, menus and dialogs inside, and a foot's own size"""
    page = open_page(browser, "index.html", 1200, 800, saved={"version": "basic"}, reduced_motion="reduce")
    picture = '<div class="dp-card-media"><img alt="" src="data:image/gif;base64,R0lGODlhAQABAAAAACw="></div>'
    page.evaluate("(h) => { document.body.innerHTML = h }", "".join(
        f'<div class="dp-card {kind}" popover id="pop-{i}">{picture}<p>Words</p></div>' for i, kind in enumerate(("", "dp-card--side", "dp-card--cover", "dp-card--flush")))
        + "".join(f'<div class="dp-card {kind}" style="inline-size: 50rem">{picture}<p>Words</p><p>More</p><dialog class="dp-dialog" id="dialog-{i}">Sample</dialog></div>' for i, kind in enumerate(("dp-card--side", "dp-card--cover")))
        + f'<div id="narrow" style="display: flex; inline-size: 18rem">{f'<div style="flex: 1"><div class="dp-card dp-card--side">{picture}<p>Words</p></div></div>' * 2}</div>'
        + '<div class="dp-card dp-card--flush"><p>Words</p><button class="dp-button dp-card-action" id="flush-foot">Go</button></div>'
          '<div class="dp-card"><p>Words</p><button class="dp-button dp-card-action" id="plain-foot">Go</button></div>')
    shown = page.evaluate("[...document.querySelectorAll('[popover]')].filter((card) => card.getBoundingClientRect().height).map((card) => card.id)")
    check("cards: a closed popover card stays hidden in every layout", not shown, shown)
    page.evaluate("document.getElementById('pop-2').showPopover()")
    check("cards: a cover popover card shows once it opens", page.locator("#pop-2").is_visible())
    page.evaluate("document.getElementById('pop-2').hidePopover()")
    columns = page.evaluate("[...document.querySelectorAll('#narrow > div')].map((column) => column.getBoundingClientRect().width)")
    check("cards: side cards share a narrow row evenly", abs(columns[0] - columns[1]) < 1 and sum(columns) < 290, columns)
    for i, kind in enumerate(("side", "cover")):
        off = page.evaluate("""(id) => { const dialog = document.getElementById(id); dialog.showModal(); const box = dialog.getBoundingClientRect(); dialog.close();
            return [box.left + box.right - document.documentElement.clientWidth, box.top + box.bottom - innerHeight].map(Math.abs) }""", f"dialog-{i}")
        check(f"cards: a dialog written in a {kind} card opens in the middle", max(off) < 2, off)
    tops = [page.locator(f"#{name}-foot").evaluate("(foot) => getComputedStyle(foot).paddingBlockStart") for name in ("flush", "plain")]
    check("cards: a button as the foot gets no extra height from the air above it in a flush card", tops[0] == tops[1], tops)
    page.context.close()


def cards(browser):
    """Cards: a picture beside, above or behind by the card's own width, sizes, feet, and text on every surface"""
    cards_around(browser)
    for width, text, direction in (("50rem", "", "ltr"), ("50rem", "", "rtl"), ("20rem", "", "ltr"), ("20rem", "200%", "rtl")):
        page = open_page(browser, "index.html", 1280, saved={"version": "basic"})
        page.evaluate("([h, size]) => { document.documentElement.style.fontSize = size; document.body.innerHTML = h }", [cards_fixture(width, direction), text])
        page.wait_for_timeout(500)
        found = page.evaluate(CARD_BOXES)
        at, name = found["cards"], f"cards {width} {direction}{' 200% text' if text else ''}"
        near = lambda a, b: abs(a - b) < 1.5
        check(f"{name}: nothing spills out of a card", not found["spills"], found["spills"])
        check(f"{name}: a picture is cropped, never squashed", all(c["fit"] == "cover" and near(c["picture"]["width"], c["media"]["width"]) and near(c["picture"]["height"], c["media"]["height"]) for c in at.values()), at)
        stacked = lambda c: near(c["media"]["width"], c["card"]["width"]) and c["body"]["top"] >= c["media"]["bottom"] - 1 and c["media"]["height"] > c["card"]["width"] * 0.7
        check(f"{name}: a side card in a narrow column stacks", stacked(at["column"]), at["column"])
        if width == "20rem":
            check(f"{name}: every side card stacks in a narrow box", all(near(at[k]["media"]["width"], at[k]["card"]["width"]) for k in ("side", "end", "flush", "tall")), at)
        else:
            for key in ("side", "flush", "tall"):
                c = at[key]
                check(f"{name}: the {key} picture sits beside the words and meets the card's edges",
                      near(c["media"]["start"], c["card"]["start"]) and near(c["media"]["top"], c["card"]["top"]) and near(c["media"]["bottom"], c["card"]["bottom"])
                      and c["body"]["start"] > c["media"]["end"] - 1 and c["media"]["width"] < c["card"]["width"] / 2, c)
            c = at["end"]
            check(f"{name}: a picture written after the words sits at the end", near(c["media"]["end"], c["card"]["end"]) and c["body"]["end"] < c["media"]["start"] + 1 and near(c["media"]["top"], c["card"]["top"]), c)
            c = at["headed"]
            check(f"{name}: a head written before the picture joins the words beside it", near(c["media"]["top"], c["card"]["top"]) and c["body"]["start"] > c["media"]["end"] - 1, c)
        for key in ("cover", "cover-long", "cover-loose"):
            c = at[key]
            check(f"{name}: {key} has the picture across the card, behind the words", all(near(c["media"][side], c["card"][side]) for side in ("top", "start", "end")) and c["media"]["bottom"] > c["body"]["top"], c)
            check(f"{name}: {key} shows picture above the words", c["body"]["top"] - c["card"]["top"] >= 100, c)
        for row, feet in found["feet"].items():
            check(f"{name}: the feet of {row} stay at the bottom", all(abs(gap) <= 1 for gap, _ in feet), feet)
        one, two = found["two"]
        check(f"{name}: a second foot follows the first at the bottom", two["top"] - one["bottom"] < 20 and two["bottom"] > one["top"], found["two"])
        check(f"{name}: a side card without a body keeps air between its words", found["air"] >= 7, found["air"])
        compact, normal, roomy, tight, inside = found["pads"]
        check(f"{name}: compact, normal and roomy pad more each time, and flush follows", compact < normal < roomy and tight == compact and inside == normal, found["pads"])
        check(f"{name}: no errors", not page.problems, page.problems[:2])
        page.context.close()
    cards_children(browser)
    cards_extras(browser)
    cards_text(browser)
    check_controls(browser, "cards", "docs/card.html", 5)


def cards_text(browser):
    """Title, text, numbers and links read on every surface and layout, in every theme, look and version"""
    words = CARD_WORDS
    html = "".join(
        f'<div class="dp-card {surface}">{words}<div class="dp-card">{words}</div></div>'
        f'<div class="dp-card dp-card--cover {surface}">{CARD_PICTURE}<div class="dp-card-body">{words}</div></div>'
        f'<div class="dp-card dp-card--side {surface}">{CARD_PICTURE}<div class="dp-card-body">{words}</div></div>'
        for surface in ("", "dp-card--deep", "dp-card--spark"))
    page = open_page(browser, SHOP, reduced_motion="reduce")
    page.wait_for_timeout(500)
    found = page.evaluate("(html) => {" + COLOR_MATH + """
        document.body.innerHTML = html;
        const fails = new Set();
        let measured = 0;
        // The surface under a word: the first filled box around it, every color of it when it is a gradient
        const under = (el) => {
            for (let box = el; box; box = box.parentElement) {
                // A cover card's words sit on its panel, which carries the card's surface
                const style = getComputedStyle(box, box.matches('.dp-card--cover') ? '::after' : null);
                if (style.backgroundImage.startsWith('linear-gradient')) return (style.backgroundImage.match(/(?:rgba?|oklab|oklch|color)\\([^)]*\\)/g) || []).map(rgba);
                if (rgba(style.backgroundColor)[3] === 255) return [rgba(style.backgroundColor)];
            }
            return [];
        };
        eachSetting((version, name) => {
            for (const word of document.querySelectorAll('.dp-card :is(.dp-card-title, .dp-card-text, .dp-card-meta, .dp-link)')) {
                const surfaces = under(word);
                measured += 1;
                const low = Math.min(...surfaces.map((surface) => ratio(rgba(getComputedStyle(word).color), surface)));
                if (!surfaces.length || low < 4.5) fails.add(`${name} on ${word.closest('.dp-card').className}: ${word.className} ${low.toFixed(2)}`);
            }
        });
        return { measured, fails: [...fails] };
    }""", html)
    check("cards: text and numbers read on every surface, layout, theme, look and version", found["measured"] > 0 and not found["fails"], (found["measured"], found["fails"][:8]))
    page.context.close()


# Text and edges that sit on a surface at any level
DEPTH_WORDS = """<h3 class="dp-card-title" data-need="4.5">Title</h3><p class="dp-card-text" data-need="4.5">Muted text</p>
<p data-need="4.5"><a class="dp-link" href="#a">Link</a></p><input class="dp-input" aria-label="Sample" data-edge>"""
# The tones for wrong and right, which a color block has no colors of its own for
DEPTH_TONES = """<p data-need="4.5" style="color: var(--dp-danger)">Wrong</p><p data-need="4.5" style="color: var(--dp-ok)">Right</p>"""


def depth_fixture():
    """A card and a plain box at every level, alone and inside a deep and a spark card"""
    def row(holder, words):
        return "".join(f'<div class="dp-card" data-dp-depth="{level}" data-level="{level}" data-in="{holder} card">{words}</div>'
                       f'<div data-dp-depth="{level}" data-level="{level}" data-in="{holder} box">{words}</div>' for level in range(6))
    blocks = "".join(f'<div class="dp-card dp-card--{tone}">{row(tone, DEPTH_WORDS)}</div>' for tone in ("deep", "spark"))
    own = "".join(f'<div class="dp-card dp-card--{tone}" data-dp-depth="{level}" data-level="{level}" data-in="a {tone} card itself">{DEPTH_WORDS}'
                  f'<div class="dp-card">{DEPTH_WORDS}</div></div>' for tone in ("deep", "spark") for level in range(6))
    # A tray in a high box must not take that box's thickness
    tray = f'<div data-dp-depth="5"><div data-dp-depth="0" data-level="0" data-in="a tray in a topmost box">{DEPTH_WORDS}</div></div>'
    return row("page", DEPTH_WORDS + DEPTH_TONES) + blocks + own + tray


def depth_contrast(browser):
    """Text keeps 4.5:1 and a field's edge 3:1 on every level"""
    page = open_page(browser, SHOP, reduced_motion="reduce")
    page.wait_for_timeout(500)
    found = page.evaluate("(html) => {" + COLOR_MATH + """
        document.body.innerHTML = html;
        const fails = new Set();
        let lowText = [99, ''], lowEdge = [99, ''];
        // What can be behind the words: the surface's color, or for a flat one in Rendered, its veil over both ends of the wash
        const surfacesOf = (el) => {
            // A flat surface shows what it lies on: a colored card, or the page, whose color is a wash in Rendered
            let surface = el.closest('[data-dp-depth], .dp-card');
            while (surface && getComputedStyle(surface).backgroundColor === 'rgba(0, 0, 0, 0)') surface = surface.parentElement.closest('[data-dp-depth], .dp-card');
            if (surface) return [rgba(getComputedStyle(surface).backgroundColor)];
            return (document.documentElement.dataset.dpVersion === 'rendered' ? ['--dp-wash-from', '--dp-wash-to'] : ['--dp-ground']).map((name) => [...token(name).slice(0, 3), 255]);
        };
        const worst = (color, surfaces) => Math.min(...surfaces.map((under) => ratio(over(color, under), under)));
        eachSetting((version, name) => {
            for (const surface of document.querySelectorAll('[data-level]')) {
                const group = surface.dataset.in;
                for (const el of surface.querySelectorAll('[data-need]')) {
                    const text = el.querySelector('a') || el;
                    if (surfacesOf(el).some((under) => under[3] < 255)) fails.add(`${name} ${group} ${surface.dataset.level}: see-through`);
                    const value = worst(rgba(getComputedStyle(text).color), surfacesOf(el));
                    const where = `${name}, ${group} level ${surface.dataset.level}, ${el.textContent}`;
                    if (value < lowText[0]) lowText = [value, where];
                    if (value < 4.5) fails.add(`${where} ${value.toFixed(2)}`);
                }
                // A field on a flat surface on the page has the page itself behind it, as a field without a surface does
                for (const field of surface.querySelectorAll(surface.dataset.level === '1' && group.startsWith('page') ? '#none' : '[data-edge]')) {
                    const value = worst(rgba(getComputedStyle(field).borderTopColor), surfacesOf(field));
                    const where = `${name}, ${group} level ${surface.dataset.level}, field edge`;
                    if (value < lowEdge[0]) lowEdge = [value, where];
                    if (value < 3) fails.add(`${where} ${value.toFixed(2)}`);
                }
            }
        });
        return { fails: [...fails], lowText, lowEdge };
    }""", depth_fixture())
    note("depth: lowest text contrast", f"{found['lowText'][0]:.2f} on {found['lowText'][1]}")
    note("depth: lowest field edge contrast", f"{found['lowEdge'][0]:.2f} on {found['lowEdge'][1]}")
    check("depth: text and field edges read on every level", not found["fails"], (len(found["fails"]), found["fails"][:8]))
    page.context.close()


# Two themes of a page's own: a white ground with a greyer raised color, and a black one
DEPTH_THEMES = {
    "white": "--dp-ground:#fff;--dp-raised:#f1f1f3;--dp-sunken:#e4e4e8;--dp-ink:#111;--dp-muted:#555;--dp-line:#777;--dp-wash-from:#fff;--dp-wash-to:#fff",
    "black": "--dp-ground:#000;--dp-raised:#111;--dp-sunken:#222;--dp-ink:#eee;--dp-muted:#aaa;--dp-line:#777;--dp-wash-from:#000;--dp-wash-to:#000",
}
# Empty surfaces, with room round each for its side. No cast shadows, so only tone and edge can tell them apart.
DEPTH_ROWS = """<div style="display: grid; gap: 30px; padding: 30px; --dp-depth-lift: 0">""" + "".join(
    f'<div style="display: flex; gap: 30px">' + "".join(f'<div class="dp-card{tone}" data-dp-depth="{level}" data-row="{name}" style="inline-size: 60px; block-size: 50px; padding: 0"></div>' for level in range(6)) + "</div>"
    for name, tone in (("plain", ""), ("deep", " dp-card--deep"), ("spark", " dp-card--spark"))) + """
    <div data-dp-depth="0" id="tray" style="inline-size: 200px; padding: 20px"><div class="dp-card" id="lying" style="block-size: 50px"></div></div></div>"""

# Reads a screenshot: each surface's color, how far its edge reaches past it on the shaded side,
# and how wide a band lies inside its lit side. Differences are distances in OKLab.
DEPTH_DRAWN = "async ([data]) => {" + READ_SCREENSHOT + """
    const lab = (x, y) => {
        const [r, g, b] = [...context.getImageData(Math.round(x), Math.round(y), 1, 1).data].map((v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
        const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
        const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
        const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
        return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
    };
    const apart = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
    const run = (start, step, against) => { let n = 0; while (n < 8 && apart(lab(start[0] + step * n, start[1]), against) > 0.025) n += 1; return n; };
    // To the outer edge: a side the color of the page still ends in a line
    const reach = (x, y) => { const page = lab(x + 14, y); let far = 0; for (let n = 0; n < 8; n += 1) if (apart(lab(x + n, y), page) > 0.025) far = n + 1; return far; };
    const drawn = (el) => {
        const box = el.getBoundingClientRect(), middle = box.top + box.height / 2;
        const face = lab(box.left + box.width / 2, middle);
        const shade = lab(box.right + 1, middle);
        return { face, side: apart(shade, face) > 0.04 ? reach(box.right, middle) : 0, darker: shade[0] < face[0], inside: run([box.left, middle], 1, face), rim: run([box.right - 1, middle], -1, face) };
    };
    const rows = {};
    for (const el of document.querySelectorAll('[data-row]')) (rows[el.dataset.row] ||= []).push(drawn(el));
    const tray = document.getElementById('tray').getBoundingClientRect();
    return { rows, lying: apart(drawn(document.getElementById('lying')).face, lab(tray.left + 10, tray.top + tray.height / 2)) };
}"""


def depth_drawn(browser):
    """On the screen, with no shadows: each level has a visibly thicker side than the one below, or a visibly lighter tone"""
    page = open_page(browser, "depth-fixture.html", 800, 600, reduced_motion="reduce",
                     before=lambda p: p.route("**/depth-fixture.html", lambda route: route.fulfill(content_type="text/html",
                         body='<!DOCTYPE html><link rel="stylesheet" href="dist/depth-ui.css"><link rel="stylesheet" href="dist/depth-ui-rendered.css"><body>')))
    page.evaluate("(html) => { document.body.innerHTML = html; }", DEPTH_ROWS)
    settings = [(theme, look, version, more) for theme in ("fig", "orchard", "harbor") for look in ("light", "dark")
                for version in ("basic", "rendered") for more in (False, True)]
    settings += [(theme, look, version, False) for theme, look in (("white", "light"), ("black", "dark")) for version in ("basic", "rendered")]
    fails, smallest_side, smallest_tone = [], (99, ""), (99, "")
    for theme, look, version, more in settings:
        name = f"{theme} {look} {version}{' more contrast' if more else ''}"
        page.evaluate("""([theme, look, version, more, own]) => {
            const root = document.documentElement;
            Object.assign(root.dataset, { dpTheme: theme, dpLook: look, dpVersion: version });
            if (more) root.dataset.dpContrast = 'more'; else delete root.dataset.dpContrast;
            root.style.cssText = own;
        }""", [theme, look, version, more, DEPTH_THEMES.get(theme, "")])
        found = page.evaluate(DEPTH_DRAWN, [base64.b64encode(page.screenshot()).decode()])
        if found["lying"] < 0.03:
            fails.append(f"{name}: a card lying in a sunken tray is {found['lying']:.3f} from it")
        for row, levels in found["rows"].items():
            for level, (low, high) in enumerate(zip(levels, levels[1:])):
                where = f"{name}, {row}, levels {level} and {level + 1}"
                tone = sum((a - b) ** 2 for a, b in zip(low["face"], high["face"])) ** 0.5
                side = high["side"] - low["side"]
                if level == 0:  # sunken is told by the band inside its shaded side, or the lit edge across from it
                    if max(low["inside"] - high["inside"], low["rim"] - high["rim"]) < 1 and tone < 0.02:
                        fails.append(f"{where}: no edge inside the sunken one")
                    continue
                if side < 1 and tone < 0.02:
                    fails.append(f"{where}: side {low['side']}px then {high['side']}px, tone {tone:.3f}")
                if high["face"][0] < low["face"][0] - 0.004:
                    fails.append(f"{where}: the higher one is darker")
                if high["side"] and high["face"][0] > 0.1 and not high["darker"] and not more:  # nothing is darker than a black face
                    fails.append(f"{where}: the side is lighter than the face, though the light comes from the other corner")
                smallest_side = min(smallest_side, (side, where))
                smallest_tone = min(smallest_tone, (tone, where))
    note("depth: smallest step in side thickness above flat", f"{smallest_side[0]}px at {smallest_side[1]}")
    note("depth: smallest step in tone above flat", f"{smallest_tone[0]:.3f} at {smallest_tone[1]}")
    check(f"depth: neighbouring levels differ as drawn, in {len(settings)} settings", not fails, (len(fails), fails[:8]))
    page.context.close()


# Parts written in odd ways: closed ones stay closed, and nothing but the look changes
DEPTH_PARTS = """<div id="plain" class="dp-card">Plain</div>
<div class="dp-card" id="wrong" data-dp-depth="9">Not a level</div>
<div id="surface" data-dp-depth="3">
  <div popover class="dp-menu" role="menu" id="menu" data-dp-depth="4"><button type="button" class="dp-menu-item">Sample</button></div>
  <dialog class="dp-dialog" id="dialog" data-dp-depth="5" aria-label="Sample"><p>Sample</p></dialog>
  <div class="dp-card" popover id="pop" data-dp-depth="2">Sample</div>
  <div class="dp-card" hidden id="gone" data-dp-depth="2">Sample</div>
  <p id="inner">No level of its own</p>
  <div data-dp-depth="0" id="nested">Sunken inside lifted</div>
</div>
<header class="dp-nav" id="bar" data-dp-depth="4"><a class="dp-nav-brand" href="#a">Sample</a></header>
<div class="dp-card dp-card--deep"><div data-dp-theme="harbor" data-dp-depth="3" id="themed">Its own theme</div></div>
<div data-dp-theme="harbor" data-dp-depth="3" id="alone">Its own theme</div>
<header class="dp-nav dp-nav--plain" id="plain-bar" data-dp-depth="3"><a class="dp-nav-brand" href="#a">Sample</a></header>
<div class="dp-hero-note" id="note" data-dp-depth="3">Sample</div>
<div class="dp-card" data-dp-depth="0" id="tray-card">Sample</div>
<div data-dp-depth="4" id="box-with-tables">
  <div class="dp-table-scroll"><table class="dp-table dp-table--sticky"><thead><tr><th id="own-head">Sample</th></tr></thead></table></div>
  <div class="dp-card-body"><div class="dp-table-scroll"><table class="dp-table dp-table--sticky"><thead><tr><th id="body-head">Sample</th></tr></thead></table></div></div>
  <dialog class="dp-dialog" open style="position: static"><div class="dp-table-scroll"><table class="dp-table dp-table--sticky"><thead><tr><th id="dialog-head">Sample</th></tr></thead></table></div></dialog>
  <div class="dp-toast"><div class="dp-table-scroll"><table class="dp-table dp-table--sticky"><thead><tr><th id="toast-head">Sample</th></tr></thead></table></div></div>
</div>"""

DEPTH_LOOK = """(id) => { const s = getComputedStyle(document.getElementById(id));
    return { fill: s.backgroundColor, ink: s.color, edge: s.borderTopWidth + ' ' + s.borderTopStyle, color: s.borderBottomColor,
             shadow: s.boxShadow, z: s.zIndex, shown: s.display !== 'none' }; }"""


def depth_edges(browser):
    """Flat words never lie on a bare picture, and browsers without light-dark() keep every edge"""
    page = open_page(browser, "index.html", reduced_motion="reduce")
    page.evaluate("""() => { document.body.innerHTML = '<div class="dp-card dp-card--cover" data-dp-depth="1" id="cover"><div class="dp-card-media"></div><p>Words</p></div>'; }""")
    fill = page.evaluate("getComputedStyle(document.getElementById('cover'), '::after').backgroundColor")
    check("depth: a flat cover card keeps the panel behind its words", fill != "rgba(0, 0, 0, 0)", fill)
    page.context.close()
    old = (ROOT / "dist" / "depth-ui.css").read_text(encoding="utf-8").replace("light-dark(#fff, #000)", "not-a-function(#fff, #000)").replace("light-dark(", "not-a-function(")
    page = open_page(browser, "index.html", saved={"contrast": "more"}, reduced_motion="reduce",
                     before=lambda p: p.route("**/dist/depth-ui.css*", lambda route: route.fulfill(body=old, content_type="text/css")))
    page.evaluate("""() => { document.documentElement.dataset.dpContrast = 'more'; document.body.innerHTML = [0, 1, 2, 3, 4, 5].map((n) => `<div class="dp-card" data-dp-depth="${n}">${n}</div>`).join(''); }""")
    bare = page.evaluate("[...document.querySelectorAll('[data-dp-depth]')].filter((el) => getComputedStyle(el).boxShadow === 'none').map((el) => el.dataset.dpDepth)")
    check("depth: every level has its edge without light-dark(), with more contrast", not bare, bare)
    page.context.close()


def depth(browser):
    """data-dp-depth: six levels that read, on any surface, without opening, hiding or stacking anything"""
    depth_contrast(browser)
    depth_drawn(browser)
    depth_edges(browser)
    for version in ("basic", "rendered"):
        page = open_page(browser, "docs/depth.html", saved={"version": version}, reduced_motion="reduce")
        page.wait_for_timeout(500)
        page.evaluate("(html) => { document.body.innerHTML = html; }", DEPTH_PARTS)
        look = lambda ident: page.evaluate(DEPTH_LOOK, ident)
        plain, wrong = look("plain"), look("wrong")
        check(f"depth {version}: a value that isn't a level leaves the card as it was", wrong == plain, (plain, wrong))
        check(f"depth {version}: a card without a level has no edge", plain["edge"] == "0px none", plain)
        check(f"depth {version}: closed menus, dialogs, popovers and hidden cards stay away", not any(look(i)["shown"] for i in ("menu", "dialog", "pop", "gone")))
        check(f"depth {version}: a level never sets the stacking order", all(look(i)["z"] == "auto" for i in ("surface", "nested", "wrong")))
        check(f"depth {version}: what is inside gets no level of its own", look("inner")["edge"] == "0px none" and look("inner")["shadow"] == "none", look("inner"))
        check(f"depth {version}: a level inside a level keeps its own", look("nested")["fill"] != look("surface")["fill"] and "inset" in look("nested")["shadow"], (look("surface"), look("nested")))
        fill = look("box-with-tables")["fill"]
        check(f"depth {version}: a sticky head straight in a leveled box or its body takes the box's tone", look("own-head")["fill"] == fill == look("body-head")["fill"], (fill, look("own-head"), look("body-head")))
        check(f"depth {version}: a sticky head in another surface inside it keeps its own", fill not in (look("dialog-head")["fill"], look("toast-head")["fill"]), (fill, look("dialog-head"), look("toast-head")))
        glass = [page.evaluate(f"getComputedStyle(document.getElementById('{i}'), '::before').content") for i in ("plain-bar", "note", "bar")]
        check(f"depth {version}: no glass lies over a level", glass == ["none"] * 3, glass)
        check(f"depth {version}: a box with a theme of its own looks the same in a deep card as outside", look("themed") == look("alone"), (look("themed"), look("alone")))
        for ident, opener in (("menu", "showPopover"), ("dialog", "showModal"), ("pop", "showPopover")):
            page.evaluate(f"document.getElementById('{ident}').{opener}()")
            open_look = look(ident)
            check(f"depth {version}: an open {ident} takes its level", open_look["shown"] and open_look["shadow"].count("inset") == 2 and "0px 0px 0px 1px" in open_look["shadow"], open_look)
            page.evaluate(f"document.getElementById('{ident}').{'close' if ident == 'dialog' else 'hidePopover'}()")
        if version == "basic":
            bar, deep = page.evaluate("() => {" + COLOR_MATH + """
                return [rgba(getComputedStyle(document.getElementById('bar')).backgroundColor), token('--dp-deep')];
            }""")
            check("depth: the navigation bar keeps its color", all(abs(a - b) < 3 for a, b in zip(bar, deep)), (bar, deep))
        page.evaluate("document.getElementById('surface').style.setProperty('--dp-depth-lift', '0')")
        flat = look("surface")["shadow"]
        check(f"depth {version}: --dp-depth-lift 0 casts nothing", flat.count("0px 0px 0px 0px") >= 2, flat)
        page.context.close()
    for look in ("light", "dark"):
        page = open_page(browser, "docs/depth.html", color_scheme=look, forced_colors="active", reduced_motion="reduce")
        page.wait_for_timeout(300)
        if page.evaluate("matchMedia('(forced-colors: active)').matches"):
            page.evaluate("(html) => { document.body.innerHTML = html; }", depth_fixture())
            edges = page.evaluate("""() => [...document.querySelectorAll('[data-level]')].filter((el) => {
                const s = getComputedStyle(el), level = Number(el.dataset.level), side = `${1 + Math.max(level - 1, 0)}px`;
                return s.borderTopWidth !== '1px' || s.borderRightWidth !== side || s.borderBottomWidth !== side
                    || s.borderTopStyle !== (level === 0 ? 'dashed' : 'solid') || s.borderTopColor === s.backgroundColor; }).length""")
            check(f"depth: forced colors, {look}: the border tells each level, dashed when sunken", edges == 0, edges)
        else:
            note(f"depth: {ENGINE} has no forced colors, so the edges are not measured")
        page.context.close()


# The fixed and sticky things on the page, found once for each walk
FIND_STUCK = """() => { window.__stuck = [...document.querySelectorAll('body *')].filter((e) => ['fixed', 'sticky'].includes(getComputedStyle(e).position)) }"""
# What hides the focused element: null when nothing does. The page's scroll
# padding leaves room between the bars. An element taller than that has to show
# one end with its focus ring, or fill the room, as WebKit centers a tall one.
# A text area has to show its start: Chrome and WebKit only bring the line you type on into view.
FOCUS_COVERED = """async () => {
    // WebKit scrolls to the focused element a frame later
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
    const at = document.activeElement;
    // a choice hides its input, and its label is what the visitor sees
    const seen = (at.getBoundingClientRect().width < 4 && at.closest('label')) || at;
    const box = seen.getBoundingClientRect();
    const name = (e) => e.localName + [...e.classList].map((c) => '.' + c).join('');
    const found = (by) => [name(seen), (seen.textContent || seen.ariaLabel || '').trim().slice(0, 30), by, Math.round(box.top)];
    // the part the window and its own scroll boxes show: what they cut off, nothing covers
    const shown = { left: Math.max(box.left, 0), right: Math.min(box.right, innerWidth), top: Math.max(box.top, 0), bottom: Math.min(box.bottom, innerHeight) };
    const padding = getComputedStyle(document.documentElement);
    const start = parseFloat(padding.scrollPaddingTop) || 0, end = innerHeight - (parseFloat(padding.scrollPaddingBottom) || 0);
    let room = end - start, width = innerWidth;
    for (let e = seen.parentElement; e !== document.body; e = e.parentElement) {
        if (getComputedStyle(e).overflowY === 'visible') continue;
        const o = e.getBoundingClientRect();
        shown.left = Math.max(shown.left, o.left); shown.right = Math.min(shown.right, o.right);
        shown.top = Math.max(shown.top, o.top); shown.bottom = Math.min(shown.bottom, o.bottom);
        room = Math.min(room, o.height); width = Math.min(width, o.width);
    }
    const isTall = box.height > room, isTextArea = seen.localName === 'textarea';
    if (shown.right - shown.left < Math.min(box.width, width) - 1) {
        const table = seen.closest('.dp-table-scroll');
        return found(table && table.scrollWidth > table.clientWidth ? 'the side of its table' : 'an edge at its side');
    }
    if (shown.bottom - shown.top < (isTall || isTextArea ? 1 : box.height - 1)) return found('an edge');
    const others = window.__stuck.filter((over) => !over.contains(seen) && !seen.contains(over));
    if (isTall || isTextArea) {
        const middle = (shown.left + shown.right) / 2;
        const clear = (from, to) => {
            for (let y = from; y < to; y++) {
                const hit = document.elementFromPoint(middle, y);
                if (!hit || others.some((over) => over.contains(hit))) return false;
            }
            return true;
        };
        if (isTall && box.top <= start + 1 && box.bottom >= end - 1) return clear(start + 1, start + 22) ? null : found('all over');
        // a line of it, and 5px for the ring outside
        const startShows = box.top > shown.top - 1 && clear(box.top - 5, box.top + 16);
        const endShows = !isTextArea && box.bottom < shown.bottom + 1 && clear(box.bottom - 16, box.bottom + 5);
        return startShows || endShows ? null : found('at both ends');
    }
    const by = others.filter((over) => {
        const o = over.getBoundingClientRect();
        const left = Math.max(shown.left, o.left), right = Math.min(shown.right, o.right);
        const top = Math.max(shown.top, o.top), bottom = Math.min(shown.bottom, o.bottom);
        if (right - left < 1 || bottom - top < 1) return false;
        // outside a rounded corner the page behind shows, and that covers nothing
        const radius = Math.min(parseFloat(getComputedStyle(seen).borderTopLeftRadius) || 0, box.width / 2, box.height / 2);
        const inside = (x, y) => Math.max(box.left + radius - x, x - box.right + radius, 0) ** 2
            + Math.max(box.top + radius - y, y - box.bottom + radius, 0) ** 2 <= radius ** 2;
        return [0.2, 0.5, 0.8].some((x) => [0.2, 0.5, 0.8].some((y) => {
            const at = [left + (right - left) * x, top + (bottom - top) * y];
            const hit = inside(...at) && document.elementFromPoint(...at);
            return hit && over.contains(hit) && !seen.contains(hit);
        }));
    });
    return by.length ? found(by.map(name).join(' ')) : null;
}"""


def walk_focus(page, key):
    """Presses Tab or Shift+Tab to the end of the page: the stops, and those that are covered"""
    page.evaluate(FIND_STUCK)
    stops, covered = 0, []
    for _ in range(900):
        page.keyboard.press(key)
        state = page.evaluate("""(key) => { const e = document.activeElement;
            if (!e || e === document.body) return 'body';
            if (e.dataset.walked === key) return 'seen';
            e.dataset.walked = key; return 'new'; }""", key)
        if state == "seen" or (state == "body" and stops):
            break
        if state == "new":
            stops += 1
            found = page.evaluate(FOCUS_COVERED)
            if found:
                covered.append(found)
    return stops, covered


def focus_fixture(bar, sidebar):
    """A page with everything that stays put: the panel button, a bar at the top or a tab bar, a sticky sidebar and table head"""
    links = "".join(f'<li><a class="dp-sidebar-link" href="#main"><span class="dp-sidebar-label">Section {n}</span></a></li>' for n in range(1, 21))
    rows = "".join(f'<tr><th scope="row">Item {n}</th><td><button type="button">Edit {n}</button></td></tr>' for n in range(1, 30))
    fields = "".join(f'<p><label class="dp-field">Field {n}<input class="dp-input"></label></p>'
                     f'<p><button type="button" class="dp-button" style="inline-size: 100%">Wide {n}</button></p>'
                     f'<p style="text-align: end"><a href="#main">At the end {n}</a></p>' for n in range(1, 9))
    top = """<header class="dp-nav"><a class="dp-nav-brand" href="#main">Sample</a>
        <button type="button" class="dp-nav-toggle" popovertarget="menu">Menu</button>
        <nav class="dp-nav-menu" id="menu" popover aria-label="Main"><ul class="dp-nav-links"><li><a href="#main">Home</a></li></ul></nav></header>"""
    tabs = '<nav class="dp-nav dp-nav--bottom" aria-label="Tabs"><ul class="dp-nav-links">' + "".join(
        f'<li><a href="#main">{name}</a></li>' for name in ("Home", "Search", "Orders", "Account")) + "</ul></nav>"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
    <title>Focus</title><script src="dist/js/head.js"></script><link rel="stylesheet" href="dist/depth-ui.css">
    <link rel="stylesheet" href="dist/depth-ui-rendered.css"></head><body><a class="dp-skip" href="#main">Skip</a>{top if 'top' in bar else ''}
    <div class="dp-wrap dp-sidebar-layout"><aside class="dp-sidebar dp-sidebar--sticky {sidebar}" aria-label="Sections">
    <nav class="dp-sidebar-nav" aria-label="Sections"><ul class="dp-sidebar-list">{links}</ul></nav></aside>
    <main id="main"><h1>Sample</h1>{fields}<div class="dp-table-scroll" tabindex="0" role="region" aria-label="Items"><table class="dp-table dp-table--sticky"><thead><tr><th scope="col">Name</th>
    <th scope="col">Action</th></tr></thead><tbody>{rows}</tbody></table></div>{fields}</main></div>{tabs if 'tabs' in bar else ''}
    <script type="module">import * as dp from './dist/js/depth-ui.js'; dp.start();</script></body></html>"""


FOCUS_WINDOWS = ((320, 640), (768, 800), (1280, 720))
FOCUS_PAGES = [SHOP, "docs/toast.html", "docs/table.html", "docs/sidebar.html"]


# At 320px with 200% text these are wider than the box around them. So is the Copy button of every docs page.
WIDER_THAN_THEIR_BOX = {"docs/toast.html": (".dp-toast-action", ".dp-close"), "docs/sidebar.html": (".dp-sidebar-link",)}


def is_known_cut(stop, path, width, text):
    """Whether a stop is cut off at its side the way it was in 0.5.0: a sort button in a table that scrolls sideways,
    which Chrome leaves where it is while a part shows, or one of the controls that are wider than their box"""
    name, words, by, _ = stop
    if by == "the side of its table":
        return ".dp-table-sort" in name
    is_copy = path.startswith("docs/") and words == "Copy"
    is_wider = is_copy or any(part in name for part in WIDER_THAN_THEIR_BOX.get(path, ()))
    return by == "an edge at its side" and width == 320 and text == "200" and is_wider


def focus(browser):
    """No focused control is covered by the panel button, a bar, a sticky sidebar or a sticky table head.
    --window walks at some of the widths only, and --whole-walk walks every docs page too."""
    fixtures = {f"focus fixture: {bar} {side or 'start'}": focus_fixture(bar, side)
                for bar, side in (("top", ""), ("top", "dp-sidebar--end"), ("tabs", ""), ("top tabs", "dp-sidebar--end"))}
    whole = "--whole-walk" in sys.argv
    pages = [*fixtures, *(["index.html", "examples/coffee-shop/about.html", "examples/coffee-shop/menu.html", SHOP, *DOCS] if whole else FOCUS_PAGES)]
    # 200% is the browser's own text size, which only Chrome can be told here
    texts = ("", "150", "200") if ENGINE == "chrome" else ("", "150")
    for path in pages:
        for version in VERSIONS:
            for width, height in (window for window in FOCUS_WINDOWS if window[0] in WIDTHS):
                for text in texts:
                    if not whole and path not in fixtures and (text == "150" or version == "rendered"):
                        continue
                    html = fixtures.get(path)
                    page = open_page(browser, "focus-fixture.html" if html else path, width, height, saved={"version": version, "text": "" if text == "200" else text},
                                     reduced_motion="reduce", before=html and (lambda p: p.route("**/focus-fixture.html", lambda route: route.fulfill(body=html, content_type="text/html"))))
                    if text == "200":
                        page.context.new_cdp_session(page).send("Page.setFontSizes", {"fontSizes": {"standard": 32}})
                    page.wait_for_timeout(400)
                    for key in ("Tab", "Shift+Tab"):
                        stops, covered = walk_focus(page, key)
                        known = [stop for stop in covered if is_known_cut(stop, path, width, text)]
                        covered = [stop for stop in covered if stop not in known]
                        setting = f"focus: {path} {version} {width}px {text or '100'}% {key}"
                        if known:
                            note(f"{setting}: {len(known)} of {stops} cut off at a side, for a reason we know")
                        check(f"{setting}: nothing covered", stops and not covered, f"{len(covered)} of {stops}: {covered[:4]}")
                    page.context.close()


def focus_moves(browser):
    """The same in a long dialog, beside a tab bar and with an open toast, and Tab brings what is half hidden into view"""
    dialog_fields(browser, focus_fixture("top", ""))
    tab_reveals(browser, focus_fixture("top", ""))
    tab_bar_clear(browser, focus_fixture("tabs", ""))
    toast_clear(browser, focus_fixture("tabs", ""))


def dialog_fields(browser, html):
    """In a dialog with a form longer than the window, every field you Tab to shows whole"""
    page = open_page(browser, "focus-fixture.html", 320, 640, reduced_motion="reduce",
                     before=lambda p: p.route("**/focus-fixture.html", lambda route: route.fulfill(body=html, content_type="text/html")))
    page.evaluate("""() => {
        const fields = Array.from({ length: 12 }, (_, n) => `<label class="dp-field">Field ${n + 1}<input class="dp-input"></label>`).join('');
        document.body.insertAdjacentHTML('beforeend', `<dialog class="dp-dialog" aria-label="Sample"><div class="dp-dialog-body">${fields}</div></dialog>`);
        document.querySelector('.dp-dialog').showModal();
    }""")
    for key in ("Tab", "Shift+Tab"):
        stops, covered = walk_focus(page, key)
        check(f"focus: {key} in a long dialog shows every field whole", stops >= 11 and not covered, f"{len(covered)} of {stops}: {covered[:4]}")
    page.context.close()


def tab_reveals(browser, html):
    """Tab brings a control that shows only in part wholly into view, also in Firefox, which leaves it there; a click
    never scrolls. Every browser stands in for Firefox: it says it is one, and its own scroll to the focus is stopped."""
    page = open_page(browser, "focus-fixture.html", 768, 800, reduced_motion="reduce", before=lambda p: (
        p.add_init_script("CSS.supports = () => true"),
        p.route("**/focus-fixture.html", lambda route: route.fulfill(body=html, content_type="text/html"))))
    page.wait_for_timeout(400)
    page.evaluate(FIND_STUCK)
    page.evaluate("""() => {
        // puts the first one at the bar, or the last one at the window's end, with this much of it showing
        window.place = (selector, at, shows) => {
            document.activeElement.blur();
            window.next = [...document.querySelectorAll(selector)].at(at === 'bar' ? 0 : -1);
            const box = next.getBoundingClientRect(), bar = document.querySelector('.dp-nav').getBoundingClientRect().bottom;
            scrollBy({ top: at === 'bar' ? box.bottom - bar - shows : box.top - innerHeight + shows, behavior: 'instant' });
        };
        document.addEventListener('keydown', (event) => {
            if (event.key === 'Tab') { event.preventDefault(); next.focus({ preventScroll: true }); }
        });
    }""")
    for selector in ("main .dp-button", "main .dp-input", "main p a", ".dp-table-scroll"):
        for at in ("bar", "end"):
            for shows in (0, 10):
                page.evaluate("(where) => place(...where)", [selector, at, shows])
                if at == "bar":
                    page.evaluate("next.focus({ preventScroll: true })")
                    check(f"focus: the check itself sees {selector} with {shows}px showing", page.evaluate(FOCUS_COVERED))
                    page.evaluate("next.blur()")
                else:
                    room = page.evaluate("Math.round(innerHeight - next.getBoundingClientRect().top)")
                    check(f"focus: {selector} starts with {shows}px showing at the end", abs(room - shows) < 2, room)
                page.keyboard.press("Tab")
                found = page.evaluate(FOCUS_COVERED)
                check(f"focus: Tab brings {selector} with {shows}px showing at the {at} into view", not found, found)
    # In a box of its own that scrolls, only that box moves: here a sticky sidebar and a dialog
    page.evaluate("""() => {
        document.body.insertAdjacentHTML('beforeend', `<dialog class="dp-dialog"><div class="dp-dialog-body" style="max-block-size: 200px; overflow-y: auto">
            <p style="block-size: 400px"></p><button type="button">In a dialog</button><p style="block-size: 400px"></p></div></dialog>`);
        // puts it at the end of its box, with this much of it showing
        window.placeIn = (element, box, shows) => {
            document.activeElement.blur();
            window.next = element;
            box.scrollBy({ top: element.getBoundingClientRect().top - box.getBoundingClientRect().bottom + shows, behavior: 'instant' });
        };
        window.look = () => { const a = next.getBoundingClientRect(), b = next.closest('.dp-sidebar, .dp-dialog-body').getBoundingClientRect();
            return [a.top >= b.top - 1 && a.bottom <= b.bottom + 1, Math.round(scrollY)]; };
        scrollTo({ top: 700, behavior: 'instant' });
    }""")
    for shows in (0, 10):
        page.evaluate("(shows) => placeIn(document.querySelectorAll('.dp-sidebar-link')[15], document.querySelector('.dp-sidebar'), shows)", shows)
        page.keyboard.press("Tab")
        page.wait_for_timeout(100)
        check(f"focus: Tab brings a sidebar link with {shows}px showing into view, and the page stays", page.evaluate("look()") == [True, 700], page.evaluate("look()"))
    # wholly in view in its box, but low on the window, where the page keeps its room for the panel button
    page.evaluate("""() => { document.activeElement.blur(); const end = document.querySelector('.dp-sidebar').getBoundingClientRect().bottom;
        window.next = [...document.querySelectorAll('.dp-sidebar-link')].findLast((link) => link.getBoundingClientRect().bottom <= end); }""")
    page.keyboard.press("Tab")
    page.wait_for_timeout(100)
    check("focus: Tab to a sidebar link that shows already moves nothing", page.evaluate("look()") == [True, 700], page.evaluate("look()"))
    # below other content it isn't stuck yet, and then the page has to move
    page.evaluate("""() => { document.activeElement.blur(); document.querySelector('.dp-sidebar-layout').style.marginBlockStart = '1200px';
        window.next = document.querySelector('.dp-sidebar-link'); scrollTo({ top: 0, behavior: 'instant' });
        scrollBy({ top: next.getBoundingClientRect().top - innerHeight + 8, behavior: 'instant' }); }""")
    page.keyboard.press("Tab")
    found = page.evaluate(FOCUS_COVERED)
    check("focus: Tab brings a link into view in a sidebar that isn't stuck yet", not found, found)
    page.evaluate("""() => { document.querySelector('.dp-sidebar-layout').style.marginBlockStart = '';
        scrollTo({ top: 700, behavior: 'instant' }); document.querySelector('.dp-dialog').showModal(); }""")
    for shows in (0, 10):
        page.evaluate("(shows) => placeIn(document.querySelector('.dp-dialog button'), document.querySelector('.dp-dialog-body'), shows)", shows)
        page.keyboard.press("Tab")
        page.wait_for_timeout(100)
        check(f"focus: Tab brings a button with {shows}px showing in a dialog into view, and the page stays", page.evaluate("look()") == [True, 700], page.evaluate("look()"))
    page.evaluate("document.querySelector('.dp-dialog').close()")
    # A sticky head sticks to its table, so its buttons do go under the bar
    page.evaluate("""() => { document.querySelector('.dp-table th').innerHTML = '<button type="button" id="sort">Name</button>'; place('#sort', 'bar', 10); }""")
    page.keyboard.press("Tab")
    found = page.evaluate(FOCUS_COVERED)
    check("focus: Tab brings a button in a sticky table head out from under the bar", not found, found)
    # A click on what still shows of it, and Tab inside what stays put, leave the page where it is
    page.evaluate("place('main .dp-button', 'bar', 20)")
    before = page.evaluate("scrollY")
    box = page.evaluate("() => { const box = next.getBoundingClientRect(); return [box.left + 20, box.bottom - 6]; }")
    page.mouse.click(*box)
    page.wait_for_timeout(100)
    check("focus: a click on a partly covered button never scrolls", page.evaluate("[document.activeElement === next || document.activeElement === document.body, scrollY]") == [True, before])
    page.evaluate("document.activeElement.blur(); next = document.querySelector('.dp-nav a')")
    page.keyboard.press("Tab")
    page.wait_for_timeout(100)
    check("focus: Tab inside the bar never scrolls", page.evaluate("[document.activeElement === next, scrollY]") == [True, before])
    page.context.close()


def tab_bar_clear(browser, html):
    """Halfway down a page with a tab bar, neither the panel button nor a toast lies over a tab. The window
    starts too short for a stuck bar, so this also covers a window that only grows taller."""
    for width, height in FOCUS_WINDOWS:
        page = open_page(browser, "focus-fixture.html", width, 480, reduced_motion="reduce",
                         before=lambda p: p.route("**/focus-fixture.html", lambda route: route.fulfill(body=html, content_type="text/html")))
        page.wait_for_timeout(400)
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(200)
        under = page.evaluate("""async () => {
            const dp = await import('/dist/js/depth-ui.js');
            dp.toast('Sample message');
            scrollTo({ top: document.body.scrollHeight / 2, behavior: 'instant' });
            await new Promise((done) => setTimeout(done, 300));
            return [...document.querySelectorAll('.dp-nav--bottom a')].flatMap((tab) => {
                const r = tab.getBoundingClientRect();
                return [0.1, 0.5, 0.9].map((x) => document.elementFromPoint(r.left + r.width * x, r.top + r.height / 2))
                    .filter((hit) => !tab.contains(hit)).map((hit) => `${tab.textContent} under ${hit.className}`);
            });
        }""")
        check(f"focus: {width}px: nothing floats over the tab bar", not under, under[:4])
        page.context.close()


def toast_clear(browser, html):
    """An open toast does not cover what has focus, and leaves none of its scroll padding behind"""
    page = open_page(browser, "focus-fixture.html", 320, 640, reduced_motion="reduce",
                     before=lambda p: p.route("**/focus-fixture.html", lambda route: route.fulfill(body=html, content_type="text/html")))
    page.wait_for_timeout(400)
    # room past the last stop, so every one of them can be scrolled clear
    page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        document.querySelector('main').insertAdjacentHTML('beforeend', '<div style="block-size: 100vh"></div>');
        dp.toast('A sample message');
    }""")
    page.wait_for_timeout(200)
    stops, covered = walk_focus(page, "Tab")
    check("focus: 320px: an open toast covers nothing you Tab to", stops and not covered, f"{len(covered)} of {stops}: {covered[:4]}")
    page.context.close()

    # On a short screen the tab bar isn't stuck, so a toast opened there moves up when the window gets taller.
    # The panel button's own room would hide a miss, so it goes.
    page = open_page(browser, "focus-fixture.html", 320, 480, reduced_motion="reduce",
                     before=lambda p: p.route("**/focus-fixture.html", lambda route: route.fulfill(body=html, content_type="text/html")))
    page.wait_for_timeout(400)
    page.evaluate("""async () => {
        document.querySelectorAll('.dp-panel-button, .dp-panel').forEach((part) => part.remove());
        const dp = await import('/dist/js/depth-ui.js');
        dp.toast('A sample message');
    }""")
    page.wait_for_timeout(200)
    page.set_viewport_size({"width": 320, "height": 800})
    page.wait_for_timeout(200)
    room, needed = page.evaluate("""() => [parseFloat(getComputedStyle(document.documentElement).scrollPaddingBottom),
        innerHeight - document.querySelector('.dp-toasts').getBoundingClientRect().top]""")
    check("focus: the page keeps room for a toast when the window gets taller", room >= needed, (room, needed))
    page.context.close()

    page = open_page(browser, "docs/toast.html")
    page.wait_for_timeout(300)
    found = page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        document.querySelectorAll('.dp-panel-button, .dp-panel').forEach((part) => part.remove());
        const read = () => getComputedStyle(document.documentElement).scrollPaddingBottom;
        const next = () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
        const before = read();
        const item = dp.toast('Sample');
        await next();
        const open = read();
        await dp.hide(item);
        await next();
        const closed = read();
        const kept = dp.toast('Sample');
        await next();
        document.querySelector('.dp-toasts').remove(); // as a router that swaps the page does: the toast stays
        await next();
        const swapped = [read(), kept.isConnected];
        await dp.hide(kept);
        await next();
        return [before, open, closed, ...swapped, read()];
    }""")
    before, opened, closed, swapped, is_kept, gone = found
    check("focus: the room for a toast is there only while a toast is, also when a router swaps the page around it",
          opened != before and is_kept and swapped == opened and before == closed == gone, found)
    page.context.close()


def search_reference(browser):
    """The search finds public names, and the JavaScript reference never turns source text into markup"""
    page = open_page(browser, "docs/card.html")
    page.wait_for_timeout(300)
    page.keyboard.press("Control+k")
    box = page.locator("dialog.doc-search input")
    first = page.locator('dialog.doc-search [role="option"]').first
    for typed, expected in (("dp-card--side", "dp-card--side"), ("card side", "dp-card--side"), ("--dp-gap", "--dp-gap"),
                            ("data-dp-depth", "data-dp-depth"), ("DP-CARD--SIDE", "dp-card--side"), ("button", "Button"),
                            ("card-side", "dp-card--side"), ("  card   side ", "dp-card--side"), ("--dp-bend", "--dp-bend"),
                            ("card", "Card"), ("table", "Table"), ("menu", "Dropdown menu"), ("toast", "Toast"), ("grid", "Stack, cluster, split, grid")):
        box.fill(typed)
        title = first.locator("span, code").first.inner_text() if first.count() else ""
        check(f"search: '{typed}' finds {expected} first", title == expected, title)
    # Names never push a page or heading out: every heading that holds the word is listed
    for word in ("table", "card"):
        box.fill(word)
        listed = page.locator("dialog.doc-search li:not(.doc-search-name)").count()
        expected = page.evaluate("""async (word) => {
            const { default: pages } = await import('./search-index.js');
            const holds = (text) => text.toLowerCase().replace(/[\\s-]+/g, ' ').includes(word);
            const headings = pages.flatMap((p) => p.headings.filter(([, h]) => holds(`${h} ${p.title}`)));
            return pages.filter((p) => holds(`${p.title} ${p.group}`)).length + Math.min(headings.length, 30);
        }""", word)
        check(f"search: names push no page or heading out of '{word}'", listed == expected, (listed, expected))
    listed = lambda typed: (box.fill(typed), page.evaluate("""[...document.querySelectorAll('dialog.doc-search li')].map((o) => ({
        title: o.firstElementChild.textContent, context: o.querySelector('small').textContent, name: o.classList.contains('doc-search-name') }))"""))[1]
    found = listed("button")
    pages = next((i for i, entry in enumerate(found) if entry["name"]), 0)
    check("search: the exact class comes right after the matching pages",
          [entry["title"] for entry in found[:pages + 1]] == ["Button", "Button group", "Close button", "dp-button"], [e["title"] for e in found[:6]])
    every = page.evaluate("async () => (await import('./search-index.js')).names.map(([name]) => name)")
    for start in ("--", "data-", "dp-"):
        found = [entry["title"] for entry in listed(start)]
        check(f"search: '{start}' lists every name that starts so, and nothing else", found == [name for name in every if name.startswith(start)] and found, found[:5])
    for typed, title in (("grid", "Stack, cluster, split, grid"), ("gallery", "List, table, gallery")):
        found = listed(typed)
        box.press("Enter")
        page.wait_for_timeout(600)
        at = page.evaluate("location.pathname.split('/').pop() + location.hash")
        expected = {"grid": "layout.html#grid-title", "gallery": "list.html#gallery-title"}[typed]
        check(f"search: '{typed}' opens the heading about it", at == expected and found[0]["title"] == title and typed in found[0]["context"].lower(), [at, found[:1]])
        page.goto(BASE + "docs/card.html")
        page.wait_for_timeout(300)
        page.keyboard.press("Control+k")
    for typed, title in (("forms", "Form"), ("components", "Button"), ("overlays", "Accessibility panel"), ("effects", "Depth levels"),
                         ("btn", "Button"), ("modal", "Dialog"), ("popup", "Dialog"), ("dropdown", "Dropdown menu"), ("dark mode", "Themes"),
                         ("navbar", "Navigation"), ("price", "List, table, gallery"), ("focus", "Motion")):
        found = [entry["title"] for entry in listed(typed) if not entry["name"]]
        check(f"search: '{typed}' finds {title}", title in found[:11], found[:6])
    found = [entry["title"] for entry in listed("layout")]
    check("search: 'layout' finds every layout page", {"Stack, cluster, split, grid", "Tiles", "Hero", "List, table, gallery", "Sidebar", "Table"} <= set(found), found[:12])
    found = [entry["title"] for entry in listed("lay") if not entry["name"]]
    check("search: a page's other words are found from their start: 'lay' is not in 'overlays'", "Tiles" in found and "Dialog" not in found, found[:12])
    found = listed("say what's happening")
    check("search: a group's name finds its pages and shows it", [e["title"] for e in found[:4]] == ["Toast", "Progress", "Spinner", "Loading"]
          and all(e["context"] == "Say what's happening" for e in found[:4]), found[:4])
    box.fill("dp-card--side")
    shown = first.evaluate("(o) => [o.querySelector('code')?.textContent, o.querySelector('small')?.textContent]")
    check("search: a name reads as code and carries its description", shown[0] == "dp-card--side" and (shown[1] or "").startswith("The picture beside"), shown)
    found = Axe().run(page).response["violations"]
    check("search: axe finds nothing among name results", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
    page.keyboard.press("Enter")
    page.wait_for_timeout(600)
    at = page.evaluate("location.pathname.split('/').pop() + location.hash")
    check("search: a name leads to the section that documents it", at == "card.html#slots", at)
    page.context.close()

    # A name or a description with markup in it shows as text
    hostile = "<img src=x onerror=alert(1)>"
    body = f"export default [];\nexport const names = {json.dumps([['dp-' + hostile, hostile, 'card.html']])};\n"
    page = open_page(browser, "docs/card.html", before=lambda p: p.route("**/search-index.js", lambda r: r.fulfill(body=body, content_type="text/javascript")))
    page.wait_for_timeout(300)
    page.keyboard.press("Control+k")
    page.keyboard.type("img")
    shown = page.locator("dialog.doc-search [role=option]")
    check("search: a name and description are never markup",
          shown.count() == 1 and hostile in shown.inner_text() and page.locator("dialog.doc-search img").count() == 0, shown.count())
    page.context.close()

    for width, text in ((320, ""), (320, "150"), (1280, "")):
        page = open_page(browser, "docs/javascript.html", width, 700, saved={"text": text})
        page.wait_for_timeout(300)
        over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        check(f"reference: no sideways scroll or errors at {width}px {text}", over <= 0 and not page.problems, [over, page.problems[:2]])
        page.context.close()


def resize_handle(browser):
    """Docs: the handle that resizes a preview, by mouse and keyboard, both ways of reading"""
    read = """(id) => {
        const example = document.querySelector(`[data-doc-example="${id}"]`);
        const handle = example.querySelector('[role="separator"]');
        const box = example.querySelector('[data-doc-preview]').getBoundingClientRect();
        const grip = handle.getBoundingClientRect();
        const at = (name) => Number(handle.getAttribute(name));
        return { width: Math.round(box.width), room: example.clientWidth, now: at('aria-valuenow'), min: at('aria-valuemin'), max: at('aria-valuemax'),
            text: handle.getAttribute('aria-valuetext'), readout: example.querySelector('[data-doc-readout]').textContent,
            picked: [...example.querySelectorAll(`[name="doc-width-${id}"]:checked`)].map((input) => input.value),
            edge: Math.round(grip.left + grip.width / 2 - (getComputedStyle(handle).direction === 'rtl' ? box.left : box.right)),
            target: Math.round(Math.min(grip.width, grip.height)), over: document.documentElement.scrollWidth - innerWidth };
    }"""

    def agrees(found):
        return (found["now"] == found["width"] and found["text"] == f"{found['width']} pixels" and f" {found['width']} px (" in found["readout"]
                and abs(found["edge"]) <= 1 and found["target"] >= 24 and found["over"] <= 0)

    for direction, wider, narrower, sign in (("ltr", "ArrowRight", "ArrowLeft", 1), ("rtl", "ArrowLeft", "ArrowRight", -1)):
        page = open_page(browser, "docs/button.html", before=lambda p: p.add_init_script(
            f"document.addEventListener('DOMContentLoaded', () => (document.documentElement.dir = '{direction}'))"))
        page.wait_for_timeout(500)
        example = page.locator("[data-doc-example]:has([data-doc-preview])").first
        name = example.get_attribute("data-doc-example")
        handle = example.locator('[role="separator"]')
        found = lambda: (page.wait_for_timeout(100), page.evaluate(read, name))[1]
        check(f"resize {direction}: the handle is named and focusable",
              handle.count() == 1 and handle.get_attribute("aria-label").startswith("Width of the ") and handle.get_attribute("aria-orientation") == "vertical"
              and handle.get_attribute("tabindex") == "0", handle.count())
        if not handle.count():
            page.context.close()
            continue
        full = found()
        check(f"resize {direction}: it starts Full, on the end edge, as wide as the example",
              agrees(full) and full["picked"] == ["full"] and full["width"] == full["max"] == full["room"], full)
        handle.focus()
        for key, expected in ((narrower, full["width"] - 16), (f"Shift+{narrower}", full["width"] - 80), (wider, full["width"] - 64),
                              ("PageDown", full["width"] - 128), ("PageUp", full["width"] - 64), ("Home", full["min"])):
            page.keyboard.press(key)
            now = found()
            check(f"resize {direction}: {key} sets the width, and every sign agrees", agrees(now) and now["width"] == expected and not now["picked"], (expected, now))
        page.keyboard.press(narrower)
        check(f"resize {direction}: no narrower than the narrowest", found()["width"] == full["min"] == 192, found())
        page.keyboard.press("End")
        now = found()
        check(f"resize {direction}: End is Full again", agrees(now) and now["width"] == full["width"] and now["picked"] == ["full"], now)
        example.locator('[value="phone"]').check(force=True)
        now = found()
        check(f"resize {direction}: a preset moves the handle with it", agrees(now) and now["width"] == 368 and now["picked"] == ["phone"], now)
        handle.scroll_into_view_if_needed()
        at = handle.bounding_box()
        x, y = at["x"] + at["width"] / 2, at["y"] + at["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.up()
        check(f"resize {direction}: a click alone changes nothing", found()["picked"] == ["phone"], found())
        for what, dx, dy in (("a few px sideways", 3, 0), ("a swipe mostly up or down", 30, 120)):
            page.mouse.down()
            page.mouse.move(x - dx * sign, y + dy, steps=10)
            now = found()
            check(f"resize {direction}: {what} resizes nothing", now["width"] == 368 and now["picked"] == ["phone"], now)
            page.mouse.up()
            page.mouse.move(x, y)
        handle.evaluate("(handle) => handle.addEventListener('pointerdown', (event) => (handle.dataset.pointer = event.pointerId))")
        page.mouse.down()
        page.mouse.move(x - 100 * sign, y, steps=5)
        handle.evaluate("(handle) => handle.dispatchEvent(new PointerEvent('pointercancel', { pointerId: Number(handle.dataset.pointer), bubbles: true }))")
        now = found()
        check(f"resize {direction}: a cancelled drag puts the box back", agrees(now) and now["width"] == 368 and now["picked"] == ["phone"], now)
        page.mouse.up()
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x - 100 * sign, y + 40, steps=5)
        now = found()
        check(f"resize {direction}: a drag narrows the box, and the line follows live",
              abs(now["width"] - 268) <= 1 and f" {now['width']} px (" in now["readout"] and not now["picked"], now)
        check(f"resize {direction}: the handle's value waits for the drag to end", now["now"] == 368 and now["text"] == "368 pixels", now)
        page.mouse.up()
        now = found()
        check(f"resize {direction}: letting go says the new width", agrees(now), now)
        at = handle.bounding_box()
        page.mouse.move(at["x"] + at["width"] / 2, y)
        page.mouse.down()
        # Past the edge but inside the window: Playwright's Firefox loses the mouse outside it
        page.mouse.move(page.viewport_size["width"] - 10 if sign > 0 else 10, y, steps=5)
        page.mouse.up()
        now = found()
        check(f"resize {direction}: a drag past the edge stops at Full", agrees(now) and now["width"] == full["width"] and now["picked"] == ["full"], now)
        page.mouse.move(x - 100 * sign, y)
        check(f"resize {direction}: after letting go the box stays put", found()["width"] == full["width"], found())
        # A release the page never hears, as over another window: the next move has no button down, and ends the drag
        at = handle.bounding_box()
        edge = at["x"] + at["width"] / 2
        page.mouse.move(edge, y)
        page.mouse.down()
        page.mouse.move(edge - 50 * sign, y, steps=5)
        handle.evaluate("(handle) => handle.dispatchEvent(new PointerEvent('pointermove', { pointerId: Number(handle.dataset.pointer), buttons: 0, clientX: 0, bubbles: true }))")
        now = found()
        check(f"resize {direction}: a move with no button down ends the drag", agrees(now) and abs(now["width"] - full["width"] + 50) <= 1, now)
        page.mouse.up()
        check(f"resize {direction}: the readout is not read out as it changes",
              example.locator("[data-doc-readout]").evaluate("(line) => !line.closest('[aria-live], [role=status], [role=alert]')"))
        # A width of one's own that a narrower window leaves no room beyond: End still means Full
        handle.focus()
        for _ in range(3):
            page.keyboard.press(narrower)
        own = found()["width"]
        page.set_viewport_size({"width": 500, "height": 800})
        page.wait_for_timeout(300)
        page.keyboard.press("End")
        page.set_viewport_size({"width": 1280, "height": 800})
        page.wait_for_timeout(300)
        now = found()
        check(f"resize {direction}: End in a narrow window stays Full when it widens",
              own < full["width"] and agrees(now) and now["width"] == full["width"] and now["picked"] == ["full"], (own, now))
        page.context.close()
    page = open_page(browser, "docs/button.html", 320, forced_colors="active")
    page.wait_for_timeout(500)
    example = page.locator("[data-doc-example]:has([data-doc-preview])").first
    name = example.get_attribute("data-doc-example")
    handles = example.locator('[role="separator"]')
    check("resize: at 320px there is a handle", handles.count() == 1, handles.count())
    if handles.count():
        now = page.evaluate(read, name)
        check("resize: at 320px the handle fits and there is no sideways scroll", agrees(now), now)
        edge = handles.evaluate("(handle) => getComputedStyle(handle, '::before').borderInlineStartWidth")
        check("resize: forced colors keep the grip", float(edge.removesuffix("px")) >= 4, edge)
    page.context.close()
    css = (ROOT / "docs" / "docs.css").read_text(encoding="utf-8")
    check("resize: the browser's corner grip is gone", not re.search(r"^\s*resize\s*:", css, re.M))


def make_sample_reference(files, mention="<main><p>dp:x</p></main>"):
    """The reference made from small sources, or the message that stops it"""
    sys.path.insert(0, str(ROOT / "tools"))
    import jsdoc
    import page_reader
    import reference as generator
    sources = {"events.d.ts": "interface DocumentEventMap {\n        /** Sent <b>now</b>. */\n        'dp:x': CustomEvent<null>;\n    }", **files}
    try:
        return generator.make_reference(sources.get, "<!-- reference -->", {"a.html": "A<i>"}, {"a.html": page_reader.PageReader(mention)})
    except jsdoc.ReferenceSourceError as error:
        return f"stopped: {error}"


def reference(browser):
    """What the JavaScript reference says, from small sources, and each thing that stops the build. No browser needed."""
    made = make_sample_reference({
        "depth-ui.js": "export {\n    a,\n    b as c\n} from './x.js';\n",
        "x.js": """/** @typedef {object} Options
 * @property {number} [size] - How big.
 */
/** @typedef {'on' | 'off'} Power */
/**
 * `dp-x` does it.
 * @param {string[]} [list=[]] - What to take.
 * @param {Options} [options] - How.
 * @param {Power} $power - The state.
 * @returns {number} How many.
 * @throws {TypeError} When it is wrong.
 * @example a()
 * @example a([], { size: 2 })
 */
export function a(list, options, $power) {}
/** A number.
 * @type {number} */
export const b = 1;
""",
    })
    text = re.sub(r"<[^>]+>", " ", made)
    text = " ".join(text.split())
    for what, said in (("an argument with a default", "list string[] , optional What to take."), ("an option", "options. size number , optional How big."),
                       ("a name with $", "$power Power The state."), ("what it returns", "Returns: number How many."),
                       ("what it throws", "Throws: TypeError When it is wrong."), ("each example", "a() a([], { size: 2 })"),
                       ("a renamed export", "dp.c A number. Value: number"), ("a named type", "Power Holds: &#x27;on&#x27; | &#x27;off&#x27;"),
                       ("the signature", "dp.a([list], [options], $power)")):
        check(f"reference: it says {what}", said in text, text[:600])
    hostile = make_sample_reference({"depth-ui.js": "/** Says <img src=x> & more.\n * @param {Array<b>} [list] - A <script>.\n * @returns {void}\n"
                                                    " * @example a('</code>')\n */\nexport function a(list) {}\n"})
    check("reference: strings from the source are never markup",
          not re.search(r"<(img|script|b|i)\b", hostile) and "&lt;img" in hostile and "&lt;/code&gt;" in hostile, hostile)
    documented = "/** Does it.\n * %s\n */\nexport function a() {}\n"
    stops = (
        ("an export with no description", "export function bare() {}\n", "bare", "no description"),
        ("an unknown tag", documented % "@return {number} One.", "depth-ui.js", "@return."),
        ("a function with no @returns", documented % "@example a()", "a has no @returns", "@returns {void}"),
        ("an arrow with no @returns", "/** Does it. */\nexport const a = () => 1;\n", "a has no @returns", "@returns {void}"),
        ("a value with no @type", "/** One. */\nexport const a = 1;\n", "a has no @type", "@type {type}"),
        ("a @param with no name", documented % "@param {string} The words.", "depth-ui.js", "name - what it is"),
        ("a @typedef with no name", documented % "@returns {void}" + "/** @typedef {string} */\n", "depth-ui.js", "@typedef {type} Name"),
        ("an export it can't read", "export default 1;\n", "depth-ui.js", "export function"),
        ("a list part it can't read", "export { a b } from './x.js';\n", "depth-ui.js", "name as other"),
        ("a @param for no argument", documented % "@param {string} b - B.\n * @returns {void}", "takes no argument called b", "Take that @param out"),
        ("an argument with no @param", "/** Does it.\n * @returns {void} */\nexport function a(b) {}\n", "a has no @param for argument 1", "@param {type} b - what it is"),
        ("a taken-apart argument with no @param", "/** Does it.\n * @returns {void} */\nexport const a = ({ b, c = ',)' } = {}) => b;\n",
         "a has no @param for argument 1", "@param {type} options - what it is"),
        ("a second taken-apart argument with no @param", "/** Does it.\n * @param {object} first - F.\n * @returns {void} */\nexport function a({ x }, { y }) {}\n",
         "a has no @param for argument 2", "@param {type} options - what it is"),
        ("a taken-apart argument before a named one", "/** Does it.\n * @param {string} b - B.\n * @returns {void} */\nexport function a({ x }, b) {}\n",
         "a has no @param for argument 1", "@param {type} options - what it is"),
        ("@param tags out of order", "/** Does it.\n * @param {string} c - C.\n * @param {string} b - B.\n * @returns {void} */\nexport function a(b, c) {}\n",
         "for each argument", "in this order: b, c"),
        ("a @param with no type", documented % "@param a - A.", "depth-ui.js", "name - what it is"),
        ("a @param with no text", documented % "@param {string} a", "depth-ui.js", "name - what it is"),
    )
    for what, source, names, advice in stops:
        said = make_sample_reference({"depth-ui.js": source})
        check(f"reference: {what} stops the build and says what to write", said.startswith("stopped") and names in said and advice in said, said)
    quoted = 'interface DocumentEventMap {\n        /** Sent later. */\n        "dp:x": CustomEvent<null>;\n    }'
    made = make_sample_reference({"depth-ui.js": documented % "@returns {void}", "events.d.ts": quoted})
    check("reference: an event in double quotes is read", "Sent later." in made, made[:600])
    said = make_sample_reference({"depth-ui.js": documented % "@returns {void}"}, mention="<main></main>")
    check("reference: an event on no page and in no group stops the build", said.startswith("stopped") and "dp:x" in said, said)

    # make_sample_reference has put tools/ on the path
    import build
    try:
        build.find_names({})
        said = ""
    except SystemExit as stopped:
        said = str(stopped)
    check("search: a public name on no page stops the build and is named", "on no docs page" in said and "dp-card" in said, said[:200])


def show_fixture(browser, path, fixture, window=1280, saved=None, rtl=False, **options):
    """A docs page, for its stylesheets and scripts, with only the fixture in its body"""
    page = open_page(browser, path, window, saved=saved, reduced_motion="reduce", **options)
    page.wait_for_timeout(300)
    page.evaluate("([html, rtl]) => { document.body.innerHTML = html; if (rtl) document.documentElement.dir = 'rtl'; }", [fixture, rtl])
    return page


def check_part_page(browser, part):
    """A part page's playground controls all find their element, and axe passes in every version, theme and look"""
    # jscpd:ignore-start  Breadcrumb's part has its own copy, with pictures, and stays as it was
    page = open_page(browser, f"docs/{part}.html", whole=True)
    missing = page.evaluate("""() => [...document.querySelectorAll('script[data-doc-play]')].flatMap((block) => {
        const preview = block.closest('[data-doc-example]').querySelector('[data-doc-preview]');
        return JSON.parse(block.textContent).controls.map((control) => control.on).filter((on) => on && !preview.querySelector(on));
    })""")
    check(f"{part} docs: every playground control finds its element", not missing, missing)
    page.context.close()
    # jscpd:ignore-end
    for version in ("basic", "rendered"):
        for theme in ("fig", "orchard", "harbor"):
            for look in ("light", "dark"):
                page = open_page(browser, f"docs/{part}.html", 900, saved={"version": version, "theme": theme, "look": look}, reduced_motion="reduce", whole=True)
                page.wait_for_timeout(450)
                found = Axe().run(page).response["violations"]
                check(f"axe: {part} {version}-{theme}-{look}", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
                page.context.close()


# Boxes that take their width from what is in them, beside two that fill and the part on its own
BOXES = {
    "alone": "PART",
    "a flex row": '<div style="display: flex">PART</div>',
    "a 1fr grid": '<div style="display: grid; grid-template-columns: 1fr">PART</div>',
    "a centered flex column": '<div style="display: flex; flex-direction: column; align-items: center">PART</div>',
    "an inline-block": '<div style="display: inline-block">PART</div>',
    "a table cell": "<table><tr><td>PART</td></tr></table>",
    "a cell beside a long one": f"<table><tr><td>PART</td><td>{'Sample words. ' * 60}</td></tr></table>",
    "a fit-content box": '<div style="inline-size: fit-content">PART</div>',
    "an absolute box": '<div style="position: relative; block-size: 30rem"><div style="position: absolute">PART</div></div>',
    "a fieldset": "<fieldset>PART</fieldset>",
}


def check_boxes(browser, path, part, markup):
    """A part neither collapses nor widens the page, whatever kind of box holds it"""
    # The last one is a small phone with large text, where the room is shortest
    for width, window, text in ((272, 1280, ""), (320, 1280, ""), (900, 1280, ""), (272, 320, "150")):
        page = show_fixture(browser, path, "".join(
            f'<div data-box="{name}" style="inline-size: {width}px; margin-block-end: 8px">{box.replace("PART", markup.replace("ID", f"box{at}-"))}</div>'
            for at, (name, box) in enumerate(BOXES.items())), window, saved={"text": text} if text else None)
        page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.refresh(document.body))")
        found = page.evaluate("""(part) => [...document.querySelectorAll('[data-box]')].map((box) => {
            const own = box.querySelector(`.dp-${part}`).getBoundingClientRect(), around = box.getBoundingClientRect();
            return { box: box.dataset.box, width: Math.round(own.width), past: Math.round(Math.max(own.right - around.right, around.left - own.left)) };
        })""", part)
        wrong = [one for one in found if one["past"] > 1 or one["width"] < 200
                 or (one["box"] in ("alone", "a flex row", "a 1fr grid") and one["width"] < width - 1)]
        check(f"{part} at {width}px{f', {text}% text' if text else ''}: keeps a width and stays inside every kind of box, filling those it filled", not wrong, wrong)
        page.context.close()


def show_uses(browser, path, part, uses, width, version, rtl=False):
    """Every listed use of a part on one page, or in an open dialog, and what of it spills, clips or can't be read"""
    body = "".join(f'<section data-use="{name}" aria-label="{name}">{markup}</section>' for name, markup in uses.items() if name != "dialog")
    if "dialog" in uses:
        body += f'<dialog class="dp-dialog" data-use="dialog" aria-label="In a dialog">{uses["dialog"]}</dialog>'
    page = show_fixture(browser, path, f'<main class="dp-stack" style="padding: 8px">{body}</main>', width, saved={"version": version}, rtl=rtl)
    page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.refresh(document.querySelector('main')))")
    for place in ["page", "dialog"] if "dialog" in uses else ["page"]:
        if place == "dialog":
            page.evaluate("document.querySelector('dialog').showModal()")
            page.wait_for_timeout(100)
        name = f"{part} uses{' in a dialog' if place == 'dialog' else ''}, {width}px {version}{' rtl' if rtl else ''}"
        spilled = page.evaluate("""([part, inDialog]) => [...document.querySelectorAll(`.dp-${part}`)]
            .filter((one) => !!one.closest('dialog') === inDialog).flatMap((one) => {
                const use = one.closest('[data-use]'), box = use.getBoundingClientRect(), own = one.getBoundingClientRect();
                const outside = (rect, around) => rect.width && (rect.left < around.left - 1 || rect.right > around.right + 1);
                // The words are measured, not scrollWidth: a step's line reaches past its item on purpose
                const words = (item) => {
                    const walker = document.createTreeWalker(item, NodeFilter.SHOW_TEXT), range = document.createRange(), rects = [];
                    while (walker.nextNode()) {
                        if (!walker.currentNode.parentElement.closest('.dp-hidden')) { range.selectNodeContents(walker.currentNode); rects.push(...range.getClientRects()); }
                    }
                    return { width: rects.length, left: Math.min(...rects.map((rect) => rect.left)), right: Math.max(...rects.map((rect) => rect.right)) };
                };
                const bad = [...one.querySelectorAll('a, li, p')].filter((item) => !item.closest('.dp-tabs-list')
                    && (outside(item.getBoundingClientRect(), own) || outside(words(item), item.getBoundingClientRect())));
                const wrong = outside(own, box) || own.width < 200 || use.scrollWidth > use.clientWidth + 1 || bad.length;
                return wrong ? [[use.dataset.use, Math.round(own.width), bad.map((item) => item.textContent.trim())]] : [];
            })""", [part, place == "dialog"])
        over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        check(f"{name}: nothing spills or is cut off", not spilled and over <= 0 and not page.problems, (spilled, over, page.problems[:2]))
        found = Axe().run(page, options={"runOnly": {"type": "tag", "values": ["wcag2a", "wcag2aa", "wcag22aa"]}}).response["violations"]
        check(f"axe: {name}", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
    return page


def pagination(browser):
    """Page links keep previous, this page, next and the status in a narrow box, and everything else in a wide one"""
    path = "docs/pagination.html"
    numbers = "".join(f'<li><a href="#p{n}"{" aria-current=page" if n == 3 else ""}><span class="dp-hidden">Page </span>{n}</a></li>' for n in (1, 2, 3, 4))
    nav = f"""<nav class="dp-pagination" aria-label="Results pages"><ul class="dp-pagination-list">
        <li><a class="dp-pagination-previous" href="#p2">Previous</a></li>{numbers}
        <li><span class="dp-pagination-gap"><span class="dp-hidden">Pages 5 to 11</span></span></li><li><a href="#p12"><span class="dp-hidden">Page </span>12</a></li>
        <li><a class="dp-pagination-next" href="#p4">Next</a></li><li class="dp-pagination-status">Page 3 of 12</li></ul></nav>"""
    measure = """() => {
        const box = document.querySelector('#box').getBoundingClientRect();
        const shown = [...document.querySelectorAll('#box li')].filter((item) => item.getClientRects().length);
        const links = [...document.querySelectorAll('#box a')].filter((link) => link.getClientRects().length);
        return {
            shown: shown.map((item) => item.textContent.replace('Page ', '').trim()),
            small: links.filter((link) => Math.min(link.offsetWidth, link.offsetHeight) < 43.5).length,
            out: shown.filter((item) => item.getBoundingClientRect().left < box.left - 1 || item.getBoundingClientRect().right > box.right + 1).length,
            scroll: document.documentElement.scrollWidth - innerWidth,
            lefts: links.slice(0, 2).map((link) => link.getBoundingClientRect().left),
        };
    }"""
    narrow = ["Previous", "3", "Next", "3 of 12"]
    for width, rtl in (("20rem", False), ("20rem", True), ("60rem", False), ("60rem", True)):
        page = show_fixture(browser, path, f'<div id="box" style="inline-size: {width}">{nav}</div>', rtl=rtl)
        name = f"pagination {width}{' rtl' if rtl else ''}"
        found = page.evaluate(measure)
        if width == "20rem":
            check(f"{name}: only previous, this page, next and the status stay", found["shown"] == narrow, found["shown"])
        else:
            check(f"{name}: every number and the gap show, and not the status", len(found["shown"]) == 8 and "3 of 12" not in found["shown"], found["shown"])
            check(f"{name}: order follows the reading direction", (found["lefts"][0] > found["lefts"][1]) == rtl, found["lefts"])
        if width == "20rem":
            tops = page.evaluate("new Set([...document.querySelectorAll('#box a')].filter((a) => a.getClientRects().length).map((a) => a.offsetTop)).size")
            check(f"{name}: the steps and this page share one line", tops == 1, tops)
        check(f"{name}: links are at least 44px and nothing leaves the box", found["small"] == 0 and found["out"] == 0 and found["scroll"] <= 0, found)
        arrows = page.evaluate("['previous', 'next'].map((side) => getComputedStyle(document.querySelector(`#box .dp-pagination-${side}`), side === 'next' ? '::after' : '::before').scale)")
        check(f"{name}: arrows {'mirror' if rtl else 'point the usual way'}", set(arrows) == {"-1 1" if rtl else "none"}, arrows)
        page.context.close()

    page = show_fixture(browser, path, f'<div id="box" style="inline-size: 60rem; display: flex"><div style="display: flex; flex: 1">{nav}</div></div>')
    found = page.evaluate(measure)
    check("pagination: in a flex row it takes the row and keeps its numbers", len(found["shown"]) == 8, found["shown"])
    spoken = page.locator("#box nav").aria_snapshot()
    check("pagination: a named landmark whose links say Page, with the gap in words and no arrows",
          'navigation "Results pages"' in spoken and 'link "Page 2"' in spoken and "Pages 5 to 11" in spoken and not {"\u2039", "\u203a", "\u2026"} & set(spoken), spoken)
    looks = page.evaluate("""() => [...document.querySelectorAll('#box a')].slice(2, 4).map((link) => {
        const style = getComputedStyle(link);
        return [style.fontWeight, style.backgroundColor];
    })""")
    check("pagination: this page differs by weight and fill", looks[0][0] != looks[1][0] and looks[0][1] != looks[1][1], looks)
    page.context.close()

    page = show_fixture(browser, path, f'<div id="box">{nav}</div>', forced_colors="active")
    borders = page.evaluate("[...document.querySelectorAll('#box a')].slice(2, 4).map((a) => [getComputedStyle(a).borderTopWidth, getComputedStyle(a).textDecorationLine])")
    check("pagination forced colors: this page keeps its own border and underline",
          not page.evaluate("matchMedia('(forced-colors: active)').matches") or (borders[1] == ["3px", "underline"] and borders[0][1] == "none"), borders)
    page.context.close()

    for version in ("basic", "rendered"):
        page = show_fixture(browser, path, f'<div id="box">{nav}</div>', 320, saved={"version": version, "text": "150"})
        found = page.evaluate(measure)
        check(f"pagination 320px at 150% text, {version}: narrow and never scrolls", found["shown"] == narrow and found["out"] == 0 and found["scroll"] <= 0, found)
        page.context.close()
    pagination_uses(browser, path, nav)
    check_boxes(browser, path, "pagination", nav)
    check_part_page(browser, "pagination")


def pagination_uses(browser, path, nav):
    """Under a table, a list and a grid: two copies and more on one page, each reached with the keyboard"""
    under = lambda above: f'<div class="dp-stack">{above}{nav}</div>'
    uses = {
        "table": under('<div class="dp-table-scroll"><table class="dp-table"><thead><tr><th scope="col">Order</th><th scope="col">Item</th></tr></thead>'
                       '<tbody><tr><td>A-104</td><td>Sample mug</td></tr></tbody></table></div>'),
        "list": under('<ul class="dp-list"><li class="dp-list-item"><div class="dp-list-text"><p class="dp-list-title">Sample result</p></div></li></ul>'),
        "grid": under('<div class="dp-grid"><div class="dp-card">Sample card</div><div class="dp-card">Another card</div></div>'),
    }
    for version in ("basic", "rendered"):
        for width in (320, 1280):
            page = show_uses(browser, path, "pagination", uses, width, version)
            for use in uses:
                links = page.locator(f"[data-use={use}] .dp-pagination a:visible")
                links.first.focus()
                reached = [links.first.evaluate("(link) => link === document.activeElement")]
                for index in range(1, links.count()):
                    if ENGINE == "webkit":  # its Tab passes over links, so each is only asked to take focus
                        links.nth(index).focus()
                    else:
                        page.keyboard.press("Tab")
                    reached.append(links.nth(index).evaluate("(link) => link === document.activeElement"))
                check(f"pagination under a {use}, {width}px {version}: the keyboard reaches every link shown", all(reached), reached)
            page.context.close()


def steps(browser):
    """Steps before the current one read as done, side by side with room and stacked when narrow"""
    path = "docs/steps.html"
    items = "".join(f'<li class="dp-steps-item" {state}>{words}</li>' for words, state in (
        ("Cart", ""), ('<a href="#a">Address</a>', 'data-dp-state="error"'), ("Payment", 'aria-current="step"'),
        ("Reviewwithoutanyspacesatallinthelabel", "")))
    fixture = f'<div id="box" style="inline-size: WIDTH"><ol class="dp-steps" aria-label="Checkout">{items}</ol></div>'
    measure = """() => {
        const box = document.querySelector('#box').getBoundingClientRect();
        const found = [...document.querySelectorAll('#box .dp-steps-item')].map((item) => {
            const mark = getComputedStyle(item, '::before'), rect = item.getBoundingClientRect();
            return { left: Math.round(rect.left), top: Math.round(rect.top), out: rect.left < box.left - 1 || rect.right > box.right + 1,
                     mark: mark.content, border: mark.borderTopStyle + ' ' + mark.borderTopWidth, weight: getComputedStyle(item).fontWeight,
                     line: getComputedStyle(item, '::after').borderTopStyle + ' ' + getComputedStyle(item, '::after').borderInlineStartStyle };
        });
        return { items: found, scroll: document.documentElement.scrollWidth - innerWidth };
    }"""
    for width, rtl in (("20rem", False), ("20rem", True), ("60rem", False), ("60rem", True)):
        page = show_fixture(browser, path, fixture.replace("WIDTH", width), rtl=rtl)
        name = f"steps {width}{' rtl' if rtl else ''}"
        found = page.evaluate(measure)
        steps_found = found["items"]
        check(f"{name}: nothing leaves the box", not any(step["out"] for step in steps_found) and found["scroll"] <= 0, found)
        if width == "20rem":
            check(f"{name}: stacked", len({step["left"] for step in steps_found}) == 1 and len({step["top"] for step in steps_found}) == 4, steps_found)
        else:
            lefts = [step["left"] for step in steps_found]
            check(f"{name}: side by side in reading order", len({step["top"] for step in steps_found}) == 1 and lefts == sorted(lefts, reverse=rtl), steps_found)
        page.context.close()

    page = show_fixture(browser, path, fixture.replace("WIDTH", "60rem"))
    steps_found = page.evaluate(measure)["items"]
    marks = [step["mark"] for step in steps_found]
    check("steps: marks say done, wrong, current number and coming number, with words for the first two",
          "\u2713" in marks[0] and "Done:" in marks[0] and "!" in marks[1] and "Problem:" in marks[1] and "3" not in marks[0] and "counter" in marks[2] and "counter" in marks[3], marks)
    check("steps: only the current step is bold", [step["weight"] for step in steps_found] == ["400", "400", "700", "400"], steps_found)
    check("steps: the line is solid after a done step and dashed after others, with none after the last",
          [step["line"].split()[0] for step in steps_found] == ["solid", "solid", "dashed", "none"], steps_found)
    spoken = page.locator("#box ol").aria_snapshot()
    check("steps: screen readers hear Done and Problem, and no bare numbers",
          "Done:" in spoken and "Problem:" in spoken and spoken.count("- listitem") == 4 and not re.search(r"listitem: .?[34]\b", spoken), spoken)
    page.evaluate("document.querySelector('#box ol').style.setProperty('--dp-steps-done-label', \"'Fait : '\")")
    check("steps: the words are yours to change", "Fait" in page.evaluate(measure)["items"][0]["mark"])
    page.evaluate("document.querySelector('#box li:last-child').dataset.dpState = 'done'")
    check("steps: a step can be marked done by hand", "\u2713" in page.evaluate(measure)["items"][3]["mark"])
    page.context.close()

    page = show_fixture(browser, path, fixture.replace("WIDTH", "60rem"), forced_colors="active")
    if page.evaluate("matchMedia('(forced-colors: active)').matches"):
        borders = [step["border"] for step in page.evaluate(measure)["items"]]
        check("steps forced colors: the current step has a thicker ring", borders[2] == "solid 4px" and set(borders[:2] + borders[3:]) == {"solid 2px"}, borders)
    page.context.close()

    for version in ("basic", "rendered"):
        page = show_fixture(browser, path, fixture.replace("WIDTH", "auto"), 320, saved={"version": version, "text": "150"})
        found = page.evaluate(measure)
        check(f"steps 320px at 150% text, {version}: stacked and never scrolls", not any(step["out"] for step in found["items"]) and found["scroll"] <= 0, found)
        page.context.close()
    steps_uses(browser, path)
    check_boxes(browser, path, "steps", f'<ol class="dp-steps">{items}</ol>')
    check_part_page(browser, "steps")


def steps_uses(browser, path):
    """Above a form, in cards and in a dialog, two copies and more on one page, each link reached"""
    steps_list = ('<ol class="dp-steps" aria-label="Checkout"><li class="dp-steps-item"><a href="#cart">Cart</a></li>'
                  '<li class="dp-steps-item" aria-current="step">Delivery address</li><li class="dp-steps-item">Payment</li></ol>')
    form = '<form class="dp-form" action="#"><div class="dp-field"><label class="dp-field-label">Street <input class="dp-input"></label></div></form>'
    uses = {
        "form": f'<div class="dp-stack">{steps_list}{form}</div>',
        "card": f'<div class="dp-card">{steps_list}{form}</div>',
        "color cards": f'<div class="dp-card dp-card--deep">{steps_list}</div><div class="dp-card dp-card--spark">{steps_list}</div>',
        "dialog": f"{steps_list}{form}",
    }
    for version in ("basic", "rendered"):
        for width, rtl in ((320, False), (320, True), (1280, False)):
            page = show_uses(browser, path, "steps", uses, width, version, rtl)
            link = page.locator("dialog .dp-steps a")
            link.focus()
            check(f"steps in a dialog, {width}px {version}{' rtl' if rtl else ''}: the link takes focus at full size",
                  link.evaluate("(a) => a === document.activeElement && a.offsetWidth >= 24 && a.offsetHeight >= 24"))
            page.context.close()


def tabs_uses(browser, path):
    """On a page, in cards and in a dialog: each set answers the keyboard on its own"""
    def tab_set(prefix):
        names = ["Order", "Delivery", "Returns and refunds"]
        links = "".join(f'<a class="dp-tabs-tab" href="#{prefix}{index}">{name}</a>' for index, name in enumerate(names))
        panels = "".join(f'<div class="dp-tabs-panel" id="{prefix}{index}"><p>Sample words about {name.lower()}.</p></div>' for index, name in enumerate(names))
        return f'<div class="dp-tabs"><div class="dp-tabs-list" aria-label="About {prefix}">{links}</div>{panels}</div>'

    uses = {
        "page": tab_set("page"),
        "card": f'<div class="dp-card">{tab_set("card")}</div>',
        "color cards": f'<div class="dp-card dp-card--deep">{tab_set("deep")}</div><div class="dp-card dp-card--spark">{tab_set("spark")}</div>',
        "dialog": tab_set("dialog"),
    }
    chosen = "[...document.querySelectorAll('.dp-tabs')].map((set) => set.querySelector('[aria-selected=true]')?.textContent)"
    for version in ("basic", "rendered"):
        for width, rtl in ((320, False), (320, True), (1280, False)):
            page = show_uses(browser, path, "tabs", uses, width, version, rtl)  # leaves the dialog open
            page.locator("dialog [role=tab]").first.focus()
            page.keyboard.press("End")
            page.keyboard.press("Tab")
            found = page.evaluate(chosen), page.evaluate("document.activeElement.id")
            name = f"tabs uses, {width}px {version}{' rtl' if rtl else ''}"
            check(f"{name}: the dialog's set answers alone, and Tab goes into its panel",
                  found == (["Order"] * 4 + ["Returns and refunds"], "dialog2"), found)
            page.keyboard.press("Escape")
            page.wait_for_timeout(100)
            page.locator("[data-use=card] [role=tab]").first.focus()
            page.keyboard.press("ArrowLeft" if rtl else "ArrowRight")
            found = page.evaluate(chosen)
            check(f"{name}: two sets on a page stay apart", found == ["Order", "Delivery", "Order", "Order", "Returns and refunds"], found)
            page.context.close()


def tabs_form(browser, path):
    """A form split across panels opens the one with the first wrong field, and focuses it"""
    field = lambda name: f'<div class="dp-field"><label class="dp-field-label">{name} <input class="dp-input" name="{name}" required></label></div>'
    fixture = ('<form data-dp-form action="#"><div class="dp-tabs"><div class="dp-tabs-list" aria-label="Booking">'
               '<a class="dp-tabs-tab" href="#who">Who</a><a class="dp-tabs-tab" href="#when">When</a></div>'
               f'<div class="dp-tabs-panel" id="who">{field("Name")}</div><div class="dp-tabs-panel" id="when">{field("Day")}</div></div>'
               '<button class="dp-button">Book</button></form>')
    page = show_fixture(browser, path, fixture)
    page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.refresh(document.querySelector('form')))")
    page.locator("[name=Name]").fill("Sample Person")
    page.locator("button").click()
    found = page.evaluate("""() => [document.activeElement.name, document.querySelector('[aria-selected=true]').textContent,
        document.activeElement.checkVisibility?.(), location.hash]""")
    check("tabs: a form opens the panel of its wrong field and focuses it, leaving the address alone", found == ["Day", "When", True, ""], found)
    page.context.close()


def tabs_long_name(browser, path):
    """One very long tab name stays whole in view, also with large text and equal widths"""
    name = "Questions people ask about deliveries, returns and gift cards"
    for version in ("", " dp-tabs--fill"):
        page = show_fixture(browser, path, f'<div class="dp-tabs{version}" style="inline-size: 272px"><div class="dp-tabs-list" aria-label="Help">'
                            f'<a class="dp-tabs-tab" href="#long">{name}</a><a class="dp-tabs-tab" href="#short">Hours</a></div>'
                            '<div class="dp-tabs-panel" id="long">Words</div><div class="dp-tabs-panel" id="short">Words</div></div>')
        page.evaluate("document.documentElement.style.fontSize = '200%'")
        page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.refresh(document.body))")
        widths = page.evaluate("""() => { const row = document.querySelector('.dp-tabs-list'), [long, short] = row.children;
            return [long.offsetWidth, row.clientWidth, long.scrollWidth - long.clientWidth, short.offsetHeight < long.offsetHeight || row.scrollWidth > row.clientWidth]; }""")
        check(f"tabs{version}: a very long name wraps inside its row", widths[0] <= widths[1] and widths[2] <= 1, widths)
        page.context.close()


def tabs_history(browser, path):
    """Back and Forward show what each step showed, in every set, and a plain "#" link changes nothing"""
    tab_set = lambda name: (f'<div class="dp-tabs"><div class="dp-tabs-list" aria-label="{name}"><a class="dp-tabs-tab" href="#{name}1">One</a>'
                            f'<a class="dp-tabs-tab" href="#{name}2">Two</a></div><div class="dp-tabs-panel" id="{name}1">{name}</div>'
                            f'<div class="dp-tabs-panel" id="{name}2">{name}</div></div>')
    page = show_fixture(browser, path, tab_set("a") + tab_set("b") + '<a href="#other" id="other-link">Other</a> <a href="#" id="top-link">Top</a><p id="other">Words</p>')
    page.evaluate("history.replaceState({ kept: 'page' }, '')")
    page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.refresh(document.body))")

    def shown():
        page.wait_for_timeout(100)
        return page.evaluate("[...document.querySelectorAll('[aria-selected=true]')].map((tab) => tab.getAttribute('aria-controls')).join(' ')")

    click = lambda target: (page.locator(target).click(), shown())[1]
    back = lambda: (page.go_back(), shown())[1]
    seen = [click("[href='#a2']"), click("[href='#b2']"), back(), back()]
    page.go_forward()
    seen.append(shown())
    check("tabs: Back and Forward restore every set", seen == ["a2 b1", "a2 b2", "a2 b1", "a1 b1", "a2 b1"], seen)
    check("tabs: the page's own history state stays", page.evaluate("history.state.kept") == "page", page.evaluate("history.state"))
    seen = [click("#other-link"), click("[href='#b2']"), back()]
    check("tabs: Back to another anchor shows what was showing there", seen == ["a2 b1", "a2 b2", "a2 b1"], seen)
    seen = [click("#top-link"), back()]
    check('tabs: a "#" link leaves the tabs alone', seen == ["a2 b1", "a2 b1"], seen)
    page.context.close()

    page = show_fixture(browser, path, tab_set("a") + tab_set("b"))
    page.evaluate("history.replaceState({ dpTabs: ['b2'] }, '')")  # as a reload finds it
    # A copy of the script of its own, which reads the step as one that has just loaded does
    page.evaluate("import('/dist/js/tabs.js?loaded').then(({ startTabs }) => document.querySelectorAll('.dp-tabs').forEach(startTabs))")
    check("tabs: a step that is loaded again shows what it showed", shown() == "a1 b2", shown())
    page.context.close()


def tabs_event(browser, path):
    """The panel that is shown says so, also when the arrows chose it, and the first one as tabs start"""
    fixture = ('<div class="dp-tabs"><div class="dp-tabs-list" aria-label="Shop"><a class="dp-tabs-tab" href="#one">One</a>'
               '<a class="dp-tabs-tab" href="#two">Two</a></div><div class="dp-tabs-panel" id="one">1</div><div class="dp-tabs-panel" id="two">2</div></div>')
    page = show_fixture(browser, path, fixture)
    page.evaluate("window.said = []; document.addEventListener('dp:select', (event) => window.said.push([event.target.id, event.target.hidden]))")
    page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.refresh(document.body))")
    page.locator("[role=tab]").first.focus()
    for key in ("ArrowRight", "ArrowLeft"):
        page.keyboard.press(key)
    said = page.evaluate("window.said")
    check("tabs: dp:select is sent on each panel as it shows", said == [["one", False], ["two", False], ["one", False]], said)
    page.context.close()


def tabs_form_folds(browser, path):
    """Only the tab of the field chosen for focus ends up open: the first wrong one, in a fold or not, unless the page hides it another way"""
    folded = lambda name: f'<details><summary>More</summary><input class="dp-input" name="{name}" aria-label="{name}" required></details>'
    plain = '<input class="dp-input" name="c" aria-label="c" required>'
    unseen = f'<div style="display: none">{plain}</div>'
    for what, middle, last, want in (("two fields in closed folds", folded("b"), folded("c"), ["Two", "b"]),
                                     ("a field in a closed fold before a plain one", folded("b"), plain, ["Two", "b"]),
                                     ("a field out of sight before a plain one", unseen, plain, ["Three", "c"])):
        panels = ("Sample words", middle, last)
        fixture = ('<form data-dp-form action="#"><div class="dp-tabs"><div class="dp-tabs-list" aria-label="Booking">'
                   '<a class="dp-tabs-tab" href="#p0">One</a><a class="dp-tabs-tab" href="#p1">Two</a><a class="dp-tabs-tab" href="#p2">Three</a></div>'
                   + "".join(f'<div class="dp-tabs-panel" id="p{at}">{words}</div>' for at, words in enumerate(panels))
                   + '</div><button class="dp-button">Book</button></form>')
        page = show_fixture(browser, path, fixture)
        page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.refresh(document.querySelector('form')))")
        page.locator("button").click()
        found = page.evaluate("[document.querySelector('[aria-selected=true]').textContent, document.activeElement.name || '']")
        check(f"tabs: with {what}, a form opens tab {want[0]}", found == want, found)
        page.context.close()


def tabs_in_layout(browser, path):
    """The page's own tabs inside the playground: their links name the address, and Back stays with their example"""
    page = open_page(browser, path)
    page.wait_for_timeout(300)
    state = lambda: (page.wait_for_timeout(200), page.evaluate("""() => [
        [...document.querySelectorAll('[data-doc-topic]')].filter((topic) => topic.checkVisibility()).map((topic) => topic.dataset.docExample).join(),
        location.hash,
        document.querySelector('[data-doc-topic]:not([hidden]) [aria-selected="true"]').getAttribute('aria-controls'),
    ]"""))[1]
    choose = lambda name: page.locator(f'.doc-picker .dp-choice:has([value="{name}"])').click()
    tab = lambda panel: page.locator(f'a[href="#{panel}"]').click()
    tab("shop-menu")
    seen = [state()]
    page.go_back()
    seen.append(state())
    choose("many")
    kept = page.evaluate("history.state?.dpTabs?.length ?? 0")
    tab("week-tuesday")
    tab("week-friday")
    page.go_back()
    seen.append(state())
    page.go_back()
    seen.append(state())
    want = [["shop", "#shop-menu", "shop-menu"], ["shop", "", "shop-hours"], ["many", "#week-tuesday", "week-tuesday"], ["many", "#many-title", "week-monday"]]
    check("tabs in the playground: a tab names the address, and Back stays with its example", seen == want and kept > 0, (seen, kept))
    page.context.close()

    page = open_page(browser, f"{path}#week-holidays", 390)
    page.wait_for_timeout(500)
    in_row = page.evaluate("""() => {
        const tab = document.querySelector('a[href="#week-holidays"]'), row = tab.closest('.dp-tabs-list').getBoundingClientRect(), own = tab.getBoundingClientRect();
        return own.left >= row.left - 1 && own.right <= row.right + 1 && own.width > 0;
    }""")
    check("tabs in the playground: an address shows the example and the tab, inside its row", state()[::2] == ["many", "week-holidays"] and in_row, (state(), in_row))
    page.context.close()


def tabs(browser):
    """Links and sections become tabs: keyboard, one panel, the address, Back, and a long row that scrolls in itself"""
    path = "docs/tabs.html"
    names = ["Hours", "Menu", "Find us", "Deliveries", "Gift cards", "Private events", "Reviews", "Questions and answers"]

    def markup(extra=""):
        links = "".join(f'<a class="dp-tabs-tab" href="#t{i}">{name}</a>' for i, name in enumerate(names))
        panels = "".join(f'<section class="dp-tabs-panel{extra}" id="t{i}"><h3>{name}</h3><p>Words about <span id="in{i}">{name}</span></p></section>' for i, name in enumerate(names))
        return f'<div class="dp-tabs"><div class="dp-tabs-list" aria-label="Shop">{links}</div>{panels}</div>'

    state = """() => {
        const row = document.querySelector('#box .dp-tabs-list').getBoundingClientRect();
        const chosen = document.querySelector('#box [aria-selected="true"]');
        const tab = chosen?.getBoundingClientRect();
        const panels = [...document.querySelectorAll('#box .dp-tabs-panel')];
        return {
            chosen: chosen?.textContent, focused: document.activeElement.textContent, hash: location.hash,
            open: panels.filter((panel) => !panel.hidden).map((panel) => panel.id),
            painted: panels.filter((panel) => panel.hidden && getComputedStyle(panel).clipPath === 'none' && panel.getBoundingClientRect().height > 2).length,
            inView: !!tab && tab.left >= row.left - 1 && tab.right <= row.right + 1,
            scroll: document.documentElement.scrollWidth - innerWidth,
        };
    }"""

    def show(width="20rem", fixture=None, started=True, rtl=False, **options):
        page = show_fixture(browser, path, f'<div id="box" style="inline-size: {width}">{fixture or markup()}</div>', rtl=rtl, **options)
        if started:
            page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.refresh(document.querySelector('#box')))")
        return page

    page = show(started=False)
    found = page.evaluate(state)
    check("tabs without a script: every section shows and the links stay links",
          len(found["open"]) == len(names) and found["chosen"] is None and page.locator("#box a[href='#t1']").count() == 1 and found["scroll"] <= 0, found)
    page.context.close()

    for rtl in (False, True):
        page = show(rtl=rtl)
        name = f"tabs{' rtl' if rtl else ''}"
        forward, back = ("ArrowLeft", "ArrowRight") if rtl else ("ArrowRight", "ArrowLeft")
        page.locator("#box [role=tab]").first.focus()
        seen = []
        for key in (back, forward, "End", "Home", forward):
            page.keyboard.press(key)
            found = page.evaluate(state)
            seen.append((found["chosen"], found["focused"] == found["chosen"], found["open"], found["inView"], found["scroll"] <= 0))
        want = [(names[i], True, [f"t{i}"], True, True) for i in (len(names) - 1, 0, len(names) - 1, 0, 1)]
        check(f"{name}: arrows, Home and End choose, focus and keep the tab whole in view, one panel open", seen == want, seen)
        page.context.close()

    page = show()
    page.locator("#box [role=tab]").first.focus()
    stops = page.evaluate("[...document.querySelectorAll('#box [role=tab]')].filter((tab) => tab.tabIndex === 0).length")
    page.keyboard.press("Tab")
    check("tabs: one stop for Tab, then into the panel", stops == 1 and page.evaluate("document.activeElement.id") == "t0", stops)
    page.locator("#box [role=tab]", has_text="Find us").click()
    page.locator("#box [role=tab]", has_text="Menu").click()
    page.go_back()
    page.wait_for_timeout(100)
    found = page.evaluate(state)
    check("tabs: Back returns to the tab before", found["chosen"] == "Find us" and found["hash"] == "#t2" and found["open"] == ["t2"], found)
    page.go_back()
    page.wait_for_timeout(100)
    found = page.evaluate(state)
    check("tabs: Back past the first choice shows the first tab again", found["chosen"] == "Hours" and found["hash"] == "", found)
    page.evaluate("location.hash = 'in5'")
    page.wait_for_timeout(100)
    found = page.evaluate(state)
    check("tabs: a link into a hidden panel opens it", found["chosen"] == names[5] and found["open"] == ["t5"] and found["inView"], found)
    spoken = page.locator("#box .dp-tabs").aria_snapshot()
    check("tabs: screen readers get a named tab list, the selected tab and its panel",
          'tablist "Shop"' in spoken and f'tab "{names[5]}" [selected]' in spoken and f'tabpanel "{names[5]}"' in spoken, spoken)
    page.context.close()

    page = show(started=False)
    page.evaluate("location.hash = 't3'")
    page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.refresh(document.querySelector('#box')))")
    check("tabs: the address opens its tab on setup", page.evaluate(state)["chosen"] == names[3])
    page.evaluate("""() => {
        const set = document.querySelector('#box .dp-tabs');
        set.querySelector('.dp-tabs-list').insertAdjacentHTML('beforeend', '<a class="dp-tabs-tab" href="#new">New</a>');
        set.insertAdjacentHTML('beforeend', '<section class="dp-tabs-panel" id="new"><h3>New</h3></section>');
        return import('/dist/js/depth-ui.js').then((dp) => dp.refresh(set.querySelector('.dp-tabs-list')));
    }""")
    page.locator("#box [role=tab]", has_text="New").click()
    check("tabs: one added later works after refresh", page.evaluate(state)["open"] == ["new"])
    if page.evaluate("'onbeforematch' in document"):
        page.evaluate("document.querySelector('#in6').dispatchEvent(new Event('beforematch', { bubbles: true }))")
        check("tabs: find in page opens the panel it found", page.evaluate(state)["chosen"] == names[6])
    page.context.close()

    for version in ("basic", "rendered"):
        page = show(fixture=markup(" dp-card"), saved={"version": version})
        found = page.evaluate(state)
        check(f"tabs {version}: a hidden panel that is a card paints nothing", found["painted"] == 0 and found["open"] == ["t0"], found)
        page.context.close()

    wide = f'<div style="display: flex"><div style="flex: 1; min-inline-size: 0">{markup()}</div></div><div style="display: grid">{markup().replace("#t", "#u").replace("id=\"t", "id=\"u").replace("id=\"in", "id=\"other")}</div>'
    page = show("100%", fixture=wide, window=320)
    sizes = page.evaluate("[...document.querySelectorAll('#box .dp-tabs-list')].map((row) => [row.scrollWidth > row.clientWidth, row.getBoundingClientRect().right <= innerWidth + 1])")
    check("tabs: many of them scroll in their row, in a flex and a grid box too", sizes == [[True, True]] * 2 and page.evaluate(state)["scroll"] <= 0, sizes)
    heights = page.evaluate("[...document.querySelectorAll('#box .dp-tabs-tab')].filter((tab) => tab.offsetHeight < 43.5).length")
    check("tabs: every tab is at least 44px high", heights == 0, heights)
    page.context.close()

    page = show("60rem", forced_colors="active")
    if page.evaluate("matchMedia('(forced-colors: active)').matches"):
        bars = page.evaluate("[...document.querySelectorAll('#box .dp-tabs-tab')].slice(0, 2).map((tab) => getComputedStyle(tab).borderBottomColor)")
        check("tabs forced colors: only the chosen tab has a bar that shows", bars[0] != bars[1], bars)
    page.context.close()
    tabs_uses(browser, path)
    tabs_long_name(browser, path)
    tabs_history(browser, path)
    tabs_event(browser, path)
    long_row = "".join(f'<a class="dp-tabs-tab" href="#IDt{at}">{name}</a>' for at, name in enumerate(names))
    long_panels = "".join(f'<div class="dp-tabs-panel" id="IDt{at}"><p>{name}</p></div>' for at, name in enumerate(names))
    check_boxes(browser, path, "tabs", f'<div class="dp-tabs"><div class="dp-tabs-list" aria-label="Shop">{long_row}</div>{long_panels}</div>')
    tabs_form(browser, path)
    tabs_form_folds(browser, path)
    tabs_in_layout(browser, path)
    check_part_page(browser, "tabs")


def find_spills(page, parts, box=None):
    """How far the page scrolls sideways, and the parts that stick out of box, or of what holds each of them.
    An avatar's picture reaches past the avatar, which cuts it off, so the avatar itself is what is measured."""
    return page.evaluate("""([parts, box]) => [Math.max(0, document.documentElement.scrollWidth - innerWidth), [...document.querySelectorAll(parts)]
        .filter((el) => el.getClientRects().length && !el.closest('.dp-hidden, .dp-avatar > img'))
        .filter((el) => { const own = el.getBoundingClientRect(), around = (box ? document.querySelector(box) : el.parentElement).getBoundingClientRect(), slack = box ? 0.5 : 1;
            return own.right > around.right + slack || own.left < around.left - slack; })
        .map((el) => el.outerHTML.slice(0, 80))]""", [parts, box])


def sample_alert(name, more=""):
    return (f'<div class="dp-alert dp-alert--danger {more}" data-case="{name}"><span class="dp-alert-icon"><span class="dp-hidden">Error:</span></span>'
            f'<p class="dp-alert-title">Sample {name}</p><p class="dp-alert-text">The sample shop opens an hour later this week.</p>'
            f'<div class="dp-actions"><a class="dp-link" href="#a">See {name} hours</a></div>'
            f'<button type="button" class="dp-close" aria-label="Dismiss {name}" data-dp-dismiss></button></div>')


ALERT_USES = (sample_alert("page", "dp-alert--banner")
    + f'<div class="dp-card">{sample_alert("card")}</div>'
    + f'<form class="dp-form">{sample_alert("form")}<button class="dp-button">Send</button></form>'
    + '<button type="button" class="dp-button" data-dp-dialog="uses">Open</button><dialog class="dp-dialog" id="uses" aria-label="Sample">'
    + f'<div class="dp-dialog-body">{sample_alert("dialog")}{sample_alert("second")}</div></dialog>')

ALERT_FIXTURE = """<div class="dp-card" style="width: 20rem"><div class="dp-alert dp-alert--danger" data-case="outer">
    <span class="dp-alert-icon"><span class="dp-hidden">Error:</span></span><p class="dp-alert-title">Averyveryveryverylongunbrokentitlewordthatmustwrapinside</p>
    <div class="dp-alert" data-case="inner"><span class="dp-alert-icon"></span><p class="dp-alert-text">Averyveryveryverylongunbrokenwordinthetextthatmustwraptoo</p></div>
    <button type="button" class="dp-close" aria-label="Dismiss" data-dp-dismiss></button></div></div>
<div class="dp-alert" data-case="bare">Only bare words</div>
<div class="dp-alert dp-alert--banner" data-case="wide"><p class="dp-alert-text">Words</p><div class="dp-actions"><a class="dp-link" href="#a">Go</a></div></div>
<div style="width: 20rem"><div class="dp-alert dp-alert--banner" data-case="narrow"><p class="dp-alert-text">Words</p><div class="dp-actions"><a class="dp-link" href="#a">Go</a></div></div></div>
<div class="dp-card dp-card--deep"><div class="dp-alert" data-case="deep"><p class="dp-alert-text">On a deep card</p></div></div>"""

# Boxes that take their width from what they hold, which a banner can't give by its words
BANNER_BOXES = {
    "a centered column": "display: flex; flex-direction: column; align-items: center",
    "a row": "display: flex",
    "a grid": "display: grid; grid-template-columns: 1fr",
    "an inline box": "display: inline-block",
}

BANNER_ACTIONS = {
    "no action": "",
    "a link": '<div class="dp-actions"><a class="dp-link" href="#a">See the sample hours</a></div>',
    "a button": '<div class="dp-actions"><button class="dp-button">Try again</button></div>',
}

# For each banner: its height, and the top, middle and bottom of its words, its action and its close button
BANNER_LINES = """() => [...document.querySelectorAll('.dp-alert')].map((banner) => {
    const span = (...parts) => {
        const boxes = parts.map((part) => part.getBoundingClientRect());
        const top = Math.min(...boxes.map((box) => box.top)), bottom = Math.max(...boxes.map((box) => box.bottom));
        return { top, middle: (top + bottom) / 2, bottom };
    };
    const action = banner.querySelector('.dp-actions > *');
    return { name: banner.dataset.case, height: banner.offsetHeight, words: span(...banner.querySelectorAll('p')),
        action: action && span(action), close: span(banner.querySelector('.dp-close')) };
})"""


def sample_banners():
    """Banners with one line of words, by themselves, with an icon, and with an icon and a title, each with every action"""
    icon = '<span class="dp-alert-icon"><span class="dp-hidden">Done:</span></span>'
    starts = {"words": "", "an icon": icon, "a title": f'{icon}<p class="dp-alert-title">Sample holiday</p>'}
    return "".join(f'<div class="dp-alert dp-alert--banner dp-alert--ok" data-case="{start}, {action}">{before}<p class="dp-alert-text">Closed on Monday.</p>'
                   f'{actions}<button type="button" class="dp-close" aria-label="Dismiss"></button></div>'
                   for start, before in starts.items() for action, actions in BANNER_ACTIONS.items())


def check_banner_choices(browser):
    """Three buttons beside a banner's words, as in a cookie notice, wrap before they squeeze the words"""
    buttons = "".join(f'<button class="dp-button">{name}</button>' for name in ("Accept all of them", "Only the needed ones", "Choose which ones"))
    for room in ("20rem", "37rem", "48rem", "70rem"):  # stacked, just past the switch, wide
        page = show_fixture(browser, "docs/alert.html", f"""<main style="inline-size: {room}"><div class="dp-alert dp-alert--banner">
            <p class="dp-alert-text">The sample shop would like to count visits, to see which pages help people.</p>
            <div class="dp-actions">{buttons}</div><button type="button" class="dp-close" aria-label="Dismiss"></button></div></main>""")
        words = page.locator(".dp-alert-text").bounding_box()["width"]
        found = find_spills(page, ".dp-alert, .dp-alert *")
        check(f"alert: with three buttons in {room}, a banner's words keep a readable width", words >= 200 and found == [0, []], [words, found])
        page.context.close()


def check_banner_lines(browser):
    """A wide banner's words, action and close button share one line, and the action adds no empty strip"""
    # 34rem is where the action moves beside the words, measured inside the banner's padding and edges
    for version in VERSIONS:
        for room, beside in (("320px", False), ("33rem", False), ("35rem", True), ("60rem", True)):
            fixture = f'<main style="inline-size: calc({room} + 2 * var(--dp-space-4) + 4px)">{sample_banners()}</main>'
            page = show_fixture(browser, "docs/alert.html", fixture, 1280, saved={"version": version})
            page.evaluate("document.fonts.ready")
            banners = page.evaluate(BANNER_LINES)
            plain = {one["name"].split(",")[0]: one["height"] for one in banners if not one["action"]}
            wrong = []
            for one in banners:
                start, action = one["name"].split(",")[0], one["action"]
                if start != "a title" and abs(one["words"]["middle"] - one["close"]["middle"]) > 1:
                    wrong.append((one["name"], "close button", one["words"]["middle"] - one["close"]["middle"]))
                if action and beside and (abs(one["words"]["middle"] - action["middle"]) > 1 or one["height"] - plain[start] > 1):
                    wrong.append((one["name"], "action", one["words"]["middle"] - action["middle"], one["height"] - plain[start]))
                if action and not beside and action["top"] < one["words"]["bottom"]:
                    wrong.append((one["name"], "action over the words", action["top"] - one["words"]["bottom"]))
            check(f"alert {version}: in a banner with {room} of room the action is {'level with' if beside else 'under'} the words", len(banners) == 9 and not wrong, wrong)
            page.context.close()


ALERT_SHAPES = """() => {
    const at = (name) => document.querySelector(`[data-case="${name}"]`);
    const box = (el) => el.getBoundingClientRect();
    const shown = (name) => getComputedStyle(at(name).querySelector(':scope > .dp-alert-icon')).display !== 'none';
    const beside = (name) => box(at(name).querySelector('.dp-actions')).left >= box(at(name).querySelector('.dp-alert-text')).right - 1;
    const outer = at('outer'), title = outer.querySelector('.dp-alert-title'), close = outer.querySelector('.dp-close');
    return {
        icons: [shown('outer'), shown('inner')],
        cut: [title, at('inner').querySelector('.dp-alert-text')].map((el) => el.scrollWidth - el.clientWidth),
        spills: [...document.querySelectorAll('.dp-alert, .dp-alert *')].filter((el) => box(el).right > box(el.closest('.dp-alert').parentElement).right + 1).length,
        level: Math.abs((box(close).top + box(close).height / 2) - (box(title).top + parseFloat(getComputedStyle(title).lineHeight) / 2)),
        target: [box(close).width, box(close).height],
        banner: [beside('wide'), beside('narrow')],
        deep: getComputedStyle(at('deep')).backgroundColor === getComputedStyle(at('deep').parentElement).backgroundColor,
    };
}"""


def alert(browser):
    """Alerts and banners: tones, parts left out, narrow and wide boxes, color blocks, closing and no script"""
    page = open_page(browser, "docs/alert.html", reduced_motion="reduce", whole=True)
    page.wait_for_timeout(500)
    preview = page.locator('[data-doc-example="alert-tones"] [data-doc-preview]')
    marks = preview.evaluate("""(box) => [...box.querySelectorAll('.dp-alert')].map((one) => {
        const icon = one.querySelector('.dp-alert-icon');
        return [icon ? icon.textContent.trim() : '', icon ? getComputedStyle(icon, '::before').borderRightWidth + getComputedStyle(icon, '::after').borderLeftWidth : ''];
    })""")
    check("alert: each tone has its own word and its own mark", [m[0] for m in marks] == ["", "Done:", "Error:"] and marks[1][1] != marks[2][1], marks)
    first = page.locator('[data-doc-example="alert-main"] [data-doc-preview] .dp-alert')
    close = first.get_by_role("button", name="Dismiss")
    close.focus()
    page.keyboard.press("Enter")
    first.wait_for(state="hidden")
    after = page.evaluate("[document.activeElement.textContent, document.activeElement.closest('[data-doc-preview]') !== null]")
    check("alert: the close button closes it and focus stays where it was", after == ["Message dismissed", True], after)
    again = page.locator("[data-doc-again] button")
    again.press("Enter")
    check("alert: the docs page shows it again, and the keyboard goes with it", first.is_visible() and close.evaluate("(one) => one === document.activeElement"))
    close.press("Enter")
    first.wait_for(state="hidden")
    page.evaluate("document.querySelector('[data-doc-example=\"alert-main\"]').hidden = true")
    again.press("Enter")
    held = page.evaluate("document.activeElement.matches('.doc-picker input:checked')")
    check("alert: shown again in an example that is out of sight, the keyboard goes to the choices", held)
    check("alert: no errors", not page.problems, page.problems[:2])
    page.context.close()

    for width in (320, 1280):
        page = show_fixture(browser, "docs/alert.html", ALERT_USES, width)
        found = find_spills(page, ".dp-alert, .dp-alert *")
        check(f"alert, {width}px: nothing spills at the top of a page, in a card or a form", found == [0, []], found)
        page.get_by_role("button", name="Open").click()
        found = find_spills(page, "dialog .dp-alert, dialog .dp-alert *")
        check(f"alert, {width}px: nothing spills in a dialog", found == [0, []], found)
        page.context.close()

    # Up to 272px wide the inline box is left out: nothing tells it how much room there is
    for width, boxes in ((272, list(BANNER_BOXES)[:3]), (1280, list(BANNER_BOXES))):
        page = show_fixture(browser, "docs/alert.html", "".join(f'<div style="{BANNER_BOXES[box]}">{sample_alert(box, "dp-alert--banner")}</div>' for box in boxes), width)
        widths = page.evaluate("[...document.querySelectorAll('.dp-alert')].map((el) => el.offsetWidth)")
        found = find_spills(page, ".dp-alert, .dp-alert *")
        check(f"alert, {width}px: a banner keeps a readable width in {', '.join(boxes)}", min(widths) >= 200 and found == [0, []], [widths, found])
        page.context.close()

    check_banner_lines(browser)
    check_banner_choices(browser)

    page = show_fixture(browser, "docs/alert.html", f'<div id="box" style="padding: 1rem">{sample_alert("edge", "dp-alert--banner")}</div>', 800)
    widths = page.evaluate("""() => {
        const [box, banner] = ['#box', '[data-case=edge]'].map((at) => document.querySelector(at));
        banner.style.marginInline = '-1rem';
        return [box.offsetWidth, banner.offsetWidth];
    }""")
    check("alert: a banner with negative margins reaches the edges of its padded box", widths[0] == widths[1], widths)
    page.context.close()

    page = show_fixture(browser, "docs/alert.html", ALERT_USES, 1280)
    page.get_by_role("button", name="Dismiss card").focus()
    page.keyboard.press("Enter")
    page.locator('[data-case="card"]').wait_for(state="hidden")
    check("alert: closing one leaves the other copies", page.locator('[data-case="page"]').is_visible() and page.locator('[data-case="form"]').is_visible())
    page.keyboard.press("Tab")
    check("alert: the next Tab goes on to what follows it", page.evaluate("document.activeElement.closest('[data-case]')?.dataset.case") == "form")  # WebKit's Tab passes links by
    page.get_by_role("button", name="Open").click()
    page.get_by_role("button", name="Dismiss dialog").focus()
    page.keyboard.press("Enter")
    page.locator('[data-case="dialog"]').wait_for(state="hidden")
    check("alert: in a dialog it closes alone, and focus stays in the dialog",
          page.evaluate("[document.querySelector('dialog').open, !!document.activeElement.closest('dialog'), !document.querySelector('[data-case=second]').hidden]") == [True, True, True])
    page.context.close()

    page = open_page(browser, "docs/alert.html", java_script_enabled=False)
    check("alert: without JavaScript the alert shows and its close button does not",
          page.locator('[data-doc-preview] .dp-alert').first.is_visible() and not page.locator("[data-doc-preview] [data-dp-dismiss]").first.is_visible())
    page.context.close()

    for direction in ("ltr", "rtl"):
        page = open_page(browser, "docs/alert.html", reduced_motion="reduce", whole=True)
        page.wait_for_timeout(300)
        page.evaluate("([html, dir]) => { document.body.innerHTML = html; document.documentElement.dir = dir; }", [ALERT_FIXTURE, direction])
        found = page.evaluate(ALERT_SHAPES)
        check(f"alert, {direction}: the ring shows by the alert's own tone, not one around it", found["icons"] == [True, False], found)
        check(f"alert, {direction}: a long word stays inside a 20rem box", found["spills"] == 0 and max(found["cut"]) <= 0, found)
        check(f"alert, {direction}: the close button sits level with the first line, 44px", found["level"] <= 2 and min(found["target"]) >= 44, found)
        check(f"alert, {direction}: on a deep card it takes the card's color", found["deep"], found)
        if direction == "ltr":
            check("alert: a banner's actions sit beside the words in a wide box only", found["banner"] == [True, False], found)
        page.context.close()

    for name, saved, moves in (("motion allowed", None, True), ("Stop motion", {"motion": "off"}, False)):
        page = open_page(browser, "docs/alert.html", saved=saved, reduced_motion="no-preference", whole=True)
        page.wait_for_timeout(300)
        time_s = page.locator("[data-doc-preview] .dp-alert").first.evaluate("(a) => getComputedStyle(a).transitionDuration")
        check(f"alert: {name}: it {'moves' if moves else 'does not move'} on leaving", (time_s != "0s") == moves, time_s)
        page.context.close()

    page = open_page(browser, "docs/alert.html", forced_colors="active", reduced_motion="reduce", whole=True)
    page.wait_for_timeout(300)
    edges = page.evaluate("[...document.querySelectorAll('[data-doc-preview] .dp-alert')].map((a) => parseFloat(getComputedStyle(a).borderTopWidth))")
    check("alert: forced colors keep a border around each", edges and min(edges) >= 1, edges)
    page.context.close()


STATE_SAMPLE = """<div class="dp-state"><h3 class="dp-state-title">Nothing found for "averyveryveryverylongunbrokensearchword"</h3>
    <p class="dp-state-text">Check the spelling, or search for fewer words.</p><button type="button" class="dp-button dp-button--small">Clear search</button></div>"""

STATE_USES = f"""<main style="padding: 1rem">{STATE_SAMPLE}<div class="dp-card">{STATE_SAMPLE}</div>
<div class="dp-table-scroll"><table class="dp-table"><thead><tr><th>Item</th><th>Price</th></tr></thead><tbody><tr><td colspan="2">{STATE_SAMPLE}</td></tr></tbody></table></div></main>"""


def states(browser):
    """Empty and error messages: long words, the three cases, nothing found, try again and no script"""
    page = open_page(browser, "docs/states.html", reduced_motion="reduce", whole=True)
    page.wait_for_timeout(500)
    spills = page.evaluate("""() => {
        const box = document.querySelector('[data-doc-example="state-kinds"] [data-doc-preview]');
        box.style.width = '18rem';
        for (const words of box.querySelectorAll('.dp-state-title, .dp-state-text')) words.append(' ' + 'unbroken'.repeat(12));
        return [...box.querySelectorAll('.dp-state > *')].filter((el) => el.getBoundingClientRect().right > el.parentElement.getBoundingClientRect().right).length;
    }""")
    check("states: a long word wraps inside a narrow box", spills == 0, spills)

    scene = page.locator("[data-doc-search-scene]")
    field, message = scene.get_by_label("Search the sample bakery"), scene.locator(".dp-state")
    field.fill("zzz")
    check("states: a search with no match shows the message and hides the list", message.is_visible() and not scene.locator(".dp-list").is_visible())
    page.wait_for_timeout(300)
    said = page.evaluate("[...document.querySelectorAll('[role=status]')].map((el) => el.textContent).join('|')")
    check("states: nothing found is said", "Nothing found" in said, said)
    message.get_by_role("button", name="Clear search").click()
    check("states: clearing brings the list back and focus to the field",
          not message.is_visible() and scene.locator(".dp-list-item:visible").count() == 3 and field.evaluate("(el) => el === document.activeElement"))

    region = page.locator("[data-doc-load-scene]")
    page.locator("[data-doc-fail] button").click()
    retry = region.get_by_role("button", name="Try again")
    retry.wait_for()
    check("states: a failed load shows the error message only",
          region.get_by_text("The specials did not load").is_visible() and not region.locator("[data-dp-content]").is_visible())
    retry.click()
    region.locator("[data-dp-content]").wait_for(state="visible")
    check("states: Try again loads the content", not region.locator(".dp-state:visible").count())
    check("states: no errors but the one the demo makes", all("specials" in problem for problem in page.problems), page.problems[:2])
    page.context.close()

    for width in (320, 1280):
        page = show_fixture(browser, "docs/states.html", STATE_USES, width)
        found = find_spills(page, ".dp-state, .dp-state *")
        check(f"states, {width}px: it fits a whole page, a card and a table's place", found == [0, []], found)
        page.context.close()

    page = open_page(browser, "docs/states.html", java_script_enabled=False)
    check("states: without JavaScript the content shows and the demo's messages do not",
          page.locator("[data-doc-search-scene] .dp-list").is_visible() and not page.locator("[data-doc-search-scene] .dp-state").is_visible()
          and page.locator("[data-doc-load-scene] [data-dp-content]").is_visible() and not page.locator("[data-doc-fail]").is_visible())
    page.context.close()


def each_look(page):
    """Sets every theme, version and light or dark on the page in turn, naming each"""
    for theme in ("fig", "orchard", "harbor"):
        for version in ("basic", "rendered"):
            for look in ("light", "dark"):
                page.evaluate("([theme, version, look]) => Object.assign(document.documentElement.dataset, { dpTheme: theme, dpVersion: version, dpLook: look })", [theme, version, look])
                yield f"{theme} {version} {look}"


def sample_ring(percent):
    return (f'<div class="dp-progress-dial"><progress class="dp-progress dp-progress--ring" max="100" value="{percent}" style="--dp-progress-percent: {percent}" '
            f'aria-label="Sample goal {percent}">{percent}%</progress><span aria-hidden="true">{percent}%</span></div>')


RING_USES = f"""<main style="padding: 1rem"><div class="dp-card">{sample_ring(40)}</div>
<div class="dp-tiles"><div class="dp-card">{sample_ring(70)}</div><div class="dp-card">{sample_ring(100)}</div></div></main>"""


def progress_ring(browser):
    """Progress rings: names, the filled share, contrast, the busy form, narrow boxes and forced colors"""
    page = open_page(browser, "docs/progress-ring.html", reduced_motion="reduce", whole=True)
    page.wait_for_timeout(500)
    ring = page.get_by_role("progressbar", name="Uploading sample photos")
    check("ring: it is the progress element, named and valued", ring.evaluate("(r) => [r.localName, r.value, r.max]") == ["progress", 40, 100])
    check("ring: it is as wide as it is tall", ring.evaluate("(r) => r.offsetWidth === r.offsetHeight && r.offsetWidth === 80"))
    # 40% is filled three quarters of the way round on the right, and not yet on the left
    sides = [0.93, 0.07]
    filled, track = bar_colors(page, ring, sides)
    check("ring: the share fills clockwise from the top", ratio(filled, track) >= 3, [filled, track])
    low = []
    rings = page.locator('[data-doc-example="ring-main"] progress, [data-doc-example="ring-blocks"] progress')
    for setting in each_look(page):
        for i in range(rings.count()):
            filled, track = bar_colors(page, rings.nth(i), sides)
            if ratio(filled, track) < 3:
                low.append(f"{setting} ring {i}: {ratio(filled, track):.2f}")
    check("ring: the fill has 3:1 against its track, every theme, look and card", rings.count() == 3 and not low, low[:8])
    busy = page.get_by_role("progressbar", name="Preparing your sample order")
    around = [x / 60 for x in range(1, 60)]
    check("ring: with reduced motion the busy ring is still dashes", busy.evaluate("(b) => !b.getAnimations().length && getComputedStyle(b).backgroundImage.includes('repeating-conic')")
          and len({tuple(c) for c in bar_colors(page, busy, around)}) > 1)
    page.context.close()

    for name, saved, moves in (("motion allowed", None, True), ("Stop motion", {"motion": "off"}, False)):
        page = open_page(browser, "docs/progress-ring.html", saved=saved, reduced_motion="no-preference", whole=True)
        page.wait_for_timeout(500)
        running = page.get_by_role("progressbar", name="Preparing your sample order").evaluate("(b) => b.getAnimations().map((a) => a.animationName)")
        check(f"ring: {name}: the busy ring {'turns' if moves else 'holds still'}", running == (["dp-turn"] if moves else []), running)
        page.context.close()

    page = open_page(browser, "docs/progress-ring.html", 320, saved={"text": "150"}, reduced_motion="reduce", whole=True)
    page.wait_for_timeout(500)
    check("ring: no sideways scroll at 320px and 150% text", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    check("ring: no errors", not page.problems, page.problems[:2])
    page.context.close()

    for width in (320, 1280):
        page = show_fixture(browser, "docs/progress-ring.html", RING_USES, width)
        found = find_spills(page, ".dp-progress-dial, .dp-progress-dial *")
        check(f"ring, {width}px: it fits a card and a tile", found == [0, []], found)
        widths = page.evaluate("[...document.querySelectorAll('progress')].map((r) => r.offsetWidth)")
        check(f"ring, {width}px: copies keep their size", widths == [80, 80, 80], widths)
        page.context.close()

    page = open_page(browser, "docs/progress-ring.html", forced_colors="active", reduced_motion="reduce", whole=True)
    page.wait_for_timeout(500)
    ring = page.get_by_role("progressbar", name="Uploading sample photos")
    filled, track = bar_colors(page, ring, [0.93, 0.07])
    check("ring: forced colors keep the filled part apart from the rest", ratio(filled, track) >= 3, [filled, track])
    edge = bar_colors(page, ring, [0, 0.01, 0.02, 0.03])
    check("ring: forced colors draw an edge around the part not filled", max(ratio(one, track) for one in edge) >= 3, [edge, track])
    page.context.close()


def sample_meter(name):
    return f'<meter class="dp-meter" min="0" max="100" value="60" aria-label="Sample {name}">60 of 100</meter>'


METER_USES = f"""<main style="padding: 1rem"><div class="dp-card">{sample_meter("card")}</div>
<div class="dp-tiles"><div class="dp-card">{sample_meter("tile")}</div></div>
<div class="dp-card"><div class="dp-table-scroll"><table class="dp-table"><thead><tr><th>Item</th><th>Stock</th><th>Price</th><th>Supplier</th></tr></thead>
<tbody><tr><td>Sample flour, stone ground</td><td>{sample_meter("cell")}</td><td>4.00</td><td>Sample Mill and Sons</td></tr></tbody></table></div></div></main>"""


def meter(browser):
    """Meters: names, three levels told by pattern and color, contrast, right to left and forced colors"""
    page = open_page(browser, "docs/meter.html", reduced_motion="reduce", whole=True)
    page.wait_for_timeout(500)
    named = page.locator("meter[id='flour']")
    check("meter: the label names it", page.get_by_label("Sample flour left").evaluate("(m) => [m.localName, m.value]") == ["meter", 82])
    levels = [page.locator(f"#{name}") for name in ("good", "middling", "poor", "full")]
    # many points inside the first tenth, which every one of them fills
    inside = [0.02 + x * 0.002 for x in range(40)]

    def pattern(bar):
        colors = bar_colors(page, bar, inside)
        return len({tuple(c) for c in colors})
    kinds = [pattern(bar) for bar in levels]
    check("meter: good is solid; middling and poor are patterned", kinds[0] == 1 and kinds[1] > 1 and kinds[2] > 1, kinds)
    shapes = [bar_colors(page, bar, inside) for bar in levels[1:3]]
    check("meter: middling and poor differ", shapes[0] != shapes[1])
    low = []
    meters = page.locator("main meter")
    for setting in each_look(page):
        for i in range(meters.count()):
            value = meters.nth(i).evaluate("(m) => m.value / m.max")
            colors = bar_colors(page, meters.nth(i), [0.02 + x * (value - 0.04) / 12 for x in range(13)] + [0.99])
            if value < 0.98 and max(ratio(c, colors[-1]) for c in colors[:-1]) < 3:
                low.append(f"{setting} meter {i}")
    check("meter: each fill has 3:1 against its track, every theme, look and card", not low, low[:8])
    ends = bar_colors(page, named, [0.05, 0.95])
    named.evaluate("(m) => (m.closest('[data-doc-preview]').dir = 'rtl')")
    mirrored = bar_colors(page, named, [0.05, 0.95])
    check("meter: right to left it fills from the right", ends[0] != ends[1] and mirrored == ends[::-1], [ends, mirrored])
    check("meter: no errors", not page.problems, page.problems[:2])
    page.context.close()

    page = open_page(browser, "docs/meter.html", 320, saved={"text": "150"}, reduced_motion="reduce", whole=True)
    page.wait_for_timeout(500)
    check("meter: no sideways scroll at 320px and 150% text", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    page.context.close()

    for width in (320, 1280):
        page = show_fixture(browser, "docs/meter.html", METER_USES, width)
        found = find_spills(page, ".dp-meter")
        check(f"meter, {width}px: it fits a card, a tile and a table cell", found == [0, []], found)
        widths = page.evaluate("[...document.querySelectorAll('meter')].map((m) => m.offsetWidth)")
        check(f"meter, {width}px: every copy stays wide enough to read", min(widths) >= 64, widths)
        page.context.close()

    page = open_page(browser, "docs/meter.html", forced_colors="active", reduced_motion="reduce", whole=True)
    page.wait_for_timeout(500)
    filled, track = bar_colors(page, page.locator("#good"), [0.3, 0.97])
    check("meter: forced colors keep the filled part apart from the track", ratio(filled, track) >= 3, [filled, track])
    page.context.close()


def part_page(browser, body, width=1280, start=False, **context):
    """The sample page with its body replaced, for a part on its own. start=True runs dp.start() on it."""
    page = show_fixture(browser, "docs/sample.html", body, width, **context)
    if start:
        page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.start({ panel: false }))")
    page.wait_for_timeout(200)
    return page


def check_axe(page, name):
    found = Axe().run(page).response["violations"]
    wrong = [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found if v["id"] not in ("region", "page-has-heading-one")]
    check(f"{name}: axe", not wrong, wrong)


def check_fits(page, name):
    """Nothing is wider than the window, or sticks out of the element with id "box\""""
    found = find_spills(page, "#box *", "#box")
    check(name, found == [0, []], found)


def check_uses(browser, name, body, part, start=False, dialog=None):
    """A part in the places it's listed for (parts-by-use), at both widths: nothing sticks out or is cut off,
    Tab reaches what's in it, and axe passes. dialog is the id of one to open."""
    cut_off = """(part) => [...document.querySelectorAll(part)].filter((el) => el.checkVisibility() &&
        (el.scrollWidth > el.clientWidth + 1 || el.getBoundingClientRect().width < 20)).map((el) => el.outerHTML.slice(0, 80))"""
    for width in (1280, 320):
        page = part_page(browser, body, width, start=start)
        if dialog:
            page.evaluate("(id) => document.getElementById(id).showModal()", dialog)
        check_fits(page, f"{name} uses at {width}: nothing sticks out")
        check(f"{name} uses at {width}: every one has its room", not page.evaluate(cut_off, part), page.evaluate(cut_off, part))
        stops = page.locator(f"{'dialog[open]' if dialog else '#box'} :is(a[href], button, input):visible")
        missed = []
        for stop in stops.all():
            stop.focus()
            if not stop.evaluate("(el) => el === document.activeElement && el.getBoundingClientRect().right <= innerWidth + 0.5"):
                missed.append(stop.evaluate("(el) => el.outerHTML.slice(0, 80)"))
        check(f"{name} uses at {width}: what's in it takes focus, in view", not missed, missed)
        check_axe(page, f"{name} uses at {width}")
        page.context.close()


DESCRIPTION_LIST_USES = """<main id="box">
  <dl class="dp-description-list"><div><dt>Order</dt><dd>Sample order on a page</dd>
    <dd class="dp-description-list-action"><a href="#a">Change</a></dd></div></dl>
  <div class="dp-card"><h2 class="dp-card-title">In a card</h2>
    <dl class="dp-description-list"><dt>Email</dt><dd>sample.person@example.com</dd></dl></div>
  <dialog class="dp-dialog" id="facts" aria-label="In a dialog"><div class="dp-dialog-body">
    <dl class="dp-description-list"><div><dt>Table</dt><dd>Sample window table</dd>
      <dd class="dp-description-list-action"><a href="#a">Move</a></dd></div></dl></div></dialog></main>"""


DESCRIPTION_LIST = """<main id="box">
  <dl class="dp-description-list" data-grouped><div><dt>Items</dt><dd>Sample bread</dd><dd>Sample roll</dd>
    <dd class="dp-description-list-action"><a href="#a">Change</a></dd></div>
    <div><dt>Reference</dt><dd>sample_reference_without_a_single_space_that_goes_on_and_on_and_on_and_on</dd></div></dl>
  <dl class="dp-description-list" data-plain><dt>Size</dt><dd>Large</dd><dt>Milk</dt><dd>Oat</dd></dl>
  <div style="display: flex"><dl class="dp-description-list" data-in-row><dt>Term</dt><dd>Value</dd></dl></div></main>"""


# Boxes that size to their content, where the list must not be wider than a phone
DESCRIPTION_LIST_SHRUNK = {name: f'<main id="box">{box}</main>'.replace("LIST", '<dl class="dp-description-list"><dt>Email</dt><dd>sample.person@example.com</dd></dl>')
    for name, box in {"a centered column": '<div style="display: flex; flex-direction: column; align-items: center">LIST</div>',
                      "an inline block": '<div style="display: inline-block">LIST</div>',
                      "a grid aligned to the start": '<div style="display: grid; justify-items: start">LIST</div>',
                      "a table cell": '<table class="dp-table"><tbody><tr><td>LIST</td></tr></tbody></table>'}.items()}

# A long action beside a term, in groups and in plain pairs
DESCRIPTION_LIST_ACTION = """<main id="box" style="inline-size: 14rem"><dl class="dp-description-list"><div><dt>Delivery</dt><dd>Sample street 1</dd>
    <dd class="dp-description-list-action"><a href="#a">Change the delivery address</a></dd></div></dl>
  <dl class="dp-description-list"><dt>Delivery</dt><dd>Sample street 1</dd>
    <dd class="dp-description-list-action"><a href="#a">Change the delivery address</a></dd></dl></main>"""


# Boxes narrower than the width it asks for when sized by its content; "box" is the one to stay inside
DESCRIPTION_LIST_NARROW = {name: f'<main id="box" style="inline-size: {width}">{box}</main>'.replace("LIST", '<dl class="dp-description-list"><dt>Email</dt><dd>sample.person@example.com</dd></dl>')
    for name, width, box in (("a one column grid at 272px", "272px", '<div style="display: grid; grid-template-columns: 1fr">LIST</div>'),
                             ("a one column grid", "14rem", '<div style="display: grid; grid-template-columns: 1fr">LIST</div>'),
                             ("a row", "14rem", '<div style="display: flex">LIST</div>'),
                             ("a centered column", "14rem", '<div style="display: flex; flex-direction: column; align-items: center">LIST</div>'))}


def description_list(browser):
    """Description lists: terms beside or above their values, the row's action, long words, right to left and the listed uses"""
    for box, body in DESCRIPTION_LIST_SHRUNK.items():
        page = part_page(browser, body, 320)
        check_fits(page, f"description list in {box} at 320: fits the window")
        page.context.close()
    for box, body in DESCRIPTION_LIST_NARROW.items():
        page = part_page(browser, body, 320)
        check_fits(page, f"description list in {box}: no wider than its box")
        page.context.close()
    page = part_page(browser, DESCRIPTION_LIST_ACTION, 320)
    terms = page.evaluate("[...document.querySelectorAll('#box dt')].map((term) => [term.offsetWidth, term.scrollWidth])")
    check("description list at 320: a long action leaves its term room", all(width >= 80 and words <= width for width, words in terms), terms)
    check_fits(page, "description list at 320: a long action stays inside")
    page.context.close()
    check_uses(browser, "description list", DESCRIPTION_LIST_USES, ".dp-description-list")
    check_uses(browser, "description list in a dialog", DESCRIPTION_LIST_USES, ".dp-description-list", dialog="facts")
    boxes = """(list) => [...document.querySelectorAll(list + ' :is(dt, dd)')].map((el) => el.getBoundingClientRect().toJSON())"""
    for width, direction in ((1280, "ltr"), (320, "ltr"), (1280, "rtl"), (320, "rtl")):
        page = part_page(browser, DESCRIPTION_LIST, width)
        page.evaluate("(d) => document.documentElement.dir = d", direction)
        name = f"description list at {width} {direction}"
        for list_name in ("[data-grouped] div:first-child", "[data-plain]"):
            term, value = page.evaluate(boxes, list_name)[:2]
            if width == 320:
                placed = value["top"] >= term["bottom"] and abs(value["left" if direction == "ltr" else "right"] - term["left" if direction == "ltr" else "right"]) < 1
            else:
                placed = abs(value["top"] - term["top"]) < 2 and (value["left"] >= term["right"] if direction == "ltr" else value["right"] <= term["left"])
            check(f"{name}: a value sits {'under' if width == 320 else 'beside'} its term: {list_name}", placed, (term, value))
        term, first, second, action = page.evaluate(boxes, "[data-grouped] div:first-child")
        check(f"{name}: several values stack in one column", second["top"] >= first["bottom"] and abs(second["left"] - first["left"]) < 1, (first, second))
        line = term if width == 320 else first  # narrow, it sits beside the term, so the values get the whole width
        at_end = action["left"] >= line["right"] - 0.5 if direction == "ltr" else action["right"] <= line["left"] + 0.5
        check(f"{name}: the action is at the end of its row's first line", at_end and action["top"] < line["bottom"], (line, action))
        if width == 320:
            check(f"{name}: a group's values are as wide as the list", first["width"] >= 319, first["width"])
            plain = page.evaluate(boxes, "[data-plain]")[1]
            check(f"{name}: a plain value is as wide as the list", plain["width"] >= 319, plain["width"])
        check_fits(page, f"{name}: a long word breaks and nothing sticks out")
        in_row = page.evaluate("document.querySelector('[data-in-row]').getBoundingClientRect().width")
        check(f"{name}: still has a width in a row that sizes to its content", in_row >= 200, in_row)
        if direction == "ltr":
            check_axe(page, name)
        page.context.close()


TIMELINE = """<main id="box"><ol class="dp-timeline">
    <li class="dp-timeline-item"><time datetime="2030-01-01">Jan 1</time><p>A long note. """ + "Sample words that wrap. " * 30 + """</p></li>
    <li class="dp-timeline-item" aria-current="step"><span class="dp-timeline-mark" aria-hidden="true">2</span><time datetime="2030-01-02">Jan 2</time>
      <p>one_very_long_word_without_any_space_in_it_that_has_to_break_somewhere_in_a_narrow_box</p>
      <ol class="dp-timeline"><li class="dp-timeline-item"><p>Inside</p></li></ol></li>
    <li class="dp-timeline-item" data-dp-coming><time datetime="2030-01-03">Jan 3</time><p>Coming: the end</p></li>
  </ol></main>"""

# What each outer item draws: its dot, its line and where its words start
TIMELINE_PARTS = """() => [...document.querySelector('.dp-timeline').children].map((item) => {
    const dot = getComputedStyle(item, '::before'), line = getComputedStyle(item, '::after'), box = item.getBoundingClientRect();
    const words = item.querySelector('p').getBoundingClientRect(), mark = item.querySelector(':scope > .dp-timeline-mark');
    return { dot: dot.content !== 'none' && [parseFloat(dot.width), dot.borderTopStyle], mark: Boolean(mark),
        line: line.content !== 'none' && [parseFloat(line.height), line.borderInlineStartStyle], height: box.height,
        indent: document.documentElement.dir === 'rtl' ? box.right - words.right : words.left - box.left,
        lineStart: parseFloat(document.documentElement.dir === 'rtl' ? line.right : line.left),
        outline: getComputedStyle(mark || item, mark ? null : '::before').outlineStyle };
})"""


TIMELINE_USES = """<main id="box">
  <ol class="dp-timeline"><li class="dp-timeline-item"><time datetime="2030-01-01">Jan 1</time><p>On a page, with <a href="#a">a link</a></p></li>
    <li class="dp-timeline-item"><time datetime="2030-01-02">Jan 2</time><p>Sample ready</p></li></ol>
  <div class="dp-card"><h2 class="dp-card-title">In a card</h2>
    <ol class="dp-timeline"><li class="dp-timeline-item dp-timeline-item--ok"><time datetime="2030-01-03">Jan 3</time><p>Sample paid</p></li></ol></div></main>"""


def check_timeline_tones(browser):
    """A tone on a coming item never shows, so each tone in the docs' examples is also on one that has happened"""
    page = open_page(browser, "docs/timeline.html", reduced_motion="reduce", whole=True)
    hidden = page.evaluate("""['ok', 'danger', 'spark', 'deep'].filter((tone) => [...document.querySelectorAll('[data-doc-preview]')].some((box) => {
        const toned = [...box.querySelectorAll('.dp-timeline-item--' + tone)];
        return toned.length && toned.every((item) => item.hasAttribute('data-dp-coming'));
    }))""")
    check("timeline: every tone in an example is on an item where it shows", not hidden, hidden)
    page.context.close()


def timeline(browser):
    """Timelines: the dot or mark, a line as tall as its item, the current and coming items, right to left and the listed uses"""
    check_timeline_tones(browser)
    check_uses(browser, "timeline", TIMELINE_USES, ".dp-timeline")
    for width, direction in ((1280, "ltr"), (320, "ltr"), (320, "rtl")):
        page = part_page(browser, TIMELINE, width)
        page.evaluate("(d) => document.documentElement.dir = d", direction)
        name = f"timeline at {width} {direction}"
        first, current, coming = page.evaluate(TIMELINE_PARTS)
        check(f"{name}: an item gets a 12px dot, and a mark takes its place", first["dot"] == [12, "solid"] and current["mark"] and not current["dot"], (first, current))
        check(f"{name}: the line runs the height of its item, and the last item has none",
              all(item["line"] and item["height"] - item["line"][0] < 40 for item in (first, current)) and not coming["line"], (first, current, coming))
        check(f"{name}: the line is under the marks, on the start side", all(item["lineStart"] == 11 for item in (first, current)), [i["lineStart"] for i in (first, current)])
        check(f"{name}: words start beside the marks, on the start side", all(30 <= item["indent"] <= 40 for item in (first, current, coming)), [i["indent"] for i in (first, current, coming)])
        check(f"{name}: the current item has a ring", current["outline"] == "solid" and first["outline"] == "none", (current["outline"], first["outline"]))
        check(f"{name}: a coming item is hollow and dashed, as is the line up to it",
              coming["dot"][1] == "dashed" and current["line"][1] == "dashed" and first["line"][1] == "solid", (coming, current["line"]))
        check_fits(page, f"{name}: nothing sticks out")
        check_axe(page, name)
        page.evaluate("document.querySelector('.dp-timeline').lastElementChild.hidden = true")
        check(f"{name}: no line leads to a hidden item", page.evaluate(TIMELINE_PARTS)[1]["line"] is False)
        page.evaluate("document.querySelectorAll('.dp-timeline-item > :not(.dp-timeline-mark)').forEach((words) => words.remove())")
        check(f"{name}: empty items keep their marks apart", all(item["height"] >= 40 for item in page.evaluate(
            "[...document.querySelectorAll('.dp-timeline > :not([hidden])')].map((item) => ({ height: item.offsetHeight }))")))
        page.context.close()


def avatar_fixture():
    wide = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='90' height='40'%3E%3Crect width='100%25' height='100%25' fill='teal'/%3E%3C/svg%3E"
    tall = wide.replace("width='90' height='40'", "width='40' height='90'")
    square = wide.replace("width='90'", "width='40'")
    stacked = "".join(f'<li><a class="dp-avatar" href="#a"><span aria-hidden="true">S{n}</span><span class="dp-hidden">Sample {n}</span></a></li>' for n in range(9))
    return f"""<main id="box" style="inline-size: 12rem">
      <p><span class="dp-avatar" data-plain aria-hidden="true">SP</span> <span class="dp-avatar" data-set style="--dp-avatar-size: 5rem" aria-hidden="true">SP</span>
        <span style="font-size: 2rem"><span class="dp-avatar" data-big-text aria-hidden="true">SP</span></span></p>
      <p><span class="dp-avatar" data-picture><img src="{square}" alt="">SQ</span> <span class="dp-avatar" data-picture><img src="{tall}" alt="">TA</span>
        <span class="dp-avatar" data-broken><img src="data:image/png;base64,AAAA" alt="">BR</span></p>
      <ul class="dp-avatars" aria-label="Sample team">{stacked}<li><span class="dp-avatar" data-more><span aria-hidden="true">+3</span><span class="dp-hidden">and 3 more</span></span></li></ul></main>"""


def avatar_uses():
    person = '<span class="dp-avatar" aria-hidden="true">SP</span> Sample Person'
    stack = ('<ul class="dp-avatars" aria-label="Sample team"><li><a class="dp-avatar" href="#a"><span aria-hidden="true">AE</span>'
             '<span class="dp-hidden">Ada Example</span></a></li><li><span class="dp-avatar"><span aria-hidden="true">+2</span>'
             '<span class="dp-hidden">and 2 more</span></span></li></ul>')
    return f"""<header class="dp-nav"><a class="dp-nav-brand" href="#a">Sample shop</a>
        <a class="dp-avatar" href="#a"><span aria-hidden="true">SP</span><span class="dp-hidden">Your account</span></a></header>
      <main id="box">
      <ul class="dp-list"><li class="dp-list-item"><h2 class="dp-list-title">{person}</h2><p class="dp-list-text">In a list row</p></li></ul>
      <article><div class="dp-cluster">{person}</div><p>A sample comment.</p></article>
      <div class="dp-card"><h2 class="dp-card-title">In a card</h2>{stack}</div>
      <table class="dp-table"><caption>In a table cell</caption><thead><tr><th scope="col">Person</th><th scope="col">Team</th></tr></thead>
        <tbody><tr><th scope="row">{person}</th><td data-label="Team">{stack}</td></tr></tbody></table></main>"""


def check_stacked_initials(browser):
    """In a stack, wide initials and a count keep clear of the avatar that laps over them, and of the gap around it"""
    names = ("WM", "MW", "+99", "WM")
    stacks = "".join(f'<ul class="dp-avatars" style="{size}">' + "".join(f'<li><span class="dp-avatar"><span aria-hidden="true">{name}</span></span></li>' for name in names) + "</ul>"
                     for size in ("", "--dp-avatar-size: 5rem"))
    for theme in ("fig", "orchard", "harbor"):
        for rtl in (False, True):
            page = show_fixture(browser, "docs/avatar.html", f'<main data-dp-theme="{theme}">{stacks}</main>', 800, rtl=rtl)
            page.evaluate("document.fonts.ready")
            room = page.evaluate("""(rtl) => [...document.querySelectorAll('.dp-avatar')].flatMap((one) => {
                const next = one.parentElement.nextElementSibling?.firstElementChild;
                if (!next) return [];
                const words = document.createRange();
                words.selectNodeContents(one.firstElementChild);
                const own = words.getBoundingClientRect(), over = next.getBoundingClientRect(), gap = parseFloat(getComputedStyle(next).boxShadow.split('px').at(-2));
                return [[one.textContent, Math.round(((rtl ? own.left - over.right : over.left - own.right) - gap) * 10) / 10]];
            })""", rtl)
            check(f"avatar {theme} {'rtl' if rtl else 'ltr'}: initials in a stack are whole, with room to the next one", len(room) == 6 and all(space >= 1 for _, space in room), room)
            page.context.close()


def avatar(browser):
    """Avatars: size from text or setting, pictures over initials, the stack's wrapping, names, right to left and the listed uses"""
    check_uses(browser, "avatar", avatar_uses(), ".dp-avatar, .dp-avatars")
    check_stacked_initials(browser)
    for width in (1280, 320):
        page = open_page(browser, "docs/avatar.html", width, whole=True)
        found = page.evaluate("""() => [...document.querySelectorAll('[data-doc-preview] .dp-cluster > .dp-avatar:first-child')].filter((one) => !one.nextElementSibling).map((one) => {
            const name = document.createRange();
            name.selectNodeContents(one.nextSibling);
            return [name.toString().trim(), Math.round(Math.min(...[...name.getClientRects()].map((line) => line.left)) - one.getBoundingClientRect().right)];
        })""")
        check(f"avatar docs at {width}: every line of a name stays beside its avatar, with room between", len(found) == 6 and all(room >= 8 for _, room in found), found)
        page.context.close()
    # width, height and initials, each as a multiple of the text size around the avatar
    size = """(s) => { const a = document.querySelector(s), text = parseFloat(getComputedStyle(a.parentElement).fontSize);
        return [a.offsetWidth, a.offsetHeight, parseFloat(getComputedStyle(a).fontSize)].map((px) => Math.round(px / text * 10) / 10); }"""
    for direction in ("ltr", "rtl"):
        page = part_page(browser, avatar_fixture(), 800)
        page.evaluate("(d) => document.documentElement.dir = d", direction)
        name = f"avatar {direction}"
        plain, big = page.evaluate(size, "[data-plain]"), page.evaluate(size, "[data-big-text]")
        check(f"{name}: 2.5 times the text, initials the text's size", plain == [2.5, 2.5, 1], plain)
        check(f"{name}: bigger text around it, bigger avatar", big == [2.5, 2.5, 1], big)
        chosen = page.evaluate("""(() => { const a = document.querySelector('[data-set]'), root = parseFloat(getComputedStyle(document.documentElement).fontSize);
            return [a.offsetWidth / root, parseFloat(getComputedStyle(a).fontSize) / root]; })()""")
        check(f"{name}: --dp-avatar-size sets it, and the initials grow", [round(x, 1) for x in chosen] == [5, 2], chosen)
        filled = page.evaluate("[...document.querySelectorAll('[data-picture] img')].map((i) => [i.offsetWidth, i.offsetHeight, i.naturalWidth])")
        check(f"{name}: a square and a tall picture fill the avatar", all(abs(f[0] - f[1]) <= 1 and f[0] >= 38 for f in filled) and all(f[2] for f in filled), filled)
        broken = page.locator("[data-broken]").screenshot()
        page.evaluate("document.querySelector('[data-broken] img').remove()")
        differs = compare_pictures(page, broken, page.locator("[data-broken]").screenshot())
        check(f"{name}: a broken picture draws nothing over the initials", differs["pixels"] == 0, differs)
        boxes = page.evaluate("[...document.querySelectorAll('.dp-avatars .dp-avatar')].map((a) => a.getBoundingClientRect().toJSON())")
        lines = sorted({round(box["top"]) for box in boxes})
        side = "left" if direction == "ltr" else "right"
        starts = [next(box[side] for box in boxes if round(box["top"]) == line) for line in lines]
        check(f"{name}: a long stack wraps, and every line starts at the same place", len(lines) > 1 and max(starts) - min(starts) < 1, (lines, starts))
        step = boxes[1]["left"] - boxes[0]["left"]
        check(f"{name}: each laps over the one before, on the reading side", abs(step - (1 if direction == "ltr" else -1) * boxes[0]["width"] * 0.9) < 1, step)
        check_fits(page, f"{name}: nothing sticks out")
        plus_first = page.evaluate("""(() => { const text = document.querySelector('[data-more] span').firstChild, range = document.createRange();
            const left = (at) => { range.setStart(text, at); range.setEnd(text, at + 1); return range.getBoundingClientRect().left; };
            return left(0) < left(1); })()""")
        check(f"{name}: the count reads +3, not 3+", plus_first)
        check(f"{name}: a stack is read as names", page.get_by_role("link", name="Sample 4", exact=True).count() == 1)
        page.locator(".dp-avatars a").nth(1).focus()
        check(f"{name}: the focused one comes to the front", page.evaluate("""(() => { const a = document.activeElement, box = a.getBoundingClientRect();
            return document.elementFromPoint(box.right - 3, box.top + box.height / 2) === a || a.contains(document.elementFromPoint(box.right - 3, box.top + box.height / 2)); })()"""))
        check_axe(page, name)
        page.context.close()


def chip_fixture():
    def removable(tag, word):
        return (f'<{tag} class="dp-chip" data-word="{word}">{word} <button type="button" class="dp-close dp-close--small" '
                f'data-dp-dismiss="" aria-label="Remove {word}" hidden></button></{tag}>')
    return f"""<main id="box">
      <h2>Filters</h2><ul class="dp-chips" data-list>{"".join(removable("li", word) for word in ("Apple", "Bread", "Cake"))}</ul>
      <h2>Recipients</h2><div class="dp-chips" data-spans>{"".join(removable("span", word) for word in ("Dill", "Egg"))}</div>
      <p><a class="dp-chip" href="#a">Go</a> <span class="dp-chip" data-long>a_very_long_tag_without_any_space_in_it_that_has_to_break_somewhere_in_a_narrow_box_or_stick_out</span></p></main>"""


def chip_uses():
    def chips(label, *words):
        items = "".join(f'<li class="dp-chip">{word} <button type="button" class="dp-close dp-close--small" data-dp-dismiss="" '
                        f'aria-label="Remove {word}" hidden></button></li>' for word in words)
        return f'<ul class="dp-chips" aria-label="{label}">{items}</ul>'
    return f"""<main id="box">
      <div class="dp-cluster"><span>Filtered by</span>{chips("Filters", "Vegan", "Under 10 dollars")}</div>
      <div class="dp-card"><h2 class="dp-card-title">In a card</h2>{chips("Made with", "Wheat", "Rye")}</div>
      <table class="dp-table"><caption>In a table cell</caption><thead><tr><th scope="col">Sample item</th><th scope="col">Tags</th></tr></thead>
        <tbody><tr><th scope="row">Sample loaf</th><td data-label="Tags">{chips("Tags", "New", "Seeded")}</td></tr></tbody></table>
      <form action="#sent"><div class="dp-field"><label for="who">Add a recipient</label>{chips("Recipients", "Ada Example", "Noor Testcase")}
        <input id="who" name="who"></div></form></main>"""


def chip(browser):
    """Chips: wrapping, targets, removing one with the focus moving on, right to left, a script-less page and the listed uses"""
    focused = "document.activeElement.getAttribute('aria-label') || document.activeElement.textContent.trim()"
    check_uses(browser, "chip", chip_uses(), ".dp-chip, .dp-chips", start=True)
    page = part_page(browser, chip_uses(), 320, start=True)
    for word, after in (("Vegan", "Under 10 dollars"), ("New", "Seeded"), ("Ada Example", "Noor Testcase")):
        page.get_by_role("button", name=f"Remove {word}").press("Enter")
        page.get_by_role("button", name=f"Remove {word}").wait_for(state="hidden")
        check(f"chip uses: after {word}, focus goes to the next chip of the same row", page.evaluate(focused) == f"Remove {after}", page.evaluate(focused))
    page.get_by_role("button", name="Remove Noor Testcase").press("Enter")
    page.get_by_role("button", name="Remove Noor Testcase").wait_for(state="hidden")
    check("chip uses: after a field's last value, focus goes to its input", page.evaluate("document.activeElement.id") == "who", page.evaluate("document.activeElement.outerHTML.slice(0, 80)"))
    check("chip uses: removing a field's value doesn't send the form", not page.url.endswith("#sent"), page.url)
    page.context.close()
    page = part_page(browser, chip_fixture(), 320)
    check("chip: without the script no remove button shows", page.locator(".dp-close:visible").count() == 0)
    page.context.close()
    for direction in ("ltr", "rtl"):
        page = part_page(browser, chip_fixture(), 320, start=True)
        page.evaluate("(d) => document.documentElement.dir = d", direction)
        name = f"chip {direction}"
        check_fits(page, f"{name}: nothing sticks out")
        check(f"{name}: a long one wraps", page.locator("[data-long]").bounding_box()["height"] > 40)
        small = page.evaluate("[...document.querySelectorAll('#box :is(a, button)')].map((c) => [c.offsetWidth, c.offsetHeight]).filter(([w, h]) => w < 24 || h < 24)")
        check(f"{name}: links and remove buttons are at least 24px", not small, small)
        words, button = page.locator('[data-word="Apple"]').bounding_box(), page.get_by_role("button", name="Remove Apple").bounding_box()
        check(f"{name}: the remove button is at the end of its chip",
              (button["x"] > words["x"] + words["width"] / 2) == (direction == "ltr"), (words, button))
        check_axe(page, name)
        page.get_by_role("button", name="Remove Apple").focus()
        page.keyboard.press("Enter")
        page.locator('[data-word="Apple"]').wait_for(state="hidden")
        check(f"{name}: focus goes to the next chip's button", page.evaluate(focused) == "Remove Bread", page.evaluate(focused))
        page.wait_for_function("document.getElementById('dp-status')?.textContent === 'Apple removed'")
        check(f"{name}: and the removal is announced", True)
        page.get_by_role("button", name="Remove Dill").focus()
        page.keyboard.press("Enter")
        page.locator('[data-word="Dill"]').wait_for(state="hidden")
        check(f"{name}: a row of spans does the same", page.evaluate(focused) == "Remove Egg", page.evaluate(focused))
        page.keyboard.press("Enter")
        page.locator('[data-word="Egg"]').wait_for(state="hidden")
        check(f"{name}: after the last one focus goes to the heading", page.evaluate(focused) == "Recipients", page.evaluate(focused))
        page.evaluate("document.addEventListener('dp:dismiss', (event) => event.preventDefault())")
        page.get_by_role("button", name="Remove Cake").click()
        check(f"{name}: preventDefault on dp:dismiss keeps a chip", page.locator('[data-word="Cake"]').is_visible())
        check(f"{name}: no errors", not page.problems, page.problems[:2])
        page.context.close()
    page = part_page(browser, chip_fixture(), 800, start=True)
    page.get_by_role("button", name="Remove Apple").click()
    page.locator('[data-word="Apple"]').wait_for(state="hidden")
    page.wait_for_timeout(300)  # the status line gets its text a moment later
    said = page.evaluate("document.getElementById('dp-status').textContent")
    check("chip: a mouse click announces the removal too", said == "Apple removed", said)
    page.context.close()
    dismiss_close(browser)
    said_on_close(browser)


def said_on_close(browser):
    """What is closed by mouse, touch or keyboard is read out once. Safari gives a pressed button no focus, so there nothing moves"""
    body = """<main id="box"><p>Sample</p><input class="dp-input" id="field" aria-label="Sample field"><div style="block-size: 90rem"></div>
        <div class="dp-alert" id="alert"><p class="dp-alert-text">Saved</p><button type="button" class="dp-close" data-dp-dismiss aria-label="Close" hidden></button></div>
        <h2>Sample cart</h2><ul class="dp-list"><li class="dp-list-item" id="item">Tea <button type="button">Remove</button></li><li class="dp-list-item">Jam <button type="button">Remove</button></li></ul>
        <table class="dp-table"><tbody><tr id="row"><td>One</td><td><button type="button">Remove</button></td></tr><tr><td>Two</td><td><button type="button">Remove</button></td></tr></tbody></table>
        <div id="note">A note <button type="button"><span>Hide</span></button></div>
        <dialog class="dp-dialog" id="ask" aria-label="Sample question"><button type="button">Done</button></dialog>
        <div style="block-size: 90rem"></div></main>"""
    listen = """async () => {
        window.dp = await import('/dist/js/depth-ui.js');
        window.heard = [];
        document.addEventListener('focusin', ({ target }) => target.matches('.dp-hidden') && target.textContent && heard.push(target.textContent));
        const line = document.querySelector('#dp-status');
        new MutationObserver(() => line.textContent && heard.push(line.textContent)).observe(line, { childList: true });
        for (const id of ['item', 'row', 'note', 'ask']) {
            const part = document.getElementById(id);
            part.querySelector('button').addEventListener('click', () => dp.hide(part, { said: `${id} gone` }));
        }
    }"""
    wanted = {"alert": "Message dismissed", "item": "item gone", "row": "row gone", "note": "note gone", "ask": "ask gone"}
    ways = {"mouse": lambda button: button.click(), "touch": lambda button: button.tap(), "keyboard": lambda button: button.press("Enter")}
    for way, press in ways.items():
        page = part_page(browser, body, start=True, has_touch=True)
        page.evaluate(listen)
        for ident, words in wanted.items():
            button = page.locator(f"#{ident} button")
            button.scroll_into_view_if_needed() if ident != "ask" else page.evaluate("document.querySelector('#ask').showModal()")
            before = page.evaluate("heard.length = 0, scrollY")
            press(button)
            page.locator(f"#{ident}").wait_for(state="hidden")
            page.wait_for_timeout(300)  # the status line may get its text a moment later
            heard, moved = page.evaluate("[heard, scrollY]")
            check(f"close, {way}: '{words}' is read out once, and the page stays where it is", heard == [words] and moved == before, (heard, before, moved))
        check(f"close, {way}: no errors", not page.problems, page.problems[:2])
        page.context.close()

    # The button is switched off while the server answers, and no browser leaves focus on it then
    page = part_page(browser, body, start=True)
    page.evaluate(listen)
    page.evaluate("""() => {
        const note = document.querySelector('#note'), old = note.querySelector('button'), button = old.cloneNode(true);
        old.replaceWith(button);
        button.addEventListener('click', () => { button.disabled = true; setTimeout(() => dp.hide(note, { said: 'note gone' }), 300); });
    }""")
    page.locator("#note button").click()
    page.locator("#note").wait_for(state="hidden")
    page.wait_for_timeout(300)
    first = page.evaluate("heard.splice(0)")
    page.evaluate("async () => { document.querySelector('#note').hidden = false; await dp.hide(document.querySelector('#note'), { said: 'again' }); }")
    page.wait_for_timeout(300)
    found = [first, page.evaluate("heard")]
    check("close: a button switched off while it waits still counts, and only once", found == [["note gone"], []], found)
    page.context.close()

    # Only what the visitor just did: not a press that was long ago, or on something else, or by a script
    page = part_page(browser, body, start=True)
    page.evaluate(listen)
    page.evaluate("for (const button of document.querySelectorAll('main button')) button.replaceWith(button.cloneNode(true))")
    gone = "(id) => { heard.length = 0; return dp.hide(document.getElementById(id), { said: 'gone' }) }"
    for ident, name, act in (("item", "focus went on to a field", lambda: (page.locator("#item button").click(), page.focus("#field"))),
                             ("row", "the last press was on something else", lambda: (page.locator("#row button").click(), page.locator("#note").click(position={"x": 5, "y": 5}))),
                             ("note", "a script pressed it", lambda: page.evaluate("document.querySelector('#note button').click()"))):
        act()
        page.evaluate(gone, ident)
        page.wait_for_timeout(300)
        check(f"close: nothing is read out when {name}", page.evaluate("heard") == [], page.evaluate("heard"))
    page.context.close()

    page = part_page(browser, """<div id="box" data-dp-region="error" aria-busy="false"><div class="dp-region-content"></div>
        <div data-dp-when="error"><button type="button" data-dp-retry>Try again</button></div></div>""", start=True)
    page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        let isWorking = false;
        await dp.fill(document.querySelector('#box'), { name: 'the menu', render: () => '<p>Soup</p>',
            source: async () => { if (!isWorking) { isWorking = true; throw new Error('Sample'); } return ['Soup']; } });
    }""")
    page.get_by_role("button", name="Try again").click()
    page.wait_for_timeout(600)
    found = page.evaluate("document.querySelector('#dp-status').textContent")
    check("close: after a press on Try again, the end of a quick load is read out", found == "Finished loading the menu", found)
    page.context.close()


def search_box(ident="q", value="", button=True, extra=""):
    """The search markup of docs/search.html, with a value or an attribute of the input when a check needs one"""
    go = '<button type="submit" class="dp-button dp-button--small">Search</button>' if button else ""
    return (f'<search class="dp-search" aria-label="Search {ident}"><form action="#sent"><label class="dp-hidden" for="{ident}">Search {ident}</label>'
            '<div class="dp-input-group"><span class="dp-input-group-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/></svg></span>'
            f'<input class="dp-input" type="search" id="{ident}" name="q" value="{value}" {extra}>'
            f'<button type="button" class="dp-close dp-close--small" data-dp-search-clear aria-label="Clear {ident}" hidden></button>{go}</div></form></search>')


def search(browser):
    """Search: the button that empties the box, in a bar, above a list and a table, and on a page of its own"""
    path = "docs/search.html"
    check_part_page(browser, "search")
    check_boxes(browser, path, "search", search_box("ID"))
    uses = {
        "a bar": f'<header class="dp-nav"><a class="dp-nav-brand" href="#a">Sample shop</a><div class="dp-nav-actions">{search_box("bar", "Rye bread", button=False)}</div></header>',
        "above a list": search_box("list", "a_very_long_word_without_any_space_" * 3) + '<ul class="dp-list"><li class="dp-list-item"><p class="dp-list-title">Sample loaf</p></li></ul>',
        "above a table": search_box("table", button=False) + '<table class="dp-table"><caption>Sample orders</caption><tbody><tr><th scope="row">Sample loaf</th><td>2</td></tr></tbody></table>',
        "a page of its own": f'<h1>Search the sample shop</h1>{search_box("page")}',
    }
    for version, width, rtl in (("basic", 320, False), ("rendered", 320, True), ("basic", 1280, True), ("rendered", 1280, False)):
        page = show_uses(browser, path, "search", uses, width, version, rtl)
        sizes = page.evaluate("""[...document.querySelectorAll('.dp-search')].map((one) => {
            const input = one.querySelector('input'), clear = one.querySelector('[data-dp-search-clear]');
            return { typing: Math.round(input.getBoundingClientRect().width), clear: clear.hidden ? null : [clear.offsetWidth, clear.offsetHeight],
                ink: getComputedStyle(clear).color === getComputedStyle(input).color };
        })""")
        check(f"search uses, {width}px {version}: room to type, a clear button of 24px where there is text, drawn in the field's color",
              all(one["typing"] >= 90 and one["ink"] and (one["clear"] is None or min(one["clear"]) >= 24) for one in sizes)
              and [one["clear"] is not None for one in sizes] == [True, True, False, False], sizes)
        page.context.close()

    fixture = f'<main>{search_box("first")}{search_box("second", "Oats", button=False)}{search_box("locked", "Kept", extra="readonly")}</main>'
    page = show_fixture(browser, path, fixture)
    page.evaluate("""import('/dist/js/depth-ui.js').then((dp) => { dp.start({ panel: false }); dp.refresh(document.body);
        window.heard = []; document.addEventListener('input', (event) => heard.push(event.target.id + ':' + event.target.value));
        window.sent = 0; document.addEventListener('submit', (event) => { event.preventDefault(); sent += 1; }); })""")
    page.wait_for_timeout(200)
    shown = "[...document.querySelectorAll('[data-dp-search-clear]')].map((button) => !button.hidden)"
    found = page.evaluate(shown)
    check("search: the clear button is there for a box with text, and not for an empty or read only one", found == [False, True, False], found)
    page.locator("#first").press_sequentially("rye")
    found = page.evaluate(shown)
    check("search: typing brings the clear button, only in its own box", found == [True, True, False], found)
    page.keyboard.press("Tab")
    check("search: Tab goes from the box to the clear button", page.evaluate("document.activeElement.getAttribute('aria-label')") == "Clear first")
    page.keyboard.press("Enter")
    found = page.evaluate("[document.querySelector('#first').value, document.activeElement.id, heard.at(-1), sent, document.querySelector('#second').value]")
    check("search: the button empties its own box, keeps the keyboard there, says so with an input event and sends nothing", found == ["", "first", "first:", 0, "Oats"], found)
    check("search: an empty box has no clear button", page.evaluate(shown) == [False, True, False])
    page.locator("#first").press_sequentially("x")
    page.locator('[aria-label="Clear first"]').click()
    check("search: a click empties it too", page.evaluate("document.querySelector('#first').value") == "")
    page.locator("#first").press_sequentially("rye")
    page.keyboard.press("Enter")
    check("search: Enter sends the form", page.evaluate("sent") == 1)
    page.evaluate("document.querySelector('#second').form.reset()")
    page.evaluate("document.querySelector('#first').form.reset()")
    page.wait_for_timeout(50)
    found = page.evaluate(shown)
    check("search: after a reset the button matches what is in the box", found == [False, True, False], found)
    page.evaluate("(box) => { document.querySelector('main').insertAdjacentHTML('beforeend', box); }", search_box("late", "Later"))
    page.evaluate("import('/dist/js/depth-ui.js').then((dp) => dp.refresh(document.body))")
    page.wait_for_timeout(100)
    check("search: a box added later is picked up by refresh()", page.evaluate(shown) == [False, True, False, True])
    page.context.close()

    # In a bar, a button beside the search stays on its line
    for width in (768, 1280):
        page = show_fixture(browser, path, f"""<header class="dp-nav"><a class="dp-nav-brand" href="#a">Sample shop</a><div class="dp-nav-actions">
            {search_box("top", button=False)}<button type="button" class="dp-button">Sign in</button></div></header>""", width)
        found = page.evaluate("""['.dp-search', '.dp-nav-actions > .dp-button'].map((one) => { const at = document.querySelector(one).getBoundingClientRect(); return Math.round(at.top + at.height / 2); })""")
        check(f"search: a button beside it in a bar shares its line, {width}px", abs(found[0] - found[1]) <= 1, found)
        page.context.close()

    # The button empties the box a visitor can type in, and only inside its own group
    odd = {
        "a hidden input comes first": search_box("scoped", "Oats").replace('<input', '<input type="hidden" name="scope" value="shop"><input', 1),
        "a fieldset that is off": f'<fieldset disabled>{search_box("off", "Oats")}</fieldset>',
        "outside the group": '<div class="dp-field"><div class="dp-input-group"><input class="dp-input" type="search" aria-label="Apart" value="Oats"></div>'
                             '<button type="button" data-dp-search-clear>Clear</button></div>',
    }
    page = show_fixture(browser, path, f"<main>{''.join(odd.values())}</main>")
    page.evaluate("import('/dist/js/depth-ui.js').then((dp) => { dp.start({ panel: false }); dp.refresh(document.body); })")
    page.wait_for_timeout(200)
    found = dict(zip(odd, page.evaluate(shown)))
    check("search: the clear button shows only where there is a box it can empty", list(found.values()) == [True, False, False], found)
    page.locator('[aria-label="Clear scoped"]').click()
    found = page.evaluate("[document.querySelector('[name=scope]').value, document.querySelector('#scoped').value, document.activeElement.id]")
    check("search: a hidden input in the group keeps its value", found == ["shop", "", "scoped"], found)
    page.context.close()

    # The browser's own clear button sits at the end of the text: a click there tells whether it is still drawn.
    # Firefox has none, so a plain field tells what this browser does.
    page = show_fixture(browser, path, f'<main>{search_box("one", "Oats")}<input type="search" id="plain" aria-label="Plain" value="Oats"></main>')
    page.evaluate("import('/dist/js/depth-ui.js').then((dp) => { dp.start({ panel: false }); dp.refresh(document.body); })")
    page.wait_for_timeout(200)
    kept = {}
    for name, field, ready in (("plain", "#plain", True), ("with the script", "#one", True), ("without it", "#one", False)):
        page.evaluate("(ready) => document.documentElement.toggleAttribute('data-dp-field-ready', ready)", ready)
        end = page.locator(field).evaluate("(one) => { const at = one.getBoundingClientRect(), style = getComputedStyle(one); return [at.right - parseFloat(style.paddingRight) - 6, at.top + at.height / 2]; }")
        page.mouse.move(*end)
        page.mouse.click(*end)
        kept[name] = page.locator(field).input_value()
    check("search: one clear button, not the browser's own beside it, which stays where no script runs",
          kept["with the script"] == "Oats" and kept["without it"] == kept["plain"], kept)
    page.context.close()

    # A search field outside a dp-search is released: it looks the same with and without the rules for search
    page = show_fixture(browser, path, '<main><div class="dp-field"><input class="dp-input" type="search" id="alone" aria-label="Alone" value="Oats"></div></main>')
    found = page.evaluate("""() => {
        const field = document.getElementById('alone');
        const look = () => [...getComputedStyle(field)].map((name) => `${name}: ${getComputedStyle(field).getPropertyValue(name)}`);
        const before = look(), reaching = [];
        let taken = 0;
        const takeOut = (holder) => [...holder.cssRules].reverse().forEach((rule) => {
            if (!rule.selectorText?.includes('search')) {
                if (rule.cssRules) takeOut(rule);
                return;
            }
            if (field.matches(rule.selectorText.replace(/::[\\w-]+/g, ''))) reaching.push(rule.selectorText);
            holder.deleteRule([...holder.cssRules].indexOf(rule));
            taken++;
        });
        [...document.styleSheets].forEach(takeOut);
        const after = look();
        return { reaching, changed: before.filter((line, at) => line !== after[at]), taken: taken > 0 };
    }""")
    check("search: a search field on its own keeps its released look", found == {"reaching": [], "changed": [], "taken": True}, found)
    page.context.close()

    # Back: some browsers put the text in again after the scripts ran
    page = browser.new_context().new_page()
    page.route("**/back.html", lambda route: route.fulfill(content_type="text/html", body=f"""<!DOCTYPE html><html lang="en"><title>Back</title>
        <link rel="stylesheet" href="/dist/depth-ui.css"><script type="module" src="/dist/js/auto.js"></script>
        <main>{search_box("again")}<div class="dp-field"><label class="dp-label" for="note">Note</label><input class="dp-input" id="note" maxlength="20">
        <p class="dp-field-count">Up to 20</p></div></main>"""))
    page.goto(f"{BASE}back.html")
    page.locator("#again").fill("rye")
    page.locator("#note").fill("seeded")
    page.goto(f"{BASE}docs/search.html")
    page.go_back()
    page.wait_for_timeout(300)
    found = page.evaluate("""[document.querySelector('#again').value, document.querySelector('[data-dp-search-clear]').hidden,
        document.querySelector('#note').value, document.querySelector('.dp-field-count').textContent]""")
    check("search: after Back, the clear button and the character count match the text that came back",
          found in (["rye", False, "seeded", "6 / 20"], ["", True, "", "0 / 20"]), found)
    page.context.close()

    for scripted, expected in ((True, False), (False, True)):
        page = open_page(browser, path, java_script_enabled=scripted)
        hidden = page.locator('[data-doc-example="search-main"] [data-dp-search-clear]')
        if scripted:
            page.locator("#search-main").fill("rye")
        check(f"search docs {'with' if scripted else 'without'} the script: the clear button is {'shown' if scripted else 'left out'}", hidden.is_hidden() == expected)
        page.context.close()


# The box's border is the system's text color by its own rule, with the browser's forcing turned off
HAS_FORCED_BORDER = """(el) => {
    el.style.forcedColorAdjust = 'none';
    const probe = document.body.appendChild(document.createElement('i'));
    probe.style.cssText = 'forced-color-adjust: none; color: CanvasText';
    const wanted = getComputedStyle(probe).color;
    probe.remove();
    return parseFloat(getComputedStyle(el).borderTopWidth) > 0 && getComputedStyle(el).borderTopColor === wanted;
}"""


def sample_tip(key, control, words, more=""):
    return f'{control}<span class="dp-tooltip" id="{key}" role="tooltip" popover="manual"{more}>{words}</span>'


TOOLTIP_USES = f"""<main id="box" class="dp-stack">
  <div class="dp-cluster">{sample_tip("on-button", '<button type="button" class="dp-button" aria-describedby="on-button">Save</button>', "Keeps a draft")}
    {sample_tip("on-icon", '<button type="button" class="dp-button dp-button--icon" aria-labelledby="on-icon"><span aria-hidden="true">B</span></button>', "Bold")}</div>
  <p>A {sample_tip("on-word", '<button type="button" class="dp-tooltip-word" aria-describedby="on-word">deposit</button>', "Paid back with the cup")} is added.</p>
  <table class="dp-table"><thead><tr><th scope="col">{sample_tip("on-head", '<button type="button" class="dp-tooltip-word" aria-describedby="on-head">Wait</button>', "From order to counter")}</th></tr></thead>
    <tbody><tr><td>4 min</td></tr></tbody></table>
  <dialog class="dp-dialog" id="asks" aria-label="Sample question"><div class="dp-dialog-body">
    {sample_tip("in-dialog", '<button type="button" class="dp-button" aria-describedby="in-dialog">In a dialog</button>', "Help in a dialog")}</div></dialog></main>"""

# One control against each edge of the window
TOOLTIP_EDGES = "".join(f'<div style="position: fixed; {where}">' + sample_tip(f"edge-{name}",
    f'<button type="button" class="dp-button" aria-describedby="edge-{name}">{name}</button>',
    "Sample words that run to a few lines in a small window") + "</div>" for name, where in (
        ("top-left", "top: 0; left: 0"), ("top-right", "top: 0; right: 0"), ("middle", "top: 50%; left: 40%"), ("bottom-right", "bottom: 0; right: 0")))

# Takes the anchor positioning away, as in a browser without it
NO_ANCHOR = """() => {
    CSS.supports = () => false;
    document.head.insertAdjacentHTML('beforeend', '<style>.dp-tooltip { position-anchor: auto; inset: auto; justify-self: auto; margin: 0; position-try-fallbacks: none }</style>');
}"""

TOOLTIP_PLACE = """(key) => {
    const tip = document.getElementById(key).getBoundingClientRect();
    const at = document.querySelector(`[aria-describedby="${key}"]`).getBoundingClientRect();
    return { above: tip.bottom <= at.top + 0.5, below: tip.top >= at.bottom - 0.5, gap: Math.min(Math.abs(at.top - tip.bottom), Math.abs(tip.top - at.bottom)),
             inside: tip.left >= -0.5 && tip.top >= -0.5 && tip.right <= document.documentElement.clientWidth + 0.5 && tip.bottom <= innerHeight + 0.5,
             width: tip.width,
             off: Math.abs((tip.left + tip.right) / 2 - (at.left + at.right) / 2) };
}"""


def tooltip_ids(browser):
    """aria-describedby as people and frameworks write it: spaces around, doubled, a line break, empty, and beside a name"""
    page = part_page(browser, """<main><span class="dp-tooltip" id="tip" role="tooltip" popover="manual">Keeps a draft</span><p id="more">More</p>
        <button type="button" class="dp-button" id="a" aria-describedby="  more   tip ">A</button>
        <button type="button" class="dp-button" id="b" aria-describedby="more
            tip">B</button>
        <button type="button" class="dp-button" id="c" aria-describedby="">C</button>
        <button type="button" class="dp-button" id="d" aria-describedby="   " aria-labelledby=" tip">D</button></main>""", start=True)
    page.evaluate("""() => { window.emptyIds = 0; const find = document.getElementById;
        document.getElementById = function (id) { if (!id) window.emptyIds += 1; return find.call(this, id); }; }""")
    found = {}
    for key in "abcd":
        page.mouse.move(900, 700)
        page.wait_for_timeout(400)
        page.locator(f"#{key}").hover()
        page.wait_for_timeout(900)
        found[key] = page.locator("#tip").is_visible()
    check("tooltip: found in odd lists of ids, and no empty one asked for", found == {"a": True, "b": True, "c": False, "d": True} and page.evaluate("window.emptyIds") == 0, (found, page.evaluate("window.emptyIds")))
    page.context.close()


def tooltip(browser):
    """The tooltip: hover, keyboard focus and Escape, the pointer resting on it, taps, names, its place, and without a script"""
    check_part_page(browser, "tooltip")
    check_uses(browser, "tooltip", TOOLTIP_USES, ".dp-button, .dp-tooltip-word", start=True)
    tooltip_ids(browser)

    page = part_page(browser, TOOLTIP_USES, start=True)
    shows = lambda key: page.locator(f"#{key}").is_visible()
    button, words = page.get_by_role("button", name="Save", exact=True), page.locator("#on-button")
    check("tooltip: hidden until asked for", not page.locator(".dp-tooltip:visible").count())
    # Firefox puts a warning in the site's console for an empty id, and most controls have only one of the two attributes
    page.evaluate("""() => { window.emptyIds = 0; const find = document.getElementById;
        document.getElementById = function (id) { if (!id) window.emptyIds += 1; return find.call(this, id); }; }""")
    button.hover()
    words.wait_for(state="visible", timeout=2000)
    check("tooltip: it looks for no element without an id", page.evaluate("window.emptyIds") == 0, page.evaluate("window.emptyIds"))
    page.mouse.move(900, 700)
    page.wait_for_timeout(400)
    check("tooltip: it is the icon button's name, also while hidden", page.get_by_role("button", name="Bold", exact=True).count() == 1)
    check("tooltip: it is the button's description, also while hidden", page.get_by_role("button", name="Save", description="Keeps a draft").count() == 1)

    button.hover()
    words.wait_for(state="visible", timeout=2000)
    found = page.evaluate(TOOLTIP_PLACE, "on-button")
    check("tooltip: hover shows it beside its button", found["inside"] and (found["above"] or found["below"]) and found["gap"] < 8, found)
    words.hover()
    page.wait_for_timeout(400)
    check("tooltip: it stays while the pointer is on it", shows("on-button"))
    page.mouse.move(900, 700)
    page.wait_for_timeout(400)
    check("tooltip: it goes when the pointer leaves", not shows("on-button"))
    check("tooltip: the control's own anchor name is put back", button.evaluate("(el) => !el.style.anchorName"))

    button.hover()
    words.wait_for(state="visible", timeout=2000)
    page.keyboard.press("Escape")
    page.mouse.move(*[v + 3 for v in (button.bounding_box()["x"], button.bounding_box()["y"])])
    page.wait_for_timeout(400)
    check("tooltip: Escape closes it, and it stays closed while the pointer rests", not shows("on-button"))
    page.mouse.move(900, 700)
    page.wait_for_timeout(200)

    # Started a second time while one shows, as a page with two bundles does
    button.hover()
    words.wait_for(state="visible", timeout=2000)
    page.evaluate("import('/dist/js/tooltip.js').then(({ startTooltip }) => startTooltip())")
    page.mouse.move(900, 700)
    page.wait_for_timeout(400)
    page.evaluate("document.body.append(document.createElement('p'))")
    page.wait_for_timeout(100)
    check("tooltip: a second start leaves nothing watching the page", not shows("on-button") and not page.problems, page.problems[:2])
    button.hover()
    words.wait_for(state="visible", timeout=2000)
    button.click()
    page.wait_for_timeout(100)
    check("tooltip: a press on its button puts it away", not shows("on-button"))
    page.mouse.move(900, 700)
    page.evaluate("document.activeElement.blur()")

    page.evaluate("document.body.tabIndex = -1; document.body.focus()")
    page.keyboard.press("Tab")
    check("tooltip: keyboard focus shows it", shows("on-button"))
    page.keyboard.press("Escape")
    check("tooltip: Escape closes it and focus stays", not shows("on-button") and button.evaluate("(el) => el === document.activeElement"))
    page.keyboard.press("Tab")
    check("tooltip: focus moving on shows the next one only", shows("on-icon") and page.locator(".dp-tooltip:visible").count() == 1)

    page.locator("[aria-describedby=on-word]").click()
    check("tooltip: a press on a word shows its tooltip", shows("on-word"))
    page.mouse.click(900, 700)
    check("tooltip: a press elsewhere closes it", not shows("on-word"))

    page.evaluate("document.getElementById('asks').showModal(); document.querySelector('[aria-describedby=in-dialog]').blur()")
    page.locator("[aria-describedby=in-dialog]").focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    check("tooltip: it shows inside a dialog", shows("in-dialog"))
    page.keyboard.press("Escape")
    page.wait_for_timeout(100)
    check("tooltip: Escape closes the tooltip and leaves the dialog open", not shows("in-dialog") and page.locator("#asks").is_visible())
    page.keyboard.press("Escape")
    page.wait_for_timeout(100)
    check("tooltip: the next Escape closes the dialog", not page.locator("#asks").is_visible())

    page.mouse.move(900, 700)
    button.hover()
    words.wait_for(state="visible", timeout=2000)
    crossed = page.get_by_role("button", name="Bold", exact=True).bounding_box()
    page.mouse.move(crossed["x"] + 5, crossed["y"] + 5)
    page.mouse.move(900, 700)
    page.wait_for_timeout(500)
    check("tooltip: crossing another control on the way out leaves none open", not page.locator(".dp-tooltip:visible").count())

    button.hover()
    words.wait_for(state="visible", timeout=2000)
    button.evaluate("(el) => el.remove()")
    page.wait_for_timeout(100)
    check("tooltip: it goes with a control taken off the page", not shows("on-button"))
    page.mouse.move(900, 700)

    page.evaluate("document.getElementById('box').insertAdjacentHTML('beforeend', `" + sample_tip("later", '<button type="button" class="dp-button" aria-describedby="later">Later</button>', "Added later") + "`)")
    page.get_by_role("button", name="Later").hover()
    page.locator("#later").wait_for(state="visible", timeout=2000)
    check("tooltip: one added later works, with no errors", shows("later") and not page.problems, page.problems[:2])
    page.context.close()

    for width, rtl, anchored in ((1280, False, True), (320, False, True), (320, True, True), (320, False, False)):
        page = part_page(browser, TOOLTIP_EDGES, width, start=True)
        if rtl:
            page.evaluate("document.documentElement.dir = 'rtl'")
        if not anchored:
            page.evaluate(NO_ANCHOR)
        wrong = []
        # Without anchors, shown wide and then narrow, so what the script set before can't count
        for width, name in [(at, name) for at in ([width] if anchored else [1280, width]) for name in ("top-left", "top-right", "middle", "bottom-right")]:
            page.set_viewport_size({"width": width, "height": 800})
            page.locator(f"[aria-describedby=edge-{name}]").hover()
            page.locator(f"#edge-{name}").wait_for(state="visible", timeout=2000)
            found = page.evaluate(TOOLTIP_PLACE, f"edge-{name}")
            beside = found["below"] if name.startswith("top") else found["above"]
            if not (found["inside"] and beside and found["gap"] < 8 and found["width"] > 180 and (name != "middle" or found["off"] < 2)):
                wrong.append((name, found))
            page.mouse.move(width / 2, 200)
            page.locator(f"#edge-{name}").wait_for(state="hidden", timeout=2000)
        check(f"tooltip at {width}{' rtl' if rtl else ''}{'' if anchored else ' without anchor positioning'}: beside its button, centered where there is room, and in the window", not wrong, wrong)
        page.context.close()

    page = part_page(browser, '<main><button type="button">First</button><div style="block-size: 150vh"></div>'
                     + sample_tip("far", '<button type="button" class="dp-button" aria-describedby="far">Far down</button>', "Below the fold")
                     + '<div style="block-size: 150vh"></div></main>', start=True)
    page.evaluate(NO_ANCHOR)
    page.get_by_role("button", name="First").focus()
    page.keyboard.press("Tab")
    page.wait_for_timeout(300)
    found = page.locator("#far").is_visible() and page.evaluate(TOOLTIP_PLACE, "far")
    check("tooltip without anchor positioning: tabbing to a control off the screen shows it beside the control", found and found["inside"] and found["gap"] < 8, found)
    page.mouse.wheel(0, 60)
    page.wait_for_timeout(300)
    found = page.locator("#far").is_visible() and page.evaluate(TOOLTIP_PLACE, "far")
    check("tooltip without anchor positioning: it follows as the page scrolls", found and found["gap"] < 8, found)
    page.context.close()

    page = part_page(browser, TOOLTIP_USES, 320, start=True, has_touch=True)
    page.locator("[aria-describedby=on-word]").tap()
    check("tooltip: a tap on a word shows it", page.locator("#on-word").is_visible())
    page.touchscreen.tap(300, 700)  # the tooltip lies over the button above
    page.get_by_role("button", name="Save", exact=True).tap()
    page.wait_for_timeout(400)
    check("tooltip: a tap on a button shows none", not page.locator(".dp-tooltip:visible").count())
    page.context.close()

    page = part_page(browser, TOOLTIP_USES, forced_colors="active", start=True)
    page.get_by_role("button", name="Save", exact=True).hover()
    page.locator("#on-button").wait_for(state="visible", timeout=2000)
    check("tooltip in forced colors: it keeps a border", page.locator("#on-button").evaluate(HAS_FORCED_BORDER))
    page.context.close()

    page = open_page(browser, "docs/tooltip.html", java_script_enabled=False)
    check("tooltip: without JavaScript they stay hidden", not page.locator(".dp-tooltip:visible").count())
    page.context.close()


def sample_popover(key, button, body, title=True, close=True):
    head = f'<h4 class="dp-popover-title" id="{key}-title">Sample heading</h4>' if title else ""
    name = f'aria-labelledby="{key}-title"' if title else 'aria-label="Sample box"'
    shut = f'<button type="button" class="dp-close" popovertarget="{key}" popovertargetaction="hide" aria-label="Close"></button>' if close else ""
    return (f'<button type="button" class="dp-button" popovertarget="{key}">{button}</button>'
            f'<div class="dp-popover" id="{key}" popover role="dialog" {name}>{head}{shut}{body}</div>')


POPOVER_BODY = '<p>Sample words with <a href="#a">a link</a>.</p><div class="dp-actions"><button type="button" class="dp-button dp-button--small">Change</button></div>'

POPOVER_USES = f"""<main id="box" class="dp-stack">
  <div class="dp-cluster">{sample_popover("from-button", "Full", POPOVER_BODY)}<a href="#after">After</a></div>
  <p>A word {sample_popover("from-word", "About", '<p>Words alone.</p>', title=False, close=False)}</p>
  <table class="dp-table"><thead><tr><th scope="col">{sample_popover("from-head", "Wait", "<p>From order to counter.</p>", close=False)}</th></tr></thead><tbody><tr><td>4 min</td></tr></tbody></table>
  <div class="dp-card dp-card--deep">{sample_popover("in-card", "In a card", POPOVER_BODY)}</div>
  <dialog class="dp-dialog" id="asks" aria-label="Sample question"><div class="dp-dialog-body">{sample_popover("in-dialog", "In a dialog", POPOVER_BODY)}</div></dialog></main>"""

POPOVER_EDGES = "".join(
    f'<div style="position: fixed; {where}">{sample_popover("edge-" + name, name, "<p>" + "Sample words that run on. " * 40 + "</p>")}</div>'
    for name, where in (("top-left", "top: 0; left: 0"), ("top-right", "top: 0; right: 0"), ("middle", "top: 50%; left: 35%"), ("bottom-right", "bottom: 0; right: 0")))

POPOVER_PLACE = """(key) => {
    const box = document.getElementById(key), own = box.getBoundingClientRect();
    const at = document.querySelector(`[popovertarget="${key}"]`).getBoundingClientRect();
    const x = box.querySelector('.dp-close').getBoundingClientRect(), title = box.querySelector('.dp-popover-title').getBoundingClientRect();
    return { beside: own.top >= at.bottom - 0.5 || own.bottom <= at.top + 0.5,
             inside: own.left >= -0.5 && own.top >= -0.5 && own.right <= document.documentElement.clientWidth + 0.5 && own.bottom <= innerHeight + 0.5,
             scrolls: box.scrollHeight > box.clientHeight, sideways: box.scrollWidth - box.clientWidth,
             head: x.right <= own.right && x.left >= own.left && x.top >= own.top && x.top < title.bottom && (x.left >= title.right - 0.5 || x.right <= title.left + 0.5) };
}"""


# A popover in a box that takes focus itself, with more that open from it but are written outside it
POPOVER_NESTED = """<main id="box" tabindex="-1">
  <button type="button" popovertarget="outer">Outer</button>
  <div class="dp-popover" id="outer" popover role="dialog" aria-label="Outer"><p>Own words</p><input aria-label="Name">
    <button type="button" popovertarget="inner">Inner</button></div>
  <div class="dp-popover" id="inner" popover role="dialog" aria-label="Inner"><p>Inner words</p>
    <button type="button" popovertarget="deep" aria-haspopup="menu">More</button></div>
  <div class="dp-menu" id="deep" popover role="menu"><button type="button" class="dp-menu-item" role="menuitem">Rename</button></div>
  <a href="#a">Away</a>
  <header class="dp-nav"><button type="button" class="dp-nav-toggle" popovertarget="sheet">Menu</button>
    <nav class="dp-nav-menu" id="sheet" popover aria-label="Main"><button type="button" popovertarget="from-sheet">From the menu</button></nav></header>
  <div class="dp-popover" id="from-sheet" popover role="dialog" aria-label="From the menu"><input aria-label="In the box"></div>
  <dialog class="dp-dialog" id="asks" aria-label="Sample question"><button type="button" popovertarget="boxed">Boxed</button>
    <div class="dp-popover" id="boxed" popover role="dialog" aria-label="Boxed"><p>Boxed words</p><input aria-label="Note"></div></dialog></main>"""


def check_popover_nesting(browser):
    """Focus that goes around a popover, or into one opened from it, has not left it"""
    page = part_page(browser, POPOVER_NESTED, 320, start=True)
    open_ones = lambda: page.evaluate("[...document.querySelectorAll('[popover]:popover-open')].map((el) => el.id)")
    press = lambda name: (page.get_by_role("button", name=name, exact=True).focus(), page.keyboard.press("Enter"), page.wait_for_timeout(150))
    away = lambda: (page.get_by_role("link", name="Away").focus(), page.wait_for_timeout(150))
    for key, opener, field, words in (("outer", "Outer", "Name", "Own words"), ("boxed", "Boxed", "Note", "Boxed words")):
        if key == "boxed":
            page.evaluate("document.getElementById('asks').showModal()")
        press(opener)
        page.get_by_role("textbox", name=field).click()
        page.get_by_text(words).click()
        page.wait_for_timeout(150)
        check(f"popover: a click on its own words keeps it open, {'in a dialog' if key == 'boxed' else 'in a box that takes focus'}", key in open_ones(), open_ones())
        page.keyboard.press("Escape")
        page.wait_for_timeout(150)
    page.evaluate("document.getElementById('asks').close()")

    press("Outer")
    press("Inner")
    page.get_by_role("button", name="Inner", exact=True).focus()
    page.keyboard.press("Tab")
    page.wait_for_timeout(150)
    check("popover: Tab from the button of one written outside keeps both open", open_ones() == ["outer", "inner"], open_ones())
    press("More")
    check("popover: a menu two steps in, written outside, keeps them all open", set(open_ones()) == {"outer", "inner", "deep"}, open_ones())
    page.keyboard.press("Escape")
    page.wait_for_timeout(150)
    away()
    check("popover: focus leaving from one written outside closes them all", not open_ones(), open_ones())

    press("Menu")
    press("From the menu")
    page.get_by_role("textbox", name="In the box").focus()
    page.wait_for_timeout(150)
    check("popover: one opened from the bar's menu keeps the menu open", set(open_ones()) == {"sheet", "from-sheet"}, open_ones())
    away()
    check("popover: focus leaving both closes the menu too", not open_ones(), open_ones())
    page.context.close()


def popover(browser):
    """The popover: opening, closing and where focus goes, its place beside the button and on a phone, scrolling, and without a script"""
    check_part_page(browser, "popover")
    check_uses(browser, "popover", POPOVER_USES, ".dp-button", start=True)
    check_popover_nesting(browser)

    # A short screen: a phone on its side, or 400% zoom. Half of it is too little to read in.
    rows = "".join(f"<p>Sample line {number} of a longer text.</p>" for number in range(12))
    items = "".join(f'<li><button type="button" class="dp-menu-item">Sample action {number}</button></li>' for number in range(12))
    tall = f"""<div style="padding-block: 4rem"><button type="button" class="dp-button" popovertarget="tall">Text</button>
        <div class="dp-popover" id="tall" popover role="dialog" aria-label="Sample">{rows}</div>
        <button type="button" class="dp-button" popovertarget="long">Actions</button><ul class="dp-menu" id="long" popover>{items}</ul></div>"""
    for width, height, rtl in ((320, 256, False), (700, 340, True)):
        page = show_fixture(browser, "docs/popover.html", tall, width, rtl=rtl)
        page.set_viewport_size({"width": width, "height": height})
        found = {}
        for name, ident in (("Text", "tall"), ("Actions", "long")):
            page.get_by_role("button", name=name, exact=True).click()
            page.wait_for_timeout(300)
            found[ident] = page.evaluate("(id) => { const at = document.getElementById(id).getBoundingClientRect(); return [at.left, at.top, at.right, at.bottom, at.height].map(Math.round); }", ident)
            page.keyboard.press("Escape")
        check(f"popover and menu on a screen of {width} by {height}: tall enough to read in, and all of it on the screen",
              all(left >= 0 and top >= 0 and right <= width and bottom <= height and tallness >= 200 for left, top, right, bottom, tallness in found.values()), found)
        page.context.close()

    page = part_page(browser, POPOVER_USES, start=True)
    opener, box = page.get_by_role("button", name="Full"), page.locator("#from-button")
    focused = lambda: page.evaluate("document.activeElement.textContent || document.activeElement.getAttribute('aria-label')")
    check("popover: closed until asked for", not page.locator(".dp-popover:visible").count())
    opener.focus()
    page.keyboard.press("Enter")
    check("popover: Enter on its button opens it, with its name", page.get_by_role("dialog", name="Sample heading").is_visible())
    page.keyboard.press("Tab")
    check("popover: Tab goes on into it", box.evaluate("(el) => el.contains(document.activeElement)"), focused())
    page.keyboard.press("Escape")
    check("popover: Escape closes it and focus returns to the button", not box.is_visible() and opener.evaluate("(el) => el === document.activeElement"), focused())

    for _ in range(2):
        opener.click()
    check("popover: a second press on its button closes it", not box.is_visible())
    opener.click()
    box.get_by_role("button", name="Change").focus()
    opener.click()
    check("popover: also with focus inside it", not box.is_visible())
    opener.click()
    box.get_by_role("button", name="Close").click()
    check("popover: the close button closes it", not box.is_visible())
    opener.click()
    page.mouse.click(1000, 700)
    check("popover: a press outside closes it", not box.is_visible())

    opener.click()
    box.get_by_role("button", name="Change").focus()
    page.keyboard.press("Tab")
    page.wait_for_timeout(100)
    check("popover: Tab past its end closes it", not box.is_visible(), focused())

    page.evaluate("document.getElementById('asks').showModal()")
    page.get_by_role("button", name="In a dialog").click()
    check("popover: it opens over a dialog", page.locator("#in-dialog").is_visible())
    page.keyboard.press("Escape")
    page.wait_for_timeout(100)
    check("popover: Escape closes the popover and leaves the dialog open", not page.locator("#in-dialog").is_visible() and page.locator("#asks").is_visible())
    page.evaluate("document.getElementById('asks').close()")

    page.evaluate("document.getElementById('box').insertAdjacentHTML('beforeend', `" + sample_popover("later", "Later", POPOVER_BODY) + "`)")
    def leave_later():
        page.get_by_role("button", name="Later").click()
        page.locator("#later").get_by_role("button", name="Change").focus()
        page.get_by_role("link", name="After").focus()

    leave_later()
    check("popover: one added later also closes when focus leaves, with no errors", not page.locator("#later").is_visible() and not page.problems, page.problems[:2])
    page.evaluate("document.getElementById('later').popover = 'manual'")
    leave_later()
    check("popover: one with popover=manual stays open", page.locator("#later").is_visible())
    page.context.close()

    for width, rtl in ((1280, False), (320, False), (320, True)):
        page = part_page(browser, POPOVER_EDGES, width, start=True)
        if rtl:
            page.evaluate("document.documentElement.dir = 'rtl'")
        wrong = []
        for name in ("top-left", "top-right", "middle", "bottom-right"):
            page.locator(f"[popovertarget=edge-{name}]").first.click()
            page.wait_for_timeout(150)
            found = page.evaluate(POPOVER_PLACE, f"edge-{name}")
            # in the middle of a phone neither side may hold it: then it covers the button and still fits
            if not (found["inside"] and found["scrolls"] and found["sideways"] <= 0 and found["head"] and (found["beside"] or (width == 320 and name == "middle"))):
                wrong.append((name, found))
            page.keyboard.press("Escape")
        check(f"popover at {width}{' rtl' if rtl else ''}: beside its button, in the window, long words scroll inside, the close button by the heading", not wrong, wrong)
        page.context.close()

    page = part_page(browser, POPOVER_USES, forced_colors="active")
    page.get_by_role("button", name="Full").click()
    check("popover in forced colors: it keeps a border", page.locator("#from-button").evaluate(HAS_FORCED_BORDER))
    page.context.close()

    page = open_page(browser, "docs/popover.html", java_script_enabled=False, reduced_motion="reduce")
    button = page.locator("[popovertarget=delivery]").first
    button.click()
    check("popover: without JavaScript it opens and closes", page.locator("#delivery").is_visible())
    page.locator("#delivery .dp-close").click()
    check("popover: without JavaScript the close button works", not page.locator("#delivery").is_visible())
    page.context.close()


def backend_refusal(shop, **answers):
    """The status and answer of an order the test backend's shop turns down, or None when it takes it"""
    try:
        with shop.transaction() as db:
            backend_data.save_order(db, backend_data.SPACE, {**backend_data.PERSON, **answers})
    except backend_data.Refused as refused:
        return refused.status, refused.answer
    return None


def backend_rows(shop):
    return shop.view(backend_data.SPACE)["rows"]


def check_backend_data():
    shop = backend_data.Shop()
    samples = backend_rows(shop)
    check("backend data: a new one holds the sample orders", [row["number"] for row in samples] == [1001, 1002, 1003], samples)

    status, answer = backend_refusal(shop, name="   ", item="cake", quantity="12", note="x" * 201)
    check("backend data: every wrong field gets its own message", status == 422 and sorted(answer["errors"]) == ["item", "name", "note", "quantity"], answer)
    check("backend data: a quantity that isn't a plain number is refused", all(backend_refusal(shop, quantity=bad) for bad in ("", "-1", "1.5", "2e1", "\u00b2", "9" * 5000)))
    check("backend data: a sold out item is a 409", backend_refusal(shop, item="roll") == (409, {"message": "Seeded rolls are sold out. Nothing was saved."}))
    check("backend data: more than is left is a 409", backend_refusal(shop, item="bun", quantity="4") == (409, {"message": "Only 3 cinnamon buns are left. Nothing was saved."}))
    check("backend data: a refused order leaves the rows as they were", backend_rows(shop) == samples, backend_rows(shop))
    with shop.transaction() as db:
        refused = []
        for name in ("", " ", "x" * 61):
            try:
                backend_data.save_upload(db, backend_data.SPACE, name, 3)
            except backend_data.Refused as one:
                refused.append(one.status)
        try:
            backend_data.remove_order(db, backend_data.SPACE, 4040)
        except backend_data.Refused as one:
            refused.append(one.status)
    check("backend data: a file without a usable name and an order that isn't there are refused", refused == [422, 422, 422, 404], refused)

    with shop.transaction() as db:
        saved = backend_data.save_order(db, backend_data.SPACE, {**backend_data.PERSON, "item": "bun"})
    check("backend data: an order gets the next number and says when few are left",
          saved["number"] == 1004 and saved["left"] == 2 and saved["notice"] == "Only 2 cinnamon buns are left.", saved)
    try:
        with shop.transaction() as db:
            backend_data.save_order(db, backend_data.SPACE, backend_data.PERSON)
            raise RuntimeError("after the write")
    except RuntimeError:
        pass
    check("backend data: an error takes back what the request wrote", [row["number"] for row in backend_rows(shop)] == [1001, 1002, 1003, 1004], backend_rows(shop))

    attack = "Robert'); DROP TABLE orders;-- <img src=x onerror=alert(1)>"
    with shop.transaction() as db:
        backend_data.save_order(db, backend_data.SPACE, {**backend_data.PERSON, "name": attack})
        found = backend_data.list_orders(db, backend_data.SPACE, "DROP TABLE")
    check("backend data: a name is kept word for word, and found by search", [row["name"] for row in found] == [attack], found)
    with shop.transaction() as db:
        backend_data.start_over(db, backend_data.SPACE, empty=True)
    check("backend data: started over empty, it holds nothing", not backend_rows(shop), backend_rows(shop))


def ask_backend(server, method, path, answers=None, **headers):
    """One request to the test backend, sent as its own page would: the status and the text. Status None when no answer came."""
    body = urllib.parse.urlencode(answers) if answers is not None else None
    sent = {"Origin": server.url, "Content-Type": "application/x-www-form-urlencoded", **headers}
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    try:
        connection.request(method, path, body, {name: value for name, value in sent.items() if value is not None})
        answer = connection.getresponse()
        return answer.status, answer.read().decode()
    except (http.client.RemoteDisconnected, ConnectionResetError, ConnectionAbortedError):
        return None, ""
    finally:
        connection.close()


def page_elsewhere(browser):
    """A page on another origin. One small file of it is enough."""
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{elsewhere.server_port}/dist/depth-ui.css")
    return page


def check_backend_draft(page, server):
    """A draft that fails is saved again, never sent as an order"""
    for wish, said in (("500", "your draft was not saved"), ("drop", "your draft was saved")):
        start_backend_over(page)
        rows = server.shop.view(backend_data.SPACE)["rows"]
        page.locator("#answer").select_option(wish)
        page.get_by_label("Name on the order").fill("Sample Draft")
        page.get_by_role("button", name="Save draft", exact=True).click()
        page.wait_for_selector("#order-form[data-dp-state=error]")
        words = page.locator(".dp-form-status").inner_text()
        page.locator("#answer").select_option("")
        page.locator("#notices button", has_text="again").click()
        page.wait_for_selector("#order-form[data-dp-state=sent]")
        found = server.shop.view(backend_data.SPACE)
        check(f"backend draft, answer={wish}: trying again saves the draft and sends no order, and the words are about a draft",
              said in words and found["rows"] == rows and (found["draft"] or {}).get("name") == "Sample Draft", (words, found["rows"][len(rows):], found["draft"]))


def check_backend_focus(page):
    """Column 2 says when nothing has the focus. That a button's going away never does that is checked with its situation."""
    start_backend_over(page)
    page.evaluate("""() => {
        const button = document.querySelector('#notices').appendChild(document.createElement('button'));
        button.focus();
        button.remove();
    }""")
    found = page.evaluate(FOCUS_NOW)
    check("backend: column 2 says when nothing has the focus", "Focus was lost" in found[2], found)


def check_backend_heard(browser, server):
    """Column 2 hears every live region, and nothing behind an open modal dialog"""
    saved = next(one for one in backend_data.SITUATIONS if one["name"] == "saved")
    # a copy of the library that writes the words into an assertive region as well
    copy = (ROOT / "dist/js/status.js").read_text(encoding="utf-8").replace("function say(line, message, fresh) {", """function say(line, message, fresh) {
    const urgent = document.getElementById('urgent') ?? document.body.appendChild(Object.assign(document.createElement('div'), { id: 'urgent' }));
    urgent.setAttribute('aria-live', 'assertive');
    urgent.textContent = message;""")
    page = backend_page(browser, server, library={"status.js": copy})
    play_situation(page, saved)
    heard = page.locator("#heard .dp-list-title").all_inner_texts()
    check("backend: words a changed library also writes to an assertive region are counted", heard.count(saved["said"][-1]) == 2, heard)
    page.evaluate("""() => {
        document.querySelector('#details').showModal();
        document.querySelector('#dp-status').textContent = 'Said behind the dialog';
    }""")
    heard = page.locator("#heard .dp-list-title").all_inner_texts()
    check("backend: what is written behind an open dialog is not counted as read out", "Said behind the dialog" not in heard, heard)
    page.context.close()


def check_backend_down(page, server):
    """The page says when the backend doesn't answer, and works again once it does"""
    page.route("**/api/**", lambda route: route.abort())
    page.get_by_role("button", name="Saved", exact=True).click()
    try:
        page.wait_for_selector("text=The backend doesn't answer", timeout=2000)
        said = True
    except PlaywrightTimeout:
        said = False
    page.unroute("**/api/**")
    check("backend: a stopped server gets a sentence on the page", said)
    page.get_by_role("button", name="Sold out", exact=True).click()
    page.wait_for_selector("body[data-ran=sold]", timeout=3000)
    check("backend: once the server is back the buttons work, and the sentence is gone", not page.locator("text=The backend doesn't answer").count())


def check_backend_last(page, server):
    """The last of an item is not sold as nearly gone"""
    start_backend_over(page)
    page.get_by_label("Name on the order").fill("Sample Last")
    page.get_by_label("What").select_option("bun")
    page.get_by_label("How many").fill("3")
    page.get_by_role("button", name="Send the order").click()
    page.wait_for_selector("#order-form[data-dp-state=sent]")
    said = page.locator("#notices").inner_text()
    check("backend: with none left it says that was the last one, not to order soon", "last one" in said and "soon" not in said, said)


def wait_until(is_true):
    """Waits for something the server does, for at most five seconds."""
    ends = time.monotonic() + 5
    while not is_true() and time.monotonic() < ends:
        time.sleep(0.01)
    return is_true()


def wait_for_log(page, server, held):
    """Waits for the held back request to be over at the server, and for an answer sent after it to reach the page."""
    log = lambda: server.shop.logs.get(backend_data.SPACE, [])
    wait_until(lambda: any(f"wait={held}" in entry["path"] for entry in log()) and all(entry["status"] is not None for entry in log()))
    page.evaluate("fetch('/api/view').then((answer) => answer.json())")


def check_backend_refused(browser):
    """A space the server will not give gets the server's own sentence, not an empty page"""
    with backend.running() as server:
        page = backend_page(browser, server, query="?space=Menu")
        for name, query, status in (("a wrong space name", "?space=Menu", 400), ("a full server", "?space=late", 429)):
            if status == 429:
                for number in range(backend_data.MOST_SPACES):
                    ask_backend(server, "GET", f"/api/orders?space=s{number}")
            said = json.loads(ask_backend(server, "GET", f"/api/orders{query}")[1])["message"]
            page.goto(server.url + query)
            page.wait_for_selector("body[data-ready]")
            shown = page.locator("body").inner_text()
            check(f"backend: {name} shows what the server said", said in shown, shown[:200])
        page.context.close()


def check_backend_lock():
    """One transaction at a time, however many threads ask"""
    shop, inside = backend_data.Shop(), threading.Event()

    def second():
        with shop.transaction():
            inside.set()

    other = threading.Thread(target=second)
    with shop.transaction():
        other.start()
        early = inside.wait(0.1)   # only a time limit can show that something does not happen
    other.join()
    check("backend data: a second thread's transaction waits for the first", not early and inside.is_set(), early)


def check_backend_routes(server):
    """An endpoint added to ROUTES, with a number in its path, is reached and allowed"""
    route = ("DELETE", "/api/samples/{number}")  # a made-up path, so no route of the server is taken away
    backend.ROUTES[route] = lambda ask: backend.reply(200, {"number": ask.number})
    try:
        found = ask_backend(server, "DELETE", "/api/samples/1004")
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        connection.request("OPTIONS", "/api/samples/1004", headers={"Origin": server.url})
        allowed = connection.getresponse().getheader("Access-Control-Allow-Methods") or ""
        connection.close()
    finally:
        del backend.ROUTES[route]
    check("backend server: a new endpoint with a number in its path is reached", found == (200, '{"number": 1004}'), found)
    check("backend server: a browser is told the methods the routes have", "DELETE" in allowed, allowed)


def check_backend_command(server):
    """--allow: only local http origins, and a second start says that the running one keeps its list"""
    def start(origin):
        """The command on the port that is taken, so it always comes back: its exit code and what it printed."""
        arguments, sys.argv = sys.argv, ["backend.py", "--port", str(server.server_port), "--allow", origin]
        try:
            with contextlib.redirect_stdout(io.StringIO()) as said, contextlib.redirect_stderr(io.StringIO()):
                backend.main()
            return 0, said.getvalue()
        except SystemExit as stopped:
            return stopped.code, ""
        finally:
            sys.argv = arguments

    found = {origin: start(origin)[0] for origin in ("null", "http://example.com:80")}
    check("backend command: --allow refuses null and other hosts", found == {"null": 2, "http://example.com:80": 2}, found)
    code, said = start("http://localhost:4999")
    check("backend command: a second start says that the running one keeps its list", code == 0 and "keeps its own list" in said, said)


def check_backend_unreadable(page):
    """An answer that isn't JSON is not the same as no answer"""
    start_backend_over(page)
    page.route("**/api/orders", lambda route: route.fulfill(content_type="text/html", body="<p>Not for a program</p>"))
    page.get_by_label("Name on the order").fill("Sample Unreadable")
    page.get_by_role("button", name="Send the order").click()
    page.wait_for_selector("#order-form[data-dp-state=error]")
    said = page.locator(".dp-form-status").inner_text()
    page.unroute("**/api/orders")
    check("backend: an answer that isn't JSON says so, not that no answer came", "isn't JSON" in said and "No answer" not in said, said)


def check_backend_removed(page, server):
    """The order is deleted once its message closed for another reason than Undo, and not at all after Undo"""
    removed = next(one for one in backend_data.SITUATIONS if one["name"] == "removed")
    numbers = lambda: [row["number"] for row in server.shop.view(backend_data.SPACE)["rows"]]
    deletes = lambda: [entry for entry in server.shop.view(backend_data.SPACE)["log"] if entry["method"] == "DELETE"]
    messages = page.locator(".dp-toasts .dp-toast")

    play_situation(page, removed)
    before = len(deletes())
    check("backend removed: while the message shows, the order is still on the server", numbers() == [1001, 1002, 1003], numbers())
    messages.get_by_role("button", name="Close").click()
    wait_until(lambda: numbers() == [1001, 1003])
    check("backend removed: closed without Undo, it is deleted, once", numbers() == [1001, 1003] and len(deletes()) == before + 1, (numbers(), len(deletes())))

    play_situation(page, removed)
    before = len(deletes())
    messages.get_by_role("button", name="Undo").click()
    page.wait_for_timeout(500)
    check("backend removed: after Undo nothing is sent and the row is back",
          page.locator("#remove-1002").is_visible() and len(deletes()) == before and numbers() == [1001, 1002, 1003], (len(deletes()), numbers()))

    play_situation(page, removed)
    for number in (1001, 1003):
        page.get_by_role("button", name=f"Remove order {number}").press("Enter")
        page.wait_for_timeout(500)
    heard = page.locator("#heard .dp-list-title").all_inner_texts()
    state = page.locator("#table-region").get_attribute("data-dp-region")
    check("backend removed: the last one says both in one message, and the list shows it is empty",
          heard[-1] == "Order 1003 removed. It was the last one." and len([one for one in heard if "last one" in one]) == 1 and state == "empty", (heard, state))
    messages.filter(has_text="1003").get_by_role("button", name="Undo").press("Enter")
    page.wait_for_timeout(500)
    state = page.locator("#table-region").get_attribute("data-dp-region")
    found = [state, page.locator("#remove-1003").is_visible(), page.get_by_text("No orders yet").first.is_visible()]
    check("backend removed: Undo of the last one brings it back and takes the empty message away", found == ["ready", True, False], found)


def check_backend_taken_back(page, server):
    """Undo counts from its first moment, and a load while a removal waits does not bring the order back"""
    removed = next(one for one in backend_data.SITUATIONS if one["name"] == "removed")
    deletes = lambda: [entry for entry in server.shop.view(backend_data.SPACE)["log"] if entry["method"] == "DELETE"]
    message = lambda number: page.locator(".dp-toasts .dp-toast", has_text=str(number))
    play_situation(page, removed)
    before = len(deletes())
    page.evaluate("""() => new Promise((done) => {
        document.querySelector('#remove-1001').click();
        const look = () => {
            const undo = [...document.querySelectorAll('.dp-toast')].find((one) => one.textContent.includes('1001'))?.querySelector('.dp-toast-action');
            if (undo) {
                undo.click();
                done();
            } else {
                requestAnimationFrame(look);
            }
        };
        look();
    })""")
    wait_until(lambda: not page.locator("#table-region tr[data-dp-leaving]").count())
    check("backend removed: Undo pressed as soon as it shows keeps the row", page.locator("#remove-1001").is_visible() and len(deletes()) == before)

    page.get_by_role("button", name="Load as a table").click()
    wait_until(lambda: page.locator("#table-region tbody tr").count() == 2)
    found = [page.locator("#table-region tbody tr").count(), page.locator("#remove-1002").count()]
    check("backend removed: a load while the removal waits leaves the order out", found == [2, 0], found)
    message(1002).get_by_role("button", name="Undo").click()
    wait_until(lambda: page.locator("#remove-1002").is_visible())
    check("backend removed: Undo after that load brings the order back, and nothing was sent",
          page.locator("#remove-1002").is_visible() and len(deletes()) == before, len(deletes()) - before)


def check_backend_uploads(page, server):
    """One message for many files, and the server keeps names and sizes only"""
    files, eight = (next(one for one in backend_data.SITUATIONS if one["name"] == name) for name in ("files", "eight"))
    play_situation(page, files)
    kept = server.shop.view(backend_data.SPACE)["uploads"]
    check("backend files: the server keeps the three names and sizes", kept == [{"name": f"sample-{n}.txt", "size": 14} for n in (1, 2, 3)], kept)
    play_situation(page, eight)
    log = [entry for entry in server.shop.view(backend_data.SPACE)["log"] if entry["path"].startswith("/api/uploads") and "answer=500" in entry["path"]]
    check("backend eight: eight were sent and failed, and nothing was kept",
          len(log) == 8 and {entry["status"] for entry in log} == {500} and not server.shop.view(backend_data.SPACE)["uploads"], len(log))
    found = ask_backend(server, "POST", "/api/uploads?name=big.txt", {"text": "x" * 5000})[0]
    check("backend server: a file over the limit is refused", found == 413, found)


def check_backend_numbers(server):
    """A number nobody can read neither breaks a request nor leaves its line in the log open"""
    for name, path, headers, status in (("wait=\u00b2", "/api/orders?wait=%C2%B2", {}, 200), ("a wait of 5000 digits", f"/api/orders?wait={'9' * 5000}", {}, 200),
                                        ("a Content-Length of \u00b2", "/api/orders", {"Content-Length": "\u00b2"}, 400)):
        found = ask_backend(server, "GET", path, **headers)[0]
        open_lines = [entry["path"][:30] for entry in server.shop.view(backend_data.SPACE)["log"] if entry["status"] is None]
        check(f"backend server: {name} is answered {status}, and no line in the log stays open", found == status and not open_lines, (found, open_lines))


def check_backend_foreign(browser, server):
    """Another website, which sends no Origin with a picture, makes no space and no line in the log"""
    for site in ("cross-site", "same-site"):
        found = ask_backend(server, "GET", f"/api/orders?space={site}", Origin=None, **{"Sec-Fetch-Site": site})[0]
        check(f"backend server: a {site} request without an Origin is refused before a space is made",
              found == 403 and site not in server.shop.spaces and site not in server.shop.logs, (found, sorted(server.shop.spaces)))
    found = ask_backend(server, "GET", "/", Origin=None, **{"Sec-Fetch-Site": "cross-site"})[0]
    check("backend server: the page still opens from a link on another website", found == 200, found)
    page = page_elsewhere(browser)
    page.evaluate("(url) => new Promise((done) => { const picture = new Image(); picture.onload = picture.onerror = done; picture.src = `${url}/api/orders?space=filled`; })", server.url)
    check("backend: a picture on another origin makes no space", "filled" not in server.shop.spaces, sorted(server.shop.spaces))
    page.close()


def check_backend_server(server):
    rows = lambda: len(server.shop.view(backend_data.SPACE)["rows"])
    before = rows()
    order = backend_data.PERSON
    for wish, status in (("answer=500", 500), ("answer=401", 401)):
        found = ask_backend(server, "POST", f"/api/orders?{wish}", order)
        check(f"backend server: with {wish} it answers {status} and saves nothing", found[0] == status and rows() == before, (found, rows()))
    found = ask_backend(server, "POST", "/api/orders?answer=drop", order)
    check("backend server: a dropped answer gives no status, and the order is saved", found[0] is None and rows() == before + 1, (found, rows()))

    refused = [("another origin", {"Origin": "http://127.0.0.1:1"}), ("no origin", {"Origin": None}), ("the origin null", {"Origin": "null"})]
    for name, headers in refused:
        found = [ask_backend(server, method, path, order, **headers)[0] for method, path in (("POST", "/api/orders"), ("PUT", "/api/drafts/1"), ("POST", "/api/reset"))]
        check(f"backend server: {name} may not write", found == [403] * 3 and rows() == before + 1, (found, rows()))

    found = [ask_backend(server, "POST", "/api/orders", {"name": "x" * 5000})[0],
             ask_backend(server, "POST", "/api/orders", order, **{"Content-Type": "text/plain"})[0],
             ask_backend(server, "GET", "/dist/../src/js/form.js")[0], ask_backend(server, "GET", "/dist/%2e%2e/package.json")[0]]
    check("backend server: a large body, another kind of body and files outside dist are refused", found == [413, 415, 404, 404], found)
    status, text = ask_backend(server, "GET", "/api/orders?as=html&answer=500")
    check("backend server: a 500 says nothing about what went wrong", (status, json.loads(text)) == (500, {"message": "Something went wrong."}), text)

    slow = threading.Thread(target=ask_backend, args=(server, "GET", "/api/orders?wait=400"))
    slow.start()
    wait_until(lambda: any("wait=400" in entry["path"] for entry in server.shop.logs.get(backend_data.SPACE, [])))
    started = time.monotonic()
    ask_backend(server, "GET", "/api/orders")
    check("backend server: a held back answer holds nothing else up", time.monotonic() - started < 0.2, time.monotonic() - started)
    slow.join()


def check_backend_sharing():
    """One backend for several local pages: their spaces, and who may call it"""
    listed = "http://127.0.0.1:4999"
    with backend.running(allowed=(listed,)) as server:
        order = backend_data.PERSON
        named = lambda space: [row["name"] for row in json.loads(ask_backend(server, "GET", f"/api/orders?space={space}")[1])]
        ask_backend(server, "POST", "/api/orders?space=menu-check", {**order, "name": "Sample Menu"}, Origin=listed)
        found = named("menu-check"), named("other")
        check("backend sharing: a listed origin may write, and another space doesn't see it",
              found[0][-1] == "Sample Menu" and len(found[1]) == len(backend_data.SAMPLE_ORDERS), found)
        for name, origin in (("another port", "http://127.0.0.1:4998"), ("localhost", "http://localhost:4999"), ("a longer name", f"{listed}.example.com")):
            found = ask_backend(server, "POST", "/api/orders?space=menu-check", order, Origin=origin)[0]
            check(f"backend sharing: {name} than the listed origin is refused", found == 403 and len(named("menu-check")) == len(backend_data.SAMPLE_ORDERS) + 1, found)
        found = [ask_backend(server, "GET", "/api/orders", Host=host)[0] for host in ("attacker.example.com", f"localhost:{server.server_port}")]
        check("backend sharing: another Host gets nothing", found == [403, 403], found)
        found = [ask_backend(server, "GET", f"/api/orders?space={bad}")[0] for bad in ("", "Menu", "a%20b", "x" * 33)]
        check("backend sharing: a space with another kind of name is refused", found == [400] * 4, found)
        found = [ask_backend(server, "GET", f"/api/orders?space=s{number}")[0] for number in range(backend_data.MOST_SPACES)]
        check("backend sharing: the spaces have a limit", found[0] == 200 and found[-1] == 429, found)
        answers = []
        for origin in (listed, "http://127.0.0.1:4998"):
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            connection.request("OPTIONS", "/api/drafts/1", headers={"Origin": origin, "Access-Control-Request-Method": "PUT"})
            answer = connection.getresponse()
            answers.append((answer.status, answer.getheader("Access-Control-Allow-Origin")))
            connection.close()
        check("backend sharing: a browser is told yes for the listed origin by name, and no for others", answers == [(204, listed), (403, None)], answers)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            backend.serve(server.server_port, ())
        check("backend sharing: a second start says where it already runs", said.getvalue().strip().endswith(f"{server.url}/"), said.getvalue())


def check_backend_stops():
    """A check that fails must not leave a server on a port"""
    try:
        with backend.running() as server:
            raise RuntimeError("a failing check")
    except RuntimeError:
        pass
    try:
        with backend.running(server.server_port):
            freed = True
    except OSError:
        freed = False
    check("backend server: it stops when the check in it fails", freed)


def backend_page(browser, server, width=1280, saved=None, query="", library=None, **context):
    """The backend's page. Errors the browser logs for the refused and lost requests are expected; others are not."""
    shown = browser.new_context(viewport={"width": width, "height": 900}, **context)
    shown.add_init_script("""window.blocked = []; document.addEventListener('securitypolicyviolation', (e) => blocked.push(`${e.violatedDirective} ${e.blockedURI}`));""")
    if saved:
        shown.add_init_script(f"localStorage.setItem('depth-ui', JSON.stringify({json.dumps(saved)}))")
    page = shown.new_page()
    page.set_default_timeout(5000)
    page.problems = []
    page.on("pageerror", lambda error: page.problems.append(str(error)))
    page.on("dialog", lambda dialog: (page.problems.append(f"a script ran: {dialog.message}"), dialog.dismiss()))
    page.on("response", lambda response: page.headers.append(response.headers.get("content-security-policy")) if response.url == f"{server.url}/" else None)
    page.headers = []
    for file, text in (library or {}).items():   # a changed copy of a file of the library
        page.route(f"**/dist/js/{file}", lambda route, _, body=text: route.fulfill(content_type="text/javascript", body=body))
    page.goto(server.url + query)
    page.wait_for_selector("body[data-ready]")
    return page


def play_situation(page, situation):
    page.get_by_role("button", name=situation["title"], exact=True).click()
    page.wait_for_selector(f"body[data-ran={situation['name']}]")


# Whether nothing has the focus, what has it, and what column 2 says about it
FOCUS_NOW = "() => [document.activeElement === document.body, document.activeElement.id, document.querySelector('#focused').textContent]"


def check_backend_situations(page, server):
    samples = len(backend_data.SAMPLE_ORDERS)
    for situation in backend_data.SITUATIONS:
        name = situation["name"]
        play_situation(page, situation)
        # words come a moment after what brings them
        wait_until(lambda: page.locator("#heard .dp-list-title").all_inner_texts() == situation["said"])
        heard = page.locator("#heard .dp-list-title").all_inner_texts()
        check(f"backend {name}: the right words are read out, once each", heard == situation["said"], heard)
        rows = server.shop.view(backend_data.SPACE)["rows"]
        check(f"backend {name}: the saved rows match", len(rows) == (0 if situation["starts_empty"] else samples + situation["added"]), rows)
        check(f"backend {name}: the page shows {situation['shows']}", page.evaluate(situation["seen"]))
        panels = page.evaluate("['frontend', 'requests'].map((id) => document.querySelectorAll(`#${id} li:not([data-none])`).length)")
        check(f"backend {name}: both developers' views hold the request", all(panels), panels)
        if name == "failed":
            page.get_by_role("button", name="Send again").focus()
            page.keyboard.press("Enter")
            page.wait_for_selector("#order-form[data-dp-state=sent]")
            check("backend failed: Send again sends it", len(server.shop.view(backend_data.SPACE)["rows"]) == samples + 1)
            found = page.evaluate(FOCUS_NOW)
            check("backend: after Send again the focus stays in the form", found[1] == "send" and "lost" not in found[2], found)
        if name == "lost":
            page.get_by_role("button", name="Load the saved orders").focus()
            page.keyboard.press("Enter")
            page.wait_for_selector("#table-region tbody tr")
            found = page.evaluate(FOCUS_NOW)
            check("backend: after Load the saved orders the focus is on the orders", found[1] == "table-region" and "lost" not in found[2], found)
            page.get_by_role("tab", name="Order", exact=True).click()


def start_backend_over(page):
    page.evaluate("document.querySelector('details').open = true")
    page.get_by_role("button", name="Start over").click()
    page.wait_for_selector("text=The sample orders are back. >> nth=0")
    page.get_by_role("tab", name="Order", exact=True).click()


def check_backend_races(page, server):
    rows = lambda: server.shop.view(backend_data.SPACE)["rows"]
    start_backend_over(page)
    page.locator("#wait").fill("100")
    page.get_by_label("Name on the order").fill("Sample Twice")
    page.get_by_role("button", name="Send the order").dblclick()
    page.wait_for_selector("#order-form[data-dp-state=sent]")
    check("backend: Send pressed twice quickly saves one order", [row["name"] for row in rows()].count("Sample Twice") == 1, rows())

    other = backend_page(page.context.browser, server)
    for one, name in ((page, "Sample First"), (other, "Sample Second")):
        one.evaluate("document.querySelector('details').open = true")
        one.locator("#wait").fill("100")
        one.get_by_label("Name on the order").fill(name)
        one.get_by_role("button", name="Send the order").click()
    for one in (page, other):
        one.wait_for_selector("#order-form[data-dp-state=sent]")
    names = [row["name"] for row in rows()]
    check("backend: two pages sending at once save two orders", {"Sample First", "Sample Second"} <= set(names), names)
    other.context.close()

    # The first answer is held back and the second is not, so the order of the two is certain
    page.get_by_role("tab", name="Search").click()
    page.locator("#wait").fill("200")
    page.locator("#words").fill("sample")
    page.locator("#wait").fill("")
    page.locator("#words").fill("cookie")
    page.locator("#words").focus()
    wait_for_log(page, server, 200)
    found = page.locator("#search-region .dp-list-title").all_inner_texts()
    check("backend: a slow first search doesn't replace the newer one, and focus stays",
          found == ["Sample Robin"] and page.evaluate("document.activeElement.id") == "words", found)

    page.get_by_role("tab", name="Orders").click()
    button = page.get_by_role("button", name="Load as a table")
    page.locator("#wait").fill("200")
    button.click()
    page.locator("#wait").fill("")
    ask_backend(server, "POST", "/api/orders", {**backend_data.PERSON, "name": "Sample Newest"})
    button.focus()
    page.keyboard.press("Enter")
    wait_for_log(page, server, 200)
    shown = page.locator("#table-region tbody th").all_inner_texts()
    check("backend: a slow first load doesn't replace the newer one, and focus stays",
          shown[-1:] == ["Sample Newest"] and button.evaluate("(el) => el === document.activeElement"), shown)


def check_backend_attack(page, server):
    attack = "<img src=x onerror=alert(1)>"
    start_backend_over(page)
    page.locator("#wait").fill("")
    page.get_by_role("tab", name="Order", exact=True).click()
    page.get_by_label("Name on the order").fill(attack)
    page.get_by_role("button", name="Send the order").click()
    page.wait_for_selector("#order-form[data-dp-state=sent]")
    shown = {"the form's message": page.locator(".dp-form-status").inner_text()}
    page.get_by_role("tab", name="Orders").click()
    page.get_by_role("button", name="Load as a table").click()
    page.get_by_role("button", name="Load as a list").click()
    last = page.locator("#table-region tbody tr").last
    last.get_by_role("button", name="Ready").click()
    shown["the toast"] = page.locator(".dp-toast-text").last.inner_text()
    last.get_by_role("button", name="Details").click()
    shown["the dialog"] = page.locator("#details-text").inner_text()
    page.keyboard.press("Escape")
    # a tab pressed while the dialog is still closing is lost, so wait until it is gone and the messages are back
    page.wait_for_function("() => !document.querySelector('#details').open && document.querySelector('.dp-toasts').parentElement === document.body")
    shown["the table"] = last.inner_text()
    shown["the list"] = page.locator("#list-region li").last.inner_text()
    page.get_by_role("tab", name="Search").click()
    page.locator("#words").fill("img")
    shown["the search"] = page.locator("#search-region li").inner_text()
    wrong = {where: text for where, text in shown.items() if attack not in text}
    check("backend: a name that is an attack is shown as plain text everywhere", not wrong and not page.locator("img").count() and not page.problems,
          (wrong, page.problems))


def check_backend_origin(browser, server):
    page = page_elsewhere(browser)
    before = server.shop.view(backend_data.SPACE)["rows"]
    # no-cors is how another site can always send a form: it can't read the answer, but the request arrives
    page.evaluate("""async (url) => {
        const body = new URLSearchParams({ name: 'Sample Elsewhere', item: 'rye', quantity: '1' });
        await fetch(`${url}/api/orders`, { method: 'POST', mode: 'no-cors', body });
        await fetch(`${url}/api/reset`, { method: 'POST', mode: 'no-cors', body: new URLSearchParams({ rows: 'none' }) });
    }""", server.url)
    after = server.shop.view(backend_data.SPACE)["rows"]
    check("backend: a page of another origin saves and removes nothing", after == before and before, (before, after))
    page.close()


def check_backend_looks(browser, server):
    for version, look in (("basic", "light"), ("rendered", "dark")):
        page = backend_page(browser, server, saved={"version": version, "look": look}, reduced_motion="reduce")
        play_situation(page, next(one for one in backend_data.SITUATIONS if one["name"] == "lost"))
        found = Axe().run(page).response["violations"]
        check(f"axe: backend {version}-{look}", not found, [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in found])
        page.context.close()
    page = backend_page(browser, server, width=320, reduced_motion="reduce")
    page.get_by_role("button", name="Nearly gone").focus()
    page.keyboard.press("Enter")
    page.wait_for_selector("body[data-ran=low]")
    top = page.evaluate("Math.round(document.querySelector('#step').getBoundingClientRect().top)")
    check("backend at 320: the result of the press is in view at once", -1 <= top < 450, top)
    wide = page.evaluate("document.documentElement.scrollWidth")
    tops = page.evaluate("[...document.querySelectorAll('#step .dp-card')].map((card) => Math.round(card.getBoundingClientRect().left))")
    check("backend at 320: run with the keyboard, nothing scrolls sideways, and the views stand in one column", wide <= 320 and len(set(tops)) == 1, (wide, tops))
    page.context.close()


def backend_checks(browser):
    """The test backend in tests/: its data, its server, and what a page made with the library shows for each answer"""
    check_backend_data()
    check_backend_lock()
    check_backend_stops()
    check_backend_sharing()
    with backend.running() as server:
        page = backend_page(browser, server)
        check_backend_situations(page, server)
        check_backend_attack(page, server)
        check_backend_races(page, server)
        check_backend_draft(page, server)
        check_backend_focus(page)
        check_backend_last(page, server)
        check_backend_removed(page, server)
        check_backend_taken_back(page, server)
        check_backend_uploads(page, server)
        check_backend_down(page, server)
        check_backend_unreadable(page)
        blocked = page.evaluate("window.blocked")
        strict = page.headers and "unsafe-inline" not in page.headers[0] and "script-src" in page.headers[0]
        check("backend: everything ran under a Content-Security-Policy without unsafe-inline", strict and not blocked and not page.problems,
              (page.headers, blocked, page.problems))
        page.context.close()
        check_backend_origin(browser, server)
        check_backend_foreign(browser, server)
        check_backend_heard(browser, server)
        check_backend_refused(browser)
        check_backend_looks(browser, server)
        check_backend_server(server)
        check_backend_numbers(server)
        check_backend_routes(server)
        check_backend_command(server)


# Every name setWords() takes. The words part fails when the library has one more or one less.
WORD_NAMES = ["messages", "close", "done", "error", "loading", "loaded", "loadFailed", "nothing", "thisPart", "missing", "wrong", "answersLeft",
              "aQuestion", "sending", "sent", "failed", "charactersLeft", "charactersOver", "sortedBy", "ascending", "descending", "dismissed", "removed",
              "on", "off", "problem", *(f"panel.{name}" for name in (
                  "title", "theme", "version", "look", "text", "motion", "toasts", "contrast", "links", "spacing", "basic", "rendered", "light", "dark",
                  "normal", "stop", "stay", "timed", "reset", "device"))]
TEXT_ONLY_WORDS = ("done", "on", "off", "problem")

# The site's own words on this page stand in ‹ ›, and the library's marked ones in « », so any other letter is the library's English.
WORDS_BODY = """<main class="dp-stack">
<section data-dp-region id="menu" style="--dp-skeleton-delay: 0.05s"><div data-dp-content></div>
    <div class="dp-state" data-dp-when="error" hidden><button type="button" class="dp-button" data-dp-retry>‹again›</button></div></section>
<form id="order">
    <div class="dp-field"><input class="dp-input" id="one" required></div>
    <div class="dp-field"><label class="dp-field-label" for="two">‹two›</label><input class="dp-input" id="two" name="‹two›" required></div>
    <div class="dp-field"><label class="dp-field-label" for="three">‹three›</label><input class="dp-input" id="three" name="‹three›" type="email" required></div>
    <div class="dp-field"><label class="dp-field-label" for="four">‹four›</label><input class="dp-input" id="four" name="‹four›" required></div>
    <button class="dp-button">‹go›</button>
</form>
<div class="dp-field"><label class="dp-field-label" for="note">‹note›</label><textarea class="dp-input" id="note" maxlength="20"></textarea>
    <p class="dp-field-count"></p></div>
<table class="dp-table"><thead><tr><th scope="col" data-dp-sort>‹price›</th></tr></thead><tbody><tr><td>2</td></tr><tr><td>1</td></tr></tbody></table>
<div class="dp-alert" id="notice"><p>‹notice›</p><button type="button" class="dp-close" data-dp-dismiss aria-label="‹shut›" hidden></button></div>
<ul class="dp-chips"><li class="dp-chip">‹apples›<button type="button" class="dp-close" data-dp-dismiss aria-label="‹take out›" hidden></button></li></ul>
<label class="dp-switch"><span>‹wifi›</span><input type="checkbox" role="switch" checked></label>
<label class="dp-switch"><span>‹sound›</span><input type="checkbox" role="switch"></label>
<ol class="dp-steps"><li class="dp-steps-item">‹cart›</li><li class="dp-steps-item" data-dp-state="error">‹pay›</li>
    <li class="dp-steps-item" aria-current="step">‹send›</li></ol>
</main>"""

# Notes everything that is written into the page from here on, also words that are gone a moment later
HEAR_ALL = """() => {
    window.heard = [];
    const keep = (text) => text?.trim() && heard.push(text.trim());
    new MutationObserver((changes) => changes.forEach((change) => {
        if (change.type === 'attributes') keep(change.target.getAttribute(change.attributeName));
        change.addedNodes.forEach((node) => keep(node.textContent));
        if (change.type === 'characterData') keep(change.target.data);
    })).observe(document.body, { subtree: true, childList: true, characterData: true, attributeFilter: ['aria-label', 'title'] });
}"""

# All that is on the page now, with what CSS writes beside switches and on the steps
READ_ALL = """() => {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const found = [];
    while (walker.nextNode()) if (walker.currentNode.parentElement.tagName !== 'SCRIPT') found.push(walker.currentNode.data);
    document.querySelectorAll('[aria-label], [title]').forEach((one) => found.push(one.getAttribute('aria-label'), one.getAttribute('title')));
    const written = (selector, pseudo) => [...document.querySelectorAll(selector)]
        .map((one) => getComputedStyle(one, pseudo).content.replace(/counter\\([^)]*\\)/g, ''));
    return [...found, ...written('.dp-switch', '::after'), ...written('.dp-steps-item', '::before')].filter((one) => one?.trim()).map((one) => one.trim());
}"""

# Each word as its name between « », with what a function got
MARK_WORDS = """async ([names, textOnly]) => {
    const dp = await import('/dist/js/depth-ui.js');
    const words = { panel: {} };
    const tell = (fact) => fact instanceof Element ? fact.name : Array.isArray(fact) ? fact.join('+') : typeof fact === 'string' || typeof fact === 'number' ? fact : '';
    for (const name of names) {
        const [group, inner] = name.split('.');
        const word = textOnly.includes(name) ? `«${name}»` : (...facts) => `«${[name, ...facts.map(tell)].join('|')}»`;
        if (inner) words.panel[inner] = word; else words[group] = word;
    }
    dp.setWords(words);
}"""


def words_page(browser, body=WORDS_BODY, script="", **context):
    """A page with the library's stylesheet and nothing that has started it"""
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Words</title><link rel="icon" href="data:,">
        <link rel="stylesheet" href="/dist/depth-ui.css"></head><body>{body}{script}</body></html>"""

    def serve(page):
        page.route("**/words-fixture.html", lambda route: route.fulfill(content_type="text/html", body=html))
        page.warnings = []
        page.on("console", lambda message: message.type == "warning" and page.warnings.append(message.text))

    return open_page(browser, "words-fixture.html", before=serve, reduced_motion="reduce", **context)


def wait_heard(page, part):
    page.wait_for_function("(part) => heard.some((one) => one.includes(part))", arg=part)


# Which word stands where: by its place, so two words can't trade places unseen
PLACES = """() => {
    const panel = document.querySelector('#dp-panel'), all = (selector) => [...panel.querySelectorAll(selector)];
    const written = (selector, pseudo) => getComputedStyle(document.querySelector(selector), pseudo).content;
    return {
        title: panel.querySelector('h2').textContent,
        legends: all('legend').map((one) => one.textContent),
        choices: all('input[type="radio"]').map((one) => [one.name, one.value, one.nextElementSibling.textContent]),
        switches: all('.dp-switch').map((one) => [one.querySelector('input').name, one.querySelector('span').textContent]),
        buttons: all('button').map((one) => one.textContent),
        beside: [written('main .dp-switch:has(input:checked)', '::after'), written('main .dp-switch:has(input:not(:checked))', '::after')],
        steps: [written('.dp-steps-item:first-child', '::before'), written('.dp-steps-item[data-dp-state="error"]', '::before')],
    };
}"""


def list_places(say):
    """What PLACES has to find. say gives a word by its name, and by what it is about."""
    panel = lambda name, *facts: say(f"panel.{name}", *facts)
    choices = [("theme", "fig", "‹fig›"), ("theme", "orchard", "‹orchard›"), ("version", "basic", panel("basic")), ("version", "rendered", panel("rendered")),
               ("look", "", panel("device", "look")), ("look", "light", panel("light")), ("look", "dark", panel("dark")), ("text", "", panel("normal")),
               *(("text", size, f"{size}%") for size in ("115", "130", "150")), ("motion", "", panel("device", "motion")), ("motion", "off", panel("stop")),
               ("toasts", "stay", panel("stay")), ("toasts", "timed", panel("timed"))]
    return {
        "title": panel("title"),
        "legends": [panel(name) for name in ("theme", "version", "look", "text", "motion", "toasts")],
        "choices": [[f"dp-{name}", value, text] for name, value, text in choices],
        "switches": [[f"dp-{name}", panel(name)] for name in ("contrast", "links", "spacing")],
        "buttons": [say("close"), panel("reset")],
        "beside": [f'"{say("on")}"', f'"{say("off")}"'],
        "steps": [f'"✓" / "{say("done")}: "', f'"!" / "{say("problem")}: "'],
    }


def check_places(page, say, name):
    found, wanted = page.evaluate(PLACES), list_places(say)
    wrong = {place: found[place] for place in wanted if found[place] != wanted[place]}
    check(name, not wrong, wrong)
    first = page.toast_places
    wanted = [say("messages"), [say("close")], ["‹plain›", f"{say('done')}: ‹saved›", f"{say('error')}: ‹broke›"]]
    check(f"{name}, in the messages", first == wanted, first)


def say_everything(page, mark):
    """Does everything the library speaks at, and gives back what it wrote. mark is how a word's sentence starts, by its name."""
    page.evaluate(HEAR_ALL)
    page.evaluate("""async () => {
        window.dp = await import('/dist/js/depth-ui.js');
        dp.start({ panel: { versions: true, themes: { fig: '‹fig›', orchard: '‹orchard›' } } });
        dp.enhanceForm(document.querySelector('#order'), { send: async () => { if (window.fails) throw new Error('‹sample›'); } });
        dp.toast('‹plain›');
        dp.toast('‹saved›', { tone: 'ok' });
        dp.toast('‹broke›', { tone: 'danger' });
        window.menu = document.querySelector('#menu');
    }""")
    wait_heard(page, "‹broke›")
    page.toast_places = page.evaluate("""() => { const region = document.querySelector('.dp-toasts');
        return [region.getAttribute('aria-label'), [...new Set([...region.querySelectorAll('.dp-close')].map((one) => one.getAttribute('aria-label')))],
                [...region.querySelectorAll('.dp-toast-text')].map((one) => one.textContent)]; }""")
    # a load that takes long enough to be spoken of, then one that is empty, one that fails and one with no name
    page.evaluate("() => { window.done = dp.fill(menu, { name: '‹menu›', source: () => new Promise((answer) => (window.answer = answer)) }) }")
    wait_heard(page, mark["loading"])
    page.evaluate("() => { answer(['‹a›', '‹b›']); return done }")
    wait_heard(page, mark["loaded"])
    page.evaluate("dp.fill(menu, { name: '‹menu›', source: async () => [] })")
    wait_heard(page, mark["nothing"])
    page.evaluate("dp.fill(menu, { name: '‹menu›', source: async () => { throw new Error('‹sample›') } }).then(() => {})")
    wait_heard(page, mark["loadFailed"])
    page.evaluate("dp.fill(menu, { source: async () => [] })")
    wait_heard(page, mark["thisPart"])

    page.get_by_role("button", name="‹go›").click()
    wait_heard(page, mark["answersLeft"])
    for field, value in (("#one", "‹1›"), ("#two", "‹2›"), ("#four", "‹4›"), ("#three", "‹not an address›")):
        page.fill(field, value)
    page.get_by_role("button", name="‹go›").click()
    page.wait_for_function("document.querySelector('#three').getAttribute('aria-invalid') === 'true'")
    page.fill("#three", "sample@example.com")
    page.get_by_role("button", name="‹go›").click()
    wait_heard(page, mark["sent"])
    page.evaluate("window.fails = true")
    for field, value in (("#one", "‹1›"), ("#two", "‹2›"), ("#three", "sample@example.com"), ("#four", "‹4›")):
        page.fill(field, value)
    page.get_by_role("button", name="‹go›").click()
    wait_heard(page, mark["failed"])

    page.fill("#note", "1" * 17)
    wait_heard(page, mark["charactersLeft"])
    page.fill("#note", "1" * 20)
    wait_heard(page, mark["charactersLeft0"])
    page.evaluate("const note = document.querySelector('#note'); note.value = '1'.repeat(22); note.dispatchEvent(new Event('input', { bubbles: true }))")
    wait_heard(page, mark["charactersOver"])
    page.locator("th button").click()
    wait_heard(page, mark["ascending"])
    page.locator("th button").click()
    wait_heard(page, mark["descending"])
    # by keyboard: it is what has focus that is read on, and WebKit gives a clicked button none
    page.get_by_role("button", name="‹shut›").press("Enter")
    wait_heard(page, mark["dismissed"])
    page.get_by_role("button", name="‹take out›").press("Enter")
    wait_heard(page, mark["removed"])
    page.locator(".dp-panel-button").click()
    page.locator("#dp-panel").wait_for()
    return page.evaluate("heard") + page.evaluate(READ_ALL)


def find_english(written):
    """What is left of each text once the site's words and the marked ones are taken out"""
    left = set()
    for text in written:
        while True:
            shorter = re.sub(r"«[^«»]*»|‹[^‹›]*›", "", text)
            if shorter == text:
                break
            text = shorter
        left.update(re.findall(r"[A-Za-z][A-Za-z' ]*", text.replace("sample@example.com", "").replace("\\a", "")))
    return sorted(left)


# What the page says with no setWords(), word for word what it said before there was one
ENGLISH_SAID = [
    "Messages", "Close", "Done: ‹saved›", "Error: ‹broke›", "Loading ‹menu›", "Finished loading ‹menu›, 2 items", "Nothing to show in ‹menu›",
    "Couldn't load ‹menu›. Use the ‹again› button.", "Nothing to show in this part", "Please fill this in.",
    "4 answers need a look: a question, ‹two›, ‹three› and 1 more.", "Sending", "Sent. Thank you.",
    "That did not go through. Your answers are still here, so please try again.", "3 characters left", "No characters left",
    "2 characters over the limit", "Sorted by ‹price›, ascending", "Sorted by ‹price›, descending", "Message dismissed", "‹apples› removed",
    '"On"', '"Off"', "Accessibility and colors", "Colors", "Version", "Light or dark", "Text size", "Motion", "Stronger contrast", "Underline links",
    "Wider text spacing", "Basic", "Rendered", "Match my device", "Light", "Dark", "Normal", "Stop motion", "Stay until closed",
    "Close by themselves", "Reset everything",
]


ENGLISH_PLACES = {
    "messages": "Messages", "close": "Close", "done": "Done", "error": "Error", "on": "On", "off": "Off", "problem": "Problem",
    **{f"panel.{name}": text for name, text in (
        ("title", "Accessibility and colors"), ("theme", "Colors"), ("version", "Version"), ("look", "Light or dark"), ("text", "Text size"),
        ("motion", "Motion"), ("toasts", "Messages"), ("contrast", "Stronger contrast"), ("links", "Underline links"), ("spacing", "Wider text spacing"),
        ("basic", "Basic"), ("rendered", "Rendered"), ("light", "Light"), ("dark", "Dark"), ("normal", "Normal"), ("stop", "Stop motion"),
        ("stay", "Stay until closed"), ("timed", "Close by themselves"), ("reset", "Reset everything"), ("device", "Match my device"))},
}


def words_marked(browser):
    """Every word marked: nothing the library writes is left in English, and every word is written somewhere"""
    page = words_page(browser)
    page.evaluate(MARK_WORDS, [WORD_NAMES, list(TEXT_ONLY_WORDS)])
    mark = {name: f"«{name}" for name in WORD_NAMES}
    mark["charactersLeft0"] = "«charactersLeft|0"
    written = say_everything(page, mark)
    check_places(page, lambda name, *facts: f"«{'|'.join([name, *facts])}»", "words: each marked word stands in its own place")
    unseen = [name for name in WORD_NAMES if not any(re.search(rf"«{re.escape(name)}[|»]", one) for one in written)]
    check("words: every word of setWords() is written or read out somewhere", not unseen, unseen)
    check("words: with every word the site's own, no English of the library is left", not find_english(written), find_english(written))
    check("words: no warning and no error on the way", not page.warnings and not [one for one in page.problems if "‹sample›" not in one and "[depth-ui]" not in one],
          (page.warnings[:3], page.problems[:3]))
    page.evaluate("async () => (await import('/dist/js/depth-ui.js')).setWords({ zzzzzzzzzzzz: '' })")
    listed = re.search(r"It has: (.*)\.$", page.warnings[-1] if page.warnings else "")
    has = sorted(listed[1].split(", ")) if listed else []
    check("words: the library has exactly the words these checks know", has == sorted([*WORD_NAMES, "panel"]), set(has) ^ set([*WORD_NAMES, "panel"]))
    page.context.close()


def words_english(browser):
    """Without setWords() every sentence is the one it was"""
    page = words_page(browser)
    mark = {"loading": "Loading", "loaded": "Finished loading", "nothing": "Nothing to show", "loadFailed": "Couldn't load", "thisPart": "this part",
            "answersLeft": "answers need a look", "sent": "Sent. Thank you.", "failed": "did not go through", "charactersLeft": "3 characters left",
            "charactersLeft0": "No characters left", "charactersOver": "over the limit", "ascending": ", ascending", "descending": ", descending",
            "dismissed": "Message dismissed", "removed": " removed"}
    written = say_everything(page, mark)
    check_places(page, lambda name, *facts: ENGLISH_PLACES[name], "words: without setWords() each word stands where it did")
    missing = [one for one in ENGLISH_SAID if not any(text == one or (one.startswith('"') and text == one) for text in written)]
    check("words: without setWords() the sentences are word for word as before", not missing, missing)
    steps = page.evaluate(READ_ALL)
    found = [one for one in ('"✓" / "Done: "', '"!" / "Problem: "') if one not in steps]
    check("words: without setWords() the steps say Done and Problem", not found, [one for one in steps if "/" in one])
    page.context.close()


# Words CSS writes, with what a CSS string can't hold as it is
HARD_WORDS = [("an apostrophe", "Ma'm"), ("double quotes", 'a "b" c'), ("a backslash", "a\\b \\41"), ("a line break", "one\ntwo")]


def words_in_css(browser):
    """on, off, done and problem reach the switches and steps as they were given, also with quotes and backslashes"""
    page = words_page(browser)
    for name, word in HARD_WORDS:
        found = page.evaluate("""async (word) => {
            const dp = await import('/dist/js/depth-ui.js');
            dp.setWords({ on: word, off: word, done: word, problem: word });
            const probe = document.createElement('i');
            document.body.append(probe);
            const read = (property) => {
                // the browser reads the value back as CSS would, and writes it as a string of its own
                probe.style.fontFamily = getComputedStyle(document.documentElement).getPropertyValue(property);
                const text = getComputedStyle(probe).fontFamily.slice(1, -1);
                return text.replace(/\\\\([0-9a-f]{1,6}) ?|\\\\(.)/gi, (all, code, one) => (code ? String.fromCodePoint(parseInt(code, 16)) : one));
            };
            const found = ['--dp-switch-on-label', '--dp-switch-off-label', '--dp-steps-done-label', '--dp-steps-error-label'].map(read);
            const shown = [getComputedStyle(document.querySelector('.dp-switch'), '::after').content, getComputedStyle(document.querySelector('.dp-steps-item'), '::before').content];
            probe.remove();
            return { found, shown };
        }""", word)
        check(f"words: CSS gets a word with {name} as it is", found["found"] == [word, word, f"{word}: ", f"{word}: "]
              and found["shown"][0] not in ("none", '"On"') and "Done" not in found["shown"][1], found)
    found = page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        document.querySelector('.dp-steps').style.setProperty('--dp-steps-done-label', '"‹nearer›"');
        dp.setWords({ done: '‹site›', on: '', off: undefined, problem: null });
        return [getComputedStyle(document.querySelector('.dp-steps-item'), '::before').content,
                getComputedStyle(document.querySelector('.dp-switch'), '::after').content, document.documentElement.getAttribute('style')];
    }""")
    check("words: a value on the steps wins, and an empty word gives the English back",
          found[0] == '"✓" / "‹nearer›"' and found[1] == '"On"' and found[2] == '--dp-steps-done-label: "‹site›: ";', found)
    found = page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        const { style } = document.documentElement;
        dp.setWords(null);
        style.setProperty('--dp-switch-on-label', '"‹own›"');
        dp.setWords({ on: '' });
        dp.setWords(null);
        const kept = getComputedStyle(document.querySelector('.dp-switch'), '::after').content;
        // what the library writes it takes off again, and what the site writes over it stays
        dp.setWords({ on: 'Sí', off: 'No' });
        style.setProperty('--dp-switch-off-label', '"‹later›"');
        dp.setWords(null);
        return [kept, style.getPropertyValue('--dp-switch-on-label'), style.getPropertyValue('--dp-switch-off-label')];
    }""")
    check("words: only what the library wrote on <html> is taken off again", found == ['"‹own›"', "", '"‹later›"'], found)
    check("words in CSS: no warning and no error", not page.warnings and not page.problems, (page.warnings, page.problems))
    page.context.close()


def words_after_start(browser):
    """A word set late is used from then on, and one the built panel shows is named in the console"""
    page = words_page(browser)
    found = page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        dp.start();
        dp.toast('‹first›', { id: 'one' });
        dp.setWords({ messages: 'Mensajes', done: 'Listo', on: 'Sí' });
        dp.toast('‹second›', { id: 'one', tone: 'ok' });
        const region = document.querySelector('.dp-toasts');
        return [region.getAttribute('aria-label'), region.querySelector('.dp-toast-text').textContent,
                getComputedStyle(document.querySelector('.dp-switch'), '::after').content];
    }""")
    check("words after start(): the next toast and the switches use them at once", found == ["Mensajes", "Listo: ‹second›", '"Sí"'] and not page.warnings,
          (found, page.warnings))
    found = page.evaluate("""async () => {
        const dp = await import('/dist/js/depth-ui.js');
        dp.setWords({ close: '<b>Cerrar</b>', panel: { title: 'Ajustes' } });
        dp.toast('‹third›');
        const close = [...document.querySelectorAll('.dp-toasts .dp-close')].at(-1);
        return [close.getAttribute('aria-label'), document.querySelector('.dp-panel-title').textContent];
    }""")
    check("words after start(): the panel keeps its words, and the console says to call setWords() before dp.start()",
          found == ["<b>Cerrar</b>", "Accessibility and colors"] and len(page.warnings) == 1
          and "close, panel.title" in page.warnings[0] and "before dp.start()" in page.warnings[0], (found, page.warnings))
    page.context.close()

    script = """<script type="module">import * as dp from '/dist/js/depth-ui.js';
        const tag = '<b>x</b>';
        dp.setWords({ close: tag, on: tag, panel: { title: tag, look: tag, device: (setting) => `${tag} ${setting}`, reset: tag, contrast: tag } });</script>
        <script type="module" src="/dist/js/auto.js"></script>"""
    page = words_page(browser, script=script)
    page.locator("#dp-panel").wait_for(state="attached")
    found = page.evaluate("""() => {
        const panel = document.querySelector('#dp-panel');
        const texts = (selector) => [...panel.querySelectorAll(selector)].map((one) => one.textContent);
        return { bold: panel.querySelectorAll('b').length, title: texts('h2')[0], legends: texts('legend'), buttons: texts('button'),
                 choices: texts('input[name="dp-look"] + span, input[name="dp-motion"] + span'), switches: texts('.dp-switch span') };
    }""")
    check("words: set before auto.js they are in the panel, and tags show as letters",
          found["bold"] == 0 and found["title"] == "<b>x</b>" and "<b>x</b>" in found["legends"] and found["buttons"] == ["<b>x</b>", "<b>x</b>"]
          and found["choices"][0] == "<b>x</b> look" and "<b>x</b> motion" in found["choices"] and "<b>x</b>" in found["switches"]
          and not page.warnings and not page.problems, (found, page.warnings, page.problems))
    page.context.close()


# Each switch with its word's height in lines, and what of it reaches past it or is cut
SWITCH_PARTS = """() => [...document.querySelectorAll('.dp-switch')].filter((one) => one.checkVisibility()).map((one) => {
    const word = getComputedStyle(one, '::after'), box = one.getBoundingClientRect(), label = one.querySelector('span');
    const inside = [label, one.querySelector('input')].every((part) => { const own = part.getBoundingClientRect();
        return own.left >= box.left - 0.5 && own.right <= Math.min(box.right, innerWidth) + 0.5; });
    return { lines: Math.round(parseFloat(word.height) / parseFloat(word.lineHeight)), whole: inside && label.scrollWidth <= label.clientWidth + 1 };
})"""


def words_in_switches(browser):
    """A long word beside a switch stays on one line, in the page and in the panel, on a narrow phone and with large text"""
    body = """<main style="padding: 1rem"><label class="dp-switch"><span>Benachrichtigungen über Lieferungen</span>
        <input type="checkbox" role="switch"></label><label class="dp-switch"><span>Newsletter</span><input type="checkbox" role="switch" checked></label></main>"""
    for text in ("100%", "200%"):
        page = words_page(browser, body=body, width=320)
        page.evaluate("""async (text) => {
            const dp = await import('/dist/js/depth-ui.js');
            document.documentElement.style.fontSize = text;
            dp.setWords({ on: 'Eingeschaltet', off: 'Ausgeschaltet', panel: { contrast: 'Stärkerer Kontrast', spacing: 'Größere Textabstände' } });
            dp.start();
        }""", text)
        for where in ("page", "panel"):
            if where == "panel":
                page.evaluate("document.querySelector('.dp-panel').showPopover()")
            found = [one for one in page.evaluate(SWITCH_PARTS)]
            wide = page.evaluate(PANEL_CUT) if where == "panel" else page.evaluate("[document.documentElement.scrollWidth - innerWidth, []]")
            check(f"words: a long switch word stays whole at 320px, {text} text, in the {where}",
                  found and all(one == {"lines": 1, "whole": True} for one in found) and wide[0] <= 0 and not wide[1], (found, wide))
            if where == "page" and text == "100%":
                found = page.evaluate("""() => {
                    const row = document.querySelector('.dp-switch'), box = (one) => one.getBoundingClientRect();
                    const label = box(row.querySelector('span')), control = box(row.querySelector('input'));
                    return [Math.round(box(row).width - label.width), control.top >= label.bottom];
                }""")
                check("words: a label without room beside them stands above the word and its switch", found == [0, True], found)
        found = page.evaluate("[...new Set([...document.querySelectorAll('.dp-panel .dp-choice span')].map((one) => getComputedStyle(one).textAlign))]")
        check(f"words: a panel choice on two lines stands centered, {text} text", found == ["center"], found)
        page.context.close()


def words_under_strict_rules(browser):
    """The words CSS writes are set under a Content-Security-Policy that allows no inline styles"""
    with backend.running() as server:
        page = backend_page(browser, server)
        found = page.evaluate("""async () => {
            const dp = await import('/dist/js/depth-ui.js');
            dp.setWords({ on: 'Sí', off: 'No', done: 'Listo', problem: 'Fallo' });
            const style = getComputedStyle(document.documentElement);
            return ['--dp-switch-on-label', '--dp-switch-off-label', '--dp-steps-done-label', '--dp-steps-error-label'].map((name) => style.getPropertyValue(name));
        }""")
        strict = page.headers and "style-src 'self'" in page.headers[0]
        blocked = page.evaluate("window.blocked")
        check("words: they reach CSS under a strict Content-Security-Policy", strict and found == ['"Sí"', '"No"', '"Listo: "', '"Fallo: "'] and not blocked,
              (found, blocked, page.headers))
        page.context.close()


CDN_ADDRESS = r"https://cdn\.jsdelivr\.net/gh/ChristianRodriguez46/depth-ui@[\d.]+/dist"


def read_words_samples(browser):
    """The code to copy on docs/words.html, by the label of its block, pointed at this copy of the library"""
    page = open_page(browser, "docs/words.html")
    blocks = page.evaluate("[...document.querySelectorAll('pre[data-doc-code]')].map((one) => [one.getAttribute('aria-label'), one.textContent])")
    check("words docs: no errors on the page", not page.problems, page.problems[:2])
    check_axe(page, "words docs")
    page.context.close()
    return {label: re.sub(CDN_ADDRESS, "/dist", code) for label, code in blocks}


def words_docs(browser):
    """The Words and languages page: its samples work as copied, and the Polish forms are the browser's own"""
    samples = read_words_samples(browser)
    shop = samples["A sample shop page in Spanish"]

    def serve(page):
        page.route("**/words-shop.html", lambda route: route.fulfill(content_type="text/html", body=shop))
        page.warnings = []
        page.on("console", lambda message: message.type == "warning" and page.warnings.append(message.text))

    page = open_page(browser, "words-shop.html", before=serve, reduced_motion="reduce")
    page.locator(".dp-panel-button").wait_for()
    page.evaluate(HEAR_ALL)
    send = page.get_by_role("button", name="Enviar el pedido")
    send.click()
    wait_heard(page, "Revisa estas respuestas (2): Nombre, Correo.")
    page.fill("#nombre", "Ana de ejemplo")
    page.fill("#correo", "ana")
    send.click()
    wait_heard(page, "Escribe un correo, como ana@example.com.")
    page.fill("#nota", "x" * 59)
    wait_heard(page, "Queda 1 carácter")
    page.fill("#correo", "ana@example.com")
    send.press("Enter")
    wait_heard(page, "Pedido enviado. Gracias.")
    # one message at a time: a second one at the same moment would be the only one heard
    check("words docs: the Spanish shop says sent once, and adds no toast", not page.locator(".dp-toast").count(), page.evaluate("heard"))
    page.get_by_role("button", name="Ver la carta").click()
    wait_heard(page, "Cargando la carta")
    wait_heard(page, "Ya está la carta")
    found = [page.evaluate("document.querySelector('.dp-panel-title').textContent"),
             page.evaluate("getComputedStyle(document.querySelector('.dp-switch'), '::after').content"),
             page.evaluate("document.querySelector('#dp-panel button').textContent")]
    check("words docs: the Spanish shop works as copied", found == ["Accesibilidad y colores", '"No"', "Cerrar"]
          and not page.warnings and not page.problems, (found, page.warnings, page.problems[:2]))
    check_axe(page, "words docs shop")
    page.context.close()

    words_docs_failures(browser, shop)

    page = words_page(browser, body="<main></main>", script=samples["setWords before auto.js"])
    page.locator("#dp-panel").wait_for(state="attached")
    found = page.evaluate("document.querySelector('#dp-panel button').textContent")
    check("words docs: the auto.js sample counts", found == "Cerrar" and not page.warnings, (found, page.warnings))
    found = page.evaluate("""async (sample) => {
        const dp = await import('/dist/js/depth-ui.js');
        const { sayWord } = await import('/dist/js/words.js');
        new Function('dp', sample)(dp);
        const forms = new Intl.PluralRules('pl').resolvedOptions().pluralCategories;
        return [[0, 1, 2, 5, 12, 22, 25].map((count) => sayWord('charactersLeft', count)), forms.sort()];
    }""", samples["A Polish count with Intl.PluralRules"])
    check("words docs: the Polish count takes the browser's forms",
          found == [["Limit osiągnięty", "Jeszcze 1 znak", "Jeszcze 2 znaki", "Jeszcze 5 znaków", "Jeszcze 12 znaków", "Jeszcze 22 znaki", "Jeszcze 25 znaków"],
                    ["few", "many", "one", "other"]], found)
    page.context.close()

    for language, title in (("es", "Cerrar"), ("fr", "Fermer"), ("en", "Close")):
        page = words_page(browser, body="<main></main>", script=f"""<script>document.documentElement.lang = '{language}';</script>
            <script type="module">import * as dp from '/dist/js/depth-ui.js';\n{samples["Words picked by the language of the page"]}</script>""")
        page.locator("#dp-panel").wait_for(state="attached")
        found = page.evaluate("document.querySelector('#dp-panel button').textContent")
        check(f"words docs: the words follow the page's lang, {language}", found == title and not page.warnings and not page.problems,
              (found, page.warnings, page.problems[:2]))
        page.context.close()


# Words of English that the Spanish shop could show or say when something goes wrong. "Error" and "No" are Spanish too.
ENGLISH_LEFT = re.compile(r"\b(the|to|not|Done|Close|Messages|Loading|Finished|Nothing|Please|Sending|Sent|answers?|characters?|load|over|limit|Use|On|Off)\b")


def words_docs_failures(browser, shop):
    """The Spanish shop when sending and loading fail, and when there is nothing to show: no English, seen or heard"""
    broken = shop
    for old, new in ((r"// Your own request goes here", "throw new Error('sample'); //"),
                     (r"const source = \(\) => .*;", "const source = async () => { if (window.fails) throw new Error('sample'); return []; };")):
        broken, changed = re.subn(old, lambda _: new, broken)
        check("words docs: the shop sample has the place for your own request", changed == 1, (old, changed))

    def serve(page):
        page.route("**/words-shop.html", lambda route: route.fulfill(content_type="text/html", body=broken))

    # the library's console errors about the two failures are meant
    page = open_page(browser, "words-shop.html", before=serve, reduced_motion="reduce", expect_errors=True)
    page.locator(".dp-panel-button").wait_for()
    page.evaluate(HEAR_ALL)
    send = page.get_by_role("button", name="Enviar el pedido")
    send.click()
    wait_heard(page, "Revisa estas respuestas (2): Nombre, Correo.")
    # the summary counts down as each answer is put right
    page.fill("#nombre", "Ana de ejemplo")
    page.press("#nombre", "Tab")
    wait_heard(page, "Revisa esta respuesta: Correo.")
    page.fill("#correo", "ana@example.com")
    send.press("Enter")
    wait_heard(page, "No se pudo enviar.")
    page.evaluate("const note = document.querySelector('#nota'); note.value = 'x'.repeat(61); note.dispatchEvent(new Event('input', { bubbles: true }))")
    wait_heard(page, "Sobra 1 carácter")
    page.get_by_role("button", name="Ver la carta").click()
    wait_heard(page, "No hay nada en la carta")
    page.evaluate("window.fails = true")
    page.get_by_role("button", name="Ver la carta").click()
    wait_heard(page, "No se pudo cargar la carta. Usa el botón Reintentar.")
    written = page.evaluate("heard") + page.evaluate(READ_ALL)
    english = [one for one in written if ENGLISH_LEFT.search(one)]
    check("words docs: the Spanish shop has no English when sending or loading fails", not english, english)
    page.context.close()


def words_other_languages(browser):
    """The words that need a rare case, in Spanish, and counts in languages with more than two forms"""
    page = words_page(browser, body="""<main><section data-dp-region id="menu"><div data-dp-content></div></section>
        <form><div class="dp-field"><input class="dp-input" required></div><div class="dp-field"><input class="dp-input" required></div>
        <button class="dp-button">‹go›</button></form></main>""")
    page.evaluate(HEAR_ALL)
    page.evaluate("""async () => {
        window.dp = await import('/dist/js/depth-ui.js');
        dp.setWords({ thisPart: 'esta parte', aQuestion: 'una pregunta', nothing: (name) => `No hay nada en ${name}`,
            loadFailed: (name) => `No se pudo cargar ${name}`, answersLeft: (count, names) => `Revisa: ${names.join(', ')}` });
        dp.start();
        dp.enhanceForm(document.querySelector('form'), { send: async () => {} });
        window.menu = document.querySelector('#menu');
    }""")
    for name, call, words in (("loadFailed", "dp.fill(menu, { source: async () => { throw new Error('‹sample›') } })", "No se pudo cargar esta parte"),
                              ("nothing and thisPart", "dp.fill(menu, { source: async () => [] })", "No hay nada en esta parte")):
        page.evaluate(f"{call}.then(() => {{}})")
        wait_heard(page, words)
        check(f"words: {name} in Spanish", words in page.evaluate("heard"), page.evaluate("heard"))
    page.get_by_role("button", name="‹go›").click()
    wait_heard(page, "Revisa: una pregunta, una pregunta")
    check("words: aQuestion in Spanish", True)
    # each language's forms by the browser's own rules, through setWords()
    for language, counts, forms in (("pl", [1, 2, 5, 22], ["one", "few", "many", "few"]),
                                    ("ar", [0, 1, 2, 3, 11, 100], ["zero", "one", "two", "few", "many", "other"])):
        found = page.evaluate("""async ([language, counts]) => {
            const { setWords, sayWord } = await import('/dist/js/words.js');
            const plural = new Intl.PluralRules(language);
            setWords({ charactersLeft: (count) => `${count} ${plural.select(count)}` });
            return counts.map((count) => sayWord('charactersLeft', count));
        }""", [language, counts])
        check(f"words: a {language} count takes its forms", found == [f"{count} {form}" for count, form in zip(counts, forms)], found)
    page.context.close()




def words(browser):
    """setWords(): the library in the site's own words"""
    words_marked(browser)
    words_english(browser)
    words_in_css(browser)
    words_after_start(browser)
    words_in_switches(browser)
    words_under_strict_rules(browser)
    words_other_languages(browser)
    words_docs(browser)


PARTS = dict(contrast=contrast, shots=shots, docs_usability=docs_usability, resize_handle=resize_handle, usability_css=usability_css, loading=loading, pictures=pictures, forms=forms, keyboard=keyboard, fallbacks=fallbacks, themes=themes, columns=columns, layout=layout, badge=badge, spinner=spinner, motion=motion, progress=progress, fields=fields, button=button, button_group=button_group, breadcrumb=breadcrumb, navbar=navbar, layouts=layouts, accordion=accordion, close=close, toast=toast, dialog=dialog, table=table, menu=menu, sidebar=sidebar, tiles=tiles, cards=cards, depth=depth, focus=focus, focus_moves=focus_moves, search_reference=search_reference, reference=reference, alert=alert, states=states, progress_ring=progress_ring, meter=meter, description_list=description_list, timeline=timeline, avatar=avatar, chip=chip, pagination=pagination, steps=steps, tabs=tabs, tooltip=tooltip, popover=popover, search=search, backend=backend_checks, words=words)
# python tests/check.py [part ...] [-v] [--browser=firefox|webkit] [--version=basic|rendered] [--window=320|768|1280] [--skip=part,...]
# Chrome by default. Firefox and WebKit are Playwright's own builds
# (python -m playwright install firefox webkit). --version limits the layout
# part to one version, --window the focus part to one width, and --skip runs
# every part but those named: CI uses them to run the parts side by side.
def option(name, default):
    return next((a.split("=", 1)[1] for a in sys.argv if a.startswith(f"--{name}=")), default)


ENGINE = option("browser", "chrome")
VERSIONS = option("version", "basic,rendered").split(",")
KNOWN_WIDTHS = [str(width) for width, _ in FOCUS_WINDOWS]
asked_widths = option("window", ",".join(KNOWN_WIDTHS)).split(",")
asked = [a for a in sys.argv[1:] if not a.startswith("-")]
skipped = [name for name in option("skip", "").split(",") if name]
# A typo must not quietly skip a part
wrong = [name for name in asked + skipped if name not in PARTS] + [v for v in VERSIONS if v not in ("basic", "rendered")]
wrong += [width for width in asked_widths if width not in KNOWN_WIDTHS]
wrong += [] if ENGINE in ("chrome", "firefox", "webkit") else [ENGINE]
if wrong:
    sys.exit(f"Unknown part, version, window or browser: {', '.join(wrong)}")
WIDTHS = [int(width) for width in asked_widths]
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome") if ENGINE == "chrome" else getattr(p, ENGINE).launch()
    for part_name, part in PARTS.items():
        if (not asked or part_name in asked) and part_name not in skipped:
            print(f"-- {part_name} ({ENGINE})", flush=True)  # so a log shows how long each part takes
            part(browser)
    browser.close()

print(f"\n{len(failures)} of {len(checked)} checks failed" if failures else f"\nAll {len(checked)} checks passed")
sys.exit(bool(failures))
