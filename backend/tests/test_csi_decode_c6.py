"""ESP32-C6 CSI layout (card A1.14): subcarriers -32..+31 in ascending order, DC at position 32."""

import numpy as np

from bvl.ingest.csi_decode import USEFUL_POS, USEFUL_POS_C6, decode_csi
from bvl.ingest.parser import CsiRecord, parse_line

# Real lines from our ESP32-C6 mini (node 1 in the 2026-12-05 test, ESP-IDF v5.4.5, firmware with the #345 fixes).
C6_HT_PROBE = (
    "CSI,1,0,205959,-42,-90,11,0,0,0,6,30167433,0,128,"
    "000000000000000005e908ea0bea0deb0eea10eb12ec13ed15ed16ef16ef17f217f117f218f217f219f317f317f118f418f319f118"
    "f118f21af31bf219f21af400001af51bf41af519f619f918f816f817f716f918f817f716f616f614f615f615f516f717f717f816f8"
    "16f916fc17fd16fe1400140213021204000000000000"
)
C6_LEGACY_LAPTOP = (
    "CSI,1,2,4264,-25,-91,12,0,0,0,6,498226445,0,128,"
    "00000000000000000000000013101210100e0e0d0a0b06090108fc06f705f205ed06ea06e608e40ae30ce30de40fe70ee80eeb0bef"
    "08f204f6fef8f8fbf1fce90000fddefbdbfad8f9d9f8daf7def8e2f8e7faebfcf100f503f908fc0cfe1100150119011b001dff1eff"
    "1dfe1bfe18fe15ff11000c0100000000000000000000"
)


def _amp64(hex_str: str) -> np.ndarray:
    b = np.frombuffer(bytes.fromhex(hex_str)[:128], dtype=np.int8).astype(np.float32)
    return np.hypot(b[0::2], b[1::2])


def test_c6_positions():
    assert len(USEFUL_POS_C6) == 52
    assert 32 not in USEFUL_POS_C6                       # DC
    assert not any(p <= 5 or p >= 59 for p in USEFUL_POS_C6)   # guard bands of a legacy frame
    # same subcarriers, same order as the classic layout: classic position p is subcarrier p (p < 32) or p - 64
    sub_classic = [p if p < 32 else p - 64 for p in USEFUL_POS]
    sub_c6 = [p - 32 for p in USEFUL_POS_C6]
    assert sub_classic == sub_c6


def test_real_c6_lines_decode_without_guard_zeros():
    for line in (C6_HT_PROBE, C6_LEGACY_LAPTOP):
        rec = parse_line(line)
        assert isinstance(rec, CsiRecord) and rec.node == 1
        amps = decode_csi(rec.hex, rec.first_word_invalid, chip="esp32c6")
        assert amps is not None and amps.shape == (52,)
        assert np.all(amps > 0), "a guard or DC position leaked into the C6 output"


def test_classic_layout_on_c6_data_is_wrong():
    # the bug A1.14 fixes: decoding C6 data with the classic layout picks up guard-band zeros
    rec = parse_line(C6_LEGACY_LAPTOP)
    amps = decode_csi(rec.hex, rec.first_word_invalid, chip="esp32")
    assert np.count_nonzero(amps == 0) >= 5


def test_c6_mapping_matches_raw_positions():
    rec = parse_line(C6_HT_PROBE)
    amps = decode_csi(rec.hex, 0, chip="esp32c6")
    raw = _amp64(rec.hex)
    assert amps[0] == raw[33]      # subcarrier +1
    assert amps[25] == raw[58]     # subcarrier +26
    assert amps[26] == raw[6]      # subcarrier -26
    assert amps[51] == raw[31]     # subcarrier -1
