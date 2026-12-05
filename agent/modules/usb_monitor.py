"""USB drive monitor agent module (card D3.1, contract 11.2).

Reports new removable drives as usb.inserted (with a salted volume serial hash)
and vanished ones as usb.removed. The raw serial is never emitted, logged or stored.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Callable

try:
    from modules.base import AgentModule
except ImportError:  # pragma: no cover - fallback when loaded without the agent on sys.path
    AgentModule = object

REPO_ROOT = Path(__file__).resolve().parents[2]  # monkeypatched by tests
STATE_PATH = Path(__file__).resolve().parents[1] / "state.json"  # shared with C's isolation; tests monkeypatch
USBSTOR_KEY = r"SYSTEM\CurrentControlSet\Services\USBSTOR"
USBSTOR_ALLOW = 3
USBSTOR_BLOCK = 4
STATE_KEY = "usbstor_start_prev"


def get_salt() -> str:
    salt = os.environ.get("BVL_SALT")
    if salt:
        return salt
    env_file = REPO_ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            if key.strip() == "BVL_SALT":
                value = value.strip().strip("'\"")
                if value:
                    return value
    raise RuntimeError("BVL_SALT not set")


def hash_serial(serial) -> str:
    if serial is None or serial == "":
        norm = "UNKNOWN"
    elif isinstance(serial, int):
        norm = f"{serial:08X}"
    else:
        norm = str(serial).strip().replace("-", "").replace(" ", "").upper() or "UNKNOWN"
    return hashlib.sha256((get_salt() + norm).encode("utf-8")).hexdigest()[:8]


def list_removable_drives() -> dict[str, str]:
    import psutil

    drives: dict[str, str] = {}
    for part in psutil.disk_partitions(all=False):
        if "removable" in (part.opts or "").lower():
            drives[part.mountpoint[:2]] = part.mountpoint
    return drives


def get_volume_info(drive: str) -> tuple[str, int | None]:
    if not sys.platform.startswith("win"):
        return ("", None)
    try:
        import ctypes

        label_buf = ctypes.create_unicode_buffer(261)
        fs_buf = ctypes.create_unicode_buffer(261)
        serial = ctypes.c_uint32(0)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            drive + "\\", label_buf, 261, ctypes.byref(serial), None, None, fs_buf, 261
        )
        if not ok:
            return ("", None)
        return (label_buf.value, serial.value)
    except Exception:  # noqa: BLE001
        return ("", None)


def _winreg():
    import winreg  # Windows only: imported here so Linux imports and CI keep working

    return winreg


def _read_state() -> dict:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_state(state: dict) -> None:
    tmp = STATE_PATH.with_name(STATE_PATH.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")  # no BOM
    os.replace(tmp, STATE_PATH)


def _get_start(reg) -> int:
    """Current USBSTOR Start value; 3 (allow) if the value is missing."""
    try:
        with reg.OpenKey(reg.HKEY_LOCAL_MACHINE, USBSTOR_KEY, 0, reg.KEY_READ) as key:
            return int(reg.QueryValueEx(key, "Start")[0])
    except FileNotFoundError:
        return USBSTOR_ALLOW


def _set_start(reg, value: int) -> None:
    with reg.OpenKey(reg.HKEY_LOCAL_MACHINE, USBSTOR_KEY, 0, reg.KEY_SET_VALUE) as key:
        reg.SetValueEx(key, "Start", 0, reg.REG_DWORD, int(value))


def _valid_start(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 4


def usb_block(args: dict) -> tuple[bool, str]:
    """Disable the USB mass-storage driver (blocks newly inserted sticks). Saves the prior value once."""
    try:
        reg = _winreg()
        old = _get_start(reg)
        state = _read_state()
        saved_now = False
        if not _valid_start(state.get(STATE_KEY)):
            # never save our own block value as the thing to restore
            state[STATE_KEY] = old if old != USBSTOR_BLOCK else USBSTOR_ALLOW
            _write_state(state)  # save BEFORE changing anything
            saved_now = True
        try:
            _set_start(reg, USBSTOR_BLOCK)
        except OSError:
            if saved_now:  # nothing changed, so do not leave a stale saved value
                state.pop(STATE_KEY, None)
                try:
                    _write_state(state)
                except OSError:
                    pass
            raise
        return True, f"USBSTOR Start {old} -> {USBSTOR_BLOCK}: new USB storage blocked"
    except (OSError, ImportError) as e:
        return False, f"cannot write registry: {e} (agent elevated?)"


def usb_unblock(args: dict) -> tuple[bool, str]:
    """Restore USBSTOR Start to the saved value (default 3) and drop the saved key."""
    try:
        reg = _winreg()
        state = _read_state()
        prev = state.get(STATE_KEY)
        if not _valid_start(prev):
            prev = USBSTOR_ALLOW
        _set_start(reg, prev)
        if STATE_KEY in state:
            state.pop(STATE_KEY)
            _write_state(state)
        return True, f"USBSTOR Start restored to {prev}"
    except (OSError, ImportError) as e:
        return False, f"cannot write registry: {e} (agent elevated?)"


class UsbMonitor(AgentModule):
    name = "usb_monitor"

    def __init__(self, host: str, cfg: dict, emit: Callable[[dict], None]) -> None:
        self.host = host
        self.cfg = cfg
        self.emit = emit
        get_salt()  # fail early if missing
        self._known = set(list_removable_drives())

    def tick(self) -> None:
        current = list_removable_drives()
        host = self.host
        for drive in current:
            if drive in self._known:
                continue
            label, serial = get_volume_info(drive)
            self.emit({
                "type": "usb.inserted", "layer": "digital", "severity": "info",
                "source": f"agent:{host}", "host": host,
                "title": f"USB drive {drive} inserted on {host}",
                "data": {
                    "drive": drive, "kind": "storage", "volume_label": label,
                    "volume_serial_hash": hash_serial(serial),
                },
            })
        for drive in self._known:
            if drive not in current:
                self.emit({
                    "type": "usb.removed", "layer": "digital", "severity": "info",
                    "source": f"agent:{host}", "host": host,
                    "title": f"USB drive {drive} removed from {host}",
                    "data": {"drive": drive},
                })
        self._known = set(current)

    def commands(self) -> dict:
        return {"usb_block": usb_block, "usb_unblock": usb_unblock}


MODULE = UsbMonitor
