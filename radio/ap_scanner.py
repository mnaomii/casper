"""Wi-Fi AP scanner (card D4.3a): flags rogue / evil-twin APs for protected SSIDs.

Run: .venv\\Scripts\\python.exe radio\\ap_scanner.py [flags]. Importable on Linux (pywifi is
imported only inside scan_pywifi). Raw BSSIDs stay in memory and the local console only.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import yaml  # noqa: E402
from bvl.privacy import hash_mac, load_own_devices, normalise_mac  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("ap_scanner")

SECURITY_RANK = {"Open": 0, "WPA-Personal": 1, "WPA2-Personal": 2, "WPA3-Personal": 3}
DEDUPE_S = 60.0


@dataclass
class Ap:
    ssid: str
    bssid: str  # normalised lowercase colon-separated
    channel: int
    security: str
    rssi: int


def freq_to_channel(freq: int) -> int:
    if freq > 100000:  # kHz (pywifi)
        freq //= 1000
    if freq == 2484:
        return 14
    if 2412 <= freq <= 2472:
        return (freq - 2407) // 5
    if 5000 <= freq <= 5900:
        return (freq - 5000) // 5
    return 0


def akm_to_security(akm: list[int]) -> str:
    if not akm or list(akm) == [0]:
        return "Open"
    if 4 in akm or 3 in akm:
        return "WPA2-Personal"
    if 2 in akm or 1 in akm:
        return "WPA-Personal"
    return "Unknown"


def evaluate_aps(aps: list[Ap], protected: list[dict]) -> list[dict]:
    by_ssid = {p["ssid"]: p for p in protected}
    rogues = []
    for ap in aps:
        p = by_ssid.get(ap.ssid)
        if p is None:
            continue
        known = [normalise_mac(b) for b in p.get("known_bssids") or []]
        expected = p.get("security")
        reason = None
        if normalise_mac(ap.bssid) not in known:
            reason = "unknown_bssid"
        elif ap.security in SECURITY_RANK and expected in SECURITY_RANK \
                and SECURITY_RANK[ap.security] < SECURITY_RANK[expected]:
            reason = "weaker_security"
        if reason:
            rogues.append({"ssid": ap.ssid, "bssid": normalise_mac(ap.bssid), "channel": ap.channel,
                           "security": ap.security, "reason": reason, "expected_bssids": known})
    return rogues


def to_event(rogue: dict) -> dict:
    return {
        "type": "radio.rogue_ap", "layer": "radio", "severity": "medium", "source": "radio",
        "title": f"Possible rogue AP for {rogue['ssid']}",
        "data": {
            "ssid": rogue["ssid"],
            "bssid_hash": hash_mac(rogue["bssid"]),
            "channel": rogue["channel"],
            "security": rogue["security"],
            "expected_bssids": [hash_mac(b) for b in rogue["expected_bssids"]],
            "reason": rogue["reason"],
        },
    }


def to_summary(aps: list[Ap], protected: list[dict], own: dict) -> list[dict]:
    known = {p["ssid"]: {normalise_mac(b) for b in p.get("known_bssids") or []} for p in protected}
    return [{"ssid": ap.ssid, "bssid_hash": hash_mac(ap.bssid),
             "known": ap.ssid in known and normalise_mac(ap.bssid) in known[ap.ssid],
             "channel": ap.channel} for ap in aps]


def scan_pywifi(wait_s: float = 4.0) -> list[Ap]:
    import pywifi  # noqa: PLC0415 - Windows-only dependency, imported lazily

    iface = pywifi.PyWiFi().interfaces()[0]
    iface.scan()
    time.sleep(wait_s)
    aps = []
    for r in iface.scan_results():
        if not r.ssid:
            continue
        try:
            bssid = normalise_mac(r.bssid)
        except ValueError:
            continue
        aps.append(Ap(r.ssid, bssid, freq_to_channel(int(r.freq)), akm_to_security(list(r.akm)),
                      int(r.signal)))
    return aps


def scan_wlanapi(wait_s: float = 4.0) -> list[Ap]:
    """D4.3b fallback: radio/wlanapi_scan.py scan() converted to Ap (privacy bit only, see its docstring)."""
    try:
        try:
            import radio.wlanapi_scan as wlanapi_scan  # noqa: PLC0415 - imported as a package
        except ImportError:
            import wlanapi_scan  # noqa: PLC0415 - run as a script (radio/ is sys.path[0])
    except ImportError:
        if not _warned.get("wlanapi"):
            _warned["wlanapi"] = True
            log.warning("wlanapi backend not available yet (D4.3b)")
        return []
    aps = []
    for r in wlanapi_scan.scan(wait_s):
        if not r["ssid"]:
            continue
        try:
            bssid = normalise_mac(r["bssid"])
        except ValueError:
            continue
        aps.append(Ap(r["ssid"], bssid, freq_to_channel(int(r["freq_khz"])),
                      "Unknown-Secured" if r["privacy"] else "Open", int(r["rssi"])))
    return aps


_warned: dict = {}


def _scan_wlanapi_safe() -> list[Ap]:
    try:
        return scan_wlanapi()
    except Exception as e:  # noqa: BLE001 - not Windows, Location off, no adapter: same handling
        log.warning("wlanapi scan failed: %s: %s", type(e).__name__, e)
        return []


def get_token() -> str | None:
    if os.environ.get("BVL_TOKEN"):
        return os.environ["BVL_TOKEN"]
    env_file = REPO_ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            if key.strip() == "BVL_TOKEN":
                value = value.strip().strip("'\"")
                if value:
                    return value
    return None


def _http_post(url: str, payload: dict, token: str | None) -> int:
    import httpx  # noqa: PLC0415

    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.post(url, json=payload, headers=headers, timeout=5.0).status_code


def load_protected(path: Path | None = None) -> list[dict]:
    p = path or REPO_ROOT / "config" / "radio.yaml"
    if not p.is_file():
        return []
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("protected_ssids") or []


def run_scan(args, backend_state: dict, protected, own, last_sent: dict, post, clock) -> None:
    """One scan cycle. backend_state tracks empty pywifi results and one-time log flags."""
    aps: list[Ap] = []
    use = args.backend
    if use in ("auto", "pywifi"):
        try:
            aps = scan_pywifi()
        except Exception as e:  # noqa: BLE001 - any adapter failure is handled the same
            log.warning("pywifi scan failed: %s", type(e).__name__)
            aps = []
        if use == "auto":
            backend_state["empty"] = 0 if aps else backend_state.get("empty", 0) + 1
            if backend_state["empty"] >= 2:
                aps = _scan_wlanapi_safe()
    elif use == "wlanapi":
        aps = _scan_wlanapi_safe()

    if args.show_protected:
        names = {p["ssid"] for p in protected}
        for ap in aps:
            if ap.ssid in names:  # raw BSSID: local console only
                print(f"protected: ssid={ap.ssid} bssid={ap.bssid} channel={ap.channel} "
                      f"security={ap.security}")

    token = None if args.dry_run else get_token()
    now = clock()
    for rogue in evaluate_aps(aps, protected):
        event = to_event(rogue)
        h = event["data"]["bssid_hash"]
        if now - last_sent.get(h, -DEDUPE_S - 1) < DEDUPE_S:
            continue
        last_sent[h] = now
        if args.dry_run:
            print(json.dumps(event), flush=True)
            continue
        try:
            code = post(f"{args.url}/api/events", event, token)
            if code >= 400:
                log.warning("POST /api/events -> HTTP %s", code)
        except Exception as e:  # noqa: BLE001
            log.warning("POST /api/events failed: %s", type(e).__name__)

    if args.dry_run:
        return
    try:
        code = post(f"{args.url}/api/radio/aps", {"aps": to_summary(aps, protected, own)}, token)
        if code in (404, 405):
            if not backend_state.get("aps_noted"):
                backend_state["aps_noted"] = True
                log.info("/api/radio/aps not implemented yet (HTTP %s); continuing", code)
        elif code >= 400:
            log.warning("POST /api/radio/aps -> HTTP %s", code)
    except Exception as e:  # noqa: BLE001
        log.warning("POST /api/radio/aps failed: %s", type(e).__name__)


def main(argv=None, post=_http_post, sleep=time.sleep, clock=time.monotonic) -> int:
    ap = argparse.ArgumentParser(description="Scan Wi-Fi APs and flag rogue ones for protected SSIDs.")
    ap.add_argument("--backend", choices=["auto", "pywifi", "wlanapi"], default="auto")
    ap.add_argument("--interval", type=float, default=10)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--show-protected", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args.url = args.url.rstrip("/")

    protected = load_protected()
    own = load_own_devices()
    state: dict = {}
    last_sent: dict = {}
    try:
        while True:
            run_scan(args, state, protected, own, last_sent, post, clock)
            if args.once:
                return 0
            sleep(args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
