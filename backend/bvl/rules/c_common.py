"""Shared helpers for role C's rules (card C3.4): bindings, presence, formatting.

Rule/Decision come from B's engine (B1.5) when it exists; until then a compatible
fallback is defined here so C's rules can be written and tested.
"""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

try:
    from bvl.core.engine import Decision, Rule  # B1.5; assumed location and names
except ImportError:  # TODO remove when B1.5 is merged
    from dataclasses import dataclass

    class Rule:  # type: ignore[no-redef]
        name = "base"
        subscribes: tuple = ()

        def on_event(self, ev, st, ctx):
            pass

        def on_tick(self, now, st, ctx):
            pass

        def on_auth_check(self, req, st, ctx):
            return None

    @dataclass(frozen=True)
    class Decision:  # type: ignore[no-redef]
        decision: str  # "allow" | "deny"
        reason: str = ""


log = logging.getLogger("bvl.rules.c_common")

REPO_ROOT = Path(__file__).resolve().parents[3]  # backend/bvl/rules/c_common.py -> repo root
UNAVAILABLE_SENSING = ("uncalibrated", "blinded")

__all__ = ["Rule", "Decision", "Bindings", "REPO_ROOT", "UNAVAILABLE_SENSING",
           "sensing_state", "presence_available", "pretty_bytes"]


def _read_yaml(path: Path | None) -> dict:
    if path is None:
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, yaml.YAMLError) as exc:
        log.warning("cannot read %s: %s", path, exc)
        return {}
    return data if isinstance(data, dict) else {}


class Bindings:
    """Who sits where: user -> (host, zone), host -> zone. Missing files mean no bindings."""

    def __init__(self, hosts_path: Path | None = None, users_path: Path | None = None) -> None:
        self.hosts_path = Path(hosts_path) if hosts_path else REPO_ROOT / "config" / "hosts.yaml"
        self.users_path = Path(users_path) if users_path else REPO_ROOT / "config" / "portal_users.yaml"
        self._hosts: dict | None = None
        self._users: dict | None = None

    def reload(self) -> None:
        hosts = _read_yaml(self.hosts_path).get("hosts") or {}
        users = _read_yaml(self.users_path).get("users") or {}
        self._hosts = {str(k): (v if isinstance(v, dict) else {}) for k, v in hosts.items()} if isinstance(hosts, dict) else {}
        self._users = ({str(k).lower(): (v if isinstance(v, dict) else {}) for k, v in users.items()}
                       if isinstance(users, dict) else {})

    def _data(self) -> tuple[dict, dict]:
        if self._hosts is None or self._users is None:
            self.reload()
        return self._hosts, self._users

    def for_user(self, user: str) -> tuple[str | None, str | None]:
        hosts, users = self._data()
        key = str(user or "").lower()
        entry = users.get(key)
        if entry and entry.get("host"):
            host = entry.get("host")
            zone = entry.get("zone") or (hosts.get(host) or {}).get("zone")
            return host, zone
        for host_name, h in hosts.items():
            members = [str(u).lower() for u in (h.get("users") or [])]
            if key and key in members:
                return host_name, h.get("zone")
        return None, None

    def zone_for_host(self, host: str) -> str | None:
        hosts, _ = self._data()
        return (hosts.get(str(host)) or {}).get("zone") if host else None

    def display_name(self, user: str) -> str:
        _, users = self._data()
        entry = users.get(str(user or "").lower()) or {}
        return entry.get("display_name") or str(user).capitalize()


def sensing_state(st) -> str | None:
    value = getattr(st, "sensing", None)
    if value is None and hasattr(st, "snapshot"):
        try:
            value = (st.snapshot() or {}).get("sensing")
        except Exception:  # noqa: BLE001 (state is B's object; never crash a rule on it)
            value = None
    return value


def presence_available(st) -> bool:
    return sensing_state(st) not in UNAVAILABLE_SENSING


def pretty_bytes(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} MB"
    return f"{n / 1000:.1f} KB"
