"""Train and evaluate the odd-behaviour anomaly score (card ML8, #379).

Usage (repo root):
    python tools/ml/train_anomaly.py --empty recordings/<empty>.jsonl \\
        --session <raw.jsonl> <labels.jsonl> [--session ...] \\
        [--out data/ml/anomaly_model.npz] [--report data/ml/anomaly_report.json] \\
        [--target-fa-per-hour 1] [--k 3 --n 5] [--stride-s 0.1] [--config config/room.yaml]

Same inputs as ``build_dataset.py`` (its loaders and feature replay are reused). Unsupervised: the
model (``bvl.sensing.ml.anomaly``) is fitted on **normal** windows only. Labels are used just to
find the odd intervals, which are left out of training and used to evaluate:
- ``foil_on`` .. ``foil_off`` (a board wrapped in foil; an unmatched ``foil_on`` runs to the end);
- ``tailgate``: ``--tailgate-before-s`` before to ``--tailgate-after-s`` after the key press.
Normal windows = everything else, minus ``--margin-s`` around odd intervals and the first
``--warmup-s`` of every recording (the spectral features need 10 s of history). The ``--empty``
recording counts as one more normal session.

Evaluation is leave-one-session-out: every session is scored by a model fitted on the normal
windows of the *other* sessions. The pooled held-out normal scores calibrate ``p``; the threshold
on ``p`` is the lowest one that keeps false alarms on held-out normal windows at or below
``--target-fa-per-hour``, once per window (k=1) and once with ``k`` of the last ``n`` windows.
Reported: false alarms per hour (held-out normal), recall and detection latency per odd kind
(held-out sessions), window AUC. The final model is refitted on all normal windows.

Input: by default every window is a robust z-score against the ``--empty`` recording (``EmptyBaseline``, as in
ML2 / ML5) and the model stores that baseline; live, the baseline is refitted at each empty-room calibration,
so overnight drift doesn't look odd (``--input raw`` keeps the raw features, as in the first version).

Simulated sessions (``sim-*``) are a sanity check only: never report their numbers as results.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT, ROOT / "backend"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from bvl.sensing.ml.anomaly import METHOD, AnomalyModel, calib_p, fit_params, score_params  # noqa: E402
from tools.ml.build_dataset import feature_rows, fit_empty, load_jsonl, load_links, load_raw  # noqa: E402

ODD_KINDS = ("foil", "tailgate")
MAX_CALIB = 20000


# ---------------------------------------------------------------------- sessions
def odd_intervals(labels: list[dict], t_end: float, *, tailgate_before_s: float = 2.0,
                  tailgate_after_s: float = 5.0) -> list[tuple[str, float, float]]:
    """``[(kind, start, end), ...]`` from a labels file."""
    out: list[tuple[str, float, float]] = []
    foil_start = None
    for item in sorted(labels, key=lambda x: float(x["t"])):
        lab, t = str(item.get("label")), float(item["t"])
        if lab == "foil_on" and foil_start is None:
            foil_start = t
        elif lab == "foil_off" and foil_start is not None:
            out.append(("foil", foil_start, t))
            foil_start = None
        elif lab == "tailgate":
            out.append(("tailgate", t - tailgate_before_s, t + tailgate_after_s))
    if foil_start is not None:
        out.append(("foil", foil_start, max(t_end, foil_start)))
    return out


def load_session(raw, labels, links: list[str], *, stride_s: float = 0.1, warmup_s: float = 10.0,
                 margin_s: float = 5.0, tailgate_before_s: float = 2.0, tailgate_after_s: float = 5.0,
                 name: str | None = None, baseline=None) -> dict:
    """Feature rows of one recording plus its masks. ``raw`` is a path or ``[(t, line), ...]``,
    ``labels`` a path, a list of label dicts or None. ``baseline`` (``EmptyBaseline``): rows become empty-room
    z-scores."""
    lines = load_raw(raw) if isinstance(raw, (str, Path)) else list(raw)
    labs = load_jsonl(labels) if isinstance(labels, (str, Path)) else list(labels or [])
    t, X, names = feature_rows(lines, links, stride_s=stride_s)
    if baseline is not None and len(X):
        X = baseline.transform(X)
    t_end = float(t[-1]) if len(t) else 0.0
    odd = odd_intervals(labs, t_end, tailgate_before_s=tailgate_before_s, tailgate_after_s=tailgate_after_s)
    warm = t >= (lines[0][0] + warmup_s if lines else 0.0)
    near_odd = np.zeros(len(t), dtype=bool)
    odd_mask = {k: np.zeros(len(t), dtype=bool) for k in ODD_KINDS}
    for kind, a, b in odd:
        odd_mask[kind] |= (t >= a) & (t <= b)
        near_odd |= (t >= a - margin_s) & (t <= b + margin_s)
    return {"name": name or (Path(raw).name if isinstance(raw, (str, Path)) else "session"),
            "t": t, "X": X, "feature_names": names, "odd": odd, "warm": warm,
            "normal": warm & ~near_odd, "odd_mask": odd_mask}


# ---------------------------------------------------------------------- folds
def loso_folds(sessions: list[dict]):
    """Yield ``(held_out_index, train_indices)``; the held-out session is never in its own training set."""
    for i in range(len(sessions)):
        train = [j for j in range(len(sessions)) if j != i and sessions[j]["normal"].sum() >= 3]
        if train:
            yield i, train


def normal_matrix(sessions: list[dict], idx) -> np.ndarray:
    return np.vstack([sessions[j]["X"][sessions[j]["normal"]] for j in idx])


# ---------------------------------------------------------------------- alarms
def persist(flags: np.ndarray, k: int, n: int) -> np.ndarray:
    """True where at least ``k`` of the last ``n`` flags (this one included) are true."""
    f = np.asarray(flags, dtype=np.int64)
    if k <= 1 and n <= 1:
        return f.astype(bool)
    c = np.concatenate([[0], np.cumsum(f)])
    i = np.arange(1, len(f) + 1)
    return (c[i] - c[np.maximum(i - n, 0)]) >= k


def alarm_onsets(t: np.ndarray, alarm: np.ndarray, merge_s: float) -> np.ndarray:
    """Indices where an alarm starts; a restart within ``merge_s`` of the last alarm window is the same alarm."""
    out = []
    last_on = -np.inf
    prev = False
    for i, a in enumerate(alarm):
        if a and not prev and t[i] - last_on > merge_s:
            out.append(i)
        if a:
            last_on = t[i]
        prev = bool(a)
    return np.array(out, dtype=np.int64)


def evaluate(sessions: list[dict], p_by_session: list[np.ndarray | None], threshold: float, *, k: int, n: int,
             stride_s: float, merge_s: float = 10.0, grace_s: float = 3.0) -> dict:
    """False alarms per hour on held-out normal windows; recall and latency per odd kind."""
    false_alarms, normal_windows = 0, 0
    hits: dict[str, list] = {kind: [] for kind in ODD_KINDS}
    for s, p in zip(sessions, p_by_session):
        if p is None:
            continue
        alarm = persist(p > threshold, k, n) & s["warm"]
        onsets = alarm_onsets(s["t"], alarm, merge_s)
        false_alarms += int(s["normal"][onsets].sum()) if len(onsets) else 0
        normal_windows += int(s["normal"].sum())
        for kind, a, b in s["odd"]:
            sel = np.nonzero((s["t"] >= a) & (s["t"] <= b + grace_s) & s["warm"])[0]
            if not len(sel):
                continue
            on = sel[alarm[sel]]
            hits[kind].append(None if not len(on) else max(0.0, float(s["t"][on[0]] - a)))
    hours = normal_windows * stride_s / 3600.0
    out = {"threshold": float(threshold), "k": int(k), "n": int(n), "normal_hours": round(hours, 4),
           "false_alarms": false_alarms, "fa_per_hour": (false_alarms / hours) if hours > 0 else None}
    for kind, lst in hits.items():
        lat = [x for x in lst if x is not None]
        out[kind] = {"events": len(lst), "detected": len(lat),
                     "recall": (len(lat) / len(lst)) if lst else None,
                     "latency_median_s": float(np.median(lat)) if lat else None,
                     "latency_max_s": float(np.max(lat)) if lat else None}
    return out


def pick_threshold(sessions, p_by_session, *, target_fa_per_hour: float, k: int, n: int, stride_s: float,
                   merge_s: float = 10.0) -> float:
    """Lowest threshold on ``p`` whose held-out false-alarm rate is at most the target (bisection)."""
    normal_p = np.concatenate([p[s["normal"]] for s, p in zip(sessions, p_by_session) if p is not None])
    cands = np.unique(np.concatenate([normal_p, [0.5]]))
    cands = cands[cands >= 0.5]

    def ok(thr):
        r = evaluate(sessions, p_by_session, thr, k=k, n=n, stride_s=stride_s, merge_s=merge_s)
        return r["fa_per_hour"] is None or r["fa_per_hour"] <= target_fa_per_hour

    lo, hi = 0, len(cands) - 1          # cands[hi] = max normal p: no normal window is above it
    if ok(cands[lo]):
        return float(cands[lo])
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if ok(cands[mid]):
            hi = mid
        else:
            lo = mid
    return float(cands[hi])


def auc(pos: np.ndarray, neg: np.ndarray) -> float | None:
    """Probability that a random odd window scores above a random normal one (ties count half)."""
    if not len(pos) or not len(neg):
        return None
    allv = np.concatenate([pos, neg])
    order = allv.argsort(kind="mergesort")
    ranks = np.empty(len(allv))
    sv = allv[order]
    r = np.arange(1, len(allv) + 1, dtype=np.float64)
    # average ranks over ties
    _, first, counts = np.unique(sv, return_index=True, return_counts=True)
    for f, c in zip(first, counts):
        if c > 1:
            r[f:f + c] = r[f:f + c].mean()
    ranks[order] = r
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def subsample_sorted(x: np.ndarray, m: int = MAX_CALIB) -> np.ndarray:
    x = np.sort(np.asarray(x, dtype=np.float64))
    if len(x) <= m:
        return x
    return x[np.unique(np.linspace(0, len(x) - 1, m).round().astype(int))]


# ---------------------------------------------------------------------- training
def train(sessions: list[dict], *, target_fa_per_hour: float = 1.0, k: int = 3, n: int = 5, stride_s: float = 0.1,
          merge_s: float = 10.0, fit_kw: dict | None = None, baseline=None) -> tuple[AnomalyModel, dict]:
    """``baseline``: the ``EmptyBaseline`` the sessions were normalised with (``load_session``), stored in the
    model so it scores empty-room z-scores; None = raw features."""
    fit_kw = dict(fit_kw or {})
    names = sessions[0]["feature_names"]
    if any(s["feature_names"] != names for s in sessions):
        raise ValueError("sessions have different feature names")
    scores: list[np.ndarray | None] = [None] * len(sessions)
    folds = []
    for i, train_idx in loso_folds(sessions):
        params = fit_params(normal_matrix(sessions, train_idx), **fit_kw)
        scores[i] = score_params(params, sessions[i]["X"])
        folds.append({"held_out": sessions[i]["name"], "train": [sessions[j]["name"] for j in train_idx]})
    held_normal = [sc[s["normal"]] for s, sc in zip(sessions, scores) if sc is not None]
    if not held_normal or not sum(len(x) for x in held_normal):
        raise ValueError("need at least two sessions with normal windows")
    calib = subsample_sorted(np.concatenate(held_normal))

    def p_of(sc):
        return None if sc is None else calib_p(calib, sc)

    p_by = [p_of(sc) for sc in scores]
    results = {}
    for kk, nn in {(1, 1), (int(k), int(n))}:
        thr = pick_threshold(sessions, p_by, target_fa_per_hour=target_fa_per_hour, k=kk, n=nn, stride_s=stride_s,
                             merge_s=merge_s)
        results[f"{kk}of{nn}"] = evaluate(sessions, p_by, thr, k=kk, n=nn, stride_s=stride_s, merge_s=merge_s)
    chosen = results[f"{int(k)}of{int(n)}"]

    neg = np.concatenate(held_normal)
    aucs = {}
    for kind in ODD_KINDS:
        pos = [sc[s["odd_mask"][kind] & s["warm"]] for s, sc in zip(sessions, scores) if sc is not None]
        pos = np.concatenate(pos) if pos else np.zeros(0)
        aucs[kind] = auc(pos, neg)

    final = fit_params(normal_matrix(sessions, [j for j, s in enumerate(sessions) if s["normal"].sum() >= 3]),
                       **fit_kw)
    final["calib"] = calib
    names_used = [s["name"] for s in sessions]
    meta = {"feature_names": list(names), "method": METHOD, "threshold": chosen["threshold"], "k": int(k),
            "n": int(n), "target_fa_per_hour": float(target_fa_per_hour),
            "trained_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "sessions": names_used,
            "n_components": int(final["components"].shape[0]),
            "simulated": any(name.startswith("sim-") for name in names_used),
            "input": "empty_z" if baseline is not None else "raw"}
    if baseline is not None:
        meta["baseline"] = baseline.to_dict()
    report = {"meta": meta, "results": results, "auc": aucs, "folds": folds,
              "sessions": [{"name": s["name"], "windows": int(len(s["t"])), "normal": int(s["normal"].sum()),
                            "odd": [[kind, round(a, 3), round(b, 3)] for kind, a, b in s["odd"]]}
                           for s in sessions]}
    return AnomalyModel(final, meta), report


def table(report: dict) -> str:
    def f(x, fmt="{:.2f}"):
        return "-" if x is None else fmt.format(x)

    lines = []
    if report["meta"].get("simulated"):
        lines.append("SIMULATED DATA: sanity check only, not a result.")
    lines.append(f"{'rule':<6} {'thr p':>8} {'FA/h':>6} {'norm h':>7} " +
                 " ".join(f"{k + ' rec':>10} {k + ' lat':>10}" for k in ODD_KINDS))
    for name, r in report["results"].items():
        cells = []
        for kind in ODD_KINDS:
            d = r[kind]
            rec = f"{d['detected']}/{d['events']}" if d["events"] else "-"
            cells.append(f"{rec:>10} {f(d['latency_median_s'], '{:.1f}s'):>10}")
        lines.append(f"{name:<6} {r['threshold']:>8.5f} {f(r['fa_per_hour']):>6} {r['normal_hours']:>7.3f} "
                     + " ".join(cells))
    lines.append("window AUC: " + ", ".join(f"{k} {f(v, '{:.3f}')}" for k, v in report["auc"].items()))
    return "\n".join(lines)


# ---------------------------------------------------------------------- sanity helper
def inject_foil(timed_lines: list[tuple[float, str]], node: int, t_on: float, t_off: float, *, gain: float = 0.1,
                noise: float = 3.0, rssi_drop: int = 20, drop: float = 0.3, seed: int = 0) -> list[tuple[float, str]]:
    """Foil-like sabotage on raw lines (tests / simulator sanity only): every CSI packet to or from ``node``
    between ``t_on`` and ``t_off`` gets its amplitudes scaled by ``gain`` plus noise, RSSI lowered, and a
    fraction ``drop`` of them is lost."""
    rng = np.random.default_rng(seed)
    out = []
    for t, line in timed_lines:
        if t_on <= t <= t_off and line.startswith("CSI,"):
            f = line.split(",")
            if int(f[1]) == node or int(f[2]) == node:
                if rng.random() < drop:
                    continue
                buf = np.frombuffer(bytes.fromhex(f[-1]), dtype=np.int8).astype(np.float64)
                buf = np.clip(np.rint(buf * gain + rng.normal(0, noise, buf.shape)), -127, 127)
                f[-1] = buf.astype(np.int8).view(np.uint8).tobytes().hex()
                f[4] = str(int(f[4]) - rssi_drop)
                line = ",".join(f)
        out.append((t, line))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Train the odd-behaviour anomaly score (ML8)")
    ap.add_argument("--empty", required=True, help="raw recording of the empty room (one more normal session)")
    ap.add_argument("--session", nargs=2, action="append", required=True, metavar=("RAW", "LABELS"))
    ap.add_argument("--config", default=str(ROOT / "config" / "room.yaml"))
    ap.add_argument("--out", default=str(ROOT / "data" / "ml" / "anomaly_model.npz"))
    ap.add_argument("--report", default=str(ROOT / "data" / "ml" / "anomaly_report.json"))
    ap.add_argument("--stride-s", type=float, default=0.1)
    ap.add_argument("--warmup-s", type=float, default=10.0)
    ap.add_argument("--margin-s", type=float, default=5.0, help="normal windows keep this far from odd intervals")
    ap.add_argument("--tailgate-before-s", type=float, default=2.0)
    ap.add_argument("--tailgate-after-s", type=float, default=5.0)
    ap.add_argument("--target-fa-per-hour", type=float, default=1.0)
    ap.add_argument("--k", type=int, default=3, help="alarm needs k odd windows ...")
    ap.add_argument("--n", type=int, default=5, help="... among the last n")
    ap.add_argument("--merge-s", type=float, default=10.0, help="alarms closer than this count as one")
    ap.add_argument("--input", choices=("empty_z", "raw"), default="empty_z",
                    help="empty_z: z-scores against --empty (drift-robust, default); raw: raw features")
    args = ap.parse_args(argv)
    if not 1 <= args.k <= args.n:
        ap.error("need 1 <= k <= n")
    links = load_links(args.config)
    kw = dict(stride_s=args.stride_s, warmup_s=args.warmup_s, margin_s=args.margin_s,
              tailgate_before_s=args.tailgate_before_s, tailgate_after_s=args.tailgate_after_s)
    baseline = fit_empty(args.empty, links, args.stride_s) if args.input == "empty_z" else None
    sessions = [load_session(args.empty, None, links, baseline=baseline, **kw)]
    sessions += [load_session(raw, labels, links, baseline=baseline, **kw) for raw, labels in args.session]
    model, report = train(sessions, target_fa_per_hour=args.target_fa_per_hour, k=args.k, n=args.n,
                          stride_s=args.stride_s, merge_s=args.merge_s, baseline=baseline)
    model.save(args.out)
    rep = Path(args.report)
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(table(report))
    print(f"wrote {args.out} and {rep}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
