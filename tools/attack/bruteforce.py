r"""The "automated attack": quick wrong passwords against the CorpAI portal (card C4.5).

    py tools\attack\bruteforce.py --portal http://<soc>:8100 --user ana [--wordlist small.txt] [--delay 0.1]

The wordlist is synthetic (``guess-01`` .. ``guess-20``); every try is meant to fail. The script
stops at the portal's lockout (exit 0). Targets outside the private demo LAN are refused (exit 2).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402

import _safety  # noqa: E402
from remote_login import decision_text  # noqa: E402  (one decision table, no drift)

DEFAULT_WORDLIST = Path(__file__).resolve().parent / "small.txt"
LOCKED_OUT_EXIT = decision_text(429, "locked_out")[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Brute-force demo against the portal (private LAN only)")
    parser.add_argument("--portal", required=True, help="e.g. http://192.168.43.10:8100")
    parser.add_argument("--user", required=True)
    parser.add_argument("--wordlist", type=Path, default=DEFAULT_WORDLIST)
    parser.add_argument("--delay", type=float, default=0.1, help="seconds between tries")
    args = parser.parse_args(argv)

    portal = args.portal.rstrip("/")
    try:
        ip = _safety.check_url(portal)
    except _safety.RefusedTarget as exc:
        return exc.code
    try:
        words = [ln.strip() for ln in args.wordlist.read_text(encoding="utf-8-sig").splitlines() if ln.strip()]
    except OSError as exc:
        print(f"[bruteforce] cannot read wordlist {args.wordlist}: {exc}")
        return 1
    n = len(words)
    _safety.announce(f"try {n} passwords against {portal}/login as user '{args.user}'", ip)

    with httpx.Client(follow_redirects=False, timeout=10) as client:
        for i, password in enumerate(words, 1):
            if i > 1 and args.delay > 0:
                time.sleep(args.delay)
            try:
                r = client.post(f"{portal}/login", data={"username": args.user, "password": password})
            except httpx.HTTPError as exc:
                print(f"[bruteforce] connection error: {exc}")
                return 1
            line, code = decision_text(r.status_code, r.headers.get("X-CorpAI-Decision"))
            print(f'[bruteforce] try {i}/{n} "{password}" -> {line}', flush=True)
            if code == LOCKED_OUT_EXIT:
                print(f"[bruteforce] stopped: locked out after {i} tries")
                return 0
    print(f"[bruteforce] finished {n} tries, no lockout triggered")
    return 1


if __name__ == "__main__":
    sys.exit(main())
