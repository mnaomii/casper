"""Per-link window features for the ML models (card ML2, #368).

The same code runs offline (``tools/ml/build_dataset.py``) and live in the
engine (ML5, #371), so training and inference see exactly the same numbers.

Per directed stream ``(src, node)`` the buffer keeps ``(t, normalised amps,
rssi)``; every packet is normalised by its mean amplitude (as in
``csi.py``), which removes AGC jumps. At time ``now`` each undirected link
gets ``PER_LINK`` features, the mean over its directions:

``score``        mean over subcarriers of the std over time (the engine's link score),
``mad``          mean over subcarriers of the median absolute deviation over time,
``iqr``          mean over subcarriers of the inter-quartile range over time,
``corr``         mean correlation over time between neighbouring subcarriers,
``e_slow``       energy in 0.1-0.5 Hz (slow body motion: someone keeping still), over ``spec_window_s``,
``e_fast``       energy in 0.5-2.0 Hz (walking), over ``spec_window_s``,
``rate_hz``      packets per second over ``rate_window_s``,
``rssi_mean``, ``rssi_std``,
``missing``      1 when the link has fewer than ``min_floor`` packets in ``max_window_s`` (features 0),
``low_rate``     1 when the stream is too slow for the fast band (``e_fast`` is 0).

Windows are rate-aware, like ``CsiLinkTracker._directed_score`` (#374): a fast
stream uses the last ``window_s``; a slow stream (ext transmitter, 1-7 Hz)
widens up to ``max_window_s`` and keeps its most recent ``min_packets``.

``EmptyBaseline`` turns raw features into robust z-scores per feature against
an empty-room recording (median, 1.4826 * MAD), leaving the two flags as they
are. Time always comes from the caller.
"""

from __future__ import annotations

import collections
import math

import numpy as np

PER_LINK = ["score", "mad", "iqr", "corr", "e_slow", "e_fast", "rate_hz", "rssi_mean", "rssi_std",
            "missing", "low_rate"]
FLAGS = ("missing", "low_rate")
SLOW_BAND = (0.1, 0.5)
FAST_BAND = (0.5, 2.0)
_SPEC_MAX_HZ = 10.0       # spectral features resample to at most this rate
_EPS = 1e-6


def feature_names(links: list[str]) -> list[str]:
    return [f"{link}:{name}" for link in links for name in PER_LINK]


def _link_id(a: int, b: int) -> str:
    return f"{min(a, b)}-{max(a, b)}"


class _Stream:
    __slots__ = ("t", "amps", "rssi")

    def __init__(self):
        self.t: collections.deque = collections.deque()
        self.amps: collections.deque = collections.deque()
        self.rssi: collections.deque = collections.deque()


def _band_energies(t: np.ndarray, rows, bands: list[tuple[float, float]], fs: float) -> list[float]:
    """Per band: mean over subcarriers of the spectral energy in it, after resampling to ``fs`` Hz.

    ``rows(idx)`` returns the amplitude rows ``idx`` (stacked): only the rows the resampling grid touches are
    built, and one FFT serves every band."""
    span = float(t[-1] - t[0])
    n = int(span * fs)
    if n < 8:
        return [0.0] * len(bands)
    grid = t[0] + np.arange(n) / fs
    # linear interpolation of every subcarrier at once (same grid for all)
    hi = np.clip(np.searchsorted(t, grid, side="right"), 1, len(t) - 1)
    lo = hi - 1
    dt = t[hi] - t[lo]
    w = np.where(dt > 0, (grid - t[lo]) / np.where(dt > 0, dt, 1.0), 0.0)[:, None]
    need, inv = np.unique(np.concatenate([lo, hi]), return_inverse=True)
    sub = rows(need)
    series = sub[inv[:n]] * (1.0 - w) + sub[inv[n:]] * w
    series -= series.mean(axis=0)
    spec = np.abs(np.fft.rfft(series, axis=0)) ** 2 / n
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    out = []
    for band in bands:
        sel = (freqs >= band[0]) & (freqs < band[1])
        out.append(float(spec[sel].sum(axis=0).mean()) if sel.any() else 0.0)
    return out


def _band_energy(t: np.ndarray, amps: np.ndarray, band: tuple[float, float], fs: float) -> float:
    """Mean over subcarriers of the spectral energy in ``band``, after resampling to ``fs`` Hz."""
    return _band_energies(t, lambda idx: amps[idx], [band], fs)[0]


def _neighbour_corr(arr: np.ndarray) -> float:
    """Mean Pearson correlation over time between subcarrier k and k+1."""
    if arr.shape[0] < 3:
        return 0.0
    x = arr - arr.mean(axis=0)
    sd = x.std(axis=0)
    a, b = x[:, :-1], x[:, 1:]
    den = sd[:-1] * sd[1:]
    ok = den > _EPS
    if not ok.any():
        return 0.0
    c = (a * b).mean(axis=0)[ok] / den[ok]
    return float(np.clip(c, -1.0, 1.0).mean())


class CsiWindowFeatures:
    """Buffers decoded CSI per directed stream and computes the feature vector at a given time."""

    def __init__(self, links: list[str], *, window_s: float = 1.0, max_window_s: float = 5.0,
                 min_packets: int = 10, min_floor: int = 4, spec_window_s: float = 10.0,
                 rate_window_s: float = 2.0):
        self.links = list(links)
        self._link_set = set(self.links)
        self.window_s = float(window_s)
        self.max_window_s = max(float(max_window_s), self.window_s)
        self.min_packets = int(min_packets)
        self.min_floor = max(2, min(int(min_floor), self.min_packets))
        self.spec_window_s = float(spec_window_s)
        self.rate_window_s = float(rate_window_s)
        self._keep_s = max(self.max_window_s, self.spec_window_s, self.rate_window_s)
        self._streams: dict[tuple[int, int], _Stream] = {}
        self.names = feature_names(self.links)

    # ------------------------------------------------------------------ input
    def add(self, src: int, node: int, t: float, amps, rssi: int) -> None:
        if src == node or _link_id(src, node) not in self._link_set:
            return
        a = np.asarray(amps, dtype=np.float64)
        mean = float(a.mean()) if a.size else 0.0
        if mean <= 0 or not math.isfinite(mean):
            return
        st = self._streams.get((src, node))
        if st is None:
            st = self._streams[(src, node)] = _Stream()
        st.t.append(float(t))
        st.amps.append(a / mean)
        st.rssi.append(float(rssi))
        self._trim(st, float(t))

    def _trim(self, st: _Stream, now: float) -> None:
        lo = now - self._keep_s
        while st.t and st.t[0] < lo:
            st.t.popleft()
            st.amps.popleft()
            st.rssi.popleft()

    # ------------------------------------------------------------------ features
    def _stream_features(self, st: _Stream, now: float) -> list[float] | None:
        self._trim(st, now)
        t = np.fromiter(st.t, dtype=np.float64, count=len(st.t))
        keep = np.nonzero(t <= now)[0]
        if not len(keep):
            return None
        t = t[keep]
        all_amps = list(st.amps)
        all_rssi = np.fromiter(st.rssi, dtype=np.float64, count=len(st.rssi))
        rssi = all_rssi[keep]

        def rows(idx) -> np.ndarray:            # amplitude rows of ``t`` positions ``idx`` (built on demand)
            return np.vstack([all_amps[keep[i]] for i in idx])

        in_win = t >= now - self.window_s
        if in_win.sum() >= self.min_packets:
            win = rows(np.nonzero(in_win)[0])
        else:
            in_max = np.nonzero(t >= now - self.max_window_s)[0]
            if len(in_max) < self.min_floor:
                return None
            if len(in_max) >= self.min_packets:
                in_max = in_max[-self.min_packets:]
            win = rows(in_max)

        score = float(win.std(axis=0).mean())
        med = np.median(win, axis=0)
        mad = float(np.median(np.abs(win - med), axis=0).mean())
        q75, q25 = np.percentile(win, [75, 25], axis=0)
        iqr = float((q75 - q25).mean())
        corr = _neighbour_corr(win)

        spec = np.nonzero(t >= now - self.spec_window_s)[0]
        ts = t[spec]
        rate_spec = (len(ts) - 1) / max(float(ts[-1] - ts[0]), _EPS) if len(ts) > 1 else 0.0
        fs = min(rate_spec, _SPEC_MAX_HZ)
        low_rate = fs < 2 * FAST_BAND[1]
        bands = ([SLOW_BAND] if fs >= 2 * SLOW_BAND[1] else []) + ([] if low_rate else [FAST_BAND])
        energies = dict(zip(bands, _band_energies(ts, lambda idx: rows(spec[idx]), bands, fs))) if bands else {}
        e_slow = energies.get(SLOW_BAND, 0.0)
        e_fast = energies.get(FAST_BAND, 0.0)

        in_rate = t >= now - self.rate_window_s
        rate_hz = float(in_rate.sum()) / self.rate_window_s
        r = rssi[in_rate] if in_rate.any() else rssi[-1:]
        return [score, mad, iqr, corr, e_slow, e_fast, rate_hz, float(r.mean()), float(r.std()),
                0.0, 1.0 if low_rate else 0.0]

    def vector(self, now: float) -> np.ndarray:
        """Raw (not normalised) feature vector in ``self.names`` order."""
        out: list[float] = []
        for link in self.links:
            a, b = (int(x) for x in link.split("-"))
            per_dir = [f for f in (self._stream_features(st, now) for key, st in self._streams.items()
                                   if key in ((a, b), (b, a))) if f is not None]
            if not per_dir:
                out.extend([0.0] * (len(PER_LINK) - 2) + [1.0, 0.0])
                continue
            vals = np.mean(np.array(per_dir), axis=0)
            vals[PER_LINK.index("missing")] = 0.0
            vals[PER_LINK.index("low_rate")] = float(max(f[PER_LINK.index("low_rate")] for f in per_dir))
            out.extend(float(v) for v in vals)
        return np.array(out, dtype=np.float64)


class EmptyBaseline:
    """Robust per-feature z-scores against an empty-room recording; flag columns pass through."""

    def __init__(self, names: list[str], median: np.ndarray, scale: np.ndarray):
        self.names = list(names)
        self.median = np.asarray(median, dtype=np.float64)
        self.scale = np.asarray(scale, dtype=np.float64)
        self._flag = np.array([n.split(":", 1)[1] in FLAGS for n in self.names])

    @classmethod
    def fit(cls, names: list[str], X: np.ndarray, *, eps: float = 1e-3) -> "EmptyBaseline":
        X = np.asarray(X, dtype=np.float64)
        names = list(names)
        median = np.zeros(len(names))
        scale = np.ones(len(names))
        missing_col = {n.split(":", 1)[0]: i for i, n in enumerate(names) if n.endswith(":missing")}
        for j, n in enumerate(names):
            link, feat = n.split(":", 1)
            if feat in FLAGS:
                continue
            rows = X[:, j]
            mi = missing_col.get(link)
            if mi is not None:
                rows = rows[X[:, mi] < 0.5]
            if rows.size == 0:
                continue
            med = float(np.median(rows))
            mad = float(np.median(np.abs(rows - med)))
            median[j] = med
            scale[j] = max(1.4826 * mad, eps, abs(med) * 0.01)
        return cls(names, median, scale)

    def transform(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, dtype=np.float64)
        Z = (X - self.median) / self.scale
        Z[..., self._flag] = X[..., self._flag]
        missing = [i for i, n in enumerate(self.names) if n.endswith(":missing")]
        for mi in missing:
            link = self.names[mi].split(":", 1)[0]
            cols = [j for j, n in enumerate(self.names) if n.startswith(link + ":") and not self._flag[j]]
            gone = X[..., mi] >= 0.5
            if np.ndim(gone) == 0:
                if gone:
                    Z[cols] = 0.0
            else:
                Z[np.ix_(gone, cols)] = 0.0
        return Z

    def to_dict(self) -> dict:
        return {"names": self.names, "median": [float(x) for x in self.median],
                "scale": [float(x) for x in self.scale]}

    @classmethod
    def from_dict(cls, d: dict) -> "EmptyBaseline":
        return cls(d["names"], np.array(d["median"]), np.array(d["scale"]))
