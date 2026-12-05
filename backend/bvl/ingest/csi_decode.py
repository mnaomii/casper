"""CSI decode: raw hex buffer -> 52 subcarrier amplitudes (card A2.3).

Layout supported: classic ESP32 and ESP32-S3, LLTF only, 128 bytes = 64
positions. Bytes are int8 two's complement; for position ``p`` (0..63) the
pair is ``(imag, real) = (b[2p], b[2p+1])``. Positions 0..31 are subcarriers
0..31, positions 32..63 are subcarriers -32..-1. We keep ``USEFUL_POS`` =
positions 1..26 and 38..63 (drop DC at 0 and the guard band 27..37).

Not supported (returns ``None``): ESP32-C5/C6 and other chips with a
different CSI layout. Amplitude does not depend on the (imag, real) order,
so a swapped order on real hardware does not change the result.
"""

from __future__ import annotations

import numpy as np

USEFUL_POS: np.ndarray = np.array(list(range(1, 27)) + list(range(38, 64)), dtype=np.intp)

_SUPPORTED_CHIPS = frozenset({"esp32", "esp32s3"})
_N_BYTES = 128


def decode_csi(hex_str: str, first_word_invalid: int = 0, chip: str = "esp32") -> np.ndarray | None:
    """Return float32 array of shape (52,) with ``|h|`` per useful subcarrier, or ``None``."""
    if chip not in _SUPPORTED_CHIPS:
        return None
    if not isinstance(hex_str, str) or len(hex_str) % 2:
        return None
    try:
        raw = bytes.fromhex(hex_str)
    except ValueError:
        return None
    if len(raw) < _N_BYTES:
        return None
    b = np.frombuffer(raw[:_N_BYTES], dtype=np.int8).astype(np.float32)
    imag = b[0::2]
    real = b[1::2]
    amp = np.hypot(real, imag).astype(np.float32)
    if first_word_invalid:
        # First 4 bytes (positions 0 and 1) are garbage. Position 0 is not kept;
        # replace position 1 with its neighbour so the vector keeps 52 entries.
        amp[1] = amp[2]
    return amp[USEFUL_POS]
