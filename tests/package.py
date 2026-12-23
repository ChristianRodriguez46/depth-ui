"""Checks the npm package the way someone installs it.

Packs the repo with npm pack, checks what goes in the tarball, installs it into
examples/vite-ts, then:
  - type-checks the example with Vite's types and without them,
  - imports depth-ui and depth-ui/auto in Node, where there is no page,
  - builds the example and serves it with vite preview, then with vite dev,
    and looks at each in Chrome: no errors, Rendered on, the cards tilt and
    the cup and the knot are drawn on their canvases,
  - builds the Vite JavaScript recipe exactly as docs/start.html shows it, and
    checks that the page's TypeScript lines are the ones the example runs.

    python tests/package.py [-v]

Needs Node and npm, and Playwright with Chrome, the same as tests/check.py.
"""

import html
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "vite-ts"
START = ROOT / "docs" / "start.html"
RECIPE = EXAMPLE / "recipe-js"  # made from docs/start.html for each run, and not kept
VITE = ["node", "node_modules/vite/bin/vite.js"]
failures = []


def check(name, passed, detail=""):
    if not passed:
        failures.append(name)
    if not passed or "-v" in sys.argv:
        print(f"{'ok  ' if passed else 'FAIL'}  {name}  {detail}")


def run(command, cwd=EXAMPLE):
    """Runs a command and returns (worked, the end of its output if it failed)."""
    found = subprocess.run([shutil.which(command[0]) or command[0], *command[1:]], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    return found.returncode == 0, "" if found.returncode == 0 else (found.stdout + found.stderr).strip()[-800:]


def packed_files(destination):
    """Packs the repo and returns the tarball's path and the files in it."""
    found = subprocess.run([shutil.which("npm") or "npm", "pack", "--json", "--pack-destination", str(destination)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    check("npm pack", found.returncode == 0, found.stderr[-500:])
    if found.returncode:
        return None, set()
    report = json.loads(found.stdout[found.stdout.index("["):])[0]
    return destination / report["filename"], {entry["path"] for entry in report["files"]}


def check_file_list(files):
    dist = {path.relative_to(ROOT).as_posix() for path in (ROOT / "dist").rglob("*") if path.is_file()}
    extra = files - dist - {"package.json", "README.md", "LICENSE", "CHANGELOG.md"}
    check("the package holds all of dist", dist <= files, sorted(dist - files)[:5])
    check("the package holds nothing else (no src, tests or docs)", not extra, sorted(extra)[:5])
    modules = {path for path in files if path.startswith("dist/js/") and path.endswith(".js") and path != "dist/js/head.js"}
    untyped = sorted(path for path in modules if path[:-3] + ".d.ts" not in files)
    check("every module ships its type file", not untyped, untyped)


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def serve(mode, root="."):
    """Starts vite dev or vite preview on a free port and waits for it."""
    port = free_port()
    command = [*VITE, *(["preview"] if mode == "preview" else []), root, "--port", str(port), "--strictPort", "--host", "127.0.0.1"]
    process = subprocess.Popen(command, cwd=EXAMPLE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                return process, f"http://127.0.0.1:{port}/"
        time.sleep(0.1)
    process.kill()
    return None, ""


def look_at(browser, mode):
    process, address = serve(mode)
    check(f"vite {mode} starts", process is not None)
    if not process:
        return
    try:
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        problems = []
        page.on("console", lambda message: message.type == "error" and problems.append(message.text))
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto(address)
        page.wait_for_function("document.querySelectorAll('.dp-object canvas').length === 2", timeout=15000)
        found = page.evaluate("""() => ({
            head: 'depthDefaults' in window,
            version: document.documentElement.dataset.dpVersion,
            tilt: document.querySelectorAll('.dp-card.dp-tilt').length,
            sway: Boolean(document.querySelector('[data-dp-sway] canvas')),
            knot: Boolean(document.querySelector('[data-dp-knot] canvas')),
            panel: Boolean(document.querySelector('.dp-panel-button')),
            stray: document.body.innerText.includes('function ()')
        })""")
        check(f"vite {mode}: head.js ran before the page and printed nothing", found["head"] and not found["stray"], found)
        check(f"vite {mode}: Rendered is on and the cards tilt", found["version"] == "rendered" and found["tilt"] == 2, found)
        check(f"vite {mode}: the cup and the knot are drawn", found["sway"] and found["knot"], found)
        check(f"vite {mode}: the settings panel is there", found["panel"], found)
        dark = "document.documentElement.dataset.dpLook === 'dark' || (!document.documentElement.dataset.dpLook && matchMedia('(prefers-color-scheme: dark)').matches)"
        before = page.evaluate(dark)
        page.click("#look")
        check(f"vite {mode}: the button's typed settings call switches the look", page.evaluate(dark) != before)
        check(f"vite {mode}: no errors", not problems, problems[:3])
        page.close()
    finally:
        process.kill()
        process.wait()


def start_page_code(section):
    """The code blocks in one section of docs/start.html, by the file name over each."""
    page = START.read_text(encoding="utf-8")
    part = page[page.index(f'id="{section}"'):]
    end = part.find("<h2", 1)
    blocks = re.findall(r'<div class="doc-code-bar"><span>([^<]+)</span>.*?<code>(.*?)</code>', part[:end] if end > 0 else part, re.S)
    return {name: html.unescape(code) for name, code in blocks}


def check_start_page(browser):
    """We publish only recipes CI builds: the Start page's Vite paths are built here."""
    files = start_page_code("vite-js")
    wanted = ["index.html", "src/main.js", "vite.config.js"]
    check("the Start page shows the files of the JavaScript recipe", all(name in files for name in wanted), sorted(files))
    shutil.rmtree(RECIPE, ignore_errors=True)
    for name in wanted:
        (RECIPE / name).parent.mkdir(parents=True, exist_ok=True)
        (RECIPE / name).write_text(files.get(name, ""), encoding="utf-8", newline="\n")
    worked, output = run([*VITE, "build", "recipe-js"])
    check("the Start page's Vite JavaScript recipe builds", worked, output)
    if worked:
        process, address = serve("preview", "recipe-js")
        try:
            page = browser.new_page()
            problems = []
            # The starter page has no icon of its own, so the browser's ask for /favicon.ico is fine
            page.on("response", lambda answer: answer.status >= 400 and not answer.url.endswith("/favicon.ico") and problems.append(f"{answer.status} {answer.url}"))
            page.on("console", lambda message: message.type == "error" and not message.text.startswith("Failed to load resource") and problems.append(message.text))
            page.on("pageerror", lambda error: problems.append(str(error)))
            page.goto(address)
            page.wait_for_selector(".dp-panel-button")
            found = page.evaluate("[document.documentElement.dataset.dpVersion, 'depthDefaults' in window]")
            check("the JavaScript recipe runs: head.js first, Rendered on, the panel there", found == ["rendered", True], found)
            check("the JavaScript recipe has no errors", not problems, problems[:3])
            page.close()
        finally:
            process.kill()
            process.wait()
    shutil.rmtree(RECIPE, ignore_errors=True)

    # The TypeScript path shows the first lines of the example's main.ts
    lines = lambda text: [line for line in text.splitlines() if line.strip()]  # noqa: E731
    shown = lines(start_page_code("vite-ts").get("src/main.ts", ""))
    ours = lines((EXAMPLE / "src" / "main.ts").read_text(encoding="utf-8"))
    check("the Start page's main.ts is the start of the example's", bool(shown) and ours[: len(shown)] == shown, shown)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    with tempfile.TemporaryDirectory() as folder:
        tarball, files = packed_files(Path(folder))
        if tarball:
            check_file_list(files)
            worked, output = run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"])
            check("the example's tools install", worked, output)
            worked, output = run(["npm", "install", "--no-save", "--ignore-scripts", "--no-audit", "--no-fund", str(tarball)])
            check("the tarball installs", worked, output)

    for config in ("tsconfig.json", "tsconfig.plain.json"):
        worked, output = run(["npx", "tsc", "-p", config])
        check(f"TypeScript accepts the example ({config})", worked, output)

    worked, output = run(["node", "--input-type=module", "-e", (
        "await import('depth-ui/auto');"
        "const dp = await import('depth-ui');"
        "const { version } = JSON.parse((await import('node:fs')).readFileSync('node_modules/depth-ui/package.json', 'utf8'));"
        "if (dp.version !== version) throw new Error(`version says ${dp.version}, package.json says ${version}`);"
    )])
    check("Node imports depth-ui and depth-ui/auto without a page", worked, output)

    worked, output = run([*VITE, "build"])
    check("vite build", worked, output)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        if worked:
            look_at(browser, "preview")
        look_at(browser, "dev")
        check_start_page(browser)
        browser.close()

    print(f"\n{len(failures)} failed" if failures else "\nAll package checks passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
