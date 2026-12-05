"""Offline evaluation of the ML9 intruder score (#383) on labelled recordings.

Usage (repo root):
    python tools/ml/eval_intruder.py --empty recordings/<empty>.jsonl \\
        --session <raw.jsonl> <labels.jsonl> [--session ...] \\
        [--config config/room.yaml] [--anomaly-model data/ml/anomaly_model.npz] \\
        [--out data/ml/intruder_eval.json]

Each session is replayed through the real ``SensingEngine`` (pure replay, recorded ``t`` as time, like
``tools/eval/evaluate.py``), calibrated on ``--empty``. Every ``badge`` label (key b) becomes an emulated
swipe of an authorised demo card through ``bvl.badge_emu`` (same parser, hashing and ``badges.yaml``
lookup as the tap page). The sensing events and the swipes feed the same ``IntruderMonitor`` the backend
runs in shadow mode; with ``--anomaly-model`` the ML8 score is computed live from the CSI as well.

Positives:
- **intruder entry**: an ``in`` label with no ``badge`` label in the ``--badge-before-s`` (5 s) before it;
- **tailgate**: a ``tailgate`` label.
A positive is detected when the level reaches ``high`` within ``[t - pre_s, t + --detect-s]``; latency is
measured from the label. False alarms = rises to ``high`` in **normal** sessions (no positive), per hour.

Simulated sessions (port ``SIM``/``SYNTH``) are a code-path check, never a result: the report says so.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from bvl import badge_emu  # noqa: E402
from bvl.core.events import complete_incoming  # noqa: E402
from bvl.sensing.ml.intruder import IntruderMonitor, merge_config  # noqa: E402
from tools.eval.evaluate import calibrate_offline, load_config  # noqa: E402
from tools.ml.build_dataset import load_jsonl, load_raw  # noqa: E402

PRE_S = 2.0
SIM_PORTS = ("SIM", "SYNTH")


# ---------------------------------------------------------------------- labels
def positives(labels: list[dict], badge_before_s: float = 5.0) -> list[tuple[str, float]]:
    """``[(kind, t), ...]``: ``intruder`` for an ``in`` without a ``badge`` just before it, ``tailgate``."""
    labs = sorted(labels, key=lambda x: float(x["t"]))
    badges = [float(x["t"]) for x in labs if x.get("label") == "badge"]
    out = []
    for item in labs:
        lab, t = item.get("label"), float(item["t"])
        if lab == "in" and not any(t - badge_before_s <= b <= t for b in badges):
            out.append(("intruder", t))
        elif lab == "tailgate":
            out.append(("tailgate", t))
    return out


def has_people(labels: list[dict]) -> bool:
    people = {"in", "door", "desk", "workbench", "rack", "count1", "count2plus", "tailgate"}
    return any(x.get("label") in people for x in labels)


def is_simulated(raw_path) -> bool:
    with Path(raw_path).open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                return json.loads(line).get("port") in SIM_PORTS
    return False


def _ensure_salt() -> None:
    """The emulated swipe hashes the UID; offline, without a .env, a throwaway salt is fine (nothing is stored)."""
    from bvl import privacy

    try:
        privacy.get_salt()
    except RuntimeError:
        os.environ["BVL_SALT"] = "ml9-offline-eval"


def authorised_uid() -> str:
    for c in badge_emu.demo_cards():
        if c["authorized"]:
            return c["uid"]
    raise RuntimeError("config/badges.yaml has no authorised card")


# ---------------------------------------------------------------------- replay
class _Probe:
    """Sensing engine + emulated badge + intruder monitor, driven by ``bvl.sensing.synth.drive``."""

    def __init__(self, cfg: dict, calibration_path: Path, monitor: IntruderMonitor, badge_times: list[float],
                 anomaly=None):
        from bvl.sensing import SensingEngine

        self.now = 0.0
        self.monitor = monitor
        self.anomaly = anomaly
        self.engine = SensingEngine(cfg, self._emit, calibration_path=calibration_path)
        self._badges = sorted(badge_times)
        self._uid = authorised_uid()
        if self._badges:
            _ensure_salt()
        self.timeline: list[dict] = []
        self.events: list[dict] = []

    def _emit(self, raw: dict) -> dict:
        ev = complete_incoming(raw, clock=lambda: self.now)
        self.events.append(ev)
        self.monitor.on_event(ev)
        return ev

    def on_record(self, rec, ts: float) -> None:
        self.now = ts
        self.engine.on_record(rec, ts)
        if self.anomaly is not None:
            self.anomaly.add(rec, ts)

    def tick(self, now: float) -> None:
        self.now = now
        while self._badges and self._badges[0] <= now:
            self._badges.pop(0)
            badge_emu.tap_uid(self._uid, self._emit, ts_us=int(now * 1e6))
        self.engine.tick(now)
        frag = self.engine.state_fragment()
        p = self.anomaly.p(now) if self.anomaly is not None else None
        alarm = self.anomaly.alarm(now) if self.anomaly is not None else None
        res, _ = self.monitor.tick(now, frag.get("occupancy", 0), frag.get("zones") or {}, ml=frag.get("ml"),
                                   anomaly_p=p, anomaly_alarm=alarm)
        self.timeline.append({"t": now, "score": res["score"], "level": res["level"],
                              "evidence": res["evidence"], "reasons": [r["case"] for r in res["reasons"]]})


def replay_session(raw_path, labels, cfg: dict, calibration: Path, icfg: dict, *, anomaly_model=None) -> dict:
    """Replay one session; returns its timeline and events. ``calibration`` is copied, never changed."""
    import shutil

    from bvl.sensing.synth import drive

    labs = load_jsonl(labels) if isinstance(labels, (str, Path)) else list(labels)
    feed = None
    if anomaly_model is not None:
        from bvl.core.intruder_live import AnomalyFeed

        feed = AnomalyFeed(anomaly_model, list(cfg.get("links") or []))
    with tempfile.TemporaryDirectory(prefix="bvl-ml9-") as tmp:
        cal = Path(tmp) / "calibration.json"
        shutil.copy(calibration, cal)
        probe = _Probe(cfg, cal, IntruderMonitor(icfg), [float(x["t"]) for x in labs if x.get("label") == "badge"],
                       anomaly=feed)
        drive(probe, load_raw(raw_path))
    return {"timeline": probe.timeline, "events": probe.events, "labels": labs}


# ---------------------------------------------------------------------- scoring
def rises(timeline: list[dict]) -> list[float]:
    """Times at which the level enters ``high``."""
    out, prev = [], "low"
    for row in timeline:
        if row["level"] == "high" and prev != "high":
            out.append(row["t"])
        prev = row["level"]
    return out


def score_session(name: str, timeline: list[dict], labels: list[dict], *, badge_before_s: float = 5.0,
                  detect_s: float = 15.0) -> dict:
    pos = positives(labels, badge_before_s)
    hits = []
    for kind, t in pos:
        first = next((r["t"] for r in timeline if t - PRE_S <= r["t"] <= t + detect_s and r["level"] == "high"),
                     None)
        reasons = next((r["reasons"] for r in timeline if r["t"] == first), []) if first is not None else []
        hits.append({"kind": kind, "t": t, "detected": first is not None,
                     "latency_s": None if first is None else round(first - t, 2), "reasons": reasons})
    up = rises(timeline)
    windows = [(t - PRE_S, t + detect_s) for _, t in pos]
    stray = [t for t in up if not any(a <= t <= b for a, b in windows)]
    duration = (timeline[-1]["t"] - timeline[0]["t"]) if len(timeline) > 1 else 0.0
    high_s = sum(0.1 for r in timeline if r["level"] == "high")
    return {"name": name, "normal": not pos, "duration_s": round(duration, 1), "positives": hits,
            "rises_to_high": len(up), "false_alarms": len(stray), "high_fraction": round(high_s / duration, 4)
            if duration else 0.0, "max_score": max((r["score"] for r in timeline), default=0.0),
            "badge_labels": sum(1 for x in labels if x.get("label") == "badge"),
            "people_without_badges": not pos and has_people(labels)
            and not any(x.get("label") == "badge" for x in labels)}


def summarise(sessions: list[dict]) -> dict:
    out = {}
    for kind in ("intruder", "tailgate"):
        hs = [h for s in sessions for h in s["positives"] if h["kind"] == kind]
        lat = sorted(h["latency_s"] for h in hs if h["detected"])
        out[kind] = {"n": len(hs), "detected": len(lat), "recall": round(len(lat) / len(hs), 3) if hs else None,
                     "median_latency_s": lat[len(lat) // 2] if lat else None}
    normal = [s for s in sessions if s["normal"]]
    hours = sum(s["duration_s"] for s in normal) / 3600.0
    fa = sum(s["false_alarms"] for s in normal)
    out["normal"] = {"sessions": len(normal), "hours": round(hours, 3), "false_alarms": fa,
                     "false_alarms_per_hour": round(fa / hours, 2) if hours > 0 else None}
    out["stray_rises_in_attack_sessions"] = sum(s["false_alarms"] for s in sessions if not s["normal"])
    return out


def table(sessions: list[dict], summary: dict, simulated: bool) -> str:
    lines = []
    if simulated:
        lines.append("SIMULATED sessions: code-path check only, NOT a result.")
    lines.append(f"{'session':<34} {'kind':<7} {'dur_s':>7} {'pos':>4} {'det':>4} {'FA':>3} {'max':>5}  note")
    for s in sessions:
        det = sum(h["detected"] for h in s["positives"])
        note = "people but no badge labels (all unbadged)" if s["people_without_badges"] else ""
        lines.append(f"{s['name'][:34]:<34} {'normal' if s['normal'] else 'attack':<7} {s['duration_s']:>7.1f} "
                     f"{len(s['positives']):>4} {det:>4} {s['false_alarms']:>3} {s['max_score']:>5.2f}  {note}")
    for kind in ("intruder", "tailgate"):
        k = summary[kind]
        lines.append(f"{kind}: {k['detected']}/{k['n']} detected, recall {k['recall']}, "
                     f"median latency {k['median_latency_s']} s")
    n = summary["normal"]
    lines.append(f"normal: {n['false_alarms']} false alarms in {n['hours']} h -> {n['false_alarms_per_hour']} per hour "
                 f"({n['sessions']} sessions); stray rises in attack sessions: "
                 f"{summary['stray_rises_in_attack_sessions']}")
    return "\n".join(lines)


def evaluate(empty, sessions: list[tuple[str, str]], *, config=ROOT / "config" / "room.yaml", anomaly_model=None,
             badge_before_s: float = 5.0, detect_s: float = 15.0, keep_timeline: bool = False) -> dict:
    cfg = load_config(config)
    icfg = merge_config(cfg.get("ml_intruder"))
    model = None
    if anomaly_model:
        from bvl.sensing.ml.anomaly import AnomalyModel
        from bvl.sensing.ml.features import feature_names

        model = AnomalyModel.load(anomaly_model, feature_names(list(cfg.get("links") or [])))
        if model is None:
            raise SystemExit(f"anomaly model {anomaly_model} could not be loaded")
    out = []
    with tempfile.TemporaryDirectory(prefix="bvl-ml9-cal-") as tmp:
        cal = calibrate_offline(empty, cfg, Path(tmp) / "calibration.json")
        for raw, labels in sessions:
            rep = replay_session(raw, labels, cfg, cal, icfg, anomaly_model=model)
            s = score_session(Path(raw).name, rep["timeline"], rep["labels"], badge_before_s=badge_before_s,
                              detect_s=detect_s)
            if keep_timeline:
                s["timeline"], s["labels"] = rep["timeline"], rep["labels"]
            out.append(s)
    simulated = any(is_simulated(raw) for raw, _ in sessions) or is_simulated(empty)
    return {"simulated": simulated, "config": {k: icfg[k] for k in ("weights", "levels", "decay_half_life_s",
                                                                    "rise_tau_s", "badge_window_s")},
            "anomaly_model": str(anomaly_model) if anomaly_model else None,
            "sessions": out, "summary": summarise(out)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate the ML9 intruder score on labelled recordings")
    ap.add_argument("--empty", required=True, help="raw recording of the empty room (calibration)")
    ap.add_argument("--session", nargs=2, action="append", required=True, metavar=("RAW", "LABELS"))
    ap.add_argument("--config", default=str(ROOT / "config" / "room.yaml"))
    ap.add_argument("--anomaly-model", default=None, help="ML8 model (.npz); omit for no anomaly term")
    ap.add_argument("--badge-before-s", type=float, default=5.0)
    ap.add_argument("--detect-s", type=float, default=15.0)
    ap.add_argument("--out", default=str(ROOT / "data" / "ml" / "intruder_eval.json"))
    args = ap.parse_args(argv)
    res = evaluate(args.empty, [tuple(s) for s in args.session], config=args.config,
                   anomaly_model=args.anomaly_model, badge_before_s=args.badge_before_s, detect_s=args.detect_s)
    print(table(res["sessions"], res["summary"], res["simulated"]))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
