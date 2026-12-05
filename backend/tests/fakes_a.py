"""Fake RoomState / RuleContext for role A rule tests (cards A4.1, A4.2)."""

from __future__ import annotations

LINKS = ["0-1", "1-2", "2-3", "0-3", "0-2", "1-3"]


class FakeState:
    """``.extras`` dict and ``.snapshot()`` returning the (mutable) dict in ``.snap``."""

    def __init__(self, snap: dict):
        self.snap = snap
        self.extras: dict = {}

    def snapshot(self) -> dict:
        return self.snap


class FakeCtx:
    def __init__(self, config: dict | None = None, t: float = 0.0):
        self._config = config or {}
        self.t = t
        self.events: list[dict] = []
        self._cooldowns: dict[str, float] = {}
        self._n = 0

    def now(self) -> float:
        return self.t

    def _record(self, type_: str, kwargs: dict) -> dict:
        self._n += 1
        ev = {"id": f"e_{self._n}", "type": type_, **kwargs}
        ev["data"] = kwargs.get("data") or {}
        ev["related"] = list(kwargs.get("related") or [])
        self.events.append(ev)
        return ev

    def emit(self, type_, **kwargs) -> dict:
        return self._record(type_, kwargs)

    def alert(self, type_, **kwargs) -> dict:
        return self._record(type_, kwargs)

    def cooldown(self, key: str, seconds: float) -> bool:
        until = self._cooldowns.get(key)
        if until is not None and self.t < until:
            return False
        self._cooldowns[key] = self.t + seconds
        return True

    def config(self, name: str) -> dict:
        return dict(self._config.get(name) or {})

    def of(self, type_: str) -> list[dict]:
        return [e for e in self.events if e["type"] == type_]


def make_snapshot(now: float, *, last_seen: dict[int, float | None] | None = None, armed: bool = False,
                  mode: str = "live", sensing: str = "ok", rate: float = 50.0, rssi: float = -45.0) -> dict:
    seen = {n: now - 0.2 for n in range(4)}
    if last_seen:
        seen.update(last_seen)
    return {
        "ts": now, "mode": mode, "armed": armed, "sensing": sensing, "occupancy": 0,
        "nodes": {str(n): {"online": True, "last_seen": seen[n], "chip": "esp32", "fw": "0.1.0",
                           "rx_rate": 150.0, "port": f"COM{n + 5}", "channel": 11} for n in range(4)},
        "links": {lid: {"z": 0.0, "active": False, "rate_hz": rate, "rssi": rssi} for lid in LINKS},
        "calibration": {"empty_at": now - 100, "zones": [],
                        "baseline": {lid: {"rate_hz": 50.0, "rssi": -45.0} for lid in LINKS}, "templates": {}},
    }
