"""Steady UDP traffic from a laptop so the ESP32s can measure CSI from it (card A1.13, ext mode).

In ext mode (`BVL_EXT_TX_MODE=y`) the boards measure CSI from frames sent by a laptop and the phone
hotspot. An idle laptop sends almost nothing, so this tool keeps it transmitting: small UDP datagrams
to the hotspot gateway. Nothing listens on the far end (port 9 is "discard"); only the radio frames
matter. Stdlib only.

Usage (repo root, laptop joined to the hotspot):
    py tools\\ext_tx.py --to 172.20.10.1 --hz 50
    py tools\\ext_tx.py                       # --to defaults to the Wi-Fi default gateway (ipconfig)

The target must be a private address: this only ever sends to the local hotspot.
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import re
import socket
import subprocess
import sys
import time

REPORT_EVERY_S = 5.0


class RefusedTarget(SystemExit):
    """Raised (exit code 2) when the target is not a private address."""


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
            raise _refuse(f"REFUSED: {target} resolves to {addr}, which is not a private address.")
    return addrs[0]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Send steady UDP datagrams to the hotspot (ext-mode transmitter).")
    p.add_argument("--to", help="target IP (default: the default gateway from ipconfig)")
    p.add_argument("--port", type=int, default=9, help="UDP port (default 9, discard)")
    p.add_argument("--hz", type=float, default=50.0, help="datagrams per second (default 50)")
    p.add_argument("--size", type=int, default=64, help="payload bytes (default 64)")
    p.add_argument("--seconds", type=float, default=0.0, help="stop after this many seconds (0 = forever)")
    return p


def validate(args: argparse.Namespace) -> None:
    if not 1 <= args.port <= 65535:
        raise SystemExit("--port must be 1..65535")
    if args.hz <= 0 or args.hz > 1000:
        raise SystemExit("--hz must be > 0 and <= 1000")
    if not 1 <= args.size <= 1400:
        raise SystemExit("--size must be 1..1400")
    if args.seconds < 0:
        raise SystemExit("--seconds must be >= 0")


def default_gateway(ipconfig_text: str | None = None) -> str | None:
    """First IPv4 'Default Gateway' in `ipconfig` output (Windows), else None."""
    if ipconfig_text is None:
        try:
            ipconfig_text = subprocess.run(["ipconfig"], capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            return None
    lines = ipconfig_text.splitlines()
    for i, line in enumerate(lines):
        if "Default Gateway" not in line and "Gateway implicit" not in line:
            continue
        # the IPv4 gateway may be on this line or on the next one (after an IPv6 entry)
        for cand in (line.split(":", 1)[-1], *(lines[i + 1:i + 3])):
            m = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", cand)
            if m:
                return m.group(1)
    return None


def run(sock, target: str, port: int, hz: float, size: int, seconds: float,
        clock=time.monotonic, sleep=time.sleep, out=print) -> int:
    """Send datagrams at `hz` until `seconds` elapsed (0 = forever). Returns the sent count."""
    period = 1.0 / hz
    start = clock()
    next_send = start
    next_report = start + REPORT_EVERY_S
    sent = errors = 0
    while True:
        now = clock()
        if seconds and now - start >= seconds:
            break
        if now >= next_report:
            out(f"sent={sent} errors={errors} target={target}:{port}")
            next_report += REPORT_EVERY_S
        if now < next_send:
            sleep(min(next_send - now, 0.05))
            continue
        try:
            sock.sendto(os.urandom(size), (target, port))
            sent += 1
        except OSError as e:     # e.g. laptop left the hotspot: keep trying, report it
            errors += 1
            if errors == 1 or errors % 100 == 0:
                out(f"send failed ({errors}): {e}")
        next_send += period
        if next_send < now - 1.0:  # fell far behind (sleep/suspend): do not burst
            next_send = now
    out(f"done: sent={sent} errors={errors}")
    return sent


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    validate(args)
    target = args.to or default_gateway()
    if not target:
        print("No --to and no default gateway found: join the hotspot or pass --to <gateway ip>.", file=sys.stderr)
        return 2
    try:
        ip = resolve_private(target)
    except RefusedTarget:
        return 2
    print(f"ext_tx: {args.hz:g} datagrams/s of {args.size} B to {ip}:{args.port} (Ctrl+C stops)")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        run(sock, ip, args.port, args.hz, args.size, args.seconds)
    except KeyboardInterrupt:
        print("stopped")
    finally:
        sock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
