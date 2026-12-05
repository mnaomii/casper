"""Occupancy and "presumed" presence (card A3.5, role A §A-3.5).

- ``count``: people inside, from door crossings (never below 0).
- ``occupied[z]``: the classifier currently confirms zone ``z``.
- ``presumed[z]``: ``z`` was the last zone with motion, nobody left
  (``count > 0``), and the motion was at most ``presume_hold_s`` ago. This is
  how a person sitting still at the desk still counts as a body (contract §14).

A zone is *present* while occupied or presumed; present false->true emits
``zone.enter``, true->false emits ``zone.exit``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

_TOL = 1e-9


@dataclass(frozen=True)
class ZoneEvent:
    type: str                 # "zone.enter" | "zone.exit"
    zone: str
    data: dict = field(default_factory=dict)


class OccupancyTracker:
    def __init__(self, zones: list[str], *, presume_hold_s: float = 120.0):
        self.zones = list(zones)
        self.presume_hold_s = float(presume_hold_s)
        self.count = 0
        self._confirmed: str | None = None
        self._last_motion: dict[str, float | None] = {z: None for z in self.zones}
        self._score: dict[str, float] = {z: 0.0 for z in self.zones}
        self._last_zone: str | None = None
        self._present: dict[str, bool] = {z: False for z in self.zones}
        self._enter_t: dict[str, float | None] = {z: None for z in self.zones}

    # ------------------------------------------------------------------ state
    def _occupied(self, z: str) -> bool:
        return self._confirmed == z

    def _presumed(self, z: str, now: float) -> bool:
        last = self._last_motion.get(z)
        return (z == self._last_zone and not self._occupied(z) and self.count > 0
                and last is not None and now - last <= self.presume_hold_s + _TOL)

    def body_in(self, zone: str, now: float) -> bool:
        return self._occupied(zone) or self._presumed(zone, now)

    def zone_states(self, now: float) -> dict[str, dict]:
        return {
            z: {"occupied": self._occupied(z), "presumed": self._presumed(z, now),
                "last_motion": self._last_motion[z], "score": float(self._score.get(z, 0.0))}
            for z in self.zones
        }

    def _check(self, now: float) -> list[ZoneEvent]:
        events: list[ZoneEvent] = []
        for z in self.zones:
            present = self.body_in(z, now)
            if present and not self._present[z]:
                self._present[z] = True
                self._enter_t[z] = now
                events.append(ZoneEvent("zone.enter", z, {"confidence": round(float(self._score.get(z, 0.0)), 2)}))
            elif not present and self._present[z]:
                self._present[z] = False
                start = self._enter_t[z] if self._enter_t[z] is not None else now
                self._enter_t[z] = None
                events.append(ZoneEvent("zone.exit", z, {"duration_s": round(now - start, 1)}))
        # exits first, then enters (a move desk -> workbench reads naturally)
        return sorted(events, key=lambda e: e.type != "zone.exit")

    # ------------------------------------------------------------------ inputs
    def on_cross(self, direction: str, now: float) -> list[ZoneEvent]:
        if direction == "in":
            self.count += 1
        elif direction == "out":
            self.count = max(0, self.count - 1)
        if self.count == 0:
            self._last_zone = None
        return self._check(now)

    def clear_presumed(self, now: float) -> list[ZoneEvent]:
        """Forget the presumed (still) body; the door count is unchanged (ML5: adopted presence model says empty)."""
        if self._last_zone is None or self._occupied(self._last_zone):
            return []
        self._last_zone = None
        return self._check(now)

    def reset(self, now: float) -> list[ZoneEvent]:
        self.count = 0
        self._last_zone = None
        return self._check(now)

    def update(self, confirmed: str | None, scores: dict[str, float], now: float) -> list[ZoneEvent]:
        self._confirmed = confirmed if confirmed in self._last_motion else None
        for z in self.zones:
            if z in scores:
                self._score[z] = float(scores[z])
        if self._confirmed is not None:
            self._last_motion[self._confirmed] = now
            self._last_zone = self._confirmed
        return self._check(now)
