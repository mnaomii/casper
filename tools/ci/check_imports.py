"""Windows-only modules must at least import (B6.9)."""
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULES = ["agent.desk_agent", "agent.modules.usb_monitor", "portal.portal", "radio.ap_scanner"]


def check_module(name, root=ROOT):
    """Return ("OK"|"FAIL"|"SKIP", detail)."""
    root = Path(root)
    if not (root / (name.replace(".", "/") + ".py")).exists():
        return "SKIP", "file not present"
    for p in (str(root), str(root / "backend")):
        if p not in sys.path:
            sys.path.insert(0, p)
    try:
        importlib.import_module(name)
    except Exception as e:  # noqa: BLE001 - any import failure is a FAIL
        return "FAIL", f"{type(e).__name__}: {e}"
    return "OK", ""


def main():
    bad = False
    for m in MODULES:
        status, detail = check_module(m)
        if status == "OK":
            print(f"OK {m}")
        elif status == "SKIP":
            print(f"SKIP {m} ({detail})")
        else:
            print(f"FAIL {m}: {detail}")
            bad = True
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
