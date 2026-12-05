"""Fake RoomState / RuleContext for role D's rule tests (card D2.1). No pytest import here."""

from __future__ import annotations

T0 = 1000.0


class FakeState:
    def __init__(self, occupancy: int = 0, armed: bool = False, occupied=()):
        self.occupancy: int = occupancy
        self.armed: bool = armed
        self.occupied: set[str] = set(occupied)  # zones with a body
        self.extras: dict = {}  # same role as RoomState.extras (R5)

    def body_in(self, zone) -> bool:
        return zone in self.occupied

    def zone_empty(self, zone) -> bool:
        return not self.body_in(zone)


class FakeCtx:
    def __init__(self, cfg: dict | None = None):
        self.cfg = dict(cfg or {})
        self.t: float = T0
        self.events: list[dict] = []
        self.alerts: list[dict] = []
        self.emitted: list[dict] = []
        self.commands: list[tuple] = []
        self._cooldowns: dict = {}
        self._n = 0
        self._cmd_n = 0

    def now(self) -> float:
        return self.t

    def config(self, name) -> dict:
        return dict(self.cfg.get(name, {}) or {})

    def cooldown(self, key, seconds) -> bool:
        last = self._cooldowns.get(key)
        if last is not None and self.t - last < seconds:
            return False
        self._cooldowns[key] = self.t
        return True

    def _event(self, type, *, severity=None, title=None, layer=None, zone=None, host=None,
               data=None, related=()) -> dict:
        self._n += 1
        ev = {
            "id": f"e_{self._n:012d}",
            "ts": self.t,
            "type": type,
            "data": dict(data or {}),
            "host": host,
            "zone": zone,
        }
        if severity is not None:
            ev.update(severity=severity, title=title or "", layer=layer, related=list(related))
        self.events.append(ev)
        return ev

    def emit(self, type, *, severity="info", title="", layer=None, zone=None, host=None,
             data=None, related=()) -> dict:
        ev = self._event(type, severity=severity, title=title, layer=layer, zone=zone, host=host,
                         data=data, related=related)
        self.emitted.append(ev)
        return ev

    def alert(self, type, *, severity, title, explanation, response, csf, zone=None, host=None,
              data=None, related=()) -> dict:
        try:
            import bvl.csf as _csf
        except ImportError:
            _csf = None
        if _csf is not None:
            _csf.check(csf)
        merged = {**(data or {}), "explanation": explanation, "response": response, "csf": csf}
        ev = self._event(type, severity=severity, title=title, zone=zone, host=host, data=merged,
                         related=related)
        self.alerts.append(ev)
        return ev

    def command(self, host, cmd, args=None, reason="") -> str:
        self._cmd_n += 1
        self.commands.append((host, cmd))
        return f"c_{self._cmd_n}"

    def recent(self, type_prefix, within_s, **match) -> list[dict]:
        out = []
        for e in self.events:
            if e["ts"] < self.t - within_s or not e["type"].startswith(type_prefix):
                continue
            if all(e["data"].get(k[6:]) == v if k.startswith("data__") else e.get(k) == v
                   for k, v in match.items()):
                out.append(e)
        return out

    def feed(self, rule, st, type, *, at=None, host=None, zone=None, data=None) -> dict:
        if at is not None:
            self.t = T0 + at
        ev = self._event(type, host=host, zone=zone, data=data)
        rule.on_event(ev, st, self)
        return ev

    def tick(self, rule, st, at) -> None:
        self.t = T0 + at
        rule.on_tick(self.t, st, self)
