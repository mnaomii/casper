"""CorpAI portal users: PBKDF2-SHA256 password hashes (card C2.1, contract §17).

Stored format: ``pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>``. Plaintext passwords
are never stored, logged or echoed.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from pathlib import Path

import yaml

ITERATIONS = 200_000
ALGO = "pbkdf2_sha256"
_HEX = re.compile(r"^[0-9a-f]+$")


def hash_password(password: str, salt: bytes | None = None, iterations: int = ITERATIONS) -> str:
    if salt is None:
        salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{ALGO}${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """True if password matches stored. Never raises: malformed input -> False."""
    try:
        algo, iters, salt_hex, hash_hex = str(stored).split("$")
        iterations = int(iters)
        if algo != ALGO or iterations <= 0 or not _HEX.match(salt_hex) or not _HEX.match(hash_hex):
            return False
        salt = bytes.fromhex(salt_hex)
        candidate = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt, iterations).hex()
        return hmac.compare_digest(candidate, hash_hex)
    except (ValueError, TypeError, AttributeError):
        return False


# Used for unknown users so that a login for a non-existent user costs one PBKDF2 too
# (timing does not reveal which usernames exist).
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def load_users(path: str | Path) -> dict[str, dict]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    users = data.get("users") or {}
    if not isinstance(users, dict):
        raise ValueError("portal users file: 'users' must be a mapping")
    out: dict[str, dict] = {}
    for name, entry in users.items():
        if not isinstance(entry, dict) or not entry.get("password_hash"):
            raise ValueError(f"portal user {name} has no password_hash")
        out[str(name).lower()] = dict(entry)
    return out


def authenticate(users: dict, username: str, password: str) -> bool:
    key = str(username or "").strip().lower()
    entry = users.get(key)
    if entry is None:
        verify_password(password, _DUMMY_HASH)
        return False
    return verify_password(password, entry.get("password_hash", ""))
