"""Score a trained sensing model file against the rules on labelled recordings (real-case check).

Usage (repo root; stop the backend while recording, it holds the COM ports):
    python tools/ml/eval_model.py --model models/sim/sensing_model.joblib \\
        --empty recordings/<empty>.jsonl \\
        --session recordings/<walk>.jsonl recordings/<walk>.labels.jsonl [--session ...] \\
        [--config config/room.yaml] [--json data/ml/eval_model.json] [--out data/ml/eval_model.md] [--no-rules]
    python tools/ml/eval_model.py --model ... --sim-dir <dir from tools/ml/simulate.py>     # simulated sessions

Recordings are the ones ``tools/eval/label_session.py`` writes (``<name>.jsonl`` + ``<name>.labels.jsonl``),
plus one recording of the empty room (``--empty``, >= 30 s, nobody inside) that both sides calibrate on.

Both sides see exactly the rows of ML2 / ML3 (one every ``--stride-s``, ``--settle-s`` dropped after each
label change):
- **ML**: features from ``tools/ml/build_dataset.py`` (the same ``CsiWindowFeatures`` the engine runs live),
  z-scored against the empty recording, then the model file loaded with the backend's own loader
  (``SensingModel.load``, so a model for other links is refused exactly as the backend would);
- **rules**: today's engine replayed on the same recordings by ``tools/ml/baseline.py`` (unless ``--no-rules``).
Per decision: rows, accuracy, macro-F1 and the confusion matrix, overall and per session. Zone is scored only
on rows with exactly one person in a known zone; the rules may answer ``none`` (no confirmed zone, counted wrong).
It never writes into the model's folder; the default outputs go to ``data/ml/``.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from bvl.sensing.ml.features import feature_names  # noqa: E402
from bvl.sensing.ml.model import DECISIONS, SensingModel, squash  # noqa: E402
from tools.ml import baseline as bl  # noqa: E402
from tools.ml import build_dataset as bd  # noqa: E402

Y_KEY = {"presence": "y_presence", "zone": "y_zone", "count": "y_count"}


def load_model(path, links: list[str]) -> SensingModel:
    model = SensingModel.load(path, feature_names(links))
    if model is None:
        raise SystemExit(f"model {path} not usable with these links {links} (missing, unreadable or trained "
                         "for another room.yaml): see the log line above")
    return model


def predict_rows(model: SensingModel, X: np.ndarray) -> dict[str, np.ndarray]:
    """Per decision the predicted class index for every row (same arithmetic as ``SensingModel.predict``)."""
    out = {}
    xs = squash(X) if len(X) else X
    for d in DECISIONS:
        clf = model.models.get(d)
        if clf is None or not len(X):
            out[d] = np.full(len(X), -1, dtype=np.int64)
            continue
        proba = clf.predict_proba(xs)
        out[d] = np.asarray(clf.classes_, dtype=np.int64)[np.argmax(proba, axis=1)]
    return out


def ml_scores(model: SensingModel, data: dict) -> dict:
    """``baseline.score`` on the model's predictions: same metrics, same zone-row filter as the rules."""
    pred = predict_rows(model, data["X"])
    sessions = []
    for sid, name in enumerate(data["session_names"]):
        sel = data["session_id"] == sid
        rows = {}
        for d in DECISIONS:
            rows[f"true_{d}"] = data[Y_KEY[d]][sel].astype(np.int64)
            rows[f"pred_{d}"] = pred[d][sel]
        sessions.append((str(name), rows))
    return bl.score(sessions)


def run(model_path, empty_path, sessions: list[tuple[str, ...]], config, *, stride_s: float = 0.1,
        settle_s: float = 1.0, rules: bool = True) -> dict:
    links = bd.load_links(config)
    model = load_model(model_path, links)
    data = bd.build(sessions, empty_path, links=links, stride_s=stride_s, settle_s=settle_s)
    meta = model.bundle.get("meta") or {}
    result = {
        "date": _dt.date.today().isoformat(),
        "model": str(model_path),
        "model_trained_at": model.trained_at,
        "model_source": meta.get("source", "unknown"),
        "model_adopted": dict(model.adopted),
        "empty": str(empty_path) if empty_path else None,
        "sessions": [str(s) for s in data["session_names"]],
        "stride_s": stride_s,
        "settle_s": settle_s,
        "ml": ml_scores(model, data),
        "rules": bl.run(empty_path, sessions, config, stride_s=stride_s, settle_s=settle_s) if rules else None,
    }
    return result


# ---------------------------------------------------------------------- report
def _pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.1f} %"


def summary_rows(result: dict) -> list[tuple[str, dict, dict | None]]:
    rules = result.get("rules")
    return [(d, result["ml"][d], rules[d] if rules else None) for d in DECISIONS]


def markdown(result: dict) -> str:
    md = [f"# Model vs rules: `{Path(result['model']).name}`", "",
          f"Date {result['date']}. Model trained {result['model_trained_at']}, source "
          f"**{result['model_source']}**, adopted {result['model_adopted']}.",
          f"Empty recording: `{result['empty'] or 'per-session'}`. Sessions: "
          + ", ".join(f"`{s}`" for s in result["sessions"]) + ".",
          f"Rows: one every {result['stride_s']} s, {result['settle_s']} s settling after each label change.", "",
          "| Decision | Rows | Rules accuracy | Rules macro-F1 | ML accuracy | ML macro-F1 |",
          "|---|---|---|---|---|---|"]
    for d, m, r in summary_rows(result):
        md.append(f"| {d} | {m['n']} | {_pct(r and r['accuracy'])} | {_pct(r and r['macro_f1'])} | "
                  f"{_pct(m['accuracy'])} | {_pct(m['macro_f1'])} |")
    for d, m, r in summary_rows(result):
        cols = m.get("pred_labels", m["labels"])
        md += ["", f"Confusion, {d}, ML (rows: true {m['labels']}, columns: predicted {cols}):", "", "```"]
        md += [" ".join(f"{v:6d}" for v in row) for row in m["confusion"]]
        md.append("```")
        if r:
            cols = r.get("pred_labels", r["labels"])
            md += [f"Confusion, {d}, rules (columns: predicted {cols}):", "", "```"]
            md += [" ".join(f"{v:6d}" for v in row) for row in r["confusion"]]
            md.append("```")
    return "\n".join(md) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Score a sensing model file against the rules on labelled recordings")
    ap.add_argument("--model", required=True, help="model file, e.g. models/sim/sensing_model.joblib")
    ap.add_argument("--empty", help="raw recording of the empty room (calibration for both ML and rules)")
    ap.add_argument("--session", nargs="+", action="append", default=[], metavar="RAW LABELS [EMPTY]")
    ap.add_argument("--sim-dir", help="add every simulated session in this folder (tools/ml/simulate.py)")
    ap.add_argument("--config", default=str(ROOT / "config" / "room.yaml"))
    ap.add_argument("--json", default=str(ROOT / "data" / "ml" / "eval_model.json"))
    ap.add_argument("--out", default=str(ROOT / "data" / "ml" / "eval_model.md"))
    ap.add_argument("--no-rules", action="store_true", help="skip the rule replay (faster, ML numbers only)")
    ap.add_argument("--stride-s", type=float, default=0.1)
    ap.add_argument("--settle-s", type=float, default=1.0)
    args = ap.parse_args(argv)
    sessions = [tuple(s) for s in args.session]
    if any(len(s) not in (2, 3) for s in sessions):
        ap.error("--session takes RAW LABELS [EMPTY]")
    if args.sim_dir:
        sessions += bd.sim_sessions(args.sim_dir)
    if not sessions:
        ap.error("give --session and/or --sim-dir")
    if not args.empty and any(len(s) == 2 for s in sessions):
        ap.error("--empty is required for sessions without their own empty recording")

    result = run(args.model, args.empty, sessions, args.config, stride_s=args.stride_s, settle_s=args.settle_s,
                 rules=not args.no_rules)
    for p, text in ((args.json, json.dumps(result, indent=2) + "\n"), (args.out, markdown(result))):
        p = Path(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    if result["model_source"] == "simulated":
        print("model trained on SIMULATED sessions only (never adopted: the rules decide live)")
    print(f"{'decision':<9} {'rows':>6}  {'rules macro-F1':>14}  {'ML macro-F1':>11}")
    for d, m, r in summary_rows(result):
        print(f"{d:<9} {m['n']:>6}  {_pct(r and r['macro_f1']):>14}  {_pct(m['macro_f1']):>11}")
    print(f"wrote {args.json} and {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
