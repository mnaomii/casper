import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules import usb_monitor  # noqa: E402
from modules.usb_monitor import UsbMonitor, hash_serial  # noqa: E402


@pytest.fixture(autouse=True)
def salt(monkeypatch):
    monkeypatch.setenv("BVL_SALT", "testsalt")


def _make(monkeypatch, states):
    """states: list of drive dicts returned by successive list_removable_drives calls."""
    it = iter(states)
    last = {}

    def fake():
        nonlocal last
        try:
            last = next(it)
        except StopIteration:
            pass
        return dict(last)

    monkeypatch.setattr(usb_monitor, "list_removable_drives", fake)
    calls = []

    def vol(drive):
        calls.append(drive)
        return ("DEMO", 0x1A2B3C4D)

    monkeypatch.setattr(usb_monitor, "get_volume_info", vol)
    events = []
    return UsbMonitor("DESK-01", {}, events.append), events, calls


def test_a_hash_vectors():
    assert hash_serial(0x1A2B3C4D) == "d2b7d9cb"
    assert hash_serial("1a2b-3c4d") == "d2b7d9cb"
    assert hash_serial(None) == hash_serial("UNKNOWN")


def test_b_baseline_not_reported(monkeypatch):
    m, events, calls = _make(monkeypatch, [{"E:": "E:\\"}, {"E:": "E:\\"}])
    m.tick()
    assert events == [] and calls == []


def test_c_inserted(monkeypatch):
    m, events, calls = _make(monkeypatch, [{}, {"F:": "F:\\"}, {"F:": "F:\\"}])
    m.tick()
    assert len(events) == 1
    e = events[0]
    assert e["type"] == "usb.inserted" and e["host"] == "DESK-01"
    assert e["layer"] == "digital" and e["severity"] == "info" and e["source"] == "agent:DESK-01"
    assert e["title"] == "USB drive F: inserted on DESK-01"
    assert e["data"] == {"drive": "F:", "kind": "storage", "volume_label": "DEMO",
                         "volume_serial_hash": hash_serial(0x1A2B3C4D)}
    m.tick()
    assert len(events) == 1 and calls == ["F:"]


def test_d_removed(monkeypatch):
    m, events, _ = _make(monkeypatch, [{}, {"F:": "F:\\"}, {}])
    m.tick()
    m.tick()
    assert len(events) == 2
    assert events[1]["type"] == "usb.removed"
    assert events[1]["data"] == {"drive": "F:"}
    assert events[1]["title"] == "USB drive F: removed from DESK-01"


def test_e_missing_salt(monkeypatch, tmp_path):
    monkeypatch.delenv("BVL_SALT")
    monkeypatch.setattr(usb_monitor, "REPO_ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="BVL_SALT not set"):
        UsbMonitor("DESK-01", {}, lambda e: None)


def test_e2_env_file_fallback(monkeypatch, tmp_path):
    monkeypatch.delenv("BVL_SALT")
    monkeypatch.setattr(usb_monitor, "REPO_ROOT", tmp_path)
    (tmp_path / ".env").write_text("# c\nOTHER=1\nBVL_SALT='testsalt'\n", encoding="utf-8")
    assert usb_monitor.get_salt() == "testsalt"
    assert hash_serial(0x1A2B3C4D) == "d2b7d9cb"


def test_f_commands(monkeypatch):
    monkeypatch.setattr(usb_monitor, "list_removable_drives", lambda: {})
    assert UsbMonitor("DESK-01", {}, lambda e: None).commands() == {}


def test_g_no_raw_serial(monkeypatch):
    m, events, _ = _make(monkeypatch, [{}, {"F:": "F:\\"}, {}])
    m.tick()
    m.tick()
    assert "1A2B3C4D" not in repr(events).upper()


def test_get_volume_info_non_windows():
    if not sys.platform.startswith("win"):
        assert usb_monitor.get_volume_info("E:") == ("", None)


def test_loads_through_module_loader(monkeypatch):
    from module_loader import load_modules

    monkeypatch.setattr(usb_monitor, "list_removable_drives", lambda: {})
    events = []
    loaded = load_modules(["usb_monitor"], "DESK-01", {}, events.append)
    assert len(loaded) == 1 and isinstance(loaded[0], UsbMonitor)
