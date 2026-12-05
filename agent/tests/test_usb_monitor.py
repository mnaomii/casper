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
    assert set(UsbMonitor("DESK-01", {}, lambda e: None).commands()) == {"usb_block", "usb_unblock"}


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


# ---------------------------------------------------------------- D3.4 block/unblock
import json  # noqa: E402


class FakeWinreg:
    HKEY_LOCAL_MACHINE = "HKLM"
    KEY_READ = 1
    KEY_SET_VALUE = 2
    REG_DWORD = 4

    def __init__(self, start=3, error=None):
        self.values = {} if start is None else {"Start": start}
        self.error = error

    def OpenKey(self, root, path, reserved=0, access=0):  # noqa: N802
        if self.error:
            raise self.error
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def QueryValueEx(self, key, name):  # noqa: N802
        if name not in self.values:
            raise FileNotFoundError(name)
        return (self.values[name], 4)

    def SetValueEx(self, key, name, r, typ, value):  # noqa: N802
        self.values[name] = value


@pytest.fixture
def reg_env(monkeypatch, tmp_path):
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"other": 1}))
    monkeypatch.setattr(usb_monitor, "STATE_PATH", state)

    def install(fake):
        monkeypatch.setattr(usb_monitor, "_winreg", lambda: fake)
        return fake

    return install, state


def test_block_saves_prev_and_sets_4(reg_env):
    install, state = reg_env
    fake = install(FakeWinreg(3))
    ok, msg = usb_monitor.usb_block({})
    assert ok and "3 -> 4" in msg
    assert fake.values["Start"] == 4
    data = json.loads(state.read_text())
    assert data["usbstor_start_prev"] == 3 and data["other"] == 1


def test_block_twice_keeps_original_prev(reg_env):
    install, state = reg_env
    install(FakeWinreg(3))
    usb_monitor.usb_block({})
    usb_monitor.usb_block({})
    assert json.loads(state.read_text())["usbstor_start_prev"] == 3


def test_block_when_already_4_without_state_restores_to_3(reg_env):
    install, state = reg_env
    fake = install(FakeWinreg(4))
    assert usb_monitor.usb_block({})[0]
    assert json.loads(state.read_text())["usbstor_start_prev"] == 3
    usb_monitor.usb_unblock({})
    assert fake.values["Start"] == 3


def test_block_missing_value_defaults_to_3(reg_env):
    install, state = reg_env
    install(FakeWinreg(None))
    assert usb_monitor.usb_block({})[0]
    assert json.loads(state.read_text())["usbstor_start_prev"] == 3


def test_unblock_restores_and_removes_key(reg_env):
    install, state = reg_env
    fake = install(FakeWinreg(3))
    usb_monitor.usb_block({})
    ok, msg = usb_monitor.usb_unblock({})
    assert ok and "restored to 3" in msg
    assert fake.values["Start"] == 3
    data = json.loads(state.read_text())
    assert "usbstor_start_prev" not in data and data["other"] == 1


def test_unblock_restores_non_default_prev(reg_env):
    install, state = reg_env
    fake = install(FakeWinreg(2))
    usb_monitor.usb_block({})
    usb_monitor.usb_unblock({})
    assert fake.values["Start"] == 2


def test_unblock_without_state_key_restores_3(reg_env):
    install, state = reg_env
    fake = install(FakeWinreg(4))
    ok, _ = usb_monitor.usb_unblock({})
    assert ok and fake.values["Start"] == 3
    assert json.loads(state.read_text()) == {"other": 1}


def test_unblock_ignores_garbage_saved_value(reg_env):
    install, state = reg_env
    state.write_text(json.dumps({"usbstor_start_prev": "evil"}))
    fake = install(FakeWinreg(4))
    assert usb_monitor.usb_unblock({})[0]
    assert fake.values["Start"] == 3


def test_missing_state_file_is_fine(reg_env):
    install, state = reg_env
    state.unlink()
    fake = install(FakeWinreg(3))
    assert usb_monitor.usb_block({})[0] and fake.values["Start"] == 4
    assert usb_monitor.usb_unblock({})[0] and fake.values["Start"] == 3


def test_permission_error_reports_elevated_and_leaves_no_state(reg_env):
    install, state = reg_env
    install(FakeWinreg(3, error=PermissionError("denied")))
    ok, msg = usb_monitor.usb_block({})
    assert not ok and "elevated" in msg
    assert "usbstor_start_prev" not in json.loads(state.read_text())
    ok, msg = usb_monitor.usb_unblock({})
    assert not ok and "elevated" in msg


def test_write_failure_rolls_back_saved_prev(reg_env):
    install, state = reg_env

    class WriteFails(FakeWinreg):
        def SetValueEx(self, *a):  # noqa: N802
            raise PermissionError("denied")

    install(WriteFails(3))
    ok, msg = usb_monitor.usb_block({})
    assert not ok and "elevated" in msg
    assert "usbstor_start_prev" not in json.loads(state.read_text())


def test_no_winreg_on_linux_returns_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(usb_monitor, "STATE_PATH", tmp_path / "state.json")
    ok, msg = usb_monitor.usb_block({})
    assert ok is False and "elevated" in msg


def test_commands_expose_block_unblock(monkeypatch):
    monkeypatch.setattr(usb_monitor, "list_removable_drives", lambda: {})
    cmds = UsbMonitor("H", {}, lambda e: None).commands()
    assert set(cmds) == {"usb_block", "usb_unblock"}
