"""Radio rule and ingest hooks. Hooks (deauth burst) are D4.2a; RadioRule alerts are D4.2b."""
import time
from collections import deque
from pathlib import Path

import yaml

from bvl.core.engine import Rule
from bvl import privacy
from bvl.privacy import display_name


_clock = time.time
DEFAULTS = {"deauth_threshold": 30, "deauth_window_s": 5}
REPO_ROOT = Path(__file__).resolve().parents[3]
RULES_YAML = REPO_ROOT / "config" / "rules.yaml"

_windows: dict[str, deque] = {}
_last_burst: dict = {}
_cfg: dict | None = None
_own: dict | None = None


def reset_state() -> None:
    """Clear sliding windows, burst memory and the cached config."""
    global _cfg, _own
    _own = None
    _windows.clear()
    _last_burst.clear()
    _cfg = None


def _field(rec, *names, default=None):
    for name in names:
        if hasattr(rec, name):
            return getattr(rec, name)
        if isinstance(rec, dict) and name in rec:
            return rec[name]
    return default


def _own_devices() -> dict:
    global _own
    if _own is None:
        _own = privacy.load_own_devices()
    return _own


def _config() -> dict:
    global _cfg
    if _cfg is None:
        cfg = dict(DEFAULTS)
        try:
            data = yaml.safe_load(Path(RULES_YAML).read_text(encoding="utf-8")) or {}
            block = data.get("radio") if isinstance(data, dict) else None
            if isinstance(block, dict):
                for key in DEFAULTS:
                    if key in block:
                        cfg[key] = block[key]
        except (OSError, yaml.YAMLError):
            pass
        _cfg = cfg
    return _cfg


def _burst_event(count, window_s, node, bssid_hash, target_hash, reasons, suffix="") -> dict:
    return {
        "type": "radio.deauth_burst", "layer": "radio", "severity": "medium",
        "source": "radio",
        "title": f"Deauth burst: {count} frames in {window_s} s{suffix}",
        "data": {"count": count, "window_s": window_s, "node": node,
                 "bssid_hash": bssid_hash, "target_hash": target_hash,
                 "reasons": reasons},
    }


def _recently_bursted(node, now, window_s) -> bool:
    last = _last_burst.get(node)
    return last is not None and now - last < window_s


def handle_mgmt_record(rec, emit) -> None:
    """R1 hook: count deauth/disassoc frames per BSSID in a sliding window."""
    cfg = _config()
    threshold, window_s = cfg["deauth_threshold"], cfg["deauth_window_s"]
    now = _clock()
    node = _field(rec, "node")
    try:
        own = _own_devices()
        bssid_hash = display_name(_field(rec, "addr3"), own=own)
        target_hash = display_name(_field(rec, "addr1"), own=own)
    except (ValueError, TypeError, AttributeError):
        return
    reason = _field(rec, "reason", default=0)

    cutoff = now - window_s
    for key in list(_windows):
        dq = _windows[key]
        while dq and dq[0][0] <= cutoff:
            dq.popleft()
        if not dq:
            del _windows[key]
    dq = _windows.setdefault(bssid_hash, deque())
    dq.append((now, reason))

    if len(dq) >= threshold and not _recently_bursted(node, now, window_s):
        _last_burst[node] = now
        emit(_burst_event(len(dq), window_s, node, bssid_hash, target_hash,
                          sorted({r for _, r in dq})))


def handle_mgmtsum_record(rec, emit) -> None:
    """R1 hook: fallback burst detection from per-second summary counters."""
    cfg = _config()
    threshold, window_s = cfg["deauth_threshold"], cfg["deauth_window_s"]
    node = _field(rec, "node")
    count = (_field(rec, "deauth", default=0) or 0) + (_field(rec, "disassoc", default=0) or 0)
    now = _clock()
    if count >= threshold and not _recently_bursted(node, now, window_s):
        _last_burst[node] = now
        emit(_burst_event(count, 5, node, "unknown", "unknown", [], " (summary)"))


class RadioRule(Rule):
    name = "radio"
    subscribes = ("radio.deauth_burst", "radio.rogue_ap")

    def on_event(self, ev, st, ctx) -> None:
        pass

    def on_tick(self, now, st, ctx) -> None:
        pass
