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


CSF_TAGS = {"alert.deauth_flood": ["DE.CM-01", "DE.AE-02"],
            "alert.rogue_ap": ["DE.CM-01", "DE.AE-02"]}
ROOM_YAML = REPO_ROOT / "config" / "room.yaml"
COOLDOWN_S = 30


def _sensing_channel() -> int | None:
    """Wi-Fi sensing channel from room.yaml, or None if unreadable."""
    try:
        doc = yaml.safe_load(Path(ROOM_YAML).read_text(encoding="utf-8")) or {}
        ch = (doc.get("sensing") or {}).get("channel")
        return int(ch) if ch is not None else None
    except (OSError, yaml.YAMLError, AttributeError, TypeError, ValueError):
        return None


class RadioRule(Rule):
    name = "radio"
    subscribes = ("radio.deauth_burst", "radio.rogue_ap")

    def on_event(self, ev, st, ctx) -> None:
        typ = ev.get("type")
        data = ev.get("data") or {}
        if typ == "radio.deauth_burst":
            if not ctx.cooldown(f"deauth:{data.get('bssid_hash')}", COOLDOWN_S):
                return
            ch = _sensing_channel()
            where = f"channel {ch}" if ch is not None else "the sensing channel"
            ctx.alert(
                "alert.deauth_flood", severity="high", zone=None,
                title="Deauthentication flood",
                explanation=(f"Deauthentication flood detected on {where}: "
                             "someone may be trying to knock devices off Wi-Fi."),
                response="alert only", csf=CSF_TAGS["alert.deauth_flood"],
                data=dict(data), related=[ev["id"]],
            )
        elif typ == "radio.rogue_ap":
            if not ctx.cooldown(f"rogue:{data.get('bssid_hash')}", COOLDOWN_S):
                return
            ssid = data.get("ssid")
            if data.get("reason") == "weaker_security":
                expl = (f"A network named {ssid} appeared with weaker security "
                        f"({data.get('security')}) than our own; it may be an evil twin.")
            else:
                expl = (f"A network named {ssid} appeared from an unknown device "
                        f"({data.get('bssid_hash')}); it may be an evil twin of our Wi-Fi.")
            ctx.alert(
                "alert.rogue_ap", severity="high", zone=None,
                title="Rogue access point", explanation=expl,
                response="alert only", csf=CSF_TAGS["alert.rogue_ap"],
                data=dict(data), related=[ev["id"]],
            )

    def on_tick(self, now, st, ctx) -> None:
        pass
