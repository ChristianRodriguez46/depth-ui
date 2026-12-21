"""Prints the integrity hashes of the files in dist/, for a release page.

    python tools/hashes.py 0.2.0

Run it in the repo folder, after tools/build.py. A CDN link to exactly that
version can use them: the browser then refuses a file that isn't the one released.
"""
import base64
import hashlib
import sys
from pathlib import Path

if len(sys.argv) != 2:
    sys.exit("usage: hashes.py <version>")
version = sys.argv[1]
DIST = Path("dist")   # in the current folder, so a copy of this file works too
files = sorted(p for p in DIST.rglob("*") if p.suffix in {".css", ".js"})
if not files:
    sys.exit("dist/ has no files. Run tools/build.py first.")

print(f"""## Integrity hashes

For CDN links to exactly `@{version}`, such as
`https://cdn.jsdelivr.net/gh/ChristianRodriguez46/depth-ui@{version}/dist/depth-ui.css`.
Put the hash in the link's `integrity`, with `crossorigin="anonymous"`.

| File | integrity |
|---|---|""")
for path in files:
    digest = base64.b64encode(hashlib.sha384(path.read_bytes()).digest()).decode()
    print(f"| `dist/{path.relative_to(DIST).as_posix()}` | `sha384-{digest}` |")
