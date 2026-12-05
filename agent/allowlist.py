"""Upload destinations that never raise an exfiltration alarm (card C1.8, ``config/allowlist.yaml``).

Domain entries are resolved ONCE when the list is built. A wildcard such as ``*.microsoft.com``
can only be approximated by resolving ``microsoft.com`` itself (documented limitation).
"""

from __future__ import annotations

import ipaddress
import logging
import socket
from pathlib import Path

import yaml

log = logging.getLogger("agent.allowlist")
DEFAULT_PATH = Path(__file__).resolve().parents[1] / "config" / "allowlist.yaml"


class Allowlist:
    def __init__(self, entries: list[dict], resolver=socket.getaddrinfo) -> None:
        self.networks: list = []
        for entry in entries or []:
            if not isinstance(entry, dict):
                log.warning("allowlist entry ignored (not a mapping): %r", entry)
                continue
            if entry.get("cidr"):
                try:
                    self.networks.append(ipaddress.ip_network(str(entry["cidr"]), strict=False))
                except ValueError as exc:
                    log.warning("allowlist cidr %r ignored: %s", entry["cidr"], exc)
            for domain in entry.get("domains") or []:
                self._add_domain(str(domain), resolver)

    def _add_domain(self, domain: str, resolver) -> None:
        base = domain[2:] if domain.startswith("*.") else domain
        try:
            infos = resolver(base, None)
        except Exception as exc:  # noqa: BLE001 (offline / bad name: keep going)
            log.warning("allowlist domain %s not resolved: %s", domain, exc)
            return
        for info in infos:
            addr = str(info[4][0]).split("%", 1)[0]
            try:
                net = ipaddress.ip_network(addr)  # a single address: /32 or /128
            except ValueError:
                continue
            if net not in self.networks:
                self.networks.append(net)

    def is_allowed(self, ip: str) -> bool:
        try:
            addr = ipaddress.ip_address(str(ip).split("%", 1)[0])
        except ValueError:
            return False
        if addr.version == 6 and addr.ipv4_mapped is not None:
            addr = addr.ipv4_mapped
        return any(addr.version == net.version and addr in net for net in self.networks)

    @classmethod
    def from_file(cls, path: str | Path | None = None, resolver=socket.getaddrinfo) -> "Allowlist":
        path = Path(path) if path else DEFAULT_PATH
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except FileNotFoundError:
            log.warning("allowlist %s missing: every upload destination is untrusted", path)
            return cls([], resolver)
        entries = data.get("upload_allowlist") if isinstance(data, dict) else None
        return cls(entries if isinstance(entries, list) else [], resolver)
