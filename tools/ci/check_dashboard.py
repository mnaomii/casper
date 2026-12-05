"""Fail if any dashboard/*.html loads src/href from outside (venue Wi-Fi may be down)."""
import re
import sys
from pathlib import Path

PATTERN = re.compile(r"""(?:src|href)\s*=\s*["'](?:https?:)?//""")
ROOT = Path(__file__).resolve().parents[2]


def find_external_refs(html_path: Path) -> list[tuple[int, str]]:
    lines = Path(html_path).read_text(encoding="utf-8").splitlines()
    return [(n, m.group(0)) for n, line in enumerate(lines, 1) for m in PATTERN.finditer(line)]


def main() -> int:
    bad = 0
    for f in sorted((ROOT / "dashboard").glob("*.html")):
        for n, text in find_external_refs(f):
            print(f"{f.relative_to(ROOT).as_posix()}:{n}: external reference ({text})")
            bad = 1
    if not bad:
        print("dashboard OK")
    return bad


if __name__ == "__main__":
    sys.exit(main())
