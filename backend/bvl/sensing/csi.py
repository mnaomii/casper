"""Per-link motion score from decoded CSI (card A3.1, role A §A-3.1).

For each directed stream ``(src, node)``:

1. normalise every packet by its mean amplitude (removes AGC jumps),
2. optionally Hampel-filter each subcarrier over the last 5 packets,
3. keep the last ``window_s`` seconds (slow streams widen up to ``max_window_s``, see ``_directed_score``),
4. score = mean over subcarriers of the standard deviation over time.

The undirected link score is the mean of its two directions. A still room
gives a low, stable score; movement in or near the link raises it. Packet
rate and RSSI are tracked per link, receive rate per node. Time always comes
from the caller; nothing here reads the wall clock.
"""

from __future__ import annotations

import collections

import numpy as np


def link_id(a: int, b: int) -> str:
    """Undirected link id, smaller node first: ``link_id(3, 0) == "0-3"``."""
    return f"{min(a, b)}-{max(a, b)}"


class _Stream:
    __slots__ = ("window", "hist", "pkts")

    def __init__(self):
        self.window: collections.deque = collections.deque()   # (t, normalised amps)
        self.hist: collections.deque = collections.deque(maxlen=4)   # last 4 normalised vectors (Hampel)
        self.pkts: collections.deque = collections.deque()     # (t, rssi) for rate / rssi stats


class CsiLinkTracker:
    def __init__(self, links: list[str], *, window_s: float = 1.0, hampel: bool = False,
                 rate_window_s: float = 2.0, min_packets: int = 10,
                 max_window_s: float = 5.0, min_floor: int = 4):
        self.links = list(links)
        self._link_set = set(self.links)
        self.window_s = float(window_s)
        self.hampel = bool(hampel)
        self.rate_window_s = float(rate_window_s)
        self.min_packets = int(min_packets)
        # rate-aware windows: never narrower than window_s, never fewer than 2 packets
        self.max_window_s = max(float(max_window_s), self.window_s)
        self.min_floor = max(2, min(int(min_floor), self.min_packets))
        self._streams: dict[tuple[int, int], _Stream] = {}
        self._node_rx: dict[int, collections.deque] = collections.defaultdict(collections.deque)

    # ------------------------------------------------------------------ input
    def add(self, src: int, node: int, t: float, amps: np.ndarray, rssi: int) -> None:
        if not (0 <= src <= 3) or src == node or link_id(src, node) not in self._link_set:
            return
        amps = np.asarray(amps, dtype=np.float64)
        mean = float(amps.mean()) if amps.size else 0.0
        if mean <= 0 or not np.isfinite(mean):
            return
        a = amps / mean
        st = self._streams.get((src, node))
        if st is None:
            st = self._streams[(src, node)] = _Stream()
        if self.hampel and len(st.hist) == 4:
            stack = np.vstack([*st.hist, a])
            med = np.median(stack, axis=0)
            mad = np.median(np.abs(stack - med), axis=0)
            outlier = (mad > 0) & (np.abs(a - med) > 3 * 1.4826 * mad)
            if outlier.any():
                a = np.where(outlier, med, a)
        st.hist.append(a)
        st.window.append((t, a))
        st.pkts.append((t, rssi))
        self._node_rx[node].append(t)
        self._trim(st, t)

    # ------------------------------------------------------------------ helpers
    def _trim(self, st: _Stream, now: float) -> None:
        lo = now - self.max_window_s     # keep the widest window; _directed_score narrows it
        while st.window and st.window[0][0] < lo:
            st.window.popleft()
        lo_r = now - self.rate_window_s
        while st.pkts and st.pkts[0][0] < lo_r:
            st.pkts.popleft()

    def _directed_score(self, src: int, node: int, now: float) -> float | None:
        """Motion score of one directed stream, or None if it is too sparse.

        Rate-aware window: a fast stream (>= ``min_packets`` packets in
        ``window_s``) uses exactly the last ``window_s`` seconds, as before. A
        slow stream widens its window up to ``max_window_s`` and uses the most
        recent packets (at most ``min_packets``) there; it returns None only
        below ``min_floor`` packets within ``max_window_s``. Each link is
        z-scored against its own empty-room baseline, so what matters is that
        a stream always gets the same window policy, not that the window
        length is equal across links.
        """
        st = self._streams.get((src, node))
        if st is None:
            return None
        self._trim(st, now)
        lo = now - self.window_s
        win = [a for t, a in st.window if t >= lo]
        if len(win) < self.min_packets:
            # slow stream (ext transmitter, 1-7 Hz): widen to max_window_s
            win = [a for _, a in st.window]
            if len(win) < self.min_floor:
                return None
            if len(win) >= self.min_packets:
                # enough packets: use only the shortest span that holds min_packets
                win = win[-self.min_packets:]
        arr = np.vstack(win)
        return float(np.std(arr, axis=0).mean())

    @staticmethod
    def _ends(link: str) -> tuple[int, int]:
        a, b = link.split("-")
        return int(a), int(b)

    # ------------------------------------------------------------------ outputs
    def scores(self, now: float) -> dict[str, float | None]:
        out: dict[str, float | None] = {}
        for link in self.links:
            a, b = self._ends(link)
            vals = [s for s in (self._directed_score(a, b, now), self._directed_score(b, a, now)) if s is not None]
            out[link] = float(np.mean(vals)) if vals else None
        return out

    def link_stats(self, now: float) -> dict[str, dict]:
        out: dict[str, dict] = {}
        lo = now - self.rate_window_s
        for link in self.links:
            a, b = self._ends(link)
            rates, rssis = [], []
            for key in ((a, b), (b, a)):
                st = self._streams.get(key)
                if st is None:
                    rates.append(0.0)
                    continue
                self._trim(st, now)
                pk = [(t, r) for t, r in st.pkts if t >= lo]
                rates.append(len(pk) / self.rate_window_s)
                rssis.extend(r for _, r in pk)
            out[link] = {"rate_hz": float(np.mean(rates)), "rssi": float(np.mean(rssis)) if rssis else None}
        return out

    def node_rx_rate(self, node: int, now: float) -> float:
        dq = self._node_rx.get(node)
        if not dq:
            return 0.0
        lo = now - self.rate_window_s
        while dq and dq[0] < lo:
            dq.popleft()
        return sum(1 for t in dq if t <= now) / self.rate_window_s

    def last_amps(self, link: str) -> np.ndarray | None:
        if link not in self._link_set:
            return None
        a, b = self._ends(link)
        vecs = []
        for key in ((a, b), (b, a)):
            st = self._streams.get(key)
            if st is not None and st.window:
                vecs.append(st.window[-1][1])
        if not vecs:
            return None
        return np.mean(vecs, axis=0)
