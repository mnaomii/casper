import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "ci" / "run_scenarios.py"
_s = importlib.util.spec_from_file_location("run_scenarios", _p)
rs = importlib.util.module_from_spec(_s)
_s.loader.exec_module(rs)


def ev(t, **data):
    return {"type": t, "data": data}


def test_normal_with_alert_fails():
    out = rs.check_scenario("normal", [ev("badge.swipe"), ev("door.cross"), ev("alert.tailgate")])
    assert out == ["unexpected alert.tailgate"]


def test_tailgate_without_alert_fails():
    assert rs.check_scenario("tailgate", [ev("door.cross")]) == ["missing alert.tailgate"]


def test_data_match():
    rs.SCENARIOS["_t"] = {"need": [("badge.swipe", "authorized", False)]}
    try:
        assert rs.check_scenario("_t", [ev("badge.swipe", authorized=True)]) == ["missing badge.swipe authorized=False"]
        assert rs.check_scenario("_t", [ev("badge.swipe", authorized=False)]) == []
    finally:
        del rs.SCENARIOS["_t"]


def test_all_satisfied():
    assert rs.check_scenario("normal", [ev("badge.swipe"), ev("door.cross")]) == []
    assert rs.check_scenario("ghost", [ev("alert.ghost")]) == []
    assert rs.check_scenario("blind", [ev("alert.sensing_blinded")]) == []
