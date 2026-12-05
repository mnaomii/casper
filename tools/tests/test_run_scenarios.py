import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "ci" / "run_scenarios.py"
_s = importlib.util.spec_from_file_location("run_scenarios", _p)
rs = importlib.util.module_from_spec(_s)
_s.loader.exec_module(rs)


def ev(t, **data):
    return {"type": t, "data": data}


def test_normal_with_alert_fails():
    out = rs.check_scenario("normal", [ev("auth.login", decision="allow"), ev("alert.tailgate")])
    assert out == ["unexpected alert.tailgate"]


def test_tailgate_without_alert_fails():
    assert rs.check_scenario("tailgate", [ev("door.cross")]) == ["missing alert.tailgate"]


def test_wrong_decision_fails():
    out = rs.check_scenario("empty_room", [ev("alert.login_no_body"), ev("auth.login", decision="allow")])
    assert out == ["missing auth.login decision=deny"]


def test_all_satisfied():
    assert rs.check_scenario("normal", [ev("auth.login", decision="allow")]) == []
    assert rs.check_scenario("ghost_usb", [ev("alert.ghost"), ev("alert.usb_intrusion")]) == []
    assert rs.check_scenario("blind", [ev("alert.sensing_blinded")]) == []
