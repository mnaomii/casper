import pytest

from bvl.sensing.calibration import HysteresisBank, LinkHysteresis, robust_baseline, zscore
from bvl.sensing.synth import LINKS


def t(k: int) -> float:
    return round(0.1 * k, 3)


def _activate(h: LinkHysteresis) -> None:
    for k in range(4):
        h.update(6.0, t(k))
    assert h.active


def test_robust_baseline():
    assert robust_baseline([1, 2, 3, 4, 100]) == (3.0, pytest.approx(1.4826))


def test_zscore():
    assert zscore(0.05, 0.01, 0.002) == pytest.approx(20.0)
    assert zscore(0.05, 0.01, 0.0001) == pytest.approx(40.0)     # eps floor
    assert zscore(0.0, 0.01, 0.002) < 0


def test_turn_on():
    h = LinkHysteresis()
    assert [h.update(6.0, t(k)) for k in range(3)] == [False, False, False]
    assert h.update(6.0, t(3)) is True


def test_glitch_resets_on_timer():
    h = LinkHysteresis()
    h.update(6.0, t(0))
    h.update(6.0, t(1))
    h.update(1.0, t(2))
    states = {k: h.update(6.0, t(k)) for k in range(3, 7)}
    assert states == {3: False, 4: False, 5: False, 6: True}


def test_turn_off():
    h = LinkHysteresis()
    _activate(h)
    for k in range(10, 25):
        assert h.update(2.0, t(k)) is True, k
    assert h.update(2.0, t(25)) is False


def test_turn_off_interrupted():
    h = LinkHysteresis()
    _activate(h)
    for k in range(10, 21):
        h.update(2.0, t(k))
    assert h.update(4.0, t(21)) is True
    for k in range(22, 37):
        assert h.update(2.0, t(k)) is True, k
    assert h.update(2.0, t(37)) is False


def test_none_keeps_state_and_resets_timers():
    h = LinkHysteresis()
    h.update(6.0, t(0))
    h.update(6.0, t(1))
    assert h.update(None, t(2)) is False
    h.update(6.0, t(3))
    assert h.update(6.0, t(5)) is False      # timer restarted at 0.3
    assert h.update(6.0, t(6)) is True
    assert h.update(None, t(7)) is True


def test_between_thresholds_never_turns_on():
    h = LinkHysteresis()
    assert not any(h.update(4.0, t(k)) for k in range(50))


def test_bank():
    bank = HysteresisBank(LINKS, z_on=5.0, z_off=3.0, z_on_s=0.3, z_off_s=1.5, eps=0.001, window_s=1.0)
    out = bank.update({"0-1": 6.0}, 0.0)
    assert set(out) == set(LINKS)
    assert not any(out.values())
    for k in range(1, 4):
        out = bank.update({"0-1": 6.0, "1-2": None}, t(k))
    assert out["0-1"] is True
    assert sum(out.values()) == 1


def test_defaults_match_room_yaml():
    h = LinkHysteresis()
    assert (h.z_on, h.z_off, h.on_s, h.off_s) == (5.0, 3.0, 0.3, 1.5)
