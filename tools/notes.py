"""Prints the text for a release page: that version's part of CHANGELOG.md, and how to use the zip.

    python tools/notes.py 0.1.0
"""
import re
import sys
from pathlib import Path

if len(sys.argv) != 2:
    sys.exit("usage: notes.py <version>")
version = sys.argv[1]
changelog = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
part = re.search(rf"^## {re.escape(version)} .*?\n(.*?)(?=^## |\Z)", changelog, re.S | re.M)
if not part or not part[1].strip():
    sys.exit(f"CHANGELOG.md has no part for {version}")

sys.stdout.reconfigure(encoding="utf-8")
print(f"""{part[1].strip()}

## Use it

1. Download `depth-ui-{version}.zip` below and unzip it into your site as a folder called `depth-ui`.
2. Copy the starter page from the README.
3. For the 3D pictures, copy what you need from the `assets` folder in the repo. They are not in the zip.""")
