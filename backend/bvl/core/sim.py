"""Scripted demo scenarios for sim mode (card B1.9b, contract §20)."""
import asyncio


def _ev(at, type_, source, title=None, severity="info", **fields):
    return {"at": at, "kind": "event", "event": {"type": type_, "source": source, "severity": severity,
                                                  "title": title or type_, **fields}}


def _swipe(at):
    return _ev(at, "badge.swipe", "badge", data={"holder": "Ana", "authorized": True, "known": True,
                                                  "uid_hash": "demo-ana"})


def _cross(at, n):
    return _ev(at, "door.cross", "sensing", data={"direction": "in", "confidence": 0.9, "occupancy_after": n})


def _attempt(at, ip):
    return _ev(at, "auth.attempt", "portal",
               data={"user": "ana", "source_ip": ip, "kind": "web", "password_ok": True})


def _check(at, ip):
    return {"at": at, "kind": "auth_check", "req": {"user": "ana", "source_ip": ip, "kind": "web"}}


_RESET = {"at": 0.0, "kind": "reset"}
_DEAUTH = [f"MGMT,1,{1000000 + i * 85000},DEAUTH,-45,ff:ff:ff:ff:ff:ff,02:00:00:00:00:01,02:00:00:00:00:01,7"
           for i in range(35)]

SCENARIOS: dict[str, dict] = {
    "normal": {"description": "Authorized badge, entry, desk use and a matching login: no alerts.", "steps": [
        _RESET, _swipe(0.5), _cross(1.5, 1),
        _ev(3.0, "zone.enter", "sensing", zone="desk", data={"confidence": 0.85}),
        _ev(4.0, "auth.unlock", "agent:DESK-01", host="DESK-01", data={"user": "ana"}),
        _attempt(5.0, "192.168.43.21"), _check(5.5, "192.168.43.21")]},
    "tailgate": {"description": "One badge swipe, two people through the door.", "steps": [
        _RESET, _swipe(0.5), _cross(1.5, 1), _cross(3.5, 2)]},
    "empty_room": {"description": "Login attempt while nobody is at the desk.", "steps": [
        _RESET, _attempt(0.5, "192.168.43.23"), _check(1.0, "192.168.43.23")]},
    "ghost_usb": {"description": "Unbadged entry, then a USB stick at the desk.", "steps": [
        _RESET, _cross(0.5, 1),
        _ev(2.5, "zone.enter", "sensing", zone="desk", data={"confidence": 0.85}),
        _ev(4.5, "usb.inserted", "agent:DESK-01", host="DESK-01",
            data={"drive": "E:", "kind": "storage", "volume_label": "DEMO-STICK", "volume_serial_hash": "demo0001"})]},
    "blind": {"description": "A sensing node is covered or jammed (simulated).", "steps": [
        _RESET, _ev(0.5, "alert.sensing_blinded", "rule:tamper", "Sensing blinded: node 2 (simulated)", "high",
                    data={"node": 2, "reason": "shielded",
                          "explanation": "Node N2 stopped hearing its neighbours: someone may be covering or "
                                         "jamming the sensor. Losing visibility is treated as an intrusion signal.",
                          "response": "alert only", "csf": ["DE.CM-02", "PR.IR"]})]},
    "exfil": {"description": "Large upload from a desk PC to an unlisted address.", "steps": [
        _RESET, _ev(0.5, "net.upload_spike", "agent:DESK-01", host="DESK-01",
                    data={"pid": 4242, "process": "python.exe", "exe": "C:\\Python312\\python.exe",
                          "remote_ip": "192.168.43.23", "remote_port": 9000, "rate_bps": 5000000,
                          "bytes_total": 20000000, "allowlisted": False})]},
    "radio": {"description": "Simulated deauth flood and a rogue access point.", "steps": [
        _RESET, {"at": 0.5, "kind": "lines", "lines": _DEAUTH, "spread_s": 3.0},
        _ev(4.0, "radio.rogue_ap", "radio",
            data={"ssid": "BVL-Corp", "bssid_hash": "ffeeddcc", "channel": 6, "security": "WPA2",
                  "expected_bssids": ["a1b2c3d4"]})]},
}


def scenario_duration(name: str) -> float:
    return max(s["at"] for s in SCENARIOS[name]["steps"]) + 1.0


async def run_scenario(rt, name: str) -> None:
    t = 0.0
    for step in SCENARIOS[name]["steps"]:
        await asyncio.sleep(max(0.0, step["at"] - t))
        t = step["at"]
        kind = step["kind"]
        if kind == "reset":
            rt.state.reset_sim()
            rt.engine.reset_cooldowns()
            ledger = rt.state.extras.get("badge_ledger")
            if ledger:
                ledger.reset()
        elif kind == "event":
            rt.emit(dict(step["event"]))
        elif kind == "auth_check":
            await rt.engine.auth_check(dict(step["req"]))
        else:  # lines
            gap = step["spread_s"] / len(step["lines"])
            for line in step["lines"]:
                rt.ingest.feed_line(line, origin="sim")
                await asyncio.sleep(gap)
            t += step["spread_s"]
