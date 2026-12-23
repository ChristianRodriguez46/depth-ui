"""Checks the sample page and the docs in a real browser (your installed Chrome).

    uv run --with-requirements tests/requirements.txt python tests/check.py

Looks at: errors, sideways scroll, accessibility (axe), the jump when a
skeleton is replaced, the loading states, the form, the keyboard, saved
choices, reduced motion, no JavaScript and high contrast mode.
"""
import base64
import re
import functools
import json
import http.server
import sys
import threading
import time
from pathlib import Path

from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOP = "examples/coffee-shop/index.html"
DOCS = [f"docs/{p.name}" for p in sorted((ROOT / "docs").glob("*.html"))]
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


def check(name, passed, detail=""):
    if not passed:
        failures.append(name)
    if not passed or "-v" in sys.argv:
        print(f"{'ok  ' if passed else 'FAIL'}  {name}  {detail}")


def open_page(browser, path, width=1280, height=800, saved=None, expect_errors=False, before=None, **context):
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
    return page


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


def loading(browser):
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


def forms(browser):
    # Fields, choices and errors on a deep or spark card take the card's colors and stay readable
    page = open_page(browser, SHOP, reduced_motion="reduce")
    fails = page.evaluate("() => {" + COLOR_MATH + """
        const controls = '<input class="dp-input" value="a" placeholder="b"><textarea class="dp-input">a</textarea><select class="dp-input"><option>a</option></select>'
            + '<input class="dp-input" value="a" disabled><input class="dp-input" value="a" aria-invalid="true">'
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
        check("choices: a click draws no ring", page.locator("input[name=people] + span").nth(1).evaluate("(e) => getComputedStyle(e).outlineStyle") == "none")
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
    page.evaluate("scrollBy(0, document.getElementById('name').getBoundingClientRect().top + 40)")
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
    page.evaluate("document.querySelector('.dp-panel').scrollTop = 9999")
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
    # A hero with dp-wrap keeps the page's side margins (tiles share the rule, see card.css)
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


def docs_usability(browser):
    """Docs: named copy buttons, labelled code regions, page list, state legends"""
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
    # A drag writes its own width (as the browser's resize handle does); a preset must replace it
    page.evaluate("document.querySelector('[data-doc-example=\"tiles\"] [data-doc-preview]').style.width = '300px'")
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
    check("docs: the phone menu names no page group twice and keeps Portfolio", shown[:4] == ["Close", "Docs", "Examples", "Portfolio"] and shown.count("Components") == 1, shown)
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
    check("rail: the first section is marked at the top", marked() == ["#examples"], marked())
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
        page.evaluate("scrollTo(0, document.documentElement.scrollHeight)")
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


# For scripts that measure contrast in the page: rgba(), over(), lum() and ratio()
COLOR_MATH = """
        const probe = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const rgba = (c) => { probe.clearRect(0, 0, 1, 1); probe.fillStyle = '#000'; probe.fillStyle = c; probe.fillRect(0, 0, 1, 1); return [...probe.getImageData(0, 0, 1, 1).data]; };
        const over = ([r, g, b, a], [R, G, B]) => [r, g, b].map((v, i) => Math.round(v * a / 255 + [R, G, B][i] * (1 - a / 255)));
        const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
        const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)]; return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
        const eachSetting = (measure) => {
            const root = document.documentElement;
            for (const version of ['basic', 'rendered']) for (const theme of ['fig', 'orchard', 'harbor']) for (const look of ['light', 'dark']) for (const more of [false, true]) {
                Object.assign(root.dataset, { dpVersion: version, dpTheme: theme, dpLook: look });
                if (more) root.dataset.dpContrast = 'more'; else delete root.dataset.dpContrast;
                measure(version, `${version} ${theme} ${look}${more ? ' more contrast' : ''}`);
            }
        };
"""


def contrast(browser):
    """Every text and surface pair, computed by the browser itself (light-dark, color-mix and all)"""
    page = open_page(browser, SHOP, reduced_motion="reduce")
    page.wait_for_timeout(500)
    fails = page.evaluate("() => {" + COLOR_MATH + """
        const el = document.createElement('i');
        document.body.append(el);
        const token = (name) => { el.style.color = `var(${name})`; return rgba(getComputedStyle(el).color); };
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
                // The glass on the bar, the hero note and the panel button, over either end of the color wash
                for (const wash of ['--dp-wash-from', '--dp-wash-to']) for (const t of ['--dp-ink', '--dp-muted', '--dp-link']) {
                    pairs.push([token(t), over(token('--dp-glass'), token(wash)), 4.5, `${t} on glass over ${wash}`]);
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
            followsText: width('h4 .dp-spinner') !== width('p .dp-spinner'),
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

        const list = make('ul', {});
        list.innerHTML = '<li><button type="button">Remove</button></li>';
        list.querySelector('button').focus();
        await dp.hide(list.firstElementChild);
        found.row = list.nextElementSibling === document.activeElement;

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
    check("motion: the focus spot for a list item goes after the list", found["row"], found)
    check("motion: hide() closes a modal inside the part and keeps focus", found["inside"] == {"open": False, "hidden": True, "modal": False, "focused": True}, found["inside"])
    check("motion: no errors from hide()", not page.problems, page.problems[:2])
    page.context.close()


BAR_BOXES = """(names) => names.map((name) => {
    const bar = document.querySelector(`[data-doc-example="${name}"] .dp-nav`);
    const box = bar.getBoundingClientRect();
    const out = [...bar.querySelectorAll('a, button, input')].filter((e) => e.getClientRects().length && !e.closest('[popover]:not(:popover-open)'))
        .filter((e) => { const r = e.getBoundingClientRect(); return r.left < box.left - 0.5 || r.right > box.right + 0.5 || r.height < 43.5; });
    return [name, bar.scrollWidth - bar.clientWidth, out.map((e) => e.textContent.trim() || e.type)];
}).filter(([, over, out]) => over > 0 || out.length)"""


def navbar(browser):
    """The navigation bar's versions: narrow and wide, right to left, large text, forced colors, the tab bar"""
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
    check("navbar: center has the name in the middle, menu before it, actions after", abs(middle(wide["brand"]) - middle(wide["bar"])) < 2 and wide["menu"]["right"] <= wide["brand"]["left"] < wide["actions"]["left"], wide)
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
    page = open_page(browser, "docs/layout.html", saved={"version": "basic"})
    page.evaluate("""() => document.querySelectorAll("details.doc-more").forEach((d) => (d.open = true))""")
    groups = page.evaluate("""() => [...new Set([...document.querySelectorAll('input[name^="doc-play-"]')].map((i) => i.name))]""")
    check("layouts docs: the examples have their controls", len(groups) == 12, groups)
    for group in groups:
        example = group.removeprefix("doc-play-").rsplit("-", 1)[0]
        code = page.locator(f'[data-doc-example="{example}"] [data-doc-code]')
        before = code.inner_text()
        page.locator(f'input[name="{group}"]').nth(1).check(force=True)
        check(f"layouts docs: {group} changes the code", code.inner_text() != before)
    check("layouts docs: no errors from the controls", not page.problems, page.problems[:2])
    page.context.close()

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
SAMPLE = """async ([data, at]) => {
    const image = new Image();
    image.src = `data:image/png;base64,${data}`;
    await image.decode();
    const canvas = Object.assign(document.createElement('canvas'), { width: image.width, height: image.height });
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.drawImage(image, 0, 0);
    return at.map((x) => [...context.getImageData(Math.floor(x * (image.width - 1)), Math.floor(image.height / 2), 1, 1).data].slice(0, 3));
}"""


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
    check("fields: the code field says what it takes", page.evaluate("""() => { const c = document.getElementById('doc-code');
        return [c.dir, c.inputMode, c.autocomplete, c.dataset.dpCodeLength, c.getAttribute('maxlength')].join() }""") == "ltr,numeric,one-time-code,6,")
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


def button(browser):
    """A busy button hides its label under a ring with a visible gap, in forced colors too"""
    button_on_cards(browser)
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
    check("button group: a click draws no focus ring", small.evaluate("(e) => getComputedStyle(e).outlineStyle") == "none")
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


PARTS = dict(contrast=contrast, shots=shots, docs_usability=docs_usability, usability_css=usability_css, loading=loading, pictures=pictures, forms=forms, keyboard=keyboard, fallbacks=fallbacks, themes=themes, columns=columns, layout=layout, badge=badge, spinner=spinner, motion=motion, progress=progress, fields=fields, button=button, button_group=button_group, breadcrumb=breadcrumb, navbar=navbar, layouts=layouts)
# python tests/check.py [part ...] [-v] [--browser=firefox|webkit] [--version=basic|rendered] [--skip=part,...]
# Chrome by default. Firefox and WebKit are Playwright's own builds
# (python -m playwright install firefox webkit). --version limits the layout
# part to one version, and --skip runs every part but those named: CI uses
# both to run the parts side by side.
def option(name, default):
    return next((a.split("=", 1)[1] for a in sys.argv if a.startswith(f"--{name}=")), default)


ENGINE = option("browser", "chrome")
VERSIONS = option("version", "basic,rendered").split(",")
asked = [a for a in sys.argv[1:] if not a.startswith("-")]
skipped = [name for name in option("skip", "").split(",") if name]
# A typo must not quietly skip a part
wrong = [name for name in asked + skipped if name not in PARTS] + [v for v in VERSIONS if v not in ("basic", "rendered")]
wrong += [] if ENGINE in ("chrome", "firefox", "webkit") else [ENGINE]
if wrong:
    sys.exit(f"Unknown part, version or browser: {', '.join(wrong)}")
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome") if ENGINE == "chrome" else getattr(p, ENGINE).launch()
    for part_name, part in PARTS.items():
        if (not asked or part_name in asked) and part_name not in skipped:
            print(f"-- {part_name} ({ENGINE})")
            part(browser)
    browser.close()

print(f"\n{len(failures)} failed" if failures else "\nAll checks passed")
sys.exit(bool(failures))
