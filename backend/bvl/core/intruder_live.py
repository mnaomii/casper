"""Live glue for the ML9 intruder score (#383): advisory only, off by default.

``config/room.yaml`` ``ml_intruder.mode``:

- ``off`` (default, or the block missing): nothing is built, nothing is published.
- ``shadow``: every tick the score is computed from the room state and the badge events and published
  as ``state["ml_intruder"]``; an ``ml.intruder`` event (severity info / low, never ``alert.*``) is
  emitted when the level changes. Rules don't subscribe to it: the rule engine stays the decision-maker.

The component is a bus listener (it sees every event, like ``RoomState.apply_event``) plus a tick task,
so neither ``bvl/rules`` nor the sensing engine is touched. With ``ml_intruder.anomaly_model`` set and
loadable, CSI records are teed from the ingest pipeline into the ML8 window features to get the anomaly ``p``.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path

from bvl.core.events import make_event, validate_event
from bvl.sensing.ml.intruder import IntruderMonitor, merge_config

log = logging.getLogger("bvl")

EVENT_TYPE = "ml.intruder"
SEVERITY = {"low": "info", "elevated": "low", "high": "low"}  # advisory: never medium+, never alert.*


class AnomalyFeed:
    """CSI records -> ML8 window features -> anomaly ``p`` and the k-of-n ``alarm``.

    Windows are scored every ``stride_s`` of record time, as in ``train_anomaly.py``, also when the caller
    ticks slower (missed windows are caught up, at most ``max_catchup`` per call), so the model's ``k`` of
    the last ``n`` windows means the same live as in the false-alarm rate it was tuned for."""

    def __init__(self, model, links: list[str], stride_s: float = 0.1, max_catchup: int = 5):
        from bvl.sensing.ml.features import CsiWindowFeatures

        self.model = model
        self.fx = CsiWindowFeatures(links)
        self.stride_s = stride_s
        self.max_catchup = max(1, int(max_catchup))
        self._persist = model.persistence()
        self._chips: dict[int, str] = {}
        self._last_t: float | None = None
        self._p: float | None = None
        self._alarm = False
        self._lock = threading.Lock()

    def add(self, rec, recv_ts: float) -> None:
        from bvl.ingest.csi_decode import decode_csi
        from bvl.ingest.parser import CsiRecord, HbRecord

        if isinstance(rec, HbRecord):
            self._chips[rec.node] = rec.chip
        elif isinstance(rec, CsiRecord) and rec.src >= 0:
            amps = decode_csi(rec.hex, rec.first_word_invalid, chip=self._chips.get(rec.node) or "esp32")
            if amps is not None:
                with self._lock:
                    self.fx.add(rec.src, rec.node, recv_ts, amps, rec.rssi)

    def _advance(self, now: float) -> None:
        if self._last_t is None:
            times = [now]
        else:
            n = int((now - self._last_t) / self.stride_s + 1e-9)
            if n <= 0:
                return
            times = [self._last_t + self.stride_s * (i + 1) for i in range(n)][-self.max_catchup:]
        for t in times:
            with self._lock:
                x = self.fx.vector(t)
            r = self.model.score(x)
            self._p = float(r["p"])
            self._alarm = self._persist.update(bool(r["odd"]))
        self._last_t = times[-1]

    def p(self, now: float) -> float | None:
        self._advance(now)
        return self._p

    def alarm(self, now: float) -> bool | None:
        """True while ``k`` of the last ``n`` windows are odd (the model's tuned rule); None before any window."""
        self._advance(now)
        return None if self._p is None else self._alarm


class _TeeSensing:
    """Wraps the sensing engine for the ingest pipeline: records go to the engine, then to the anomaly feed."""

    def __init__(self, inner, feed: AnomalyFeed):
        self._inner, self._feed, self._failed = inner, feed, False

    def on_record(self, rec, recv_ts):
        out = self._inner.on_record(rec, recv_ts)
        try:
            self._feed.add(rec, recv_ts)
        except Exception:  # the feed must never break ingest
            if not self._failed:
                self._failed = True
                log.exception("ml_intruder: anomaly feed failed; anomaly term off")
        return out

    def __getattr__(self, name):
        return getattr(self._inner, name)


class IntruderAdvisor:
    def __init__(self, rt, cfg: dict, anomaly: AnomalyFeed | None = None):
        self.rt = rt
        self.cfg = cfg
        self.monitor = IntruderMonitor(cfg)
        self.anomaly = anomaly
        self._lock = threading.Lock()
        self._anomaly_failed = False

    def on_event(self, ev: dict) -> None:
        if ev.get("type") == EVENT_TYPE:
            return
        with self._lock:
            self.monitor.on_event(ev)

    def _anomaly(self, now: float) -> tuple[float | None, bool | None]:
        if self.anomaly is None or self._anomaly_failed:
            return None, None
        try:
            return self.anomaly.p(now), self.anomaly.alarm(now)
        except Exception:
            self._anomaly_failed = True
            log.exception("ml_intruder: anomaly score failed; anomaly term off")
            return None, None

    def tick(self, now: float) -> dict:
        st = self.rt.state
        snap = st.snapshot()
        ml = (getattr(st, "_frag", None) or {}).get("ml")  # ML5 (#371) output, when it exists
        p, alarm = self._anomaly(now)
        with self._lock:
            res, prev = self.monitor.tick(now, snap["occupancy"], snap["zones"], ml=ml,
                                          anomaly_p=p, anomaly_alarm=alarm)
        state = {"mode": self.cfg["mode"], "ts": now, **res}
        st.ml_intruder = state
        if prev is not None:
            self._publish(res, prev)
        return state

    def _publish(self, res: dict, prev: str) -> None:
        r = res["reasons"][0] if res["reasons"] else None
        top = "evidence gone" if r is None else (f"fading: {r['text']}" if r.get("fading") else r["text"])
        title = f"Intruder score {res['level']} ({res['score']:.2f}): {top} (advisory)"
        ev = make_event(EVENT_TYPE, severity=SEVERITY[res["level"]], layer="physical", source="ml", title=title,
                        data={"score": res["score"], "level": res["level"], "prev_level": prev,
                              "reasons": res["reasons"], "badged": res["badged"], "suspects": res["suspects"],
                              "advisory": True},
                        clock=self.rt.clock)
        validate_event(ev)
        self.rt.bus.publish(ev)


def _load_anomaly(rt, cfg: dict) -> AnomalyFeed | None:
    path = cfg.get("anomaly_model")
    if not path:
        return None
    from bvl.sensing.ml.anomaly import AnomalyModel
    from bvl.sensing.ml.features import feature_names

    links = list((rt.room_cfg or {}).get("links") or [])
    p = Path(path)
    model = AnomalyModel.load(p if p.is_absolute() else Path(rt.root) / p, feature_names(links))
    if model is None:
        return None
    feed = AnomalyFeed(model, links)
    pipeline = getattr(rt.ingest, "pipeline", None)
    if pipeline is None or getattr(pipeline, "sensing", None) is None:
        log.warning("ml_intruder: no ingest pipeline; anomaly term off")
        return None
    pipeline.sensing = _TeeSensing(pipeline.sensing, feed)
    return feed


def attach_intruder(rt) -> IntruderAdvisor | None:
    """Build the advisor from ``rt.room_cfg["ml_intruder"]``; None (and nothing attached) when off."""
    cfg = merge_config((rt.room_cfg or {}).get("ml_intruder"))
    if cfg["mode"] == "off":
        return None
    if cfg["mode"] != "shadow":
        log.warning("ml_intruder.mode %r unknown (off | shadow); intruder score off", cfg["mode"])
        return None
    try:
        anomaly = _load_anomaly(rt, cfg)
    except Exception:
        log.exception("ml_intruder: anomaly model failed to load; anomaly term off")
        anomaly = None
    adv = IntruderAdvisor(rt, cfg, anomaly)
    rt.bus.add_listener(adv.on_event)
    log.info("ml_intruder: shadow mode (advisory), anomaly term %s", "on" if anomaly else "off")
    return adv
