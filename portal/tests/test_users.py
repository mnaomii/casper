import hashlib
import re
import subprocess
import sys
from pathlib import Path

import yaml

PORTAL = Path(__file__).resolve().parents[1]
REPO = PORTAL.parent
sys.path.insert(0, str(PORTAL))

import users  # noqa: E402
from users import authenticate, hash_password, load_users, verify_password  # noqa: E402

USERS_YAML = REPO / "config" / "portal_users.yaml"
HASH_RE = re.compile(r"^pbkdf2_sha256\$200000\$[0-9a-f]{32}\$[0-9a-f]{64}$")


def test_round_trip():
    h = hash_password("x")
    assert verify_password("x", h) is True
    assert verify_password("y", h) is False


def test_random_salt():
    assert hash_password("x") != hash_password("x")


def test_fixed_salt_matches_hashlib():
    salt = bytes(range(16))
    expected = hashlib.pbkdf2_hmac("sha256", b"x", salt, 200_000).hex()
    assert hash_password("x", salt=salt) == f"pbkdf2_sha256$200000${salt.hex()}${expected}"


def test_malformed_stored_values():
    for bad in ("", "plain", "pbkdf2_sha256$x$y$z", "md5$1$00$00", "pbkdf2_sha256$0$00$00", None):
        assert verify_password("x", bad) is False


def test_load_real_yaml():
    u = load_users(USERS_YAML)
    assert set(u) == {"ana", "bogdan"}
    assert u["ana"]["host"] == "DESK-01" and u["ana"]["zone"] == "desk"
    assert u["bogdan"]["host"] is None and u["bogdan"]["zone"] is None
    for entry in u.values():
        assert HASH_RE.match(entry["password_hash"])


def test_load_users_requires_hash(tmp_path):
    p = tmp_path / "u.yaml"
    p.write_text("users:\n  x: {display_name: X}\n", encoding="utf-8")
    try:
        load_users(p)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_authenticate_demo_users():
    u = load_users(USERS_YAML)
    assert authenticate(u, "ana", "CorpAI-Demo-Ana-1") is True
    assert authenticate(u, "ANA", "CorpAI-Demo-Ana-1") is True
    assert authenticate(u, "ana", "wrong") is False
    assert authenticate(u, "bogdan", "CorpAI-Demo-Bogdan-1") is True
    assert authenticate(u, "nobody", "x") is False


def test_unknown_user_still_runs_pbkdf2(monkeypatch):
    calls = []
    real = users.verify_password
    monkeypatch.setattr(users, "verify_password", lambda p, s: calls.append(s) or real(p, s))
    assert users.authenticate({}, "nobody", "x") is False
    assert calls == [users._DUMMY_HASH]


def test_yaml_has_no_plaintext_password_key():
    data = yaml.safe_load(USERS_YAML.read_text(encoding="utf-8"))
    for entry in data["users"].values():
        assert "password" not in entry
    assert "CorpAI-Demo" not in USERS_YAML.read_text(encoding="utf-8")


def test_cli_prints_snippet():
    r = subprocess.run([sys.executable, str(PORTAL / "hashpw.py"), "--user", "t", "--password", "pw"],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    assert lines[0] == "  t:"
    assert lines[1] == '    display_name: "T"'
    assert lines[2] == "    host: null" and lines[3] == "    zone: null"
    m = re.match(r'^    password_hash: "(.*)"$', lines[4])
    assert m and HASH_RE.match(m.group(1))
    assert verify_password("pw", m.group(1))
    assert "pw\n" not in r.stdout
