"""Fail when a requirements file has a line that is not pinned with == (B6.8)."""
import re
import sys
from pathlib import Path

PIN = re.compile(r"^[A-Za-z0-9_.\-]+(\[[A-Za-z0-9_,\-]+\])?==[A-Za-z0-9_.\-+!]+$")


def bad_lines(path):
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        t = line.strip()
        if t and not t.startswith("#") and not PIN.match(t):
            yield n, t


def main(argv):
    bad = False
    for f in argv or ["backend/requirements.txt"]:
        for n, t in bad_lines(f):
            print(f"FAIL {f}:{n}: {t} is not pinned with ==")
            bad = True
    if not bad:
        print("pins OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
