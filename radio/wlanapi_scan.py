"""Native Windows WLAN API scanner (card D4.3b): fallback for radio/ap_scanner.py --backend wlanapi.

Calls WlanScan + WlanGetNetworkBssList from wlanapi.dll through ctypes. The structures below are
importable on Linux; WinDLL is touched only inside scan(), so parse_bss_list() runs in Linux tests.

Layout notes (checked against the Microsoft docs, 64-bit Windows):
- Win32 ULONG/LONG are always 32 bit, so the structures use c_uint32/c_int32, not c_ulong/c_long
  (c_ulong is 64 bit on Linux and would break the test layout). BOOLEAN is one unsigned byte.
- sizeof(WLAN_BSS_ENTRY) == 360 (8-byte aligned because of the ULONGLONG timestamps); the entries
  of WLAN_BSS_LIST start at offset 8, right after dwTotalSize and dwNumberOfItems.

Limit: WlanGetNetworkBssList carries no auth/cipher info, only the 802.11 privacy capability bit.
ap_scanner maps it to "Unknown-Secured" (not ranked), so this fallback detects unknown-BSSID clones
and open clones of a secured network, but not a WPA2-to-WPA downgrade clone.
Raw BSSIDs are returned in memory only; ap_scanner hashes them before anything leaves the laptop.
"""
from __future__ import annotations

import ctypes
import sys
import time
from ctypes import POINTER, Structure, byref, c_int32, c_uint16, c_uint32, c_uint64, c_ubyte, c_void_p

CAP_PRIVACY = 0x0010
DOT11_BSS_TYPE_ANY = 3
WLAN_CLIENT_VERSION_2 = 2


class DOT11_SSID(Structure):
    _fields_ = [("uSSIDLength", c_uint32), ("ucSSID", c_ubyte * 32)]


class WLAN_RATE_SET(Structure):
    _fields_ = [("uRateSetLength", c_uint32), ("usRateSet", c_uint16 * 126)]


class WLAN_BSS_ENTRY(Structure):
    _fields_ = [
        ("dot11Ssid", DOT11_SSID),
        ("uPhyId", c_uint32),
        ("dot11Bssid", c_ubyte * 6),
        ("dot11BssType", c_uint32),  # enum DOT11_BSS_TYPE
        ("dot11BssPhyType", c_uint32),  # enum DOT11_PHY_TYPE
        ("lRssi", c_int32),
        ("uLinkQuality", c_uint32),
        ("bInRegDomain", c_ubyte),  # BOOLEAN
        ("usBeaconPeriod", c_uint16),
        ("ullTimestamp", c_uint64),
        ("ullHostTimestamp", c_uint64),
        ("usCapabilityInformation", c_uint16),
        ("ulChCenterFrequency", c_uint32),  # kHz
        ("wlanRateSet", WLAN_RATE_SET),
        ("ulIeOffset", c_uint32),  # relative to the start of this entry
        ("ulIeSize", c_uint32),
    ]


class WLAN_BSS_LIST_HEADER(Structure):
    """WLAN_BSS_LIST without its variable-length wlanBssEntries array."""
    _fields_ = [("dwTotalSize", c_uint32), ("dwNumberOfItems", c_uint32)]


class GUID(Structure):
    _fields_ = [("Data1", c_uint32), ("Data2", c_uint16), ("Data3", c_uint16), ("Data4", c_ubyte * 8)]


class WLAN_INTERFACE_INFO(Structure):
    _fields_ = [("InterfaceGuid", GUID), ("strInterfaceDescription", c_uint16 * 256),  # WCHAR[256]
                ("isState", c_uint32)]


class WLAN_INTERFACE_INFO_LIST(Structure):
    _fields_ = [("dwNumberOfItems", c_uint32), ("dwIndex", c_uint32),
                ("InterfaceInfo", WLAN_INTERFACE_INFO * 1)]


ENTRIES_OFFSET = 8  # == WLAN_BSS_LIST.wlanBssEntries offset (entry alignment 8)


def parse_bss_list(buf: bytes) -> list[dict]:
    """Pure: parse a copied WLAN_BSS_LIST buffer into plain dicts (raw BSSIDs, in memory only)."""
    if len(buf) < ENTRIES_OFFSET:
        return []
    count = int.from_bytes(buf[4:8], "little")
    size = ctypes.sizeof(WLAN_BSS_ENTRY)
    out = []
    for i in range(count):
        start = ENTRIES_OFFSET + i * size
        if start + size > len(buf):
            break  # truncated buffer: keep what is complete
        e = WLAN_BSS_ENTRY.from_buffer_copy(buf, start)
        n = min(int(e.dot11Ssid.uSSIDLength), 32)
        out.append({
            "ssid": bytes(e.dot11Ssid.ucSSID[:n]).decode("utf-8", errors="replace"),
            "bssid": ":".join(f"{b:02x}" for b in e.dot11Bssid),
            "rssi": int(e.lRssi),
            "freq_khz": int(e.ulChCenterFrequency),
            "privacy": bool(e.usCapabilityInformation & CAP_PRIVACY),
        })
    return out


def _load_wlanapi():
    dll = ctypes.WinDLL("wlanapi.dll")
    dll.WlanOpenHandle.argtypes = [c_uint32, c_void_p, POINTER(c_uint32), POINTER(c_void_p)]
    dll.WlanOpenHandle.restype = c_uint32
    dll.WlanEnumInterfaces.argtypes = [c_void_p, c_void_p, POINTER(POINTER(WLAN_INTERFACE_INFO_LIST))]
    dll.WlanEnumInterfaces.restype = c_uint32
    dll.WlanScan.argtypes = [c_void_p, POINTER(GUID), c_void_p, c_void_p, c_void_p]
    dll.WlanScan.restype = c_uint32
    dll.WlanGetNetworkBssList.argtypes = [c_void_p, POINTER(GUID), c_void_p, c_uint32, c_int32, c_void_p,
                                          POINTER(POINTER(WLAN_BSS_LIST_HEADER))]
    dll.WlanGetNetworkBssList.restype = c_uint32
    dll.WlanFreeMemory.argtypes = [c_void_p]
    dll.WlanFreeMemory.restype = None
    dll.WlanCloseHandle.argtypes = [c_void_p, c_void_p]
    dll.WlanCloseHandle.restype = c_uint32
    return dll


def _check(rc: int, call: str) -> None:
    if rc != 0:  # ERROR_SUCCESS; e.g. 5 = access denied (Location off), 1062 = WLAN service stopped
        raise OSError(rc, f"{call} failed with Win32 error {rc}")


def scan(wait_s: float = 4.0) -> list[dict]:
    """Trigger a scan on the first WLAN interface and return parse_bss_list() of the BSS list."""
    if sys.platform != "win32":
        raise RuntimeError("wlanapi only on Windows")
    dll = _load_wlanapi()
    negotiated = c_uint32()
    handle = c_void_p()
    _check(dll.WlanOpenHandle(WLAN_CLIENT_VERSION_2, None, byref(negotiated), byref(handle)), "WlanOpenHandle")
    ifaces = POINTER(WLAN_INTERFACE_INFO_LIST)()
    bss = POINTER(WLAN_BSS_LIST_HEADER)()
    try:
        _check(dll.WlanEnumInterfaces(handle, None, byref(ifaces)), "WlanEnumInterfaces")
        if ifaces.contents.dwNumberOfItems == 0:
            return []
        guid = GUID.from_buffer_copy(ifaces.contents.InterfaceInfo[0].InterfaceGuid)
        _check(dll.WlanScan(handle, byref(guid), None, None, None), "WlanScan")
        time.sleep(wait_s)
        _check(dll.WlanGetNetworkBssList(handle, byref(guid), None, DOT11_BSS_TYPE_ANY, 0, None, byref(bss)),
               "WlanGetNetworkBssList")
        raw = ctypes.string_at(bss, bss.contents.dwTotalSize)
        return parse_bss_list(raw)
    finally:
        if bss:
            dll.WlanFreeMemory(bss)
        if ifaces:
            dll.WlanFreeMemory(ifaces)
        dll.WlanCloseHandle(handle, None)
