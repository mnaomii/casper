"""SensingEngine: the object B wires into the backend (cards A3.6a, A3.6b).

Core (A3.6a): ingests CSI/HB/MMW records, computes per-link scores,
z-scores and active flags, runs the empty-room calibration, tracks nodes and
returns the sensing part of the room state (contract §14).

Full (A3.6b): every tick also runs the zone classifier, the door state
machine and the occupancy tracker, and emits ``zone.enter``, ``zone.exit``
and ``door.cross`` events (contract §11.2).

ML (card ML5): with ``enable_ml=True`` (the live backend) and ``room.yaml`` ``sensing.ml`` set to ``shadow`` or
``auto``, the presence / zone / count models of ``bvl.sensing.ml.live`` run every tick; see that module for
what an adopted model changes. Offline tools and tests keep the default ``enable_ml=False``: rules only.

Time comes only from ``recv_ts`` (records) and ``now`` (ticks); this class
never reads the wall clock, so it is replayable and testable.
"""

from __future__ import annotations

import asyncio
import copy
import logging
from pathlib import Path
from typing import Callable

import numpy as np

from bvl.ingest.csi_decode import decode_csi
from bvl.ingest.parser import CsiRecord, HbRecord, MmwRecord
from bvl.sensing.calibration import (
    CalibrationError,
    CalibrationStore,
    EmptyCalibrator,
    HysteresisBank,
)
from bvl.sensing.csi import CsiLinkTracker
from bvl.sensing.door import DoorStateMachine
from bvl.sensing.occupancy import OccupancyTracker, ZoneEvent
from bvl.sensing.scan import ScanSession
from bvl.sensing.zones import ZONES, ZoneCalibrator, ZoneClassifier, features

log = logging.getLogger("bvl.sensing")

DEFAULT_LINKS = ["0-1", "1-2", "2-3", "0-3", "0-2", "1-3"]
DEFAULT_ZONES = ["door", "desk", "workbench", "rack"]
SENSING_DEFAULTS = {
    "window_s": 1.0, "z_on": 5.0, "z_off": 3.0, "z_on_s": 0.3, "z_off_s": 1.5,
    "eps": 0.001, "hampel": False, "node_online_s": 2.0,
    "zone_gate_sum": 8.0, "zone_min_similarity": 0.7, "zone_hold_s": 0.5,
    "max_window_s": 5.0, "min_floor": 4,
}
TICKS_PER_S = 10.0          # B calls tick() every 100 ms


class SensingEngine:
    def __init__(self, room_cfg: dict, emit: Callable[[dict], None], *,
                 calibration_path: str | Path = "data/calibration.json", enable_ml: bool = False,
                 ml_root: str | Path = "."):
        room_cfg = room_cfg or {}
        self.emit = emit
        self.links: list[str] = list(room_cfg.get("links") or DEFAULT_LINKS)
        nodes_cfg = room_cfg.get("nodes") or {0: {}, 1: {}, 2: {}, 3: {}}
        self.node_ids: list[int] = sorted(int(n) for n in nodes_cfg)
        # A1.14: `kind: ext` = a phone / laptop seen only as a CSI source (ext slot), not an ESP32 with a port
        self.node_kind: dict[int, str] = {
            int(n): ("ext" if str((c or {}).get("kind", "esp32")) == "ext" else "esp32") for n, c in nodes_cfg.items()
        }
        self.zone_ids: list[str] = list(room_cfg.get("zones") or DEFAULT_ZONES)
        self.cfg: dict = {**SENSING_DEFAULTS, **(room_cfg.get("sensing") or {})}

        self.tracker = CsiLinkTracker(self.links, window_s=float(self.cfg["window_s"]),
                                      hampel=bool(self.cfg["hampel"]),
                                      max_window_s=float(self.cfg["max_window_s"]),
                                      min_floor=int(self.cfg["min_floor"]))
        self.hyst = HysteresisBank(self.links, **self.cfg)
        self.store = CalibrationStore(calibration_path, links=self.links)
        zones_cfg = room_cfg.get("zones") or {}
        zone_links = {z: list(c["links"]) for z, c in zones_cfg.items() if isinstance(c, dict) and c.get("links")}
        self.classifier = ZoneClassifier(self.links, gate_sum=float(self.cfg["zone_gate_sum"]),
                                         min_similarity=float(self.cfg["zone_min_similarity"]),
                                         hold_s=float(self.cfg["zone_hold_s"]), zone_links=zone_links)
        door_cfg = room_cfg.get("door") or {}
        door_link = door_cfg.get("link", "0-3")      # one link, or a list (A1.15 diamond layout)
        self.door = DoorStateMachine(
            self.links, door_link=[str(x) for x in door_link] if isinstance(door_link, (list, tuple)) else str(door_link),
            outside_to_inside_s=float(door_cfg.get("outside_to_inside_s", 3.0)),
            inside_to_quiet_s=float(door_cfg.get("inside_to_quiet_s", 4.0)),
            inside_memory_s=float(door_cfg.get("inside_memory_s", 4.0)),
            refractory_s=float(door_cfg.get("refractory_s", 2.0)),
            tailgate_window_s=float(door_cfg.get("tailgate_window_s", 8.0)),
            long_crossing_s=float(door_cfg.get("long_crossing_s", 2.5)),
            off_s=float(self.cfg["z_off_s"]),
            dominance=float(door_cfg.get("dominance", 2.0)),
            dominant_min_s=float(door_cfg.get("dominant_min_s", 0.3)),
            compare_s=float(door_cfg.get("compare_s", 2.0)),
            activity_ratio=float(door_cfg.get("activity_ratio", 1.5)),
            activity_min_delta=float(door_cfg.get("activity_min_delta", 3.0)),
        )
        self._door0 = copy.deepcopy(self.door)       # pristine state, restored after a scan (A1.16a)
        self.occupancy = OccupancyTracker(self.zone_ids, presume_hold_s=float(self.cfg.get("presume_hold_s", 120.0)))
        self.zone_labels: dict[str, str] = {
            z: str((zones_cfg.get(z) or {}).get("label", z)) for z in self.zone_ids
        }

        self._nodes: dict[int, dict] = {
            n: {"last_seen": None, "chip": None, "fw": None, "port": None, "channel": None}
            for n in self.node_ids
        }
        self._now: float | None = None
        self._z: dict[str, float | None] = {link: None for link in self.links}
        self._active: dict[str, bool] = {link: False for link in self.links}
        self._stats: dict[str, dict] = {link: {"rate_hz": 0.0, "rssi": None} for link in self.links}
        self._scores: dict[str, float | None] = {link: None for link in self.links}
        self._rx_rate: dict[int, float] = {n: 0.0 for n in self.node_ids}
        self._replay = False
        self._confirmed_zone: str | None = None

        self._calibrator: EmptyCalibrator | None = None
        self._zone_cal: ZoneCalibrator | None = None
        self._cal_future: asyncio.Future | None = None

        self._scan: ScanSession | None = None        # A1.16a: only when room.yaml has a `scan:` block
        self._scan_future: asyncio.Future | None = None
        scan_cfg = room_cfg.get("scan")
        if isinstance(scan_cfg, dict):
            rx_pos = {n: tuple(float(v) for v in (c or {}).get("pos", (0, 0))) for n, c in nodes_cfg.items()
                      if self.node_kind[int(n)] != "ext"}
            self._scan = ScanSession(scan_cfg, float((room_cfg.get("room") or {}).get("side_m", 3.0)),
                                     {int(n): p for n, p in rx_pos.items()}, Path(calibration_path).parent / "scans")

        self.ml = None
        if enable_ml:
            from bvl.sensing.ml.live import build_live_ml

            self.ml = build_live_ml(room_cfg, self.links, root=ml_root)

        self.load_calibration()

    # ------------------------------------------------------------------ input
    def on_record(self, rec, recv_ts: float) -> None:
        if isinstance(rec, CsiRecord):
            if rec.src < 0:
                return
            if self._scan is not None:
                self._scan.add(rec.src, rec.node, rec.rssi)
            rx = self._nodes.get(rec.node)
            chip = (rx or {}).get("chip") or "esp32"   # from the receiver's HB; classic layout until the first HB
            amps = decode_csi(rec.hex, rec.first_word_invalid, chip=chip)
            if amps is None:
                return
            self.tracker.add(rec.src, rec.node, recv_ts, amps, rec.rssi)
            if self.ml is not None:
                self.ml.add(rec.src, rec.node, recv_ts, amps, rec.rssi)
            self._seen(rec.node, recv_ts)
            if self.node_kind.get(rec.src) == "ext":
                self._seen(rec.src, recv_ts)      # an ext transmitter only shows up as a CSI source
        elif isinstance(rec, HbRecord):
            node = self._seen(rec.node, recv_ts)
            if node is not None:
                node.update(chip=rec.chip, fw=rec.fw, channel=rec.channel)
        elif isinstance(rec, MmwRecord):
            self._seen(rec.node, recv_ts)

    def _seen(self, node_id: int, ts: float) -> dict | None:
        node = self._nodes.get(node_id)
        if node is not None:
            node["last_seen"] = ts
        return node

    def set_node_port(self, node: int, port: str) -> None:
        if node in self._nodes:
            self._nodes[node]["port"] = port

    def set_replay(self, flag: bool) -> None:
        self._replay = bool(flag)

    # ------------------------------------------------------------------ tick
    def tick(self, now: float) -> None:
        self._now = now
        if self._scan is not None and self._scan.tick(now):
            self._scan_cleanup()
            fut, self._scan_future = self._scan_future, None
            if fut is not None and not fut.done():
                fut.set_result({"kind": "scan"})
        scores = self.tracker.scores(now)
        stats = self.tracker.link_stats(now)
        self._scores = scores
        self._stats = stats
        self._rx_rate = {n: self.tracker.node_rx_rate(n, now) for n in self.node_ids}

        if self._calibrator is not None:
            zs: dict[str, float | None] = {link: None for link in self.links}
            self._run_calibration(now, scores, stats)
        else:
            eps = float(self.cfg["eps"])
            zs = {link: self.store.z(link, scores.get(link), eps) for link in self.links}
            if self._zone_cal is not None:
                self._run_zone_calibration(now, zs)
        self._z = zs
        self._active = self.hyst.update(zs, now)
        if self.ml is not None:
            self.ml.tick(now)
        self._after_tick(now)

    def _after_tick(self, now: float) -> None:
        """Zones, door and occupancy (A3.6b). Silent while calibrating or uncalibrated.

        Replay mode still runs (the replay must go through the same pipeline).
        """
        if self._calibration_running() or self._scan_running() or not self.store.is_calibrated():   # A1.16a: the scan walk is no event
            self._confirmed_zone = None
            return
        z_by_link = {link: (z if z is not None else 0.0) for link, z in self._z.items()}
        ml_zone = self.ml.zone_label() if self.ml is not None else None
        res = self.classifier.update(z_by_link, now, ml_zone=ml_zone)
        self._confirmed_zone = res.confirmed
        for cross in self.door.update(self._active, now, z=z_by_link):
            zone_events = self.occupancy.on_cross(cross.direction, now)
            data = {"direction": cross.direction, "confidence": round(float(cross.confidence), 2),
                    "occupancy_after": int(self.occupancy.count), "long_crossing": bool(cross.long_crossing)}
            self._add_ml_count(data)
            self.emit({
                "type": "door.cross", "layer": "physical", "severity": "info", "source": "sensing",
                "title": "Door: person entered" if cross.direction == "in" else "Door: person left",
                "zone": "door", "data": data,
            })
            self._emit_zone_events(zone_events)
        self._emit_zone_events(self.occupancy.update(res.confirmed, res.scores, now))
        if self.ml is not None and res.confirmed is None and self.ml.room_empty(now):
            self._emit_zone_events(self.occupancy.clear_presumed(now))   # ML5: adopted presence says empty

    def _add_ml_count(self, data: dict) -> None:
        label = self.ml.count_label() if self.ml is not None else None
        if label is not None:
            data["ml_count"] = label

    def _emit_zone_events(self, events: list[ZoneEvent]) -> None:
        for ev in events:
            label = self.zone_labels.get(ev.zone, ev.zone)
            title = f"Movement in {label} zone" if ev.type == "zone.enter" else f"{label} zone empty"
            data = dict(ev.data)
            if ev.type == "zone.enter":
                self._add_ml_count(data)
            self.emit({"type": ev.type, "layer": "physical", "severity": "info", "source": "sensing",
                       "title": title, "zone": ev.zone, "data": data})

    # ------------------------------------------------------------------ calibration
    def _run_calibration(self, now: float, scores, stats) -> None:
        cal = self._calibrator
        if cal.started_at is None:
            cal.start(now)
        cal.add(now, scores, stats)
        if not cal.is_done(now):
            return
        fut, self._cal_future = self._cal_future, None
        self._calibrator = None
        seconds = int(cal.seconds) if float(cal.seconds).is_integer() else cal.seconds
        try:
            baselines = cal.finish()
        except CalibrationError as exc:
            log.warning("empty-room calibration failed: %s", exc)
            if self.ml is not None:
                self.ml.abort_empty_calibration()
            if fut is not None and not fut.done():
                fut.set_exception(exc)
            return
        if self.ml is not None:
            self.ml.finish_empty_calibration()
        self.store.set_empty(baselines, now, seconds, cal.inactive_links)
        if cal.inactive_links:
            log.warning("empty-room calibration: links %s had too few scores and are inactive (no baseline)",
                        ", ".join(cal.inactive_links))
        try:
            self.store.save()
        except OSError:
            log.exception("could not save calibration to %s", self.store.path)
        result = {"kind": "empty", "seconds": seconds}
        if cal.inactive_links:
            result["inactive_links"] = list(cal.inactive_links)
        warn = bool(cal.inactive_links)
        self.emit({"type": "sensing.calibrated", "layer": "physical", "severity": "low" if warn else "info",
                   "source": "sensing",
                   "title": ("Empty-room calibration done, inactive links: " + ", ".join(cal.inactive_links))
                   if warn else "Empty-room calibration done", "zone": None, "data": dict(result)})
        if fut is not None and not fut.done():
            fut.set_result(result)

    def _run_zone_calibration(self, now: float, zs: dict[str, float | None]) -> None:
        cal = self._zone_cal
        if cal.started_at is None:
            cal.start(now)
        cal.add(now, features(zs, self.links))
        if not cal.is_done(now):
            return
        fut, self._cal_future = self._cal_future, None
        self._zone_cal = None
        zone = cal.zone
        seconds = int(cal.seconds) if float(cal.seconds).is_integer() else cal.seconds
        try:
            vec = cal.finish()
        except CalibrationError as exc:
            log.warning("zone calibration for %s failed: %s", zone, exc)
            if fut is not None and not fut.done():
                fut.set_exception(exc)
            return
        self.store.set_zone_template(zone, vec, now, seconds)
        try:
            self.store.save()
        except OSError:
            log.exception("could not save calibration to %s", self.store.path)
        self.classifier.set_template(zone, vec)
        result = {"kind": "zone", "zone": zone, "seconds": seconds}
        self.emit({"type": "sensing.calibrated", "layer": "physical", "severity": "info", "source": "sensing",
                   "title": f"Zone {zone} calibrated", "zone": zone, "data": dict(result)})
        if fut is not None and not fut.done():
            fut.set_result(result)

    def _calibration_running(self) -> bool:
        return self._calibrator is not None or self._zone_cal is not None

    @property
    def calibrating_empty(self) -> bool:
        """An empty-room calibration is running (read-only; the ML8 anomaly feed refits its baseline meanwhile)."""
        return self._calibrator is not None

    def begin_calibrate_empty(self, seconds: int) -> None:
        if self._calibration_running() or self._scan_running():
            raise RuntimeError("calibration already running")
        self._calibrator = EmptyCalibrator(self.links, seconds, ticks_per_s=TICKS_PER_S,
                                           optional_links=self._optional_links())
        if self.ml is not None:
            self.ml.begin_empty_calibration()

    def _optional_links(self) -> list[str]:
        """Links touching an ext transmitter may stay silent; the door links are always required."""
        def ext(link: str) -> bool:
            return any(self.node_kind.get(int(n)) == "ext" for n in link.split("-"))
        return [link for link in self.links if ext(link) and link not in self.door.door_links]

    async def calibrate_empty(self, seconds: int) -> dict:
        self.begin_calibrate_empty(seconds)
        fut = asyncio.get_running_loop().create_future()
        self._cal_future = fut
        return await fut

    def begin_calibrate_zone(self, zone: str, seconds: int) -> None:
        if zone not in ZONES:
            raise ValueError(f"unknown zone {zone!r}; expected one of {ZONES}")
        if not self.store.is_calibrated():
            raise CalibrationError("calibrate empty room first")
        if self._calibration_running() or self._scan_running():
            raise RuntimeError("calibration already running")
        self._zone_cal = ZoneCalibrator(zone, seconds, gate_sum=float(self.cfg["zone_gate_sum"]))

    async def calibrate_zone(self, zone: str, seconds: int) -> dict:
        self.begin_calibrate_zone(zone, seconds)
        fut = asyncio.get_running_loop().create_future()
        self._cal_future = fut
        return await fut

    def _scan_running(self) -> bool:
        return self._scan is not None and self._scan.active

    def begin_scan(self, label: str) -> None:
        if self._scan is None:
            raise ValueError("scan not configured")
        if self._calibration_running() or self._scan.active:
            raise RuntimeError("scan or calibration already running")
        self._scan.begin(label)

    async def scan(self, label: str) -> dict:
        self.begin_scan(label)
        fut = asyncio.get_running_loop().create_future()
        self._scan_future = fut
        return await fut

    def _scan_cleanup(self) -> None:
        """The walk confused the door counter, and the door / zone logic saw nothing for minutes: start them fresh."""
        self.reset_count()
        self.door = copy.deepcopy(self._door0)
        self.classifier.confirmed = self.classifier._cand = self.classifier._cand_since = None

    def stop_scan(self) -> None:
        if self._scan is not None:
            was_running = self._scan.active
            self._scan.stop()
            if was_running:
                self._scan_cleanup()
        fut, self._scan_future = self._scan_future, None
        if fut is not None and not fut.done():
            fut.set_result({"kind": "scan", "stopped": True})

    def load_calibration(self, path: str | Path | None = None) -> bool:
        if path is not None:
            self.store.path = Path(path)
        ok = self.store.load()
        if ok:
            for zone, vec in self.store.zone_templates.items():
                if zone in self.classifier.templates:
                    try:
                        self.classifier.set_template(zone, vec)
                    except ValueError:
                        log.warning("ignoring saved template for %s: wrong length", zone)
        return ok

    def reset_count(self) -> None:
        now = self._now if self._now is not None else 0.0
        self._emit_zone_events(self.occupancy.reset(now))

    # ------------------------------------------------------------------ output
    def _sensing_state(self) -> str:
        if self._replay:
            return "replay"
        if self._calibration_running():
            return "calibrating"
        if not self.store.is_calibrated():
            return "uncalibrated"
        return "ok"

    def _zones_fragment(self) -> dict:
        return self.occupancy.zone_states(self._now if self._now is not None else 0.0)

    def state_fragment(self) -> dict:
        online_s = float(self.cfg["node_online_s"])
        links = {}
        for link in self.links:
            z = self._z.get(link)
            rssi = self._stats.get(link, {}).get("rssi")
            links[link] = {
                "z": round(float(z), 2) if z is not None else 0.0,
                "active": bool(self._active.get(link, False)),
                "rate_hz": round(float(self._stats.get(link, {}).get("rate_hz") or 0.0), 1),
                "rssi": int(round(rssi)) if rssi is not None else None,
            }
        nodes = {}
        for n, info in self._nodes.items():
            last = info["last_seen"]
            online = last is not None and self._now is not None and self._now - last <= online_s
            kind = self.node_kind.get(n, "esp32")
            nodes[str(n)] = {
                "online": bool(online),
                # ext nodes publish no last_seen: the tamper rule's silent check (last_seen based) is for ESP32s
                # only; a phone or laptop that pauses its traffic is not a blinded sensor (A1.14).
                "last_seen": last if kind == "esp32" else None,
                "chip": info["chip"] if kind == "esp32" else None,
                "fw": info["fw"] if kind == "esp32" else None,
                "rx_rate": round(float(self._rx_rate.get(n, 0.0)), 1), "port": info["port"],
                "channel": info["channel"] if kind == "esp32" else None,
                "kind": kind,
            }
        calibration = {
            "empty_at": self.store.empty_at,
            "inactive_links": list(self.store.inactive_links),
            "zones": [z for z in self.zone_ids if z in self.store.zone_templates],
            "baseline": {link: {"rate_hz": bl.rate_hz, "rssi": bl.rssi} for link, bl in self.store.baselines.items()},
            "templates": {z: list(v) for z, v in self.store.zone_templates.items()},
        }
        frag = {
            "sensing": self._sensing_state(),
            "occupancy": int(self.occupancy.count),
            "zones": self._zones_fragment(),
            "links": links,
            "nodes": nodes,
            "calibration": calibration,
        }
        if self._scan is not None:
            frag["scan"] = self._scan.fragment()
        if self.ml is not None:
            frag["ml"] = self.ml.fragment(int(self.occupancy.count))
        return frag

    @property
    def confirmed_zone(self) -> str | None:
        """Zone the classifier confirmed at the last tick (None when none / uncalibrated); read-only (A7.2)."""
        return self._confirmed_zone

    def debug_amplitudes(self, link: str) -> list[float] | None:
        amps = self.tracker.last_amps(link)
        return None if amps is None else [float(x) for x in np.asarray(amps)]
