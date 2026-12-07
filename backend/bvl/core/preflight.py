"""Stage readiness checks (B5.1). Every check is isolated: a failure becomes ok=False, never an exception."""
import asyncio
import datetime
import shutil


def _backend(rt, snap):
    return True, f"up, mode={snap['mode']}"


def _token(rt, snap):
    t = rt.token or ""
    ok = not t.startswith("REPLACE_") and len(t) >= 16
    return ok, "token set" if ok else ("token is the example value" if t.startswith("REPLACE_") else "token too short")


def _esp32(snap) -> list[dict]:
    # ext nodes (phone, laptop) report no fw or channel; a missing kind (pre-A1.14 snapshot) means esp32
    return [v for v in snap["nodes"].values() if v.get("kind") != "ext"]


def _nodes_online(rt, snap):
    nodes = snap["nodes"]
    want = len((rt.room_cfg or {}).get("nodes") or {})
    n = sum(1 for v in nodes.values() if v.get("online"))
    return want > 0 and len(nodes) == want and n == want, f"{n}/{want} online"


def _channel(rt, snap):
    chans = [v.get("channel") for v in _esp32(snap)]
    if not any(c is not None for c in chans):
        return True, "not reported by nodes"
    want = ((rt.room_cfg or {}).get("sensing") or {}).get("channel")
    if all(c == want for c in chans):
        return True, f"all on {want}"
    return False, f"nodes on {chans}, expected {want}"


def _firmware_same(rt, snap):
    fws = {v.get("fw") for v in _esp32(snap)}
    return len(fws) == 1 and None not in fws, "fw " + ", ".join(sorted(map(str, fws))) if fws else "no nodes"


def _link_rates(rt, snap):
    links = (rt.room_cfg or {}).get("links") or []
    ext = {n for n, v in snap["nodes"].items() if v.get("kind") == "ext"}
    # ext links (phone/laptop) run at 1-7 lines/s; ESP-NOW 30-40, about 20 with RATE 20 (#345)
    rate = {k: (snap["links"].get(k) or {}).get("rate_hz") or 0 for k in links}
    bad = [k for k in links if rate[k] < (1 if ext & set(k.split("-")) else 20)]
    if bad:
        return False, "low: " + ", ".join(f"{k} {rate[k]:g} Hz" for k in bad) + " (need >= 20 Hz, ext >= 1 Hz)"
    return bool(links), f"{len(links)}/{len(links)} links ok (>= 20 Hz, ext >= 1 Hz)" if links else "no links in room.yaml"


def _calibration_fresh(rt, snap):
    at = (snap["calibration"] or {}).get("empty_at")
    if at is None:
        return False, "not calibrated"
    age = rt.clock() - at
    return 0 <= age < 900, f"calibrated {int(age // 60)} min ago"


def _mode_live(rt, snap):
    return snap["mode"] == "live", f"mode={snap['mode']}"


def _disk_space(rt, snap):
    free = shutil.disk_usage(rt.root / "data" if (rt.root / "data").exists() else rt.root).free / 1e9
    return free >= 1, f"{free:.0f} GB free"


def _clock(rt, snap):
    dt = datetime.datetime.fromtimestamp(rt.clock())
    return dt.year >= 2025, dt.isoformat(timespec="seconds")


async def run_preflight(rt) -> list[dict]:
    try:
        snap = rt.state.snapshot()
    except Exception as e:  # noqa: BLE001
        snap = None
        snap_err = e
    checks = [_backend, _token, _nodes_online, _channel, _firmware_same, _link_rates, _calibration_fresh,
              _mode_live, _disk_space, _clock]
    out = []
    for f in checks:
        name = f.__name__[1:]
        try:
            if snap is None:
                raise RuntimeError(f"state unavailable: {snap_err}")
            r = f(rt, snap)
            ok, detail = await r if asyncio.iscoroutine(r) else r
        except Exception as e:  # noqa: BLE001
            ok, detail = False, f"error: {e}"
        out.append({"name": name, "ok": bool(ok), "detail": detail})
    return out
