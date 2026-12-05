"""CSI decode: raw hex buffer -> 52 subcarrier amplitudes (cards A2.3, A1.14).

Bytes are int8 two's complement; for position ``p`` (0..63) the pair is ``(imag, real) = (b[2p], b[2p+1])``.
Only the first 128 bytes (64 positions, one LTF) are used. The output is always the same 52 subcarriers in the
same order: +1..+26, then -26..-1, so links from different chips line up.

Classic ESP32 and ESP32-S3 (LLTF): positions 0..31 are subcarriers 0..31, positions 32..63 are subcarriers
-32..-1. ``USEFUL_POS`` = positions 1..26 and 38..63 (drop DC at 0 and the guard band 27..37).

ESP32-C6 (``chip="esp32c6"``, A1.14): positions are in ascending order, subcarrier -32..+31 at position 0..63
(DC at 32). Measured on our ESP32-C6 mini (2026-12-05, firmware with the #345 fixes, ESP-IDF v5.4.5) by
averaging |h| per position over 400 frames each:
  - legacy frames (laptop / phone, 52 subcarriers): zero at positions 0..5, 32, 59..63 (= -32..-27, 0, +27..+31);
  - HT20 ESP-NOW probes (56 subcarriers): zero at positions 0..3, 32, 61..63 (= -32..-29, 0, +29..+31);
  - the classic ESP32-CAM, same frames: zero at positions 27..37, as above.
This matches the esp-csi/ESP-IDF description of the C5/C6 buffer (one LTF, subcarriers in index order).
``USEFUL_POS_C6`` = positions 33..58 (+1..+26) and 6..31 (-26..-1).

Other chips (C3, C5, C61, ...) return ``None``. Amplitude does not depend on the (imag, real) order, so a
swapped order on real hardware does not change the result.
"""

from __future__ import annotations

import numpy as np

USEFUL_POS: np.ndarray = np.array(list(range(1, 27)) + list(range(38, 64)), dtype=np.intp)
USEFUL_POS_C6: np.ndarray = np.array(list(range(33, 59)) + list(range(6, 32)), dtype=np.intp)

_LAYOUT = {"esp32": USEFUL_POS, "esp32s3": USEFUL_POS, "esp32c6": USEFUL_POS_C6}
_N_BYTES = 128


def decode_csi(hex_str: str, first_word_invalid: int = 0, chip: str = "esp32") -> np.ndarray | None:
    """Return float32 array of shape (52,) with ``|h|`` per useful subcarrier, or ``None``."""
    useful = _LAYOUT.get(chip)
    if useful is None:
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
        # First 4 bytes (positions 0 and 1) are garbage. On the classic layout position 0 is not kept, so
        # replace position 1 with its neighbour to keep 52 entries. On the C6 positions 0..1 are guard band.
        amp[1] = amp[2]
    return amp[useful]
