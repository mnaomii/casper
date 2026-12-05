import ctypes
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from radio import ap_scanner, wlanapi_scan  # noqa: E402
from radio.wlanapi_scan import WLAN_BSS_ENTRY, parse_bss_list  # noqa: E402


@pytest.fixture(autouse=True)
def salt(monkeypatch):
    monkeypatch.setenv("BVL_SALT", "testsalt")


def entry(ssid: bytes, bssid: bytes, rssi: int, freq: int, cap: int) -> WLAN_BSS_ENTRY:
    e = WLAN_BSS_ENTRY()
    e.dot11Ssid.uSSIDLength = len(ssid)
    e.dot11Ssid.ucSSID[: len(ssid)] = list(ssid)
    e.dot11Bssid[:] = list(bssid)
    e.lRssi = rssi
    e.ulChCenterFrequency = freq
    e.usCapabilityInformation = cap
    return e


def bss_list(*entries: WLAN_BSS_ENTRY) -> bytes:
    body = b"".join(bytes(e) for e in entries)
    total = 8 + len(body)
    return total.to_bytes(4, "little") + len(entries).to_bytes(4, "little") + body


def two_entry_buf() -> bytes:
    return bss_list(entry(b"BVL-Corp", bytes.fromhex("deadbeef0001"), -55, 2437000, 0x0431),
                    entry(b"Cafe", bytes.fromhex("020000000002"), -70, 5180000, 0x0401))


def test_struct_layout_matches_win64():
    # Microsoft docs layout on 64-bit Windows: sizeof(WLAN_BSS_ENTRY) == 360
    assert ctypes.sizeof(WLAN_BSS_ENTRY) == 360
    off = {name: getattr(WLAN_BSS_ENTRY, name).offset for name, _ in WLAN_BSS_ENTRY._fields_}
    assert off["uPhyId"] == 36 and off["dot11Bssid"] == 40 and off["dot11BssType"] == 48
    assert off["lRssi"] == 56 and off["bInRegDomain"] == 64 and off["usBeaconPeriod"] == 66
    assert off["ullTimestamp"] == 72 and off["usCapabilityInformation"] == 88
    assert off["ulChCenterFrequency"] == 92 and off["wlanRateSet"] == 96
    assert off["ulIeOffset"] == 352 and off["ulIeSize"] == 356
    assert ctypes.sizeof(wlanapi_scan.WLAN_INTERFACE_INFO) == 532


def test_parse_bss_list_two_entries():
    out = parse_bss_list(two_entry_buf())
    assert len(out) == 2
    assert out[0] == {"ssid": "BVL-Corp", "bssid": "de:ad:be:ef:00:01", "rssi": -55,
                      "freq_khz": 2437000, "privacy": True}
    assert out[1]["ssid"] == "Cafe" and out[1]["privacy"] is False and out[1]["freq_khz"] == 5180000


def test_parse_bss_list_short_or_truncated():
    assert parse_bss_list(b"") == []
    buf = two_entry_buf()
    assert len(parse_bss_list(buf[:-10])) == 1  # second entry incomplete: dropped


def test_parse_bad_utf8_ssid_replaced():
    out = parse_bss_list(bss_list(entry(b"\xffX", bytes(6), -60, 2412000, 0)))
    assert out[0]["ssid"] == "�X"


@pytest.mark.skipif(sys.platform == "win32", reason="non-Windows behaviour")
def test_scan_raises_off_windows():
    with pytest.raises(RuntimeError, match="wlanapi only on Windows"):
        wlanapi_scan.scan(wait_s=0)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_scan_windows_smoke():
    assert isinstance(wlanapi_scan.scan(wait_s=0.1), list)


def test_import_on_linux_subprocess():
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0,'.'); import radio.wlanapi_scan"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_scan_wlanapi_converts_to_ap(monkeypatch):
    raw = parse_bss_list(two_entry_buf()) + [
        {"ssid": "", "bssid": "02:00:00:00:00:03", "rssi": -80, "freq_khz": 2412000, "privacy": True}]
    monkeypatch.setattr(wlanapi_scan, "scan", lambda wait_s=4.0: raw)
    aps = ap_scanner.scan_wlanapi()
    assert [(a.ssid, a.bssid, a.channel, a.security, a.rssi) for a in aps] == [
        ("BVL-Corp", "de:ad:be:ef:00:01", 6, "Unknown-Secured", -55),
        ("Cafe", "02:00:00:00:00:02", 36, "Open", -70)]


def test_unknown_secured_clone_flags_unknown_bssid_only(monkeypatch):
    protected = [{"ssid": "BVL-Corp", "known_bssids": ["aa:bb:cc:dd:ee:ff"], "security": "WPA2-Personal"}]
    ours = ap_scanner.Ap("BVL-Corp", "aa:bb:cc:dd:ee:ff", 6, "Unknown-Secured", -40)
    clone = ap_scanner.Ap("BVL-Corp", "de:ad:be:ef:00:01", 6, "Unknown-Secured", -40)
    open_ours = ap_scanner.Ap("BVL-Corp", "aa:bb:cc:dd:ee:ff", 6, "Open", -40)
    rogues = ap_scanner.evaluate_aps([ours, clone, open_ours], protected)
    assert [(r["bssid"], r["reason"]) for r in rogues] == [
        ("de:ad:be:ef:00:01", "unknown_bssid"), ("aa:bb:cc:dd:ee:ff", "weaker_security")]


def test_wlanapi_backend_off_windows_is_graceful(monkeypatch, capsys):
    if sys.platform == "win32":
        pytest.skip("non-Windows behaviour")
    calls = []
    rc = ap_scanner.main(["--backend", "wlanapi", "--once", "--dry-run"],
                         post=lambda *a: calls.append(a) or 200)
    assert rc == 0 and calls == []


class FakeDll:
    """Stands in for wlanapi.dll: fills the out-pointers the way Windows does and records frees."""

    def __init__(self, n_ifaces=1):
        self.calls, self.freed, self.keep = [], [], []
        self.n_ifaces = n_ifaces

    def WlanOpenHandle(self, ver, res, negotiated, handle):
        self.calls.append("open")
        handle._obj.value = 1234
        return 0

    def WlanEnumInterfaces(self, h, res, pp):
        self.calls.append("enum")
        lst = wlanapi_scan.WLAN_INTERFACE_INFO_LIST(dwNumberOfItems=self.n_ifaces)
        lst.InterfaceInfo[0].InterfaceGuid.Data1 = 0xCAFE
        self.keep.append(lst)
        pp._obj.contents = lst
        return 0

    def WlanScan(self, h, guid, ssid, ie, res):
        self.calls.append(("scan", guid._obj.Data1))
        return 0

    def WlanGetNetworkBssList(self, h, guid, ssid, bss_type, sec, res, pp):
        self.calls.append(("bss", bss_type))
        buf = ctypes.create_string_buffer(two_entry_buf())
        self.keep.append(buf)
        pp._obj.contents = wlanapi_scan.WLAN_BSS_LIST_HEADER.from_buffer(buf)
        return 0

    def WlanFreeMemory(self, p):
        self.freed.append(p)

    def WlanCloseHandle(self, h, res):
        self.calls.append("close")
        return 0


def test_scan_flow_with_fake_dll(monkeypatch):
    fake = FakeDll()
    monkeypatch.setattr(wlanapi_scan.sys, "platform", "win32")
    monkeypatch.setattr(wlanapi_scan, "_load_wlanapi", lambda: fake)
    out = wlanapi_scan.scan(wait_s=0)
    assert [r["ssid"] for r in out] == ["BVL-Corp", "Cafe"]
    assert fake.calls == ["open", "enum", ("scan", 0xCAFE), ("bss", 3), "close"]
    assert len(fake.freed) == 2  # BSS list and interface list


def test_scan_frees_and_closes_on_error(monkeypatch):
    fake = FakeDll()
    fake.WlanScan = lambda *a: 5  # ERROR_ACCESS_DENIED (Location off)
    monkeypatch.setattr(wlanapi_scan.sys, "platform", "win32")
    monkeypatch.setattr(wlanapi_scan, "_load_wlanapi", lambda: fake)
    with pytest.raises(OSError):
        wlanapi_scan.scan(wait_s=0)
    assert fake.calls[-1] == "close" and len(fake.freed) == 1


def test_scan_no_interface_returns_empty(monkeypatch):
    fake = FakeDll(n_ifaces=0)
    monkeypatch.setattr(wlanapi_scan.sys, "platform", "win32")
    monkeypatch.setattr(wlanapi_scan, "_load_wlanapi", lambda: fake)
    assert wlanapi_scan.scan(wait_s=0) == []
    assert fake.calls == ["open", "enum", "close"]
