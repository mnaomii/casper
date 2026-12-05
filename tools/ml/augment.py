"""Augment real training rows (card ML4, #370). Never applied to a held-out session.

Works on the feature table of ``build_dataset.py`` (empty-room z-scores, ``feature_names`` order):
- per row and link a gain factor in ``1 +- gain`` on that link's features (a slightly different coupling),
- Gaussian noise on every non-flag feature,
- with probability ``drop_p`` a link goes missing for that row (packet loss / a silent ext transmitter):
  its features become 0 and its ``missing`` flag 1.
Time shifts are already covered by the 0.1 s stride over 1 s windows (neighbouring rows overlap 90 %).
"""

from __future__ import annotations

import numpy as np

FLAGS = ("missing", "low_rate")


def _link_columns(names: list[str]) -> dict[str, tuple[list[int], int | None]]:
    out: dict[str, tuple[list[int], int | None]] = {}
    for j, n in enumerate(names):
        link, feat = n.split(":", 1)
        cols, miss = out.get(link, ([], None))
        if feat == "missing":
            miss = j
        elif feat not in FLAGS:
            cols = cols + [j]
        out[link] = (cols, miss)
    return out


def augment(X, names: list[str], *, copies: int = 2, gain: float = 0.1, noise: float = 0.1,
            drop_p: float = 0.05, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(X_aug, idx)``: ``copies`` altered copies of every row, ``idx`` = the source row of each."""
    X = np.asarray(X, dtype=np.float64)
    if copies <= 0 or len(X) == 0:
        return np.zeros((0, X.shape[1] if X.ndim == 2 else 0)), np.zeros(0, dtype=np.int64)
    rng = np.random.default_rng(seed)
    links = _link_columns(list(names))
    idx = np.tile(np.arange(len(X)), copies)
    A = X[idx].copy()
    n = len(A)
    for cols, miss in links.values():
        if not cols:
            continue
        g = rng.uniform(1.0 - gain, 1.0 + gain, size=(n, 1))
        A[:, cols] = A[:, cols] * g + noise * rng.standard_normal((n, len(cols)))
        if miss is not None and drop_p > 0:
            gone = rng.random(n) < drop_p
            A[np.ix_(gone, cols)] = 0.0
            A[gone, miss] = 1.0
    return A, idx
