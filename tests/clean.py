"""Makes sure nothing private got into the repo: paths from a computer, email
addresses, or keys.    python tests/clean.py
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = {
    "a path from a computer": r"[A-Za-z]:[\\/]+Users[\\/]|/(?:home|Users)/\w+/|wsl\.localhost",
    "an email address": r"(?!\S*@example\.)[\w.+-]+@[\w-]+\.(?:com|net|org|edu|io)\b",
    "a key": r"(?i)(?:api[_-]?key|secret|password)\s*[:=]\s*['\"][^'\"]{8,}",
}
SKIP = {"tests/clean.py"}

files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
found = 0
for name in filter(None, files):
    path = ROOT / name
    if name in SKIP or not path.is_file() or path.suffix in {".webp", ".woff2", ".png"}:
        continue
    for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        for what, pattern in PRIVATE.items():
            if re.search(pattern, line):
                found += 1
                print(f"{name}:{number}: {what}: {line.strip()[:100]}")
print(f"{found} found" if found else "Nothing private found")
sys.exit(bool(found))
