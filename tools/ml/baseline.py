"""Baseline for the ML models: today's rule engine scored on labelled sessions (card ML3, #369).

Usage (repo root):
    python tools/ml/baseline.py --empty recordings/<empty>.jsonl \\
        --session <raw.jsonl> <labels.jsonl> [<own empty.jsonl>] [--session ...] \\
        [--config config/room.yaml] [--out docs/eval-results.md] [--json data/ml/baseline.json] \\
        [--stride-s 0.1] [--settle-s 1.0]

Pure replay like ``tools/eval/evaluate.py`` (A7.2): the empty recording calibrates a fresh ``SensingEngine``,
then every session is played through it with ``bvl.sensing.synth.drive`` (recorded ``t`` = tick time).
A session given with its own empty recording (as in ML2, e.g. the simulator's ``sim-NNN.empty.jsonl``) is
calibrated on that one instead.
Rows and labels are exactly the ones of ML2 (``tools/ml/build_dataset.py``): one row every ``--stride-s``
from 1 s after the first line, labels from ``label_states`` / ``label_at`` (settling windows and foil dropped).
At each row the rule prediction is the engine state at the latest 100 ms tick:

- presence: any zone ``occupied`` or ``presumed``, or ``occupancy > 0``;
- zone (rows with exactly one person in a known zone): the confirmed zone, ``none`` when there is none;
- count 0 / 1 / 2+: ``occupancy`` (door crossings) clipped to 2.

Per decision: accuracy, macro-F1 (mean over the true classes present of the per-class F1) and the
confusion matrix, overall and per session. Writes ``--json`` (read by ML4 / ML5) and replaces the
``## ML baseline`` section of ``--out``. Synthetic or simulated input is a code-path check, not a result.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from tools.eval.evaluate import _Probe, calibrate_offline, load_config  # noqa: E402
from tools.ml.build_dataset import EMPTY_WARMUP_S, ZONES, label_at, label_states, load_jsonl, load_raw  # noqa: E402

SECTION = "## ML baseline"
TITLE = "# Evaluation results"
TICK_EPS = 1e-6
DECISIONS = {
    "presence": {"labels": ["empty", "occupied"]},
    "zone": {"labels": list(ZONES), "pred_labels": list(ZONES) + ["none"]},
    "count": {"labels": ["0", "1", "2+"]},
}
NONE_ZONE = len(ZONES)


# ---------------------------------------------------------------------- rules
def rule_predictions(fragment: dict, confirmed_zone: str | None) -> tuple[int, int, int]:
    """``(presence, zone, count)`` the rules say for one engine state.

    ``zone`` is an index into ``ZONES``, or ``len(ZONES)`` (= ``none``) without a confirmed zone.
    """
    occupancy = int(fragment.get("occupancy") or 0)
    zones = fragment.get("zones") or {}
    presence = int(occupancy > 0 or any(z.get("occupied") or z.get("presumed") for z in zones.values()))
    zone = ZONES.index(confirmed_zone) if confirmed_zone in ZONES else NONE_ZONE
    return presence, zone, min(max(occupancy, 0), 2)


class _StateProbe(_Probe):
    """The A7.2 probe, plus the rule prediction recorded at every tick."""

    def __init__(self, config: dict, calibration_path: Path):
        super().__init__(config, calibration_path)
        self.states: list[tuple[float, int, int, int]] = []

    def tick(self, now: float) -> None:
        super().tick(now)
        self.states.append((now, *rule_predictions(self.engine.state_fragment(), self.engine.confirmed_zone)))


def row_times(timed_lines: list[tuple[float, str]], stride_s: float) -> list[float]:
    """Row times of ``build_dataset.feature_rows`` (same start, same float accumulation)."""
    if not timed_lines:
        return []
    t_last = timed_lines[-1][0]
    tick = timed_lines[0][0] + EMPTY_WARMUP_S
    out = []
    while tick <= t_last + 1e-9:
        out.append(tick)
        tick += stride_s
    return out


def replay_states(raw_path, config: dict, calibration_path) -> list[tuple[float, int, int, int]]:
    """Play one recording through a fresh engine; ``[(tick_t, presence, zone, count), ...]``."""
    from bvl.sensing.synth import drive

    with tempfile.TemporaryDirectory(prefix="bvl-ml3-") as tmp:
        cal = Path(tmp) / "calibration.json"
        shutil.copy(calibration_path, cal)
        probe = _StateProbe(config, cal)
        drive(probe, load_raw(raw_path))
        return probe.states


def session_rows(states: list[tuple[float, int, int, int]], labels: list[dict], times: list[float],
                 settle_s: float) -> dict[str, np.ndarray]:
    """Labelled rows of one session: ``true_*`` from the labels, ``pred_*`` from the rule state at each row."""
    lab_states = label_states(labels)
    tick_t = np.array([s[0] for s in states], dtype=np.float64)
    cols: dict[str, list[int]] = {k: [] for k in ("true_presence", "pred_presence", "true_zone", "pred_zone",
                                                  "true_count", "pred_count")}
    for t in times:
        lab = label_at(lab_states, float(t), settle_s)
        if lab is None:
            continue
        i = int(np.searchsorted(tick_t, t + TICK_EPS, side="right")) - 1
        if i < 0:
            continue
        _, presence, zone, count = states[i]
        cols["true_presence"].append(lab["presence"])
        cols["pred_presence"].append(presence)
        cols["true_zone"].append(lab["zone"])
        cols["pred_zone"].append(zone)
        cols["true_count"].append(lab["count"])
        cols["pred_count"].append(count)
    return {k: np.array(v, dtype=np.int64) for k, v in cols.items()}


# ---------------------------------------------------------------------- metrics
def accuracy(y_true, y_pred) -> float | None:
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    return float(np.mean(y_true == y_pred)) if y_true.size else None


def macro_f1(y_true, y_pred) -> float | None:
    """Mean over the true classes present of the per-class F1; None without rows."""
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    if y_true.size == 0:
        return None
    f1s = []
    for c in np.unique(y_true):
        tp = int(np.sum((y_true == c) & (y_pred == c)))
        fp = int(np.sum((y_true != c) & (y_pred == c)))
        fn = int(np.sum((y_true == c) & (y_pred != c)))
        f1s.append(2 * tp / (2 * tp + fp + fn))
    return float(np.mean(f1s))


def confusion(y_true, y_pred, n_true: int, n_pred: int) -> list[list[int]]:
    cm = np.zeros((n_true, n_pred), dtype=np.int64)
    if len(y_true):
        np.add.at(cm, (np.asarray(y_true), np.asarray(y_pred)), 1)
    return cm.tolist()


def _round(x: float | None) -> float | None:
    return None if x is None else round(x, 4)


def score(sessions: list[tuple[str, dict[str, np.ndarray]]]) -> dict:
    """Per decision: overall n / accuracy / macro-F1 / confusion and the same per session."""
    out = {}
    for dec, spec in DECISIONS.items():
        labels = spec["labels"]
        pred_labels = spec.get("pred_labels", labels)
        yt_all, yp_all, per_session = [], [], {}
        for name, rows in sessions:
            yt, yp = rows[f"true_{dec}"], rows[f"pred_{dec}"]
            if dec == "zone":
                keep = yt >= 0
                yt, yp = yt[keep], yp[keep]
            yt_all.append(yt)
            yp_all.append(yp)
            per_session[name] = {"n": int(yt.size), "accuracy": _round(accuracy(yt, yp)),
                                 "macro_f1": _round(macro_f1(yt, yp))}
        yt = np.concatenate(yt_all) if yt_all else np.zeros(0, dtype=np.int64)
        yp = np.concatenate(yp_all) if yp_all else np.zeros(0, dtype=np.int64)
        res = {"labels": list(labels)}
        if "pred_labels" in spec:
            res["pred_labels"] = list(pred_labels)
        res.update({"n": int(yt.size), "accuracy": _round(accuracy(yt, yp)), "macro_f1": _round(macro_f1(yt, yp)),
                    "confusion": confusion(yt, yp, len(labels), len(pred_labels)), "per_session": per_session})
        out[dec] = res
    return out


def _unique_names(paths: list[str]) -> list[str]:
    names, seen = [], {}
    for p in paths:
        name = Path(p).name
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    return names


def run(empty_path, sessions: list[tuple[str, ...]], config, *, stride_s: float = 0.1, settle_s: float = 1.0,
        date: str | None = None) -> dict:
    """Replay and score every ``(raw, labels)`` or ``(raw, labels, own_empty)`` session; the baseline.json dict.

    The engine is calibrated on the session's own empty recording if given, else on ``empty_path``.
    """
    cfg = load_config(config)
    names = _unique_names([item[0] for item in sessions])
    scored = []
    with tempfile.TemporaryDirectory(prefix="bvl-ml3-cal-") as tmp:
        cals: dict[str, Path] = {}

        def calibration_for(path: str) -> Path:
            if path not in cals:
                cals[path] = calibrate_offline(path, cfg, Path(tmp) / f"calibration-{len(cals)}.json")
            return cals[path]

        for name, item in zip(names, sessions):
            raw, labels = item[0], item[1]
            own_empty = item[2] if len(item) > 2 and item[2] else None
            if own_empty is None and not empty_path:
                raise ValueError(f"no empty recording for {raw}: give --empty or a per-session empty")
            states = replay_states(raw, cfg, calibration_for(str(own_empty or empty_path)))
            rows = session_rows(states, load_jsonl(labels), row_times(load_raw(raw), stride_s), settle_s)
            scored.append((name, rows))
    return {"date": date or _dt.date.today().isoformat(), "stride_s": stride_s, "settle_s": settle_s,
            "sessions": names, **score(scored)}


# ---------------------------------------------------------------------- report
def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.1f} %"


def _f1(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def section_markdown(result: dict, empty_name: str | None = None) -> str:
    md = [SECTION, "",
          f"Date: {result['date']}. Empty recording(s): `{empty_name or 'n/a'}`. "
          f"Sessions: {', '.join(f'`{s}`' for s in result['sessions']) or 'none'}.",
          f"Rows: one every {result['stride_s']} s, {result['settle_s']} s settling after each label change "
          "(same rows as ML2 `tools/ml/build_dataset.py`). Rules: presence = any zone occupied or presumed, "
          "or occupancy > 0; zone = confirmed zone, only on rows with one person in a known zone "
          "(no confirmed zone = `none`, counted wrong); count = occupancy clipped to 2.",
          "Generated by `tools/ml/baseline.py`; machine-readable copy in `data/ml/baseline.json`.", ""]
    for dec in DECISIONS:
        res = result[dec]
        md += [f"### {dec.capitalize()}", "",
               "| Session | n | Accuracy | Macro-F1 |", "|---|---|---|---|",
               f"| **all** | {res['n']} | {_pct(res['accuracy'])} | {_f1(res['macro_f1'])} |"]
        for name, s in res["per_session"].items():
            md.append(f"| `{name}` | {s['n']} | {_pct(s['accuracy'])} | {_f1(s['macro_f1'])} |")
        cols = res.get("pred_labels", res["labels"])
        md += ["", "Confusion matrix, all sessions (rows: true, columns: predicted):", "",
               "| true \\ predicted | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
        for lab, row in zip(res["labels"], res["confusion"]):
            md.append(f"| {lab} | " + " | ".join(str(v) for v in row) + " |")
        md.append("")
    return "\n".join(md).rstrip() + "\n"


def replace_section(text: str, section: str) -> str:
    """Put ``section`` (starting with ``## ML baseline``) in place of the existing one, or append it."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == SECTION), None)
    if start is None:
        body = text.rstrip("\n")
        return (body + "\n\n" if body else "") + section
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    before = "\n".join(lines[:start]).rstrip("\n")
    after = "\n".join(lines[end:]).strip("\n")
    out = (before + "\n\n" if before else "") + section
    return out + ("\n" + after + "\n" if after else "")


def write_section(out_path, section: str) -> Path:
    out = Path(out_path)
    text = out.read_text(encoding="utf-8") if out.exists() else TITLE + "\n"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(replace_section(text, section), encoding="utf-8")
    return out


# ---------------------------------------------------------------------- cli
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Score today's rule engine on labelled sessions (ML3 baseline)")
    ap.add_argument("--empty", help="raw recording of the empty room (calibration, >= 30 s)")
    ap.add_argument("--session", nargs="+", action="append", required=True, metavar="RAW LABELS [EMPTY]",
                    help="a recording and its labels, optionally its own empty recording (as in ML2)")
    ap.add_argument("--config", default=str(ROOT / "config" / "room.yaml"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "eval-results.md"))
    ap.add_argument("--json", default=str(ROOT / "data" / "ml" / "baseline.json"))
    ap.add_argument("--stride-s", type=float, default=0.1)
    ap.add_argument("--settle-s", type=float, default=1.0)
    args = ap.parse_args(argv)
    for s in args.session:
        if len(s) not in (2, 3):
            ap.error(f"--session takes RAW LABELS [EMPTY], got {len(s)} values")
    if not args.empty and any(len(s) < 3 for s in args.session):
        ap.error("give --empty, or an own empty recording for every --session")

    result = run(args.empty, [tuple(s) for s in args.session], args.config,
                 stride_s=args.stride_s, settle_s=args.settle_s)
    js = Path(args.json)
    js.parent.mkdir(parents=True, exist_ok=True)
    js.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    empties = sorted({Path(e).name for e in [args.empty] + [s[2] for s in args.session if len(s) > 2] if e})
    out = write_section(args.out, section_markdown(result, "`, `".join(empties)))
    for dec in DECISIONS:
        r = result[dec]
        print(f"{dec}: n={r['n']} accuracy {_pct(r['accuracy'])} macro-F1 {_f1(r['macro_f1'])}")
    print(f"wrote {js} and the '{SECTION}' section of {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
