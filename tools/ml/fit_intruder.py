"""Fit the ML9 intruder-score weights (#383) from labelled recordings. Optional: the defaults work alone.

Usage (repo root):
    python tools/ml/fit_intruder.py --empty recordings/<empty>.jsonl \\
        --session <raw.jsonl> <labels.jsonl> [--session ...] \\
        [--anomaly-model data/ml/anomaly_model.npz] [--target-fa-per-hour 1] \\
        [--out data/ml/intruder_weights.json]

Every session is replayed once (same replay as ``eval_intruder.py``) and the per-tick case evidence is
kept. Then a grid over the case weights re-runs only the noisy-OR + smoothing step, and picks the
weights with the best recall on intruder entries (``in`` without a ``badge`` in the 5 s before) and
tailgates, among those with at most ``--target-fa-per-hour`` false alarms per hour on the normal
sessions; ties go to fewer false alarms, lower latency, then the weights closest to the defaults.

It prints the ``weights:`` line to paste into ``config/room.yaml`` ``ml_intruder``; it never edits the
config. The fit is in-sample: check it with ``eval_intruder.py`` on sessions that were not used here.
Simulated sessions are a code-path check only, never a result.
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from bvl.sensing.ml.intruder import CASES, IntruderScorer  # noqa: E402
from tools.ml.eval_intruder import evaluate, score_session, summarise  # noqa: E402

GRID = (0.5, 0.65, 0.8, 0.9, 0.95)


def rescore(timeline: list[dict], scorer: IntruderScorer) -> list[dict]:
    scorer.reset()
    out = []
    for row in timeline:
        res = scorer.step(row["t"], row["evidence"])
        out.append({"t": row["t"], "level": res["level"], "score": res["score"],
                    "reasons": [r["case"] for r in res["reasons"]]})
    return out


def fit(sessions: list[dict], icfg: dict, *, grid=GRID, target_fa_per_hour: float = 1.0) -> dict:
    """``sessions``: eval results with ``timeline`` (from ``evaluate(..., keep_timeline=True)``)."""
    used = [c for c in CASES if any(r["evidence"].get(c, 0.0) > 0 for s in sessions for r in s["timeline"])]
    defaults = {c: float(icfg["weights"][c]) for c in CASES}
    scorer = IntruderScorer(icfg)
    best, tried = None, []
    for combo in itertools.product(grid, repeat=len(used)):
        w = dict(defaults, **dict(zip(used, combo)))
        scorer.weights = w
        scored = [score_session(s["name"], rescore(s["timeline"], scorer), s["labels"]) for s in sessions]
        summ = summarise(scored)
        n = summ["intruder"]["n"] + summ["tailgate"]["n"]
        det = summ["intruder"]["detected"] + summ["tailgate"]["detected"]
        fa = summ["normal"]["false_alarms_per_hour"] or 0.0
        lats = [summ[k]["median_latency_s"] for k in ("intruder", "tailgate") if summ[k]["median_latency_s"] is not None]
        lat = sum(lats) / len(lats) if lats else 0.0
        dist = sum(abs(w[c] - defaults[c]) for c in CASES)
        key = (fa <= target_fa_per_hour, det / n if n else 0.0, -fa, -lat, -dist)
        tried.append(1)
        if best is None or key > best[0]:
            best = (key, w, summ)
    _, w, summ = best
    return {"weights": w, "fitted_cases": used, "combinations": len(tried), "summary": summ,
            "meets_target": best[0][0], "target_fa_per_hour": target_fa_per_hour}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fit the ML9 intruder-score weights from labelled recordings")
    ap.add_argument("--empty", required=True)
    ap.add_argument("--session", nargs=2, action="append", required=True, metavar=("RAW", "LABELS"))
    ap.add_argument("--config", default=str(ROOT / "config" / "room.yaml"))
    ap.add_argument("--anomaly-model", default=None)
    ap.add_argument("--target-fa-per-hour", type=float, default=1.0)
    ap.add_argument("--out", default=str(ROOT / "data" / "ml" / "intruder_weights.json"))
    args = ap.parse_args(argv)
    from bvl.sensing.ml.intruder import merge_config
    from tools.eval.evaluate import load_config

    res = evaluate(args.empty, [tuple(s) for s in args.session], config=args.config,
                   anomaly_model=args.anomaly_model, keep_timeline=True)
    icfg = merge_config(load_config(args.config).get("ml_intruder"))
    out = fit(res["sessions"], icfg, target_fa_per_hour=args.target_fa_per_hour)
    out["simulated"] = res["simulated"]
    if res["simulated"]:
        print("SIMULATED sessions: code-path check only, NOT a result.")
    print(f"default summary: {json.dumps(res['summary'])}")
    print(f"fitted summary:  {json.dumps(out['summary'])} (in-sample; meets target: {out['meets_target']})")
    w = out["weights"]
    print("paste into config/room.yaml ml_intruder:")
    print("  weights: {" + ", ".join(f"{c}: {w[c]}" for c in CASES) + "}")
    p = Path(args.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"wrote {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
