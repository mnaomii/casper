import numpy as np

from bvl.ingest.csi_decode import USEFUL_POS, decode_csi
from bvl.ingest.parser import CsiRecord, parse_line
from bvl.sensing.synth import synth_lines


def _hex_with(pairs: dict[int, tuple[int, int]], fill: tuple[int, int] = (1, 1)) -> str:
    """128 bytes; pairs maps position -> (imag, real)."""
    b = []
    for p in range(64):
        imag, real = pairs.get(p, fill)
        b += [imag & 0xFF, real & 0xFF]
    return bytes(b).hex()


def test_synth_line_decodes():
    rec = next(parse_line(line) for _, line in synth_lines([], 0.5) if line.startswith("CSI,"))
    assert isinstance(rec, CsiRecord)
    amps = decode_csi(rec.hex, rec.first_word_invalid)
    assert amps.shape == (52,)
    assert amps.dtype == np.float32
    assert np.all(amps > 0)
    assert np.all(amps < 127 * 1.5)


def test_hand_vector():
    amps = decode_csi(_hex_with({5: (3, 4)}))
    assert amps[4] == 5.0          # position 5 is USEFUL_POS index 4


def test_guard_positions_dropped():
    assert len(USEFUL_POS) == 52
    assert 0 not in USEFUL_POS
    assert not any(27 <= p <= 37 for p in USEFUL_POS)


def test_first_word_invalid():
    hex_str = _hex_with({1: (50, 50), 2: (3, 4)})
    ok = decode_csi(hex_str, 0)
    bad = decode_csi(hex_str, 1)
    assert ok[0] != bad[0]
    assert bad[0] == bad[1] == 5.0
    np.testing.assert_array_equal(ok[1:], bad[1:])


def test_rejects():
    assert decode_csi("00" * 100) is None
    assert decode_csi(_hex_with({}), chip="esp32c6") is None
    assert decode_csi("zz") is None
    assert decode_csi("abc") is None


def test_longer_input_uses_first_128_bytes():
    hex_str = _hex_with({5: (3, 4)})
    np.testing.assert_array_equal(decode_csi(hex_str + "7f" * 64), decode_csi(hex_str))


def test_negative_bytes():
    amps = decode_csi(_hex_with({5: (-3, -4)}))
    assert amps[4] == 5.0


def test_s3_supported():
    assert decode_csi(_hex_with({}), chip="esp32s3") is not None
