"""Train the presence / zone / count models: pretrain on simulated, fine-tune on real (card ML4, #370).

Usage (repo root):
    python tools/ml/simulate.py --out recordings/sim --sessions 40                       # ML1
    python tools/ml/build_dataset.py --sim-dir recordings/sim --out data/ml/sim.npz      # ML2
    python tools/ml/build_dataset.py --empty ... --session ... --out data/ml/dataset.npz # real sessions
    python tools/ml/baseline.py ... --json data/ml/baseline.json                         # ML3
    python tools/ml/train.py --sim data/ml/sim.npz --real data/ml/dataset.npz \\
        --baseline data/ml/baseline.json --out data/ml/sensing_model.joblib --report docs/eval-results.md

Per decision (presence, zone, count 0/1/2+) one ``MLPClassifier(64, 32)``:
1. **pretrain** on the simulated sessions (``--sim``; skipped without it);
2. **fine-tune** on the real training sessions plus their augmentations (``augment.py``), with a 20 %
   rehearsal sample of simulated rows so every class stays known; ``warm_start`` keeps the pretrained
   weights, the learning rate drops to ``--finetune-lr``;
3. **evaluate** leave-one-session-out on the real sessions (pretraining once; the held-out session is never
   augmented or seen), next to a "real only, no pretraining" variant;
4. **adopt** a decision only if its held-out macro-F1 beats the rule baseline (ML3) by ``--margin``
   (default 5 points, from #47). No baseline for a decision -> not adopted;
5. refit on all real sessions and save the bundle (``bvl.sensing.ml.model``).
Synthetic numbers are never reported: every number in the report comes from held-out real sessions.
"""

from __future__ import annotations

import argparse
import copy
import datetime as _dt
import json
import sys
import warnings
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "backend", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from bvl.sensing.ml.model import CLASSES, DECISIONS, FORMAT_VERSION, SensingModel, squash  # noqa: E402
from tools.ml.augment import augment  # noqa: E402

Y_KEY = {"presence": "y_presence", "zone": "y_zone", "count": "y_count"}
HIDDEN = (64, 32)


# ---------------------------------------------------------------------- metrics
def confusion(y_true, y_pred, n: int) -> list[list[int]]:
    m = np.zeros((n, n), dtype=int)
    for t, p in zip(y_true, y_pred):
        m[int(t), int(p)] += 1
    return m.tolist()


def macro_f1(y_true, y_pred) -> float | None:
    """Mean over the true classes present of per-class F1 (same definition as ML3)."""
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    if len(y_true) == 0:
        return None
    f1s = []
    for c in np.unique(y_true):
        tp = int(np.sum((y_true == c) & (y_pred == c)))
        fp = int(np.sum((y_true != c) & (y_pred == c)))
        fn = int(np.sum((y_true == c) & (y_pred != c)))
        f1s.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(f1s))


def accuracy(y_true, y_pred) -> float | None:
    y_true = np.asarray(y_true)
    return None if len(y_true) == 0 else float(np.mean(y_true == np.asarray(y_pred)))


# ---------------------------------------------------------------------- data
def load_npz(path) -> dict:
    z = np.load(path, allow_pickle=False)
    return {k: z[k] for k in z.files}


def rows(data: dict, decision: str):
    y = data[Y_KEY[decision]]
    m = y >= 0
    return data["X"][m], y[m], data["session_id"][m]


# ---------------------------------------------------------------------- models
def _mlp(seed: int, lr: float, epochs: int):
    from sklearn.neural_network import MLPClassifier

    return MLPClassifier(hidden_layer_sizes=HIDDEN, learning_rate_init=lr, max_iter=epochs, alpha=1e-3,
                         batch_size=256, random_state=seed, early_stopping=False, tol=0.0,
                         n_iter_no_change=epochs + 1)


def _fit(clf, X, y):
    from sklearn.exceptions import ConvergenceWarning

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        clf.fit(squash(X), y)
    return clf


def pretrain(Xs, ys, *, seed: int, epochs: int, lr: float = 1e-3):
    return _fit(_mlp(seed, lr, epochs), Xs, ys)


def finetune(base, X, y, *, names, seed: int, epochs: int, lr: float, aug_copies: int,
             rehearsal: tuple[np.ndarray, np.ndarray] | None, rehearsal_frac: float = 0.2):
    """Fine-tune a copy of ``base`` (or train from scratch if None) on ``X, y`` + augmentations + rehearsal."""
    Xa, idx = augment(X, names, copies=aug_copies, seed=seed)
    Xt, yt = np.vstack([X, Xa]), np.concatenate([y, y[idx]])
    if rehearsal is not None and len(rehearsal[0]):
        rng = np.random.default_rng(seed + 1)
        k = min(len(rehearsal[0]), max(1, int(rehearsal_frac * len(Xt))))
        pick = rng.choice(len(rehearsal[0]), size=k, replace=False)
        Xt, yt = np.vstack([Xt, rehearsal[0][pick]]), np.concatenate([yt, rehearsal[1][pick]])
    if base is None:
        return _fit(_mlp(seed, lr, epochs), Xt, yt)
    clf = copy.deepcopy(base)
    clf.set_params(warm_start=True, learning_rate_init=lr, max_iter=epochs, n_iter_no_change=epochs + 1)
    if set(np.unique(yt)) != set(clf.classes_):
        # warm_start needs the same classes; a missing one stays known through the pretrained weights only
        # if rehearsal covers it. Otherwise fall back to training from scratch on this data.
        return _fit(_mlp(seed, lr * 3, epochs * 2), Xt, yt)
    return _fit(clf, Xt, yt)


def _scores(y, pred, n_classes) -> dict:
    return {"n": int(len(y)), "accuracy": accuracy(y, pred), "macro_f1": macro_f1(y, pred),
            "confusion": confusion(y, pred, n_classes)}


def evaluate_decision(decision: str, real: dict, sim: dict | None, *, seed: int, pre_epochs: int,
                      ft_epochs: int, ft_lr: float, aug_copies: int) -> dict:
    """Leave-one-session-out on the real sessions; returns scores and the pretrained base model."""
    names = [str(n) for n in real["feature_names"]]
    X, y, sid = rows(real, decision)
    n_classes = len(CLASSES[decision])
    base, rehearsal = None, None
    if sim is not None:
        Xs, ys, _ = rows(sim, decision)
        if len(np.unique(ys)) >= 2:
            base = pretrain(Xs, ys, seed=seed, epochs=pre_epochs)
            rehearsal = (Xs, ys)
    sessions = sorted(set(int(s) for s in sid))
    res: dict = {"sessions": len(sessions), "pretrained": base is not None}
    if len(sessions) < 2 or len(np.unique(y)) < 2:
        res.update({"ml": _scores([], [], n_classes), "real_only": _scores([], [], n_classes),
                    "note": "needs at least 2 real sessions and 2 classes"})
        return {"result": res, "base": base, "rehearsal": rehearsal}
    pred_ml, pred_ro, truth, skipped = [], [], [], []
    for s in sessions:
        tr, te = sid != s, sid == s
        if not np.any(tr) or (len(np.unique(y[tr])) < 2 and base is None):
            # nothing to learn the other classes from: this session is not scored (listed in the report)
            skipped.append(s)
            continue
        ml = finetune(base, X[tr], y[tr], names=names, seed=seed + s, epochs=ft_epochs, lr=ft_lr,
                      aug_copies=aug_copies, rehearsal=rehearsal)
        if len(np.unique(y[tr])) < 2:
            # the other real sessions hold one class only (e.g. the only session with several zones is held out):
            # the pretrained model still knows every class through rehearsal, a real-only model can only say this one
            pred_ro.append(np.full(int(np.sum(te)), y[tr][0]))
        else:
            ro = finetune(None, X[tr], y[tr], names=names, seed=seed + s, epochs=ft_epochs * 2, lr=1e-3,
                          aug_copies=aug_copies, rehearsal=None)
            pred_ro.append(ro.predict(squash(X[te])))
        pred_ml.append(ml.predict(squash(X[te])))
        truth.append(y[te])
    res["skipped_sessions"] = [int(s) for s in skipped]
    yt = np.concatenate(truth) if truth else np.zeros(0)
    res["ml"] = _scores(yt, np.concatenate(pred_ml) if pred_ml else yt, n_classes)
    res["real_only"] = _scores(yt, np.concatenate(pred_ro) if pred_ro else yt, n_classes)
    return {"result": res, "base": base, "rehearsal": rehearsal}


def decide(result: dict, baseline_f1: float | None, margin: float) -> tuple[bool, str]:
    f1 = result["ml"]["macro_f1"]
    if f1 is None:
        return False, "not evaluated (" + result.get("note", "no held-out rows") + ")"
    if baseline_f1 is None:
        return False, f"no rule baseline to compare with (ML macro-F1 {f1:.3f})"
    if f1 >= baseline_f1 + margin:
        return True, f"ML macro-F1 {f1:.3f} beats the rules ({baseline_f1:.3f}) by >= {margin * 100:.0f} points"
    return False, f"ML macro-F1 {f1:.3f} does not beat the rules ({baseline_f1:.3f}) by {margin * 100:.0f} points"


def train_all(real: dict, sim: dict | None, baseline: dict | None, *, seed: int = 0, pre_epochs: int = 40,
              ft_epochs: int = 20, ft_lr: float = 3e-4, aug_copies: int = 2, margin: float = 0.05,
              decisions=DECISIONS) -> tuple[SensingModel, dict]:
    names = [str(n) for n in real["feature_names"]]
    if sim is not None and [str(n) for n in sim["feature_names"]] != names:
        raise ValueError("simulated and real datasets have different features (room.yaml links?)")
    models, adopted, scores = {}, {}, {}
    for d in decisions:
        ev = evaluate_decision(d, real, sim, seed=seed, pre_epochs=pre_epochs, ft_epochs=ft_epochs, ft_lr=ft_lr,
                               aug_copies=aug_copies)
        res = ev["result"]
        bl = ((baseline or {}).get(d) or {}).get("macro_f1")
        ok, why = decide(res, bl, margin)
        res.update({"baseline_macro_f1": bl, "adopted": ok, "reason": why})
        X, y, _ = rows(real, d)
        if len(np.unique(y)) >= 2:
            models[d] = finetune(ev["base"], X, y, names=names, seed=seed, epochs=ft_epochs, lr=ft_lr,
                                 aug_copies=aug_copies, rehearsal=ev["rehearsal"])
        elif ev["base"] is not None:
            models[d] = ev["base"]
        adopted[d] = ok and d in models
        scores[d] = res
    bundle = {
        "version": FORMAT_VERSION,
        "feature_names": names,
        "classes": CLASSES,
        "models": models,
        "adopted": adopted,
        "scores": scores,
        "trained_at": _dt.date.today().isoformat(),
        "sessions": [str(s) for s in real["session_names"]],
        "baseline": {"names": names, "median": [float(x) for x in real["baseline_median"]],
                     "scale": [float(x) for x in real["baseline_scale"]]},
        "margin": margin,
    }
    return SensingModel(bundle), scores


# ---------------------------------------------------------------------- report
def _pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.1f} %"


def report_section(scores: dict, sessions: list[str], pretrained: bool) -> str:
    lines = ["## ML models", "",
             f"Trained {_dt.date.today().isoformat()} on {len(sessions)} real sessions"
             f"{', pretrained on simulated sessions (ML1)' if pretrained else ''}. "
             "Every number is leave-one-session-out on the real sessions; simulated data is never scored.", "",
             "| Decision | Rows | Rules macro-F1 | ML accuracy | ML macro-F1 | Real-only macro-F1 | Adopted |",
             "|---|---|---|---|---|---|---|"]
    for d, r in scores.items():
        lines.append(f"| {d} | {r['ml']['n']} | {_pct(r.get('baseline_macro_f1'))} | {_pct(r['ml']['accuracy'])} | "
                     f"{_pct(r['ml']['macro_f1'])} | {_pct(r['real_only']['macro_f1'])} | "
                     f"{'yes' if r.get('adopted') else 'no'} |")
    lines.append("")
    for d, r in scores.items():
        lines.append(f"- **{d}:** {'adopted' if r.get('adopted') else 'not adopted'}: {r.get('reason', '')}.")
        if r.get("skipped_sessions"):
            names = ", ".join(sessions[i] if i < len(sessions) else str(i) for i in r["skipped_sessions"])
            lines.append(f"  Not scored when held out (the other sessions have one class only): {names}.")
    for d, r in scores.items():
        if r["ml"]["n"]:
            lines += ["", f"Confusion, {d} (rows = truth {CLASSES[d]}, columns = ML prediction):", "", "```"]
            lines += [" ".join(f"{v:6d}" for v in row) for row in r["ml"]["confusion"]]
            lines.append("```")
    return "\n".join(lines) + "\n"


def write_section(path, heading: str, body: str) -> Path:
    """Replace the ``heading`` section of a markdown file (up to the next ``## ``), or append it."""
    path = Path(path)
    text = path.read_text(encoding="utf-8") if path.exists() else "# Evaluation results\n"
    lines = text.splitlines(keepends=True)
    start = next((i for i, ln in enumerate(lines) if ln.strip() == heading), None)
    if start is None:
        new = text.rstrip("\n") + "\n\n" + body
    else:
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        new = "".join(lines[:start]) + body + ("\n" + "".join(lines[end:]) if end < len(lines) else "")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new, encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Train presence / zone / count models (ML4)")
    ap.add_argument("--real", required=True, help="real dataset from build_dataset.py")
    ap.add_argument("--sim", help="simulated dataset (build_dataset.py --sim-dir); omit to skip pretraining")
    ap.add_argument("--baseline", help="rule baseline json from tools/ml/baseline.py (ML3)")
    ap.add_argument("--out", default=str(ROOT / "data" / "ml" / "sensing_model.joblib"))
    ap.add_argument("--report", default=str(ROOT / "docs" / "eval-results.md"))
    ap.add_argument("--no-report", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--pretrain-epochs", type=int, default=40)
    ap.add_argument("--finetune-epochs", type=int, default=20)
    ap.add_argument("--finetune-lr", type=float, default=3e-4)
    ap.add_argument("--aug-copies", type=int, default=2)
    ap.add_argument("--margin", type=float, default=0.05, help="adoption margin in macro-F1 (0.05 = 5 points)")
    args = ap.parse_args(argv)
    real = load_npz(args.real)
    sim = load_npz(args.sim) if args.sim else None
    baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8")) if args.baseline else None
    if baseline is None:
        print("warning: no --baseline: nothing will be adopted (the rules keep every decision)")
    model, scores = train_all(real, sim, baseline, seed=args.seed, pre_epochs=args.pretrain_epochs,
                              ft_epochs=args.finetune_epochs, ft_lr=args.finetune_lr, aug_copies=args.aug_copies,
                              margin=args.margin)
    out = model.save(args.out)
    for d, r in scores.items():
        print(f"{d:<9} rows {r['ml']['n']:>6}  ML macro-F1 {_pct(r['ml']['macro_f1']):>8}  "
              f"real-only {_pct(r['real_only']['macro_f1']):>8}  rules {_pct(r.get('baseline_macro_f1')):>8}  "
              f"-> {'ADOPTED' if r['adopted'] else 'rules stay'}")
    if not args.no_report:
        write_section(args.report, "## ML models",
                      report_section(scores, [str(s) for s in real["session_names"]], sim is not None))
        print(f"report: {args.report}")
    print(f"model: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
