"""Guardrail shared by every attack-simulation script (card C4.1, contract §18).

Every script calls ``check_url()`` / ``resolve_private()`` first: targets that resolve to
anything but a private-network address are refused. There is deliberately no bypass flag
and no environment variable that disables this check.
"""

from __future__ import annotations

import ipaddress
import socket
import sys
from urllib.parse import urlsplit


class RefusedTarget(SystemExit):
    """Raised (exit code 2) when a target is not on the private demo LAN."""


def _refuse(message: str) -> RefusedTarget:
    print(message, file=sys.stderr)
    return RefusedTarget(2)


def is_private_addr(addr: str) -> bool:
    """True if addr is a literal private/loopback IP address (False for anything else)."""
    try:
        return ipaddress.ip_address(addr).is_private
    except ValueError:
        return False


def resolve_private(target: str) -> str:
    """Resolve target; EVERY resolved address must be private. Returns the first address."""
    try:
        infos = socket.getaddrinfo(target, None)
    except (socket.gaierror, UnicodeError, OSError):
        raise _refuse(f"REFUSED: cannot resolve {target}.") from None
    addrs: list[str] = []
    for info in infos:
        addr = str(info[4][0]).split("%", 1)[0]  # strip an IPv6 zone id
        if addr not in addrs:
            addrs.append(addr)
    if not addrs:
        raise _refuse(f"REFUSED: cannot resolve {target}.")
    for addr in addrs:
        if not is_private_addr(addr):
            raise _refuse(
                f"REFUSED: {target} resolves to {addr}, which is not a private address. "
                "Attack scripts only run on the demo LAN."
            )
    return addrs[0]


def check_url(url: str) -> str:
    """Refuse URLs whose host is not private; return the resolved IP."""
    try:
        host = urlsplit(url).hostname
    except ValueError:
        host = None
    if not host:
        raise _refuse(f"REFUSED: no host in URL {url}")
    return resolve_private(host)


def announce(action: str, ip: str) -> None:
    print(f"[attack-sim] about to: {action} -> {ip} (private LAN only)")
