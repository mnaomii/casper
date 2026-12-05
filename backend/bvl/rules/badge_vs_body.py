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
        self.generation = 0  # bumped by reset(); rules drop their per-entry state when it changes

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
        self.generation += 1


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

    def __init__(self):
        self._swipe: dict | None = None  # last authorized swipe: {ts, holder, id, used, first_cross_id}
        self._zone_pending: dict | None = None  # zone-ghost candidate waiting for its door event: {id, ts}
        self._zone_ghost_ts: float | None = None  # ts of the last ghost raised via zone
        self._ledger_gen: int | None = None

    def _ledger(self, st) -> BadgeLedger:
        ledger = st.extras.setdefault("badge_ledger", BadgeLedger())  # R5
        gen = getattr(ledger, "generation", 0)
        if gen != self._ledger_gen:  # ledger was reset (sim scenario start): forget old entries
            self._ledger_gen = gen
            self._swipe = self._zone_pending = self._zone_ghost_ts = None
        return ledger

    @staticmethod
    def _cfg(ctx) -> dict:
        c = ctx.config("badge_vs_body")
        return {"badge_window_s": c.get("badge_window_s", 10), "tailgate_window_s": c.get("tailgate_window_s", 8),
                "order_grace_s": c.get("order_grace_s", 2.0), "cooldown_s": c.get("cooldown_s", 15)}

    def on_event(self, ev, st, ctx) -> None:
        ledger = self._ledger(st)
        cfg = self._cfg(ctx)
        t = ev["ts"]
        data = ev.get("data") or {}
        if ev["type"] == "badge.swipe":
            if data.get("authorized") is True:
                self._swipe = {"ts": t, "holder": data.get("holder", "unknown"), "id": ev["id"],
                               "used": False, "first_cross_id": None}
                return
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
        elif ev["type"] == "door.cross":
            direction = data.get("direction")
            if direction == "out":
                ledger.remove_one()
            elif direction == "in":
                self._door_in(ev, t, data, ledger, cfg, ctx)
        elif ev["type"] == "zone.enter":
            window = cfg["badge_window_s"]
            if (self._zone_pending is None and st.occupancy == 0 and not ledger.inside()
                    and not (self._swipe and t - self._swipe["ts"] <= window)
                    and not ctx.recent("door.cross", window, data__direction="in")):
                self._zone_pending = {"id": ev["id"], "ts": t}

    def _door_in(self, ev, t, data, ledger, cfg, ctx) -> None:
        self._zone_pending = None  # this crossing belongs to the pending zone event
        window = cfg["badge_window_s"]
        swipe = self._swipe if self._swipe and t - self._swipe["ts"] <= window else None
        if swipe is None:
            if self._zone_ghost_ts is not None and t - self._zone_ghost_ts <= window:
                self._zone_ghost_ts = None  # same person as the zone ghost: already counted
                return
            ledger.add("unknown")
            self._ghost(ctx, cfg, ev["id"], "door")
        elif not swipe["used"]:
            swipe["used"] = True
            swipe["first_cross_id"] = ev["id"]
            ledger.add(swipe["holder"])
            if data.get("long_crossing"):
                ledger.add("unknown")
                self._tailgate(ctx, cfg, swipe, ev["id"])
        else:
            ledger.add("unknown")
            if t - swipe["ts"] <= cfg["tailgate_window_s"]:  # 8-10 s after the swipe: known gap, no alert
                self._tailgate(ctx, cfg, swipe, ev["id"])

    def _tailgate(self, ctx, cfg, swipe, cross_id) -> None:
        if not ctx.cooldown("tailgate", cfg["cooldown_s"]):
            return
        related = [swipe["id"]]
        for rid in (swipe["first_cross_id"], cross_id):
            if rid and rid not in related:
                related.append(rid)
        holder = swipe["holder"]
        ctx.alert("alert.tailgate", severity="high", zone="door", title="Tailgating at the door",
                  explanation=f"One badge ({holder}) opened the door but two people entered.",
                  response="alert only", csf=CSF_TAGS["alert.tailgate"],
                  data={"holder": holder, "people": 2}, related=related)

    def _ghost(self, ctx, cfg, ev_id, via) -> None:
        if not ctx.cooldown("ghost", cfg["cooldown_s"]):
            return
        ctx.alert("alert.ghost", severity="high", zone="door", title="Entry without badge",
                  explanation="Someone entered without badging in.", response="alert only",
                  csf=CSF_TAGS["alert.ghost"], data={"via": via}, related=[ev_id])

    def on_tick(self, now, st, ctx) -> None:
        ledger = self._ledger(st)
        pending = self._zone_pending
        if pending and now - pending["ts"] >= self._cfg(ctx)["order_grace_s"]:
            # a body appeared inside without passing the door sensor
            self._zone_pending = None
            self._zone_ghost_ts = pending["ts"]
            ledger.add("unknown")
            self._ghost(ctx, self._cfg(ctx), pending["id"], "zone")
