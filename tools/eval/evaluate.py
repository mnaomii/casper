"""Offline accuracy evaluation of labelled recordings through the real SensingEngine (card A7.2).

Usage (repo root):
    python tools/eval/evaluate.py --empty recordings/<empty>.jsonl \\
        --session <raw.jsonl> <labels.jsonl> [--session ...] \\
        [--config config/room.yaml] [--out docs/eval-results.md] [--png docs/eval-chart.png] [--settle-s 1.5]

Pure replay: the recorded ``t`` is used both as ``recv_ts`` and as tick time (no sleeping).
Synthetic 100 % is a code-path check, not a result.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import shutil
import statistics
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

ZONES = ["door", "desk", "workbench", "rack"]
ZONE_LABELS = ZONES + ["empty"]
PRED_COLS = ZONES + ["none"]
POINT_LABELS = ("in", "out")
DOOR_BEFORE_S = 1.0
DOOR_AFTER_S = 6.0
EMPTY_CAL_S = 30


# ---------------------------------------------------------------------- io
def load_jsonl(path) -> list[dict]:
    out = []
    with Path(path).open(encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.strip()
            if raw:
                out.append(json.loads(raw))
    return out


def load_raw(path) -> list[tuple[float, str]]:
    lines = [(float(o["t"]), str(o["line"])) for o in load_jsonl(path) if "t" in o and "line" in o]
    lines.sort(key=lambda item: item[0])
    return lines


def load_config(config) -> dict:
    if isinstance(config, dict):
        return config
    import yaml

    with Path(config).open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


# ---------------------------------------------------------------------- engine
class _Probe:
    """Wraps the engine for ``drive``: stamps events with the tick time and records the confirmed zone."""

    def __init__(self, config: dict, calibration_path: Path):
        from bvl.sensing import SensingEngine

        self.now: float | None = None
        self.events: list[tuple[float, dict]] = []
        self.ticks: list[tuple[float, str | None]] = []
        self.engine = SensingEngine(config, self._emit, calibration_path=calibration_path)

    def _emit(self, ev: dict) -> None:
        self.events.append((self.now, dict(ev)))

    def tick(self, now: float) -> None:
        self.now = now
        self.engine.tick(now)
        self.ticks.append((now, self.engine.confirmed_zone))

    def on_record(self, rec, ts: float) -> None:
        self.engine.on_record(rec, ts)


def calibrate_offline(empty_path, config, calibration_path, seconds: int = EMPTY_CAL_S) -> Path:
    """Play an empty-room recording through a fresh engine with ``begin_calibrate_empty`` and save the file."""
    from bvl.sensing.synth import drive

    calibration_path = Path(calibration_path)
    probe = _Probe(load_config(config), calibration_path)
    probe.engine.begin_calibrate_empty(seconds)
    drive(probe, load_raw(empty_path))
    if not any(ev.get("type") == "sensing.calibrated" for _, ev in probe.events):
        raise RuntimeError(f"empty-room calibration did not finish on {empty_path} "
                           f"(needs at least {seconds} s of data)")
    return calibration_path


def run_offline(raw_path, config, calibration_path=None, empty_path=None):
    """Return ``(events_with_time, ticks)`` for one session recording.

    The engine works on a calibration file in a temp dir: a copy of ``calibration_path``
    and/or the result of calibrating on ``empty_path``.
    """
    from bvl.sensing.synth import drive

    cfg = load_config(config)
    with tempfile.TemporaryDirectory(prefix="bvl-eval-") as tmp:
        cal = Path(tmp) / "calibration.json"
        if calibration_path is not None:
            shutil.copy(calibration_path, cal)
        if empty_path is not None:
            calibrate_offline(empty_path, cfg, cal)
        probe = _Probe(cfg, cal)
        drive(probe, load_raw(raw_path))
        return probe.events, probe.ticks


# ---------------------------------------------------------------------- metrics
def _zone_segments(labels: list[dict], end_t: float) -> list[tuple[float, float, str]]:
    zl = sorted((float(x["t"]), x["label"]) for x in labels if x.get("label") in ZONE_LABELS)
    segs = []
    for i, (t, lab) in enumerate(zl):
        t_next = zl[i + 1][0] if i + 1 < len(zl) else end_t
        if t_next > t:
            segs.append((t, t_next, lab))
    return segs


def _ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def evaluate_session(engine_events: list[tuple[float, dict]], labels: list[dict],
                     ticks: list[tuple[float, str | None]], settle_s: float) -> dict:
    end_t = max([t for t, _ in ticks] + [float(x["t"]) for x in labels] + [0.0])
    failures: list[str] = []

    # zone accuracy
    segments = []
    confusion = {row: {col: 0 for col in PRED_COLS} for row in ZONE_LABELS}
    zone_latency: list[float] = []
    enters = [(t, ev.get("zone")) for t, ev in engine_events if ev.get("type") == "zone.enter"]
    for start, end, lab in _zone_segments(labels, end_t):
        votes = Counter(z for t, z in ticks if start + settle_s <= t < end and z is not None)
        pred = votes.most_common(1)[0][0] if votes else "none"
        correct = pred == lab or (lab == "empty" and pred == "none")
        confusion[lab][pred if pred in PRED_COLS else "none"] += 1
        latency = None
        if lab in ZONES:
            first = next((t for t, z in enters if z == lab and start <= t < end), None)
            if first is not None:
                latency = first - start
                zone_latency.append(latency)
        segments.append({"start": start, "end": end, "label": lab, "pred": pred, "correct": correct,
                         "latency": latency})
        if not correct:
            failures.append(f"zone segment {start:.1f}-{end:.1f} s labelled `{lab}`, predicted `{pred}`")
    n_ok = sum(s["correct"] for s in segments)

    # door crossings
    crosses = sorted((t, (ev.get("data") or {}).get("direction")) for t, ev in engine_events
                     if ev.get("type") == "door.cross")
    used = [False] * len(crosses)
    door = {d: {"tp": 0, "fn": 0, "fp": 0} for d in POINT_LABELS}
    door_latency: list[float] = []
    for lt, lab in sorted((float(x["t"]), x["label"]) for x in labels if x.get("label") in POINT_LABELS):
        match = next((i for i, (ct, d) in enumerate(crosses)
                      if not used[i] and d == lab and lt - DOOR_BEFORE_S <= ct <= lt + DOOR_AFTER_S), None)
        if match is None:
            door[lab]["fn"] += 1
            failures.append(f"door `{lab}` labelled at {lt:.1f} s: no matching door.cross")
        else:
            used[match] = True
            door[lab]["tp"] += 1
            door_latency.append(crosses[match][0] - lt)
    for i, (ct, d) in enumerate(crosses):
        if not used[i]:
            if d in door:
                door[d]["fp"] += 1
            failures.append(f"door.cross `{d}` at {ct:.1f} s has no label (false positive)")
    for d in door.values():
        d["precision"] = _ratio(d["tp"], d["tp"] + d["fp"])
        d["recall"] = _ratio(d["tp"], d["tp"] + d["fn"])

    return {
        "segments": segments, "zone_correct": n_ok, "zone_total": len(segments),
        "zone_accuracy": _ratio(n_ok, len(segments)), "confusion": confusion,
        "door": door, "latency": {"zone": zone_latency, "door": door_latency}, "failures": failures,
    }


def merge_results(results: list[dict]) -> dict:
    """Sum several ``evaluate_session`` results."""
    confusion = {row: {col: 0 for col in PRED_COLS} for row in ZONE_LABELS}
    door = {d: {"tp": 0, "fn": 0, "fp": 0} for d in POINT_LABELS}
    out = {"segments": [], "zone_correct": 0, "zone_total": 0, "confusion": confusion, "door": door,
           "latency": {"zone": [], "door": []}, "failures": []}
    for r in results:
        out["segments"] += r["segments"]
        out["zone_correct"] += r["zone_correct"]
        out["zone_total"] += r["zone_total"]
        out["failures"] += r["failures"]
        for k in ("zone", "door"):
            out["latency"][k] += r["latency"][k]
        for row in ZONE_LABELS:
            for col in PRED_COLS:
                confusion[row][col] += r["confusion"][row][col]
        for d in POINT_LABELS:
            for k in ("tp", "fn", "fp"):
                door[d][k] += r["door"][d][k]
    for d in door.values():
        d["precision"] = _ratio(d["tp"], d["tp"] + d["fp"])
        d["recall"] = _ratio(d["tp"], d["tp"] + d["fn"])
    out["zone_accuracy"] = _ratio(out["zone_correct"], out["zone_total"])
    return out


# ---------------------------------------------------------------------- report
def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.0f} %"


def _lat(values: list[float]) -> str:
    if not values:
        return "n/a"
    return f"median {statistics.median(values):.2f} s, max {max(values):.2f} s (n={len(values)})"


def per_zone_accuracy(result: dict) -> dict[str, float | None]:
    acc = {}
    for lab in ZONE_LABELS:
        segs = [s for s in result["segments"] if s["label"] == lab]
        acc[lab] = _ratio(sum(s["correct"] for s in segs), len(segs))
    return acc


def _door_table(title: str, res: dict | None) -> list[str]:
    lines = [f"### {title}", ""]
    if res is None:
        return lines + ["No sessions.", ""]
    lines += ["| Direction | TP | FN | FP | Precision | Recall |", "|---|---|---|---|---|---|"]
    for d in POINT_LABELS:
        r = res["door"][d]
        lines.append(f"| {d} | {r['tp']} | {r['fn']} | {r['fp']} | {_pct(r['precision'])} | {_pct(r['recall'])} |")
    return lines + [""]


def write_report(sessions: list[tuple[str, dict]], out_path, png_path=None, date: str | None = None) -> Path:
    total = merge_results([r for _, r in sessions])
    single = [r for name, r in sessions if "pair" not in name]
    paired = [r for name, r in sessions if "pair" in name]
    acc = per_zone_accuracy(total)
    date = date or _dt.date.today().isoformat()

    md = ["# Evaluation results","", f"Date: {date}. Sessions: {', '.join(n for n, _ in sessions) or 'none'}.", "",
          "## Zone accuracy", "",
          f"Overall: {_pct(total['zone_accuracy'])} ({total['zone_correct']}/{total['zone_total']} segments).", "",
          "| Zone | Segments | Accuracy |", "|---|---|---|"]
    for lab in ZONE_LABELS:
        n = sum(1 for s in total["segments"] if s["label"] == lab)
        md.append(f"| {lab} | {n} | {_pct(acc[lab])} |")
    md += ["", "Confusion matrix (rows: true label, columns: predicted):", "",
           "| true \\ predicted | " + " | ".join(PRED_COLS) + " |", "|---" * (len(PRED_COLS) + 1) + "|"]
    for row in ZONE_LABELS:
        md.append(f"| {row} | " + " | ".join(str(total["confusion"][row][c]) for c in PRED_COLS) + " |")
    md += ["", "## Door crossings", ""]
    md += _door_table("Single", merge_results(single) if single else None)
    md += _door_table("Paired", merge_results(paired) if paired else None)
    md += ["## Latency", "",
           f"- Zone (segment start to first `zone.enter`): {_lat(total['latency']['zone'])}",
           f"- Door (event time minus label time): {_lat(total['latency']['door'])}", "",
           "## Blinding", "", "To be filled by A7.3 (foil / unplug timings).", "",
           "## Failures", ""]
    md += [f"- {f}" for f in total["failures"]] or ["- none"]

    if png_path is not None:
        note = write_png(acc, png_path)
        md += ["", f"Chart: {note}"]

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(md) + "\n", encoding="utf-8")
    return out


def write_png(acc: dict[str, float | None], png_path) -> str:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return "skipped (matplotlib is not installed: `pip install -r tools/eval/requirements.txt`)."
    labels = list(acc)
    values = [100 * (acc[k] or 0.0) for k in labels]
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.bar(labels, values, color="#4c78a8")
    ax.set_ylim(0, 100)
    ax.set_ylabel("Accuracy (%)")
    ax.set_title("Zone accuracy per label")
    fig.tight_layout()
    Path(png_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png_path, dpi=120)
    plt.close(fig)
    return f"`{Path(png_path).name}`."


# ---------------------------------------------------------------------- cli
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate labelled recordings offline (A7.2)")
    ap.add_argument("--empty", help="empty-room recording used for the calibration (30 s)")
    ap.add_argument("--calibration", help="existing calibration.json instead of --empty")
    ap.add_argument("--session", nargs=2, action="append", metavar=("RAW", "LABELS"), required=True)
    ap.add_argument("--config", default=str(ROOT / "config" / "room.yaml"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "eval-results.md"))
    ap.add_argument("--png", default=str(ROOT / "docs" / "eval-chart.png"))
    ap.add_argument("--settle-s", type=float, default=1.5)
    args = ap.parse_args(argv)
    if not args.empty and not args.calibration:
        ap.error("give --empty (or --calibration)")

    cfg = load_config(args.config)
    with tempfile.TemporaryDirectory(prefix="bvl-eval-cal-") as tmp:
        cal = Path(tmp) / "calibration.json"
        if args.calibration:
            shutil.copy(args.calibration, cal)
        if args.empty:
            calibrate_offline(args.empty, cfg, cal)
        results = []
        for raw, labels in args.session:
            events, ticks = run_offline(raw, cfg, calibration_path=cal)
            res = evaluate_session(events, load_jsonl(labels), ticks, args.settle_s)
            results.append((Path(raw).name, res))
            print(f"{Path(raw).name}: zone {_pct(res['zone_accuracy'])}, "
                  f"door in recall {_pct(res['door']['in']['recall'])}, out recall {_pct(res['door']['out']['recall'])}")
    out = write_report(results, args.out, args.png)
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
