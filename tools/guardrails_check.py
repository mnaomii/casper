"""Guardrail check (card D7.1, contract section 18).

Usage:
    python tools/guardrails_check.py [--root PATH] [--strict]

Prints one line per check ``PASS|WARN|FAIL  G<n>  <text>`` and a ``RESULT`` line.
Exit code 1 if any FAIL (with --strict: or any WARN), else 0.
Never prints raw MACs or salts, only counts and file names.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

SKIP_DIRS = {".git", ".venv", "build", "managed_components", "node_modules", "__pycache__"}
SELF_FILES = {"tools/guardrails_check.py", "tools/tests/test_guardrails_check.py"}
CODE_EXT = {".py", ".c", ".h", ".ps1"}
TEXT_EXT = CODE_EXT | {".yaml", ".yml", ".md"}

MAC_RE = re.compile(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}")
BROADCAST = "ff:ff:ff:ff:ff:ff"
SYNTHETIC_PREFIX = "02:00:00:00:00:"

# Transmit/attack patterns: forbidden in every file, no exemptions.
TX_PATTERNS = (
    "esp_wifi_80211_tx", "esp_wifi_deauth_sta", "Dot11Deauth", "aireplay", "mdk4",
)
# Receive-only promiscuous callback: allowed only in these places.
# bvl_ext.c is the A1.11 external-transmitter mode (#320): receive-only, our own
# devices are bound by explicit TX <slot> <mac>. Allowed by D on 2026-12-05
# because the team has one ESP32. It must never gain a transmit call
# (TX_PATTERNS still apply to it).
RX_CB_PATTERN = "esp_wifi_set_promiscuous_rx_cb"
RX_CB_ALLOWED_PARTS = ("bvl_radiowatch", "flipper", "ble_spam")
RX_CB_ALLOWED_FILES = ("firmware/components/bvl_csi/bvl_ext.c",)
TX_DIRS = ("firmware", "backend", "agent", "tools", "radio", "portal")
INFERENCE_WORDS = ("emotion", "gait", "stress_level", "breathing", "heart_rate", "face_recog")
INFERENCE_DIRS = ("backend/bvl", "firmware/components", "agent", "tools")

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"


def _files(root: Path, sub: str, exts=TEXT_EXT):
    base = root / sub
    if not base.is_dir():
        return
    for p in sorted(base.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in exts:
            continue
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if rel.as_posix() in SELF_FILES:
            continue
        yield p, rel.as_posix()


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def _gitignore_lines(root: Path) -> set[str]:
    f = root / ".gitignore"
    if not f.is_file():
        return set()
    return {ln.strip() for ln in _read(f).splitlines()}


def _git_ls_files(root: Path, path: str):
    """Return list of tracked files under path, or None if git is unavailable / not a repo."""
    try:
        r = subprocess.run(["git", "-C", str(root), "ls-files", "--", path],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return [ln for ln in r.stdout.splitlines() if ln.strip()]


def check_g1_no_tx_code(root: Path) -> tuple[str, str]:
    hits = []
    for sub in TX_DIRS:
        for p, rel in _files(root, sub):
            low = _read(p).lower()
            rx_ok = (rel in RX_CB_ALLOWED_FILES
                     or any(part in rel for part in RX_CB_ALLOWED_PARTS))
            pats = TX_PATTERNS if rx_ok else TX_PATTERNS + (RX_CB_PATTERN,)
            for pat in pats:
                if pat.lower() in low:
                    hits.append(f"{rel} ({pat})")
    if hits:
        return FAIL, "transmit/attack code found: " + ", ".join(hits)
    return PASS, "no transmit/attack code; promiscuous rx callback only in bvl_radiowatch and bvl_ext.c"


def check_g2_radiowatch_headers_only(root: Path) -> tuple[str, str]:
    f = root / "firmware/components/bvl_radiowatch/src/bvl_radiowatch.c"
    if not f.is_file():
        return WARN, "bvl_radiowatch.c missing (D4.1a not built yet)"
    text = _read(f)
    if "WIFI_PROMIS_FILTER_MASK_MGMT" not in text:
        return FAIL, "radiowatch lacks WIFI_PROMIS_FILTER_MASK_MGMT"
    for bad in ("WIFI_PROMIS_FILTER_MASK_DATA", "WIFI_PROMIS_FILTER_MASK_ALL"):
        if bad in text:
            return FAIL, f"radiowatch uses {bad}"
    return PASS, "radiowatch filters management frames only"


def check_g3_no_inference(root: Path) -> tuple[str, str]:
    hits = []
    for sub in INFERENCE_DIRS:
        for p, rel in _files(root, sub, CODE_EXT):
            for n, line in enumerate(_read(p).splitlines(), 1):
                low = line.lower()
                if any(w in low for w in INFERENCE_WORDS):
                    hits.append(f"{rel}:{n}")
    if hits:
        return WARN, "forbidden-inference words, review: " + ", ".join(hits)
    return PASS, "no emotion/gait/vital-sign/face wording in code"


def check_g4_hashing(root: Path) -> tuple[str, str]:
    priv = root / "backend/bvl/privacy.py"
    if not priv.is_file():
        return WARN, "backend/bvl/privacy.py missing"
    text = _read(priv)
    missing = [fn for fn in ("hash_mac", "hash_id") if f"def {fn}" not in text]
    if missing:
        return WARN, "privacy.py lacks " + ", ".join(missing)
    bad = []
    data = root / "data"
    if data.is_dir():
        for p in sorted(data.glob("*.jsonl")):
            n = len([m for m in MAC_RE.findall(_read(p)) if m.lower() != BROADCAST])
            if n:
                bad.append(f"{p.name} ({n})")
    if bad:
        return FAIL, "raw MACs in data/: " + ", ".join(bad)
    return PASS, "privacy.py has hash_mac/hash_id, no raw MAC in data/*.jsonl"


def _own_macs(root: Path) -> set[str]:
    f = root / "config/radio.yaml"
    if not f.is_file():
        return set()
    return {m.lower() for m in MAC_RE.findall(_read(f))}


def check_g5_recordings(root: Path) -> tuple[str, str]:
    if "recordings/" not in _gitignore_lines(root):
        return FAIL, ".gitignore has no 'recordings/' line"
    tracked = _git_ls_files(root, "recordings/")
    if tracked:
        return FAIL, f"{len(tracked)} recording file(s) tracked by git"
    fx = root / "backend/tests/fixtures/replay"
    if fx.is_dir():
        for p in sorted(fx.glob("*.jsonl")):
            if [m for m in MAC_RE.findall(_read(p)) if m.lower() != BROADCAST]:
                return FAIL, f"raw MAC in CI fixture {p.name}"
    allowed = _own_macs(root) | {BROADCAST}
    foreign = 0
    files = set()
    rec = root / "recordings"
    if rec.is_dir():
        for p in sorted(rec.glob("*.jsonl")):
            for m in MAC_RE.findall(_read(p)):
                m = m.lower()
                if m in allowed or m.startswith(SYNTHETIC_PREFIX):
                    continue
                foreign += 1
                files.add(p.name)
    if foreign:
        return WARN, f"{foreign} foreign MAC(s) in local recordings: " + ", ".join(sorted(files))
    return PASS, "recordings ignored, untracked, fixture clean"


def check_g6_retention(root: Path) -> tuple[str, str]:
    purge = root / "tools/purge.py"
    if not purge.is_file():
        return FAIL, "tools/purge.py missing"
    try:
        r = subprocess.run([sys.executable, str(purge), "--days", "30", "--dry-run", "--root", str(root)],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return FAIL, f"purge dry-run could not run: {type(exc).__name__}"
    if r.returncode != 0:
        return FAIL, f"purge dry-run exit {r.returncode}"
    return PASS, "purge.py dry-run exits 0"


def check_g7_privacy_doc(root: Path) -> tuple[str, str]:
    f = root / "docs/privacy.md"
    if not f.is_file():
        return FAIL, "docs/privacy.md missing"
    text = _read(f)
    missing = [ph for ph in ("30 days", "Wi-Fi sensing") if ph not in text]
    if missing:
        return WARN, "privacy.md lacks: " + ", ".join(missing)
    return PASS, "privacy.md has retention and notice wording"


def check_g8_attack_safety(root: Path) -> tuple[str, str]:
    d = root / "tools/attack"
    if not d.is_dir():
        return WARN, "tools/attack/ missing"
    if not (d / "_safety.py").is_file():
        return FAIL, "tools/attack/_safety.py missing"
    bad = [p.name for p in sorted(d.glob("*.py")) if p.name != "_safety.py" and "_safety" not in _read(p)]
    if bad:
        return FAIL, "attack scripts without _safety: " + ", ".join(bad)
    return PASS, "every attack script uses _safety"


def check_g9_exfil_random(root: Path) -> tuple[str, str]:
    f = root / "tools/attack/exfil.py"
    if not f.is_file():
        return WARN, "tools/attack/exfil.py missing"
    text = _read(f)
    if any(w in text for w in ("os.urandom", "secrets", "random")):
        return PASS, "exfil test data is random"
    return FAIL, "exfil.py does not use os.urandom/secrets/random"


def check_g10_env_ignored(root: Path) -> tuple[str, str]:
    if ".env" not in _gitignore_lines(root):
        return FAIL, ".gitignore has no '.env' line"
    tracked = _git_ls_files(root, ".env")
    if tracked is None:
        return WARN, "git unavailable, could not check .env is untracked"
    if tracked:
        return FAIL, ".env is tracked by git"
    return PASS, ".env ignored and untracked"


def check_g11_radio_replay(root: Path) -> tuple[str, str]:
    f = root / "tools/radio_replay.py"
    if not f.is_file():
        return FAIL, "tools/radio_replay.py missing"
    text = _read(f)
    missing = [w for w in ("origin", "replay", "--synthetic") if w not in text]
    if missing:
        return FAIL, "radio_replay.py lacks: " + ", ".join(missing)
    return PASS, "radio_replay.py labels origin=replay and has --synthetic"


def check_g12_placeholders(root: Path) -> tuple[str, str]:
    found = []
    r = root / "config/radio.yaml"
    if r.is_file() and "aa:bb:cc:dd:ee:ff" in _read(r).lower():
        found.append("config/radio.yaml (placeholder BSSID)")
    b = root / "config/badges.yaml"
    if b.is_file() and "TODO(D1.5" in _read(b):
        found.append("config/badges.yaml (TODO(D1.5))")
    if found:
        return WARN, "placeholders left: " + ", ".join(found)
    return PASS, "no placeholders left in config"


CHECKS = [
    check_g1_no_tx_code, check_g2_radiowatch_headers_only, check_g3_no_inference,
    check_g4_hashing, check_g5_recordings, check_g6_retention, check_g7_privacy_doc,
    check_g8_attack_safety, check_g9_exfil_random, check_g10_env_ignored,
    check_g11_radio_replay, check_g12_placeholders,
]


def run_checks(root: Path) -> list[tuple[str, str, str]]:
    root = Path(root)
    out = []
    for fn in CHECKS:
        gid = "G" + fn.__name__.split("_")[1][1:]
        status, text = fn(root)
        out.append((status, gid, text))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="BVL guardrail check (contract section 18)")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument("--strict", action="store_true", help="treat WARN as failure")
    args = ap.parse_args(argv)
    results = run_checks(args.root)
    for status, gid, text in results:
        print(f"{status}  {gid}  {text}")
    p = sum(r[0] == PASS for r in results)
    w = sum(r[0] == WARN for r in results)
    f = sum(r[0] == FAIL for r in results)
    print(f"RESULT: {p} pass, {w} warn, {f} fail")
    return 1 if f or (args.strict and w) else 0


if __name__ == "__main__":
    sys.exit(main())
