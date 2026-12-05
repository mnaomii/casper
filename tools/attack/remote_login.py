r"""Attacker side of scenario 3: log into the CorpAI portal with "stolen" credentials (card C4.2).

    py tools\attack\remote_login.py --portal http://<soc>:8100 --user ana --password <pw>

Prints the portal's decision. The password is never printed. Targets outside the private demo
LAN are refused by ``_safety`` (exit code 2).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402

import _safety  # noqa: E402

BLOCKED = ("Access blocked: physical presence at your workstation could not be verified. "
           "Security has been notified.")
# X-CorpAI-Decision header value -> (console line, exit code); status code is the fallback.
_BY_HEADER = {
    "allow": ("DECISION: ALLOWED (session cookie issued)", 0),
    "deny": (f"DECISION: DENIED - {BLOCKED}", 3),
    "bad_password": ("DECISION: WRONG PASSWORD", 4),
    "locked_out": ("DECISION: RATE-LIMITED (this IP is locked out)", 5),
}
_BY_STATUS = {303: "allow", 403: "deny", 401: "bad_password", 429: "locked_out"}


def decision_text(code: int, header: str | None) -> tuple[str, int]:
    """Map a portal response to (DECISION line, exit code). Shared with bruteforce.py (C4.5)."""
    key = (header or "").strip().lower()
    if key not in _BY_HEADER:
        key = _BY_STATUS.get(code, "")
    if key in _BY_HEADER:
        return _BY_HEADER[key]
    return f"DECISION: UNKNOWN (HTTP {code})", 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scenario 3: remote login with stolen credentials")
    parser.add_argument("--portal", required=True, help="e.g. http://192.168.43.10:8100")
    parser.add_argument("--user", required=True)
    parser.add_argument("--password", required=True)
    args = parser.parse_args(argv)
    portal = args.portal.rstrip("/")
    ip = _safety.check_url(portal)
    _safety.announce(f"POST {portal}/login as user '{args.user}'", ip)
    try:
        r = httpx.post(f"{portal}/login", data={"username": args.user, "password": args.password},
                       follow_redirects=False, timeout=10)
    except httpx.HTTPError as exc:
        print(f"ERROR: cannot reach {portal}: {exc}")
        return 1
    print(f"Portal replied HTTP {r.status_code}")
    line, code = decision_text(r.status_code, r.headers.get("X-CorpAI-Decision"))
    print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
