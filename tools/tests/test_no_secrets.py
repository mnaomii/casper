"""Secret hygiene checks (card C6.2, contract §15/§17, R4: the repo is public)."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
REAL_SECRET = re.compile(r"^[0-9a-f]{32}$")
SECRET_LINE = re.compile(r"""(BVL_TOKEN|BVL_SALT)\s*[:=]\s*["']?[0-9a-f]{32}\b""")
HASH_FORMAT = re.compile(r"^pbkdf2_sha256\$\d+\$[0-9a-f]{32}\$[0-9a-f]{64}$")
MAX_BYTES = 1_000_000
# Obviously fake example values that the docs use on purpose (C6.2 card "see the test bite").
KNOWN_FAKE = {"0123456789abcdef0123456789abcdef"}


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=REPO)


@pytest.fixture(scope="module", autouse=True)
def _need_git():
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    r = _git("rev-parse", "--is-inside-work-tree")
    if r.returncode != 0 or r.stdout.strip() != "true":
        pytest.skip("not a git work tree")


def test_env_not_tracked():
    assert _git("ls-files", ".env").stdout.strip() == ""


def test_gitignore_has_env():
    lines = [ln.strip() for ln in (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()]
    assert ".env" in lines


def _parse_env(path: Path) -> dict[str, str]:
    values = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("'\"")
    return values


def test_env_example_values_are_fake():
    values = _parse_env(REPO / ".env.example")
    for key in ("BVL_TOKEN", "BVL_SALT"):
        assert key in values, f"{key} missing from .env.example"
        assert not REAL_SECRET.match(values[key].lower()), f"{key} in .env.example looks like a real value"


def test_no_real_secret_in_tracked_files():
    hits = []
    for rel in _git("ls-files", "-z").stdout.split("\0"):
        if not rel:
            continue
        path = REPO / rel
        try:
            if not path.is_file() or path.stat().st_size > MAX_BYTES:
                continue
            text = path.read_bytes().decode("utf-8", errors="ignore")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for m in SECRET_LINE.finditer(line):
                value = re.search(r"[0-9a-f]{32}", m.group(0)).group(0)
                if value not in KNOWN_FAKE:
                    hits.append(f"{rel}:{n}")
    assert not hits, f"possible real BVL_TOKEN/BVL_SALT committed at: {hits}"


def _walk_keys(node, found: list) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            found.append((k, v))
            _walk_keys(v, found)
    elif isinstance(node, list):
        for item in node:
            _walk_keys(item, found)


def test_portal_users_only_hashes():
    path = REPO / "config" / "portal_users.yaml"
    if not path.exists():
        pytest.skip("config/portal_users.yaml does not exist yet (C2.1)")
    yaml = pytest.importorskip("yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    pairs: list = []
    _walk_keys(data, pairs)
    assert not [k for k, _ in pairs if k == "password"], "plaintext 'password' key in portal_users.yaml"
    hashes = [(k, v) for k, v in pairs if k == "password_hash"]
    assert hashes, "no password_hash entries found"
    for _, value in hashes:
        assert isinstance(value, str) and HASH_FORMAT.match(value), f"bad password_hash format: {value!r}"
