import importlib
import types

import bvl.rules as rules


def _run(table=None):
    """Execute the registry module body (optionally with another table) and return its namespace."""
    src = open(rules.__file__, encoding="utf-8").read()
    if table is not None:
        src = src.replace('("tamper", "TamperRule"),', ",".join(map(repr, table)) + ",")
        src = src.replace('("badge_vs_body", "BadgeVsBodyRule"),', "")
        src = src.replace('("usb_vs_body", "UsbVsBodyRule"),', "")
        src = src.replace('("radio", "RadioRule"),', "")
        src = src.replace('("login_vs_body", "LoginVsBodyRule"),', "")
        src = src.replace('("bruteforce", "BruteforceRule"),', "")
        src = src.replace('("exfil", "ExfilRule"),', "")
    ns = {}
    exec(compile(src, "registry", "exec"), ns)
    return ns


def test_real_registry_loads_tamper_and_usb():
    assert [r.name for r in importlib.reload(rules).RULES] == ["tamper", "badge_vs_body", "usb_vs_body", "radio", "login_vs_body", "exfil", "bruteforce"]
    assert rules.LOAD_ERRORS == {}


def test_missing_module_is_skipped(caplog):
    with caplog.at_level("WARNING", logger="bvl"):
        ns = _run([("nope_missing", "X")])
    assert ns["RULES"] == [] and "nope_missing" in ns["LOAD_ERRORS"]
    assert "rule nope_missing not loaded" in caplog.text


def test_fake_module(monkeypatch):
    class TamperRule:
        name = "fake"
    monkeypatch.setattr(importlib, "import_module", lambda n: types.SimpleNamespace(TamperRule=TamperRule))
    assert [r.name for r in _run()["RULES"]] == ["fake"]
