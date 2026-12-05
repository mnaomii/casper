"""Sensor tamper rule: losing the sensor is itself a security event (cards A4.1, A4.2).

- ``alert.node_offline`` (medium): a node sent no line for ``silent_s``.
- ``alert.sensing_blinded`` (high), ``reason: "silent"``: two or more nodes
  silent at once, or one silent while the room is armed.
- ``alert.sensing_blinded`` (high), ``reason: "shielded"``: a node still talks
  but all three of its links collapsed (rate or RSSI) for ``shield_s`` (foil).
- ``system.sensing_restored`` (info): no silent or shielded node for
  ``restore_s`` after any of the above.

The rule reads only ``st.snapshot()`` (contract §14) and writes
``st.extras["blinded"]``; B's ``RoomState.snapshot()`` reports
``sensing: "blinded"`` from that flag. Time comes from ``now``.
CSF (contract §24.2): ``DE.CM-02``, ``PR.IR``.
"""

from __future__ import annotations

try:
    from bvl.core.engine import Rule
except ImportError:                      # until B1.5 is merged
    class Rule:                          # minimal stand-in with the contract §13.1 interface
        name = "base"
        subscribes: tuple[str, ...] = ()

        def on_event(self, ev, st, ctx):
            return None

        def on_tick(self, now, st, ctx):
            return None

        def on_auth_check(self, req, st, ctx):
            return None

CSF = ["DE.CM-02", "PR.IR"]
DEFAULTS = {"silent_s": 2.0, "rate_drop_ratio": 0.2, "rssi_drop_db": 15, "shield_s": 2.0, "restore_s": 5.0}
NODE_COOLDOWN_S = 30.0


def _cfg(ctx) -> dict:
    try:
        cfg = ctx.config("tamper") or {}
    except Exception:   # noqa: BLE001 - a missing block must never crash the rule
        cfg = {}
    return {key: cfg.get(key, default) for key, default in DEFAULTS.items()}


class TamperRule(Rule):
    name = "tamper"
    subscribes = ()                       # tick only

    def __init__(self):
        self._alerting: set[int] = set()  # node ids currently silent or shielded (A4.2 restores them)
        self._bad_since: dict[int, float] = {}   # node -> time all three of its links went bad
        self._ok_since: float | None = None      # start of the current all-good stretch (restore timer)

    def _silent_nodes(self, snap: dict, now: float, silent_s: float) -> list[int]:
        silent = []
        for key, node in sorted((snap.get("nodes") or {}).items(), key=lambda kv: int(kv[0])):
            last = (node or {}).get("last_seen")
            if last is not None and now - last > silent_s:
                silent.append(int(key))
        return silent

    @staticmethod
    def _node_links(snap: dict, n: int) -> list[str]:
        return [lid for lid in (snap.get("links") or {}) if str(n) in lid.split("-")]

    @staticmethod
    def _link_bad(link: dict, base: dict, cfg: dict) -> bool:
        rate, base_rate = link.get("rate_hz"), base.get("rate_hz")
        if rate is not None and base_rate is not None and base_rate > 0                 and rate < float(cfg["rate_drop_ratio"]) * base_rate:
            return True
        rssi, base_rssi = link.get("rssi"), base.get("rssi")
        return rssi is not None and base_rssi is not None and rssi < base_rssi - float(cfg["rssi_drop_db"])

    def _bad_nodes(self, snap: dict, silent: list[int], cfg: dict) -> list[int]:
        """Nodes (not silent) whose links are all bad right now; [] when shield detection is skipped."""
        baseline = (snap.get("calibration") or {}).get("baseline") or {}
        if snap.get("sensing") in ("uncalibrated", "calibrating") or not baseline:
            return []
        links = snap.get("links") or {}
        bad = []
        for key in sorted((snap.get("nodes") or {}), key=int):
            n = int(key)
            if n in silent:
                continue
            lids = self._node_links(snap, n)
            if lids and all(lid in baseline and self._link_bad(links[lid] or {}, baseline[lid] or {}, cfg)
                            for lid in lids):
                bad.append(n)
        return bad

    def on_tick(self, now: float, st, ctx) -> None:
        snap = st.snapshot()
        if snap.get("mode") == "sim":
            return
        cfg = _cfg(ctx)
        silent = self._silent_nodes(snap, now, float(cfg["silent_s"]))
        offline_ids = []
        for n in silent:
            self._alerting.add(n)
            if ctx.cooldown(f"node_offline:{n}", NODE_COOLDOWN_S):
                last = snap["nodes"][str(n)]["last_seen"]
                ev = ctx.alert(
                    "alert.node_offline", severity="medium", title=f"Node N{n} offline",
                    explanation=(f"Node N{n} stopped sending data: someone may have unplugged or jammed the sensor. "
                                 "Losing visibility is treated as an intrusion signal."),
                    response="alert only", csf=list(CSF),
                    data={"node": n, "silent_s": round(now - last, 1)},
                )
                if isinstance(ev, dict) and ev.get("id"):
                    offline_ids.append(ev["id"])
        if len(silent) >= 2 or (silent and snap.get("armed")):
            if ctx.cooldown("blinded_silent", NODE_COOLDOWN_S):
                ctx.alert(
                    "alert.sensing_blinded", severity="high", title="Sensing blinded: nodes silent",
                    explanation=("Several sensor nodes went silent at once (or the room is armed): the room can no "
                                 "longer be watched. Losing visibility is treated as an intrusion signal."),
                    response="alert only", csf=list(CSF),
                    data={"reason": "silent", "nodes": list(silent)}, related=offline_ids,
                )
            st.extras["blinded"] = True

        # A4.2: shielded nodes (still talking, all links collapsed)
        bad = self._bad_nodes(snap, silent, cfg)
        for n in list(self._bad_since):
            if n not in bad:
                del self._bad_since[n]
        shield_s = float(cfg["shield_s"])
        for n in bad:
            since = self._bad_since.setdefault(n, now)
            if now - since >= shield_s - 1e-9 and n not in self._alerting:
                if ctx.cooldown(f"shield:{n}", NODE_COOLDOWN_S):
                    ctx.alert(
                        "alert.sensing_blinded", severity="high", title=f"Sensing blinded: node N{n} shielded",
                        explanation=(f"Node N{n} stopped hearing its neighbours: someone may be covering or jamming "
                                     "the sensor. Losing visibility is treated as an intrusion signal."),
                        response="alert only", csf=list(CSF),
                        data={"reason": "shielded", "node": n, "links": self._node_links(snap, n)},
                    )
                st.extras["blinded"] = True
                self._alerting.add(n)

        # A4.2: restore once everything has been fine for restore_s
        if silent or bad:
            self._ok_since = None
            return
        if not self._alerting:
            self._ok_since = None
            return
        if self._ok_since is None:
            self._ok_since = now
        if now - self._ok_since >= float(cfg["restore_s"]) - 1e-9:
            ctx.emit(
                "system.sensing_restored", severity="info", layer="system", title="Sensing restored: all nodes back",
                data={"nodes": sorted(self._alerting), "suggestion": "recalibrate_empty"},
            )
            self._alerting.clear()
            self._ok_since = None
            st.extras["blinded"] = False
