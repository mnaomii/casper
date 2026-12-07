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


_RESET = {"at": 0.0, "kind": "reset"}

SCENARIOS: dict[str, dict] = {
    "normal": {"description": "Authorized badge, entry and desk use: no alerts.", "steps": [
        _RESET, _swipe(0.5), _cross(1.5, 1),
        _ev(3.0, "zone.enter", "sensing", zone="desk", data={"confidence": 0.85})]},
    "tailgate": {"description": "One badge swipe, two people through the door.", "steps": [
        _RESET, _swipe(0.5), _cross(1.5, 1), _cross(3.5, 2)]},
    "ghost": {"description": "Someone comes in without a badge swipe.", "steps": [
        _RESET, _cross(0.5, 1),
        _ev(2.5, "zone.enter", "sensing", zone="desk", data={"confidence": 0.85})]},
    "blind": {"description": "A sensing node is covered or jammed (simulated).", "steps": [
        _RESET, _ev(0.5, "alert.sensing_blinded", "rule:tamper", "Sensing blinded: node 2 (simulated)", "high",
                    data={"node": 2, "reason": "shielded",
                          "explanation": "Node N2 stopped hearing its neighbours: someone may be covering or "
                                         "jamming the sensor. Losing visibility is treated as an intrusion signal.",
                          "response": "alert only", "csf": ["DE.CM-02", "PR.IR"]})]},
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
        else:  # event
            rt.emit(dict(step["event"]))
