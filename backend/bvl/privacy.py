"""Salted hashing of MACs, badge UIDs and serials at ingestion (contract §18.7).

Raw identifiers must never reach events or logs: callers use these helpers to
turn them into short salted hashes.
The salt is read lazily so importing this module never requires BVL_SALT.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

_MAC_RE = re.compile(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}")
_BROADCAST = "ff:ff:ff:ff:ff:ff"


def get_salt() -> str:
    salt = os.environ.get("BVL_SALT")
    if salt:
        return salt
    env_file = REPO_ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            if key.strip() == "BVL_SALT":
                value = value.strip().strip("'\"")
                if value:
                    return value
    raise RuntimeError("BVL_SALT not set")


def normalise_mac(mac: str) -> str:
    digits = mac.strip().replace(":", "").replace("-", "").replace(" ", "").lower()
    if not re.fullmatch(r"[0-9a-f]{12}", digits):
        raise ValueError("invalid MAC address")
    return ":".join(digits[i:i + 2] for i in range(0, 12, 2))


def normalise_uid(uid: str) -> str:
    cleaned = uid.strip().replace(":", "").replace("-", "").replace(" ", "").upper()
    if not re.fullmatch(r"[0-9A-F]+", cleaned):
        raise ValueError("invalid UID")
    return cleaned


def _digest(normalised: str) -> str:
    return hashlib.sha256((get_salt() + normalised).encode("utf-8")).hexdigest()[:8]


def hash_mac(mac: str) -> str:
    return _digest(normalise_mac(mac))


def hash_id(value: str) -> str:
    return _digest(normalise_uid(value))


def find_raw_macs(text: str) -> list[str]:
    return [m for m in _MAC_RE.findall(text) if m.lower() != _BROADCAST]
