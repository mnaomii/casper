"""Turn labelled recordings into one training table for the ML models (card ML2, #368).

Usage (repo root):
    python tools/ml/build_dataset.py --empty recordings/<empty>.jsonl \\
        --session <raw.jsonl> <labels.jsonl> [<own empty.jsonl>] [--session ...] \\
        [--config config/room.yaml] [--out data/ml/dataset.npz] [--stride-s 0.1] [--settle-s 1.0]
    python tools/ml/build_dataset.py --sim-dir recordings/sim --out data/ml/sim.npz     # simulated (ML1)

Works for real recordings (``label_session.py``) and simulated ones (ML1, #367): both are
``{"t", "line"}`` raw files with a ``.labels.jsonl`` next to them. Every raw line goes through the
real parser and CSI decoder; features come from ``bvl.sensing.ml.features`` (the same code the
engine runs live), one row every ``--stride-s`` seconds.

Labels (hold until the next label of the same kind):
- zone ``door`` / ``desk`` / ``workbench`` / ``rack``; ``empty`` = nobody inside (also count 0);
- count ``count0`` / ``count1`` / ``count2plus``; a zone label while the count is 0 or unknown sets it to 1;
- ``still_on`` / ``still_off`` mark someone keeping still; ``foil_on`` .. ``foil_off`` rows are dropped
  (a wrapped board is not normal sensing); ``in`` / ``out`` / ``tailgate`` are ignored here.
Rows before the first label, and within ``--settle-s`` after a zone or count change, are dropped, so a
label describes the whole window.

Output ``.npz``: ``X`` (features as robust z-scores against the empty recording), ``X_raw``,
``y_presence`` (0/1), ``y_zone`` (index into ``zones``, -1 when empty, 2+ or unknown), ``y_count``
(0/1/2 = 2+), ``y_still`` (0/1), ``session_id``, ``session_names``, ``t``, ``feature_names``,
``zones``, ``links``, ``baseline_median``, ``baseline_scale``.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from bvl.ingest.csi_decode import decode_csi  # noqa: E402
from bvl.ingest.parser import CsiRecord, HbRecord, parse_line  # noqa: E402
from bvl.sensing.ml.features import CsiWindowFeatures, EmptyBaseline  # noqa: E402

ZONES = ["door", "desk", "workbench", "rack"]
COUNT_LABELS = {"count0": 0, "count1": 1, "count2plus": 2}
DEFAULT_LINKS = ["0-1", "2-3", "0-3", "0-2", "1-3"]
EMPTY_WARMUP_S = 1.0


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


def load_links(config) -> list[str]:
    path = Path(config)
    if not path.exists():
        return list(DEFAULT_LINKS)
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return list(cfg.get("links") or DEFAULT_LINKS)


# ---------------------------------------------------------------------- labels
def label_states(labels: list[dict]) -> list[tuple[float, dict, bool]]:
    """``[(t, state, changed), ...]`` after each label; ``changed`` = zone or count changed."""
    zone, count, still, foil = None, None, False, False
    out = []
    for item in sorted(labels, key=lambda x: float(x["t"])):
        lab, t = str(item.get("label")), float(item["t"])
        before = (zone, count)
        if lab == "empty":
            zone, count = "empty", 0
        elif lab in ZONES:
            zone = lab
            if count in (None, 0):
                count = 1
        elif lab in COUNT_LABELS:
            count = COUNT_LABELS[lab]
            if count == 0:
                zone = "empty"
            elif zone == "empty":
                zone = None
        elif lab == "still_on":
            still = True
        elif lab == "still_off":
            still = False
        elif lab == "foil_on":
            foil = True
        elif lab == "foil_off":
            foil = False
        else:
            continue
        out.append((t, {"zone": zone, "count": count, "still": still, "foil": foil}, (zone, count) != before))
    return out


def label_at(states: list[tuple[float, dict, bool]], t: float, settle_s: float) -> dict | None:
    """Label row for a window ending at ``t``, or None if the row must be dropped."""
    cur = None
    last_change = None
    for ts, st, changed in states:
        if ts > t:
            break
        cur = st
        if changed:
            last_change = ts
    if cur is None or cur["count"] is None or cur["foil"]:
        return None
    if last_change is not None and t - last_change < settle_s:
        return None
    count = int(cur["count"])
    zone = cur["zone"]
    return {
        "presence": int(count > 0),
        "zone": ZONES.index(zone) if count == 1 and zone in ZONES else -1,
        "count": min(count, 2),
        "still": int(bool(cur["still"]) and count > 0),
    }


# ---------------------------------------------------------------------- features
def feature_rows(timed_lines: list[tuple[float, str]], links: list[str], *, stride_s: float,
                 start: float | None = None) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Replay raw lines in order; one raw feature row every ``stride_s`` seconds. Returns ``(t, X, names)``."""
    fx = CsiWindowFeatures(links)
    chips: dict[int, str] = {}
    if not timed_lines:
        return np.zeros(0), np.zeros((0, len(fx.names))), fx.names
    t_first, t_last = timed_lines[0][0], timed_lines[-1][0]
    tick = (t_first + EMPTY_WARMUP_S) if start is None else start
    ts, rows = [], []
    i = 0
    n = len(timed_lines)
    while tick <= t_last + 1e-9:
        while i < n and timed_lines[i][0] <= tick:
            t, line = timed_lines[i]
            i += 1
            rec = parse_line(line)
            if isinstance(rec, HbRecord):
                chips[rec.node] = rec.chip
            elif isinstance(rec, CsiRecord) and rec.src >= 0:
                amps = decode_csi(rec.hex, rec.first_word_invalid, chip=chips.get(rec.node) or "esp32")
                if amps is not None:
                    fx.add(rec.src, rec.node, t, amps, rec.rssi)
        ts.append(tick)
        rows.append(fx.vector(tick))
        tick += stride_s
    return np.array(ts), np.array(rows), fx.names


def fit_empty(empty_path, links: list[str], stride_s: float) -> EmptyBaseline:
    _, X, names = feature_rows(load_raw(empty_path), links, stride_s=stride_s)
    if len(X) == 0:
        raise ValueError(f"no CSI in the empty recording {empty_path}")
    return EmptyBaseline.fit(names, X)


def build(sessions: list[tuple[str, ...]], empty_path: str | None, *, links: list[str], stride_s: float = 0.1,
          settle_s: float = 1.0) -> dict:
    """``sessions`` items are ``(raw, labels)`` or ``(raw, labels, empty)``.

    A session with its own empty recording (the simulator writes one per session, ML1) is normalised against
    it; the others against ``empty_path``. The stored ``baseline_*`` arrays are those of ``empty_path`` (or
    of the last session's own empty when ``empty_path`` is None).
    """
    cache: dict[str, EmptyBaseline] = {}

    def baseline_for(path: str) -> EmptyBaseline:
        if path not in cache:
            cache[path] = fit_empty(path, links, stride_s)
        return cache[path]

    main_baseline = baseline_for(empty_path) if empty_path else None
    cols: dict[str, list] = {k: [] for k in ("X", "X_raw", "t", "y_presence", "y_zone", "y_count", "y_still",
                                             "session_id")}
    names_out: list[str] = []
    names: list[str] = []
    for sid, item in enumerate(sessions):
        raw_path, labels_path = item[0], item[1]
        own_empty = item[2] if len(item) > 2 and item[2] else None
        if own_empty is None and main_baseline is None:
            raise ValueError(f"no empty recording for {raw_path}: give --empty or a per-session empty")
        baseline = baseline_for(own_empty) if own_empty else main_baseline
        if empty_path is None:
            main_baseline = baseline
        states = label_states(load_jsonl(labels_path))
        ts, X, names = feature_rows(load_raw(raw_path), links, stride_s=stride_s)
        names_out.append(Path(raw_path).name)
        Z = baseline.transform(X) if len(X) else X
        for t, row, zrow in zip(ts, X, Z):
            lab = label_at(states, float(t), settle_s)
            if lab is None:
                continue
            cols["X"].append(zrow)
            cols["X_raw"].append(row)
            cols["t"].append(float(t))
            cols["y_presence"].append(lab["presence"])
            cols["y_zone"].append(lab["zone"])
            cols["y_count"].append(lab["count"])
            cols["y_still"].append(lab["still"])
            cols["session_id"].append(sid)
    n_feat = len(main_baseline.names) if main_baseline is not None else len(names)
    return {
        "X": np.array(cols["X"], dtype=np.float64).reshape(-1, n_feat),
        "X_raw": np.array(cols["X_raw"], dtype=np.float64).reshape(-1, n_feat),
        "t": np.array(cols["t"], dtype=np.float64),
        "y_presence": np.array(cols["y_presence"], dtype=np.int64),
        "y_zone": np.array(cols["y_zone"], dtype=np.int64),
        "y_count": np.array(cols["y_count"], dtype=np.int64),
        "y_still": np.array(cols["y_still"], dtype=np.int64),
        "session_id": np.array(cols["session_id"], dtype=np.int64),
        "session_names": np.array(names_out),
        "feature_names": np.array(main_baseline.names if main_baseline is not None else names),
        "zones": np.array(ZONES),
        "links": np.array(links),
        "baseline_median": main_baseline.median if main_baseline is not None else np.zeros(n_feat),
        "baseline_scale": main_baseline.scale if main_baseline is not None else np.ones(n_feat),
    }


def sim_sessions(sim_dir) -> list[tuple[str, str, str]]:
    """``(raw, labels, empty)`` for every ``sim-NNN`` session the simulator wrote (ML1)."""
    out = []
    for raw in sorted(Path(sim_dir).glob("sim-*.jsonl")):
        if raw.name.endswith((".labels.jsonl", ".empty.jsonl")):
            continue
        stem = raw.name[: -len(".jsonl")]
        labels, empty = raw.with_name(stem + ".labels.jsonl"), raw.with_name(stem + ".empty.jsonl")
        if labels.exists() and empty.exists():
            out.append((str(raw), str(labels), str(empty)))
    return out


def summary(data: dict) -> str:
    lines = [f"{len(data['t'])} rows, {data['X'].shape[1] if data['X'].ndim == 2 else 0} features, "
             f"{len(data['session_names'])} sessions"]
    for sid, name in enumerate(data["session_names"]):
        sel = data["session_id"] == sid
        pres = Counter(int(x) for x in data["y_presence"][sel])
        zone = Counter(ZONES[z] if z >= 0 else "-" for z in data["y_zone"][sel])
        count = Counter({0: "0", 1: "1", 2: "2+"}[int(c)] for c in data["y_count"][sel])
        lines.append(f"  {name}: {int(sel.sum())} rows | presence {dict(pres)} | zone {dict(zone)} | "
                     f"count {dict(count)} | still {int(data['y_still'][sel].sum())}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the ML training table from labelled recordings (ML2)")
    ap.add_argument("--empty", help="raw recording of the empty room (baseline)")
    ap.add_argument("--session", nargs="+", action="append", default=[], metavar="RAW LABELS [EMPTY]",
                    help="a recording and its labels, optionally its own empty recording")
    ap.add_argument("--sim-dir", help="add every simulated session in this folder (tools/ml/simulate.py)")
    ap.add_argument("--config", default=str(ROOT / "config" / "room.yaml"))
    ap.add_argument("--out", default=str(ROOT / "data" / "ml" / "dataset.npz"))
    ap.add_argument("--stride-s", type=float, default=0.1)
    ap.add_argument("--settle-s", type=float, default=1.0)
    args = ap.parse_args(argv)
    sessions = [tuple(s) for s in args.session]
    if any(len(s) not in (2, 3) for s in sessions):
        ap.error("--session takes RAW LABELS [EMPTY]")
    if args.sim_dir:
        sessions += sim_sessions(args.sim_dir)
    if not sessions:
        ap.error("give --session and/or --sim-dir")
    if not args.empty and any(len(s) == 2 for s in sessions):
        ap.error("--empty is required for sessions without their own empty recording")
    data = build(sessions, args.empty, links=load_links(args.config),
                 stride_s=args.stride_s, settle_s=args.settle_s)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, **data)
    print(summary(data))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
