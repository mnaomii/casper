"""Badge vs body rule skeleton and BadgeLedger (D2.1). Filled by D2.2-D2.4.

Rules reach the ledger with ``st.extras.setdefault("badge_ledger", BadgeLedger())``.
"""
from pathlib import Path

import yaml

from bvl.core.engine import Rule
from bvl.privacy import hash_id, normalise_uid

REPO_ROOT = Path(__file__).resolve().parents[3]
BADGES_PATH = REPO_ROOT / "config" / "badges.yaml"  # tests monkeypatch this

CSF_TAGS = {  # contract 24.2
    "alert.tailgate": ["PR.AA-06", "DE.CM-02", "DE.AE-03"],
    "alert.ghost": ["PR.AA-06", "DE.CM-02", "DE.AE-03"],
    "alert.after_hours": ["PR.AA-06", "DE.CM-02", "DE.AE-03"],
    "alert.badge_denied": ["PR.AA-06", "DE.CM-02"],
    "alert.linger": ["DE.CM-02", "DE.CM-03"],
}


class BadgeLedger:
    def __init__(self):
        self._holders: list[str] = []

    def add(self, holder: str) -> None:
        self._holders.append(holder)

    def remove_one(self) -> None:
        if self._holders:
            self._holders.pop(0)

    def inside(self) -> list[str]:
        return list(self._holders)

    def has_unbadged_inside(self) -> bool:
        return "unknown" in self._holders

    def reset(self) -> None:
        self._holders.clear()


def load_badges(path=None) -> dict[str, dict]:
    """{normalised UID: {holder, authorized, zones}}; missing file -> {}."""
    p = Path(path) if path else BADGES_PATH
    if not p.is_file():
        return {}
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    out: dict[str, dict] = {}
    for b in data.get("badges") or []:
        out[normalise_uid(str(b["uid"]))] = {
            "holder": str(b["holder"]),
            "authorized": bool(b.get("authorized", False)),
            "zones": list(b.get("zones") or []),
        }
    return out


def lookup_badge(uid: str) -> dict | None:
    """Entry for the UID, or None. Reads BADGES_PATH on every call (no cache)."""
    return load_badges().get(normalise_uid(uid))


def _field(rec, *names):
    for n in names:
        v = getattr(rec, n, None)
        if v is not None:
            return v
    for n in names:
        try:
            return rec[n]
        except (KeyError, TypeError, IndexError):
            continue
    return None


def handle_badge_record(rec, emit) -> None:
    """R1 hook: BADGE record -> badge.swipe event (UID hashed, never emitted raw)."""
    uid = _field(rec, "uid", "uid_hex")
    if not uid:
        return
    try:
        uid_hash = hash_id(uid)
        entry = lookup_badge(uid)
    except ValueError:
        return
    if entry is not None:
        holder, authorized, known = entry["holder"], entry["authorized"], True
    else:
        holder, authorized, known = "unknown", False, False
    emit({
        "type": "badge.swipe", "layer": "physical", "severity": "info", "source": "badge",
        "zone": "door", "title": f"Badge swipe: {holder}",
        "data": {"uid_hash": uid_hash, "holder": holder, "authorized": authorized, "known": known},
    })


class BadgeVsBodyRule(Rule):
    name = "badge_vs_body"
    subscribes = ("badge.swipe", "door.cross", "zone.enter")

    def on_event(self, ev, st, ctx) -> None:
        if ev["type"] == "badge.swipe":
            data = ev["data"]
            if data.get("authorized") is not False:
                return
            uid_hash = data.get("uid_hash")
            if not ctx.cooldown(f"badge_denied:{uid_hash}", 10):
                return
            holder = data.get("holder", "unknown")
            known = data.get("known", True)
            if known:
                explanation = f"The badge of {holder} is not authorized."
            else:
                explanation = f"An unknown badge (id {uid_hash}) was presented at the door."
            ctx.alert("alert.badge_denied", severity="medium", zone="door",
                      title=f"Badge denied: {holder}", explanation=explanation,
                      response="alert only", csf=CSF_TAGS["alert.badge_denied"],
                      data={"uid_hash": uid_hash, "holder": holder, "known": known},
                      related=[ev["id"]])
        else:
            pass

    def on_tick(self, now, st, ctx) -> None:
        pass
