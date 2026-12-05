"""USB drive monitor agent module (card D3.1, contract 11.2).

Reports new removable drives as usb.inserted (with a salted volume serial hash)
and vanished ones as usb.removed. The raw serial is never emitted, logged or stored.
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path
from typing import Callable

try:
    from modules.base import AgentModule
except ImportError:  # pragma: no cover - fallback when loaded without the agent on sys.path
    AgentModule = object

REPO_ROOT = Path(__file__).resolve().parents[2]  # monkeypatched by tests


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
        return {}


MODULE = UsbMonitor
