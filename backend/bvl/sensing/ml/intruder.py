"""Intruder score: sensing + anomaly fused with the badge reader (card ML9, #383). Stdlib only.

One number per tick, 0-1: "there is probably a person in the room who did not badge in", plus the
reasons. It is **advisory**: nothing here raises ``alert.*``; the rule engine stays the decision-maker.

Two parts, both pure (time always comes from the caller):

``BadgeTracker``
    Its own view of who badged in, from the same events the badge rule sees (``badge.swipe``,
    ``door.cross``, ``system.mode``). An authorised swipe is a *credit* for ``badge_window_s``; a
    ``door.cross in`` uses a credit (badged holder) or, without one, counts as a *suspect*. A
    ``long_crossing`` on a badged entry is remembered as a weak hint of two people on one swipe. An
    ``out`` removes a suspect first, then a long-crossing hint, then a holder. A credit that expires while the sensing sees a body nobody accounts
    for is taken as that person (the door detector missed the crossing); the door ``in`` that follows
    within the window is then not counted twice. When the room has looked empty for ``empty_reset_s``
    the tracker forgets everyone.

``IntruderScorer``
    A transparent formula over named cases. Each case gives evidence ``e_i`` in [0, 1]:

    ========  ====================================================================================
    ghost     a body in the room (door count, occupied / presumed zone, ML presence) and nobody
              badged in (no holder, no fresh credit); 1 when a door ``in`` came without a badge
    excess    more bodies than badge holders (door count, suspects, ML count): tailgate / two people on
              one swipe. Weaker hints: more occupied zones than holders (``zone_excess_evidence``), a
              long door crossing on a badged entry (``long_crossing_evidence``), noisy-OR'ed
    desk      a body at the desk zone and nobody badged in (``presumed_evidence`` when presumed)
    anomaly   ML8 odd-behaviour alarm while nobody is badged in: 1 while the model's own ``k`` of the
              last ``n`` windows are odd (the rule its false-alarm rate was tuned and measured with,
              ``AnomalyFeed``). Without an alarm flag (``anomaly_p`` only):
              ``clip((p - anomaly_p0) / (1 - anomaly_p0), 0, 1)``, smoothed over ``anomaly_tau_s``
    ========  ====================================================================================

    ``score_now = 1 - prod_i (1 - w_i * e_i)`` (noisy-OR, weights in ``config/room.yaml``
    ``ml_intruder.weights``). The published score follows ``score_now`` up with time constant
    ``rise_tau_s`` and decays towards it with half-life ``decay_half_life_s``. Level: ``high`` at
    ``levels.high``, ``elevated`` at ``levels.elevated``, ``low`` otherwise, with ``level_hysteresis``
    on the way down. Every case with ``w_i * e_i >= reason_min`` is a reason.

``IntruderEvidence`` is the per-tick input; ML5 (#371) presence / count and the ML8 anomaly ``p`` are
optional fields, so they plug in without code changes (``ml_from_fragment`` reads ML5's
``state_fragment()["ml"]``). An ML5 decision is used only if its model was adopted, i.e. beat the rule
baseline on held-out sessions (``adopted: true``; older fragments without it: ``used: true``).
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field

CASES = ("ghost", "excess", "desk", "anomaly")
LEVELS = ("low", "elevated", "high")

DEFAULTS: dict = {
    "mode": "off",
    "badge_window_s": 10.0,          # an authorised swipe covers a door ``in`` this long (badge_vs_body default)
    "empty_reset_s": 3.0,            # room empty this long -> forget holders and suspects
    "desk_zone": "desk",
    "presumed_evidence": 0.7,        # a presumed (still, not moving) body counts this much
    "zone_excess_evidence": 0.5,     # more occupied zones than holders counts this much
    "long_crossing_evidence": 0.5,   # a long door crossing on a badged entry (maybe two people) counts this much
    "ml_count_min_p": 0.6,           # ML5 count is used only at or above this confidence
    "anomaly_p0": 0.95,              # anomaly p below this is no evidence
    "anomaly_tau_s": 2.0,            # anomaly evidence is smoothed (one odd window is not enough)
    "rise_tau_s": 0.3,
    "decay_half_life_s": 5.0,
    "levels": {"elevated": 0.4, "high": 0.7},
    "level_hysteresis": 0.05,
    "reason_min": 0.2,
    "weights": {"ghost": 0.9, "excess": 0.8, "desk": 0.95, "anomaly": 0.75},
    "anomaly_model": None,           # live only: path of the ML8 model; None = no anomaly term
    "anomaly_baseline": "data/ml/anomaly_empty_baseline.json",  # live: refitted at every empty calibration
}

REASON_TEXT = {
    "ghost": "body in the room, nobody badged in",
    "excess": "more people than badge holders (tailgate / two on one swipe)",
    "desk": "body at the desk, nobody badged in",
    "anomaly": "odd behaviour while nobody is badged in",
}


def merge_config(cfg: dict | None) -> dict:
    """``DEFAULTS`` overlaid with ``cfg`` (one level deep for ``levels`` / ``weights``)."""
    out = copy.deepcopy(DEFAULTS)
    for k, v in (cfg or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    mode = out.get("mode")
    out["mode"] = "off" if mode in (None, False, "off") else str(mode)
    return out


@dataclass(frozen=True)
class IntruderEvidence:
    """Everything the scorer looks at in one tick."""

    occupancy: int = 0                       # door count (state["occupancy"])
    zones_occupied: tuple[str, ...] = ()     # zones with motion now
    zones_presumed: tuple[str, ...] = ()     # zones with a presumed (still) body
    badged_inside: int = 0                   # authorised holders inside
    fresh_badges: int = 0                    # authorised swipes not yet matched to an entry
    suspects: int = 0                        # door entries without a badge
    long_crossings: int = 0                  # badged entries with a long door crossing (maybe two people)
    ml_presence_p: float | None = None       # ML5: P(room occupied), optional
    ml_count: int | None = None              # ML5: 0 / 1 / 2 (= 2+), optional
    ml_count_p: float | None = None
    anomaly_p: float | None = None           # ML8 calibrated p, optional
    anomaly_alarm: bool | None = None        # ML8 k-of-n alarm (AnomalyFeed); when set, used instead of p

    @property
    def badged(self) -> int:
        return self.badged_inside + self.fresh_badges


def _adopted(d) -> bool:
    """An ML5 decision counts only if its model beat the rules (``adopted``); older fragments: ``used``."""
    if not isinstance(d, dict):
        return False
    return d.get("adopted", d.get("used")) is True


def ml_from_fragment(ml: dict | None) -> dict:
    """ML5's ``state_fragment()["ml"]`` -> ``{ml_presence_p, ml_count, ml_count_p}`` (missing parts None).
    Decisions whose model was not adopted are left out (None)."""
    out = {"ml_presence_p": None, "ml_count": None, "ml_count_p": None}
    if not isinstance(ml, dict) or ml.get("mode") == "off":
        return out
    pres = ml.get("presence")
    if _adopted(pres) and isinstance(pres.get("p"), (int, float)):
        p = float(pres["p"])
        lab = str(pres.get("label", "")).lower()
        out["ml_presence_p"] = p if lab in ("occupied", "1", "true", "present") else 1.0 - p
    cnt = ml.get("count")
    if _adopted(cnt) and cnt.get("label") is not None:
        lab = str(cnt["label"]).strip().rstrip("+")
        if lab.isdigit():
            out["ml_count"] = min(int(lab), 2)
            out["ml_count_p"] = float(cnt.get("p") or 0.0)
    return out


def evidence_from_state(occupancy: int, zones: dict, tracker: "BadgeTracker", **extra) -> IntruderEvidence:
    """Build the evidence from a §14 ``occupancy`` + ``zones`` and the tracker (``extra``: ML / anomaly fields)."""
    occ = tuple(z for z, v in (zones or {}).items() if v.get("occupied"))
    pres = tuple(z for z, v in (zones or {}).items() if v.get("presumed") and not v.get("occupied"))
    return IntruderEvidence(occupancy=int(occupancy or 0), zones_occupied=occ, zones_presumed=pres,
                            badged_inside=tracker.badged, fresh_badges=tracker.fresh,
                            suspects=tracker.suspects, long_crossings=tracker.long_crossings, **extra)


class BadgeTracker:
    """Who badged in, from ``badge.swipe`` / ``door.cross`` / ``system.mode`` events (see module doc)."""

    def __init__(self, cfg: dict | None = None):
        c = merge_config(cfg)
        self.window = float(c["badge_window_s"])
        self.empty_reset_s = float(c["empty_reset_s"])
        self.reset()

    def reset(self) -> None:
        self.badged = 0
        self.suspects = 0
        self.long_crossings = 0
        self._credits: list[float] = []   # ts of authorised swipes not used yet
        self._claims: list[float] = []    # ts of credits taken by a body before its door ``in``
        self._empty_since: float | None = None

    @property
    def fresh(self) -> int:
        return len(self._credits)

    def on_event(self, ev: dict) -> None:
        t, ts = ev.get("type"), float(ev.get("ts") or 0.0)
        data = ev.get("data") or {}
        if t == "system.mode":
            self.reset()
        elif t == "badge.swipe":
            if data.get("authorized") is True:
                self._credits.append(ts)
        elif t == "door.cross":
            if data.get("direction") == "in":
                self._door_in(ts, bool(data.get("long_crossing")))
            elif data.get("direction") == "out":
                if self.suspects:
                    self.suspects -= 1
                elif self.long_crossings:
                    self.long_crossings -= 1
                elif self.badged:
                    self.badged -= 1

    def _door_in(self, ts: float, long_crossing: bool) -> None:
        self._empty_since = None
        self._claims = [c for c in self._claims if ts - c <= self.window]
        self._credits = [c for c in self._credits if ts - c <= self.window]
        if self._claims:
            self._claims.pop(0)               # this person was already counted from the zones
        elif self._credits:
            self._credits.pop(0)
            self.badged += 1
            if long_crossing:
                self.long_crossings += 1      # door link busy too long: maybe two people on one swipe
        else:
            self.suspects += 1

    def tick(self, now: float, occupancy: int, body_zones: int) -> None:
        """Expire credits and reset on an empty room. ``body_zones`` = zones occupied or presumed now."""
        seen = max(int(occupancy or 0), 1 if body_zones else 0)
        keep = []
        for c in self._credits:
            if now - c <= self.window:
                keep.append(c)
            elif seen > self.badged + self.suspects:   # the swipe's person is the body nobody accounts for
                self.badged += 1
                self._claims.append(now)
        self._credits = keep
        if occupancy or body_zones:
            self._empty_since = None
        elif self._empty_since is None:
            self._empty_since = now
        elif now - self._empty_since >= self.empty_reset_s:
            self.badged = self.suspects = self.long_crossings = 0
            self._claims.clear()


class IntruderScorer:
    """Noisy-OR over named cases with rise / decay smoothing (see module doc). < 1 ms per update."""

    def __init__(self, cfg: dict | None = None):
        self.cfg = merge_config(cfg)
        self.weights = {k: float(self.cfg["weights"].get(k, 0.0)) for k in CASES}
        self.reset()

    def reset(self) -> None:
        self.score = 0.0
        self.level = "low"
        self._t: float | None = None
        self._anom = 0.0
        self._last_reasons: list[dict] = []

    # ------------------------------------------------------------------ evidence per case
    def evidence(self, ev: IntruderEvidence, dt: float = 0.0) -> dict[str, float]:
        c = self.cfg
        pres_e = float(c["presumed_evidence"])
        body = 0.0
        if ev.occupancy > 0 or ev.zones_occupied or ev.suspects > 0:
            body = 1.0
        elif ev.zones_presumed:
            body = pres_e
        if ev.ml_presence_p is not None:
            body = max(body, min(max(float(ev.ml_presence_p), 0.0), 1.0))
        nobody_badged = ev.badged <= 0
        e = dict.fromkeys(CASES, 0.0)
        if nobody_badged:
            e["ghost"] = body
            desk = c["desk_zone"]
            if desk in ev.zones_occupied:
                e["desk"] = 1.0
            elif desk in ev.zones_presumed:
                e["desk"] = pres_e
        else:
            bodies = max(ev.occupancy, ev.badged_inside + ev.suspects)
            hard = 1.0 if bodies > ev.badged else 0.0
            ml = 0.0
            if (ev.ml_count is not None and ev.ml_count_p is not None and ev.ml_count > ev.badged
                    and ev.ml_count_p >= float(c["ml_count_min_p"])):
                ml = float(ev.ml_count_p)
            zone_e = float(c["zone_excess_evidence"]) if len(ev.zones_occupied) > ev.badged else 0.0
            long_e = float(c["long_crossing_evidence"]) if ev.long_crossings > 0 else 0.0
            soft = 1.0 - (1.0 - zone_e) * (1.0 - long_e)   # two weak hints together count more
            e["excess"] = max(hard, ml, soft)
        if ev.anomaly_alarm is not None:     # k-of-n alarm: already persistent, no extra smoothing
            self._anom = 1.0 if (ev.anomaly_alarm and nobody_badged) else 0.0
            e["anomaly"] = self._anom
            return e
        p0 = float(c["anomaly_p0"])
        a = 0.0
        if ev.anomaly_p is not None and nobody_badged:
            a = min(max((float(ev.anomaly_p) - p0) / max(1.0 - p0, 1e-6), 0.0), 1.0)
        tau = float(c["anomaly_tau_s"])
        if tau <= 0:
            self._anom = a
        elif dt > 0:
            self._anom += (a - self._anom) * (1.0 - math.exp(-dt / tau))
        e["anomaly"] = self._anom
        return e

    # ------------------------------------------------------------------ update
    def update(self, now: float, ev: IntruderEvidence) -> dict:
        """One tick: evidence -> ``{"score", "level", "reasons", "target", "evidence"}``."""
        dt = 0.0 if self._t is None else max(0.0, now - self._t)
        return self.step(now, self.evidence(ev, dt))

    def step(self, now: float, e: dict[str, float]) -> dict:
        """Combine per-case evidence ``e`` (as returned by ``evidence``) and smooth. Used by ``fit_intruder``."""
        first = self._t is None
        dt = 0.0 if first else max(0.0, now - self._t)
        self._t = now
        parts = {k: self.weights[k] * e[k] for k in CASES}
        rest = 1.0
        for v in parts.values():
            rest *= 1.0 - min(max(v, 0.0), 1.0)
        target = 1.0 - rest
        if target >= self.score:
            tau = float(self.cfg["rise_tau_s"])
            k = 1.0 if tau <= 0 or first else 1.0 - math.exp(-dt / tau)
        else:
            hl = float(self.cfg["decay_half_life_s"])
            k = 1.0 if hl <= 0 else 1.0 - 0.5 ** (dt / hl)
        self.score += (target - self.score) * k
        self.level = self._level(self.score)
        rmin = float(self.cfg["reason_min"])
        reasons = [{"case": k_, "contribution": round(v, 3), "text": REASON_TEXT[k_]}
                   for k_, v in sorted(parts.items(), key=lambda kv: -kv[1]) if v >= rmin]
        if reasons:
            self._last_reasons = reasons
        elif self.level != "low":  # decaying: say why it was raised, marked as fading
            reasons = [{**r, "fading": True} for r in self._last_reasons]
        else:
            self._last_reasons = []
        return {"score": round(self.score, 3), "level": self.level, "reasons": reasons,
                "target": round(target, 3), "evidence": {k_: round(v, 3) for k_, v in e.items()}}

    def _level(self, s: float) -> str:
        lv = self.cfg["levels"]
        hi, el, hy = float(lv["high"]), float(lv["elevated"]), float(self.cfg["level_hysteresis"])
        cur = LEVELS.index(self.level)
        if s >= hi or (cur == 2 and s >= hi - hy):
            return "high"
        if s >= el or (cur >= 1 and s >= el - hy):
            return "elevated"
        return "low"


@dataclass
class IntruderMonitor:
    """Tracker + scorer: feed events and ticks, get the score. Shared by the live glue and the offline eval."""

    cfg: dict | None = None
    tracker: BadgeTracker = field(init=False)
    scorer: IntruderScorer = field(init=False)

    def __post_init__(self):
        self.cfg = merge_config(self.cfg)
        self.tracker = BadgeTracker(self.cfg)
        self.scorer = IntruderScorer(self.cfg)

    def on_event(self, ev: dict) -> None:
        if ev.get("type") == "system.mode":
            self.scorer.reset()
        self.tracker.on_event(ev)

    def tick(self, now: float, occupancy: int, zones: dict, *, ml: dict | None = None,
             anomaly_p: float | None = None, anomaly_alarm: bool | None = None) -> tuple[dict, str | None]:
        """One tick. Returns ``(result, previous_level)``; ``previous_level`` is None when the level is unchanged."""
        body_zones = sum(1 for v in (zones or {}).values() if v.get("occupied") or v.get("presumed"))
        self.tracker.tick(now, occupancy, body_zones)
        ev = evidence_from_state(occupancy, zones, self.tracker, anomaly_p=anomaly_p, anomaly_alarm=anomaly_alarm,
                                 **ml_from_fragment(ml))
        before = self.scorer.level
        res = self.scorer.update(now, ev)
        res["badged"] = ev.badged
        res["suspects"] = ev.suspects
        return res, (before if res["level"] != before else None)
