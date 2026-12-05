"""Demo-morning refit at the venue (card ML7, #373): fine-tune Saturday's models on a short fresh set.

Usage (repo root, after the morning recordings, see docs/ml-recording-protocol.md "Sunday morning refit"):
    python tools/ml/refit.py --empty recordings/ml-sun-empty-<HHMMSS>.jsonl \\
        --session recordings/ml-sun-zones-<HHMMSS>.jsonl recordings/ml-sun-zones-<HHMMSS>.labels.jsonl \\
        --session recordings/ml-sun-two-<HHMMSS>.jsonl recordings/ml-sun-two-<HHMMSS>.labels.jsonl \\
        [--model data/ml/sensing_model.joblib] [--re-evaluate --baseline data/ml/baseline.json]

What it does:
1. builds the feature table of the new sessions (``build_dataset.py``: same windows, z-scores against the new
   empty recording);
2. backs the model up to ``data/ml/sensing_model.<timestamp>.joblib``;
3. per decision, continues training Saturday's network with ``partial_fit`` (a few passes, low learning rate)
   on the new rows plus a ``--rehearsal-frac`` share of Saturday's rows (``--rehearsal``, if that file exists),
   so it adapts to today's room without forgetting a class today's short set lacks;
4. keeps Saturday's adoption flags, unless ``--re-evaluate``: then the ML4 adoption rule runs again,
   leaving each new session out in turn (needs 2+ new sessions per decision);
5. writes the model, prints per-decision accuracy on the new sessions before (held out: Saturday's model never saw
   them) and after (seen in the refit), and the run time.

The backend loads the model at start: restart it afterwards. The live empty baseline is refitted by the empty-room
calibration (sensing.html wizard), which the morning protocol runs anyway.
"""

from __future__ import annotations

import argparse
import copy
import datetime as _dt
import json
import shutil
import sys
import time
import warnings
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from bvl.sensing.ml.model import CLASSES, DECISIONS, SensingModel, squash  # noqa: E402
from tools.ml import build_dataset as bd  # noqa: E402
from tools.ml import train as tr  # noqa: E402

DEFAULT_MODEL = ROOT / "data" / "ml" / "sensing_model.joblib"
DEFAULT_REHEARSAL = ROOT / "data" / "ml" / "dataset.npz"


def backup(path: Path, now: _dt.datetime | None = None) -> Path:
    stamp = (now or _dt.datetime.now()).strftime("%Y%m%d-%H%M%S")
    dst = path.with_name(f"{path.stem}.{stamp}{path.suffix}")
    shutil.copy2(path, dst)
    return dst


def _known(clf, X, y):
    keep = np.isin(y, clf.classes_)
    return X[keep], y[keep]


def refit_one(clf, X, y, *, epochs: int, lr: float, rehearsal=None, rehearsal_frac: float = 0.2, seed: int = 0):
    """A copy of ``clf`` trained further with ``partial_fit`` on ``X, y`` (+ some rehearsal rows)."""
    clf = copy.deepcopy(clf)
    X, y = _known(clf, np.asarray(X, dtype=np.float64), np.asarray(y))
    if rehearsal is not None and len(rehearsal[0]):
        Xr, yr = _known(clf, *rehearsal)
        if len(Xr):
            rng = np.random.default_rng(seed)
            k = min(len(Xr), max(1, int(rehearsal_frac * len(X))))
            pick = rng.choice(len(Xr), size=k, replace=False)
            X, y = np.vstack([X, Xr[pick]]), np.concatenate([y, yr[pick]])
    if len(X) == 0:
        return clf
    clf.set_params(learning_rate_init=lr, random_state=seed)
    opt = getattr(clf, "_optimizer", None)
    if opt is not None and hasattr(opt, "learning_rate_init"):
        opt.learning_rate_init = lr               # Adam keeps its own copy from Saturday's fit
        opt.learning_rate = lr
    Xs = squash(X)
    from sklearn.exceptions import ConvergenceWarning

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        for _ in range(max(1, int(epochs))):
            clf.partial_fit(Xs, y)               # one shuffled pass in mini-batches
    return clf


def _scores(clf, X, y, decision: str) -> dict:
    if clf is None or len(y) == 0:
        return {"n": int(len(y)), "accuracy": None, "macro_f1": None}
    pred = clf.predict(squash(X))
    return {"n": int(len(y)), "accuracy": tr.accuracy(y, pred), "macro_f1": tr.macro_f1(y, pred),
            "confusion": tr.confusion(y, pred, len(CLASSES[decision]))}


def re_evaluate(decision: str, clf, data: dict, *, epochs: int, lr: float, rehearsal, seed: int) -> dict:
    """Leave each new session out: refit Saturday's model on the others, score the held-out one."""
    X, y, sid = tr.rows(data, decision)
    sessions = sorted(set(int(s) for s in sid))
    if clf is None or len(sessions) < 2:
        return {"ml": {"n": 0, "accuracy": None, "macro_f1": None}, "note": "needs at least 2 new sessions"}
    truth, preds = [], []
    for s in sessions:
        tr_m, te_m = sid != s, sid == s
        m = refit_one(clf, X[tr_m], y[tr_m], epochs=epochs, lr=lr, rehearsal=rehearsal, seed=seed + s)
        truth.append(y[te_m])
        preds.append(m.predict(squash(X[te_m])))
    yt, yp = np.concatenate(truth), np.concatenate(preds)
    return {"ml": {"n": int(len(yt)), "accuracy": tr.accuracy(yt, yp), "macro_f1": tr.macro_f1(yt, yp)},
            "sessions": len(sessions)}


def refit(model: SensingModel, data: dict, *, epochs: int = 8, lr: float = 1e-4, rehearsal_data: dict | None = None,
          rehearsal_frac: float = 0.2, re_eval: bool = False, baseline: dict | None = None,
          margin: float | None = None, seed: int = 0) -> tuple[SensingModel, dict]:
    names = [str(n) for n in data["feature_names"]]
    if names != model.feature_names:
        raise ValueError("the new sessions have other features than the model (room.yaml links changed?)")
    bundle = dict(model.bundle)
    models, adopted = dict(model.models), dict(model.adopted)
    margin = float(bundle.get("margin", 0.05) if margin is None else margin)
    report: dict = {}
    for d in DECISIONS:
        clf = models.get(d)
        X, y, _ = tr.rows(data, d)
        reh = None
        if rehearsal_data is not None:
            Xr, yr, _ = tr.rows(rehearsal_data, d)
            reh = (Xr, yr)
        r = {"before": _scores(clf, X, y, d), "adopted_before": bool(adopted.get(d))}
        if clf is not None and len(y):
            if re_eval:
                ev = re_evaluate(d, clf, data, epochs=epochs, lr=lr, rehearsal=reh, seed=seed)
                bl = ((baseline or {}).get(d) or {}).get("macro_f1")
                ok, why = tr.decide(ev, bl, margin)
                if ev["ml"]["macro_f1"] is not None:
                    adopted[d] = ok
                r.update({"re_evaluated": ev["ml"], "baseline_macro_f1": bl, "reason": why})
            models[d] = refit_one(clf, X, y, epochs=epochs, lr=lr, rehearsal=reh, rehearsal_frac=rehearsal_frac,
                                  seed=seed)
        r["after"] = _scores(models.get(d), X, y, d)
        r["adopted"] = bool(adopted.get(d))
        report[d] = r
    now = _dt.datetime.now().isoformat(timespec="minutes")
    bundle.update({
        "models": models, "adopted": adopted, "trained_at": now,
        "baseline": {"names": names, "median": [float(x) for x in data["baseline_median"]],
                     "scale": [float(x) for x in data["baseline_scale"]]},
        "refits": list(bundle.get("refits", [])) + [{"at": now, "sessions": [str(s) for s in data["session_names"]],
                                                     "re_evaluated": bool(re_eval)}],
    })
    return SensingModel(bundle), report


def _pct(x) -> str:
    return "  n/a" if x is None else f"{100 * x:5.1f}%"


def print_report(report: dict, seconds: float) -> None:
    print(f"{'decision':<9} {'rows':>6}  {'acc before':>10}  {'acc after':>9}  adopted")
    for d, r in report.items():
        flag = ("yes" if r["adopted"] else "no") + ("" if r["adopted"] == r["adopted_before"] else " (changed)")
        print(f"{d:<9} {r['before']['n']:>6}  {_pct(r['before']['accuracy']):>10}  {_pct(r['after']['accuracy']):>9}  {flag}")
        if "reason" in r:
            print(f"          re-evaluated: {r['reason']}")
    print("acc before = Saturday's model on the new sessions (held out); acc after = seen in the refit.")
    print(f"refit done in {seconds:.1f} s")


def main(argv: list[str] | None = None) -> int:
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser(description="Refit the sensing models on this morning's sessions (ML7)")
    ap.add_argument("--empty", required=True, help="raw recording of the empty room (this morning)")
    ap.add_argument("--session", nargs="+", action="append", default=[], metavar="RAW LABELS [EMPTY]")
    ap.add_argument("--model", default=str(DEFAULT_MODEL))
    ap.add_argument("--out", default=None, help="where to write the refitted model (default: --model)")
    ap.add_argument("--rehearsal", default=str(DEFAULT_REHEARSAL),
                    help="Saturday's dataset (.npz) to mix in; skipped if the file is missing")
    ap.add_argument("--rehearsal-frac", type=float, default=0.2)
    ap.add_argument("--re-evaluate", action="store_true", help="run the adoption rule again on the new sessions")
    ap.add_argument("--baseline", default=str(ROOT / "data" / "ml" / "baseline.json"))
    ap.add_argument("--margin", type=float, default=None)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--config", default=str(ROOT / "config" / "room.yaml"))
    ap.add_argument("--stride-s", type=float, default=0.1)
    ap.add_argument("--settle-s", type=float, default=1.0)
    args = ap.parse_args(argv)
    sessions = [tuple(s) for s in args.session]
    if not sessions or any(len(s) not in (2, 3) for s in sessions):
        ap.error("give at least one --session RAW LABELS [EMPTY]")
    model_path = Path(args.model)
    model = SensingModel.load(model_path)
    if model is None:
        print(f"no usable model at {model_path}: run tools/ml/train.py first", file=sys.stderr)
        return 2
    data = bd.build(sessions, args.empty, links=bd.load_links(args.config), stride_s=args.stride_s,
                    settle_s=args.settle_s)
    print(bd.summary(data))
    reh = None
    if args.rehearsal and Path(args.rehearsal).exists():
        reh = tr.load_npz(args.rehearsal)
        if [str(n) for n in reh["feature_names"]] != model.feature_names:
            print(f"rehearsal set {args.rehearsal} has other features: not used")
            reh = None
    baseline = None
    if args.re_evaluate and Path(args.baseline).exists():
        baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    saved = backup(model_path)
    print(f"backup: {saved}")
    new, report = refit(model, data, epochs=args.epochs, lr=args.lr, rehearsal_data=reh,
                        rehearsal_frac=args.rehearsal_frac, re_eval=args.re_evaluate, baseline=baseline,
                        margin=args.margin, seed=args.seed)
    out = new.save(Path(args.out) if args.out else model_path)
    print(f"wrote {out}")
    print_report(report, time.perf_counter() - t0)
    print("restart the backend to load it; run the empty-room calibration at the stage spot if not done yet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
