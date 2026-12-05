"""Fake RoomState / RuleContext for role C's rule tests (card C3.4). No pytest import here."""

from __future__ import annotations

T0 = 1000.0
ALERT_SEVERITIES = ("medium", "high", "critical")


class FakeState:
    def __init__(self, occupied=(), sensing="ok", extras=None):
        self.occupied: set[str] = set(occupied)
        self.sensing: str = sensing
        self.extras: dict = dict(extras or {})

    def body_in(self, zone) -> bool:
        return zone in self.occupied

    def zone_empty(self, zone) -> bool:
        return not self.body_in(zone)

    def snapshot(self) -> dict:
        return {"sensing": self.sensing}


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

    # ---- RuleContext API (contract §13.2)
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

    def _event(self, type, *, severity="info", title="", layer=None, zone=None, host=None,
               data=None, related=(), source="test") -> dict:
        self._n += 1
        ev = {
            "id": f"e_{self._n:012d}",
            "ts": self.t,
            "type": type,
            "layer": layer,
            "severity": severity,
            "source": source,
            "title": title,
            "zone": zone,
            "host": host,
            "data": dict(data or {}),
            "related": list(related),
        }
        self.events.append(ev)
        return ev

    def emit(self, type, *, severity="info", title="", layer=None, zone=None, host=None, data=None,
             related=()) -> dict:
        ev = self._event(type, severity=severity, title=title, layer=layer, zone=zone, host=host,
                         data=data, related=related, source="rule")
        self.emitted.append(ev)
        return ev

    def alert(self, type, *, severity, title, explanation, response, csf, zone=None, host=None,
              data=None, related=()) -> dict:
        assert severity in ALERT_SEVERITIES, f"alert severity {severity!r} not in {ALERT_SEVERITIES}"
        assert len(title) <= 80, f"alert title longer than 80 chars: {title!r}"
        try:
            from bvl import csf as csf_mod
        except ImportError:
            csf_mod = None
        if csf_mod is not None and hasattr(csf_mod, "check"):
            csf_mod.check(csf)
        merged = dict(data or {})
        merged.update({"explanation": explanation, "response": response, "csf": list(csf)})
        ev = self._event(type, severity=severity, title=title, layer=None, zone=zone, host=host,
                         data=merged, related=related, source="rule")
        self.alerts.append(ev)
        return ev

    def command(self, host, cmd, args=None, reason="") -> str:
        self._cmd_n += 1
        self.commands.append((host, cmd, args))
        return f"c_{self._cmd_n}"

    def recent(self, type_prefix, within_s, **match) -> list[dict]:
        out = []
        for ev in self.events:
            if ev["ts"] < self.t - within_s or not ev["type"].startswith(type_prefix):
                continue
            ok = True
            for key, want in match.items():
                if key.startswith("data__"):
                    have = ev["data"].get(key[len("data__"):])
                else:
                    have = ev.get(key)
                if have != want:
                    ok = False
                    break
            if ok:
                out.append(ev)
        return out

    # ---- test drivers
    def feed(self, rule, st, type, *, at=None, host=None, zone=None, data=None) -> dict:
        if at is not None:
            self.t = T0 + at
        ev = self._event(type, host=host, zone=zone, data=data, source="test")
        rule.on_event(ev, st, self)
        return ev

    def auth_check(self, rule, st, req, *, at=None):
        if at is not None:
            self.t = T0 + at
        return rule.on_auth_check(req, st, self)

    def tick(self, rule, st, at) -> None:
        self.t = T0 + at
        rule.on_tick(self.t, st, self)
