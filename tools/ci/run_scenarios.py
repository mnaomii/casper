"""Run sim scenarios 1-5 against a live backend and assert their alerts (B6.5, contract §20)."""
import argparse
import json
import os
import sys
import time
import urllib.request

# scenario -> (must contain, must not contain alert.*, rules that produce them)
# an item is (type, data key, value) or just the type
SCENARIOS = {
    "normal": {"need": [("auth.login", "decision", "allow")], "no_alerts": True, "rules": []},
    "tailgate": {"need": ["alert.tailgate"], "rules": ["badge_vs_body"]},
    "empty_room": {"need": ["alert.login_no_body", ("auth.login", "decision", "deny")], "rules": ["login_vs_body"]},
    "ghost_usb": {"need": ["alert.ghost", "alert.usb_intrusion"], "rules": ["badge_vs_body", "usb_vs_body"]},
    "blind": {"need": ["alert.sensing_blinded"], "rules": ["tamper"]},
}


def check_scenario(name, events):
    """Return what is missing or unexpected; empty list means the scenario passed."""
    spec = SCENARIOS[name]
    problems = []
    for item in spec["need"]:
        t, *kv = (item,) if isinstance(item, str) else item
        if not any(e["type"] == t and (not kv or (e.get("data") or {}).get(kv[0]) == kv[1]) for e in events):
            problems.append(f"missing {t}" + (f" {kv[0]}={kv[1]}" if kv else ""))
    if spec.get("no_alerts"):
        problems += [f"unexpected {t}" for t in sorted({e["type"] for e in events if e["type"].startswith("alert.")})]
    return problems


def call(base, path, token, body=None):
    req = urllib.request.Request(base + path, headers={"Authorization": f"Bearer {token}"})
    if body is not None:
        req.data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--token", default=os.environ.get("BVL_TOKEN", ""))
    a = ap.parse_args(argv)
    for _ in range(40):  # wait up to 20 s for the backend
        try:
            health = call(a.base, "/api/health", a.token)
            break
        except OSError:
            time.sleep(0.5)
    else:
        print("FAIL backend: /api/health not reachable after 20 s")
        return 1
    loaded = set(health.get("rules_loaded", []))
    call(a.base, "/api/control/mode", a.token, {"mode": "sim"})
    failed = False
    for name, spec in SCENARIOS.items():
        absent = [r for r in spec["rules"] if r not in loaded]
        if absent:
            print(f"SKIP {name}: rule {absent[0]} not loaded")
            continue
        last = call(a.base, "/api/events?since=0&limit=1", a.token)
        start = last[-1]["ts"] if last else 0  # server clock: newest event so far
        dur = call(a.base, "/api/sim/scenario", a.token, {"name": name})["duration_s"]
        time.sleep(dur + 1.5)
        events = call(a.base, f"/api/events?since={start}&limit=1000", a.token)
        problems = check_scenario(name, events)
        if problems:
            failed = True
            print(f"FAIL {name}: " + "; ".join(problems))
        else:
            print(f"OK {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
