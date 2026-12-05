"""Fail if code and docs/00-SHARED-CONTRACT.md drift: alert types, CSF ids, config yaml.

Run from the repo root with PYTHONPATH=backend.
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXTRA_TYPES: set[str] = set()  # a type whose contract PR is still open
TYPE_RE = re.compile(r"`([a-z_]+(?:\.[a-z_]+)+)`")
ALERT_RE = re.compile(r"""["'](alert\.[a-z_]+)["']""")
CSF_RE = re.compile(r"""["']((?:GV|ID|PR|DE|RS|RC)\.[A-Z]{2}(?:-\d{2})?)["']""")


def _hits(path, root, regex):
    text = Path(path).read_text(encoding="utf-8")
    for n, line in enumerate(text.splitlines(), 1):
        for m in regex.finditer(line):
            yield f"{Path(path).relative_to(root).as_posix()}:{n}", m.group(1)


def check_alert_types(root) -> list[str]:
    root = Path(root)
    doc = (root / "docs" / "00-SHARED-CONTRACT.md").read_text(encoding="utf-8")
    section = doc.split("### 11.2 Catalogue", 1)[1]
    section = re.split(r"^## ", section, maxsplit=1, flags=re.M)[0]
    allowed = set(TYPE_RE.findall(section)) | EXTRA_TYPES
    return [
        f"FAIL alert type: {where} {t} not in contract 11.2"
        for f in sorted((root / "backend" / "bvl" / "rules").glob("*.py"))
        for where, t in _hits(f, root, ALERT_RE)
        if t not in allowed
    ]


def check_csf_ids(root) -> list[str]:
    root = Path(root)
    try:
        from bvl import csf
    except ImportError:
        print("SKIP csf: bvl.csf missing")
        return []
    problems = []
    for f in sorted((root / "backend" / "bvl").rglob("*.py")):
        for where, i in _hits(f, root, CSF_RE):
            try:
                csf.check([i])
            except Exception as e:  # check() raises on an unknown id
                problems.append(f"FAIL csf id: {where} {i}: {e}")
    return problems


def check_configs(root) -> list[str]:
    problems = []
    for f in sorted((Path(root) / "config").glob("*.yaml")):
        try:
            ok = isinstance(yaml.safe_load(f.read_text(encoding="utf-8")), dict)
        except yaml.YAMLError as e:
            problems.append(f"FAIL config: {f.name} does not parse: {e}")
            continue
        if not ok:
            problems.append(f"FAIL config: {f.name} is not a mapping")
    return problems


def main() -> int:
    problems = check_alert_types(ROOT) + check_csf_ids(ROOT) + check_configs(ROOT)
    print("\n".join(problems) if problems else "contract OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
