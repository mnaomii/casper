# Body-vs-Logs

Cross-checks what the logs say against who is physically in the room.

![Body-vs-Logs dashboard: a tailgating alert, one badge swipe but two people through the door](docs/img/dashboard.png)

## What it is

Access logs record what credentials did, not whether anyone was physically there. Body-vs-Logs adds that missing fact.

The sensing layer is designed for four ESP32 nodes at the corners of a room, each one broadcasting ESP-NOW packets that the other three receive. A body moving through the room distorts the Wi-Fi CSI (channel state information) of the packets between nodes, which gives zone presence and door crossings without cameras. A FastAPI backend cross-checks that physical picture against digital and radio events: badge swipes, portal logins, USB insertions, uploads, deauth frames and rogue access points. When the room and the logs disagree, it raises an alert or acts: denies the login, locks the desk PC, suspends the process, isolates the host.

Every rule and alert is tagged with the NIST CSF 2.0 IDs it implements (for example `DE.CM-02`), and the dashboard shows the tags.

## How it works

- `backend/bvl/core/`: event bus, room state, rule engine, REST and WebSocket API on port 8000, hash-chained event log, sim mode, incident reports.
- `backend/bvl/ingest/`: parses the nodes' serial lines (CSI, heartbeat, badge, management frames), live or from a recording.
- `backend/bvl/sensing/`: turns CSI into per-link scores, zone presence, door crossings and occupancy, with empty-room and per-zone calibration.
- `backend/bvl/rules/`: the seven rules (badge vs body, login vs body, USB vs body, exfiltration, brute force, radio, sensor tamper).
- `dashboard/`: vanilla JS, no build step, served by the backend at `/`. Room map, alert card, timeline, Logs vs Body view, CSF strip.
- `portal/`: CorpAI login portal on port 8100. Before it opens a session it asks the backend (`POST /api/auth/check`) whether someone is at the user's desk.
- `agent/`: Windows desk agent. Reports unlocks, logons, USB drives and upload spikes, and runs the backend's lock, suspend, isolate and release commands over `/ws/agent`.
- `radio/ap_scanner.py`: scans nearby Wi-Fi networks and reports access points that clone a protected SSID.
- `firmware/`: ESP-IDF v5.4 firmware: ESP-NOW probes and CSI capture, plus components for the RC522 badge reader and a deauth watcher.

```
ESP32 nodes --serial--> ingest --> sensing ---+
                                              +--> event bus --> rules --> alerts, deny / lock / isolate
portal, desk agent, AP scanner --HTTP/WS------+        |
                                                       +--> dashboard (/ws/ui), event log
```

## What it catches

| # | Scenario | Logs say | Room says | Response |
|---|---|---|---|---|
| 1 | Normal | Ana's badge, desk unlock, portal login | One person came in and sat at the desk | No alert; login verified by presence |
| 2 | Tailgate | One badge swipe | Two people came through the door | `alert.tailgate` (high) |
| 3 | Login without a body | Ana's correct password on the portal, from another laptop | Nobody at the desk | Login denied, DESK-01 locked, `alert.login_no_body` (high) |
| 4 | Ghost + USB | No badge swipe, then a USB drive in DESK-01 | Someone walked in and went to the desk | `alert.ghost`, then `alert.usb_intrusion` (high), DESK-01 locked |
| 5 | Blinding | Nothing unusual | A node goes silent or is wrapped in foil | `alert.sensing_blinded` (high): losing the sensor is itself an alert |
| 6 | Exfiltration | Large upload from DESK-01 to an unknown host | Desk zone empty | Process suspended, DESK-01 isolated, `alert.exfiltration` (critical) |
| 7 | Radio attack | Our network looks normal: same SSID | A deauth flood on the air, and an access point with our SSID but an unknown BSSID | `alert.deauth_flood`, `alert.rogue_ap` |

## Quickstart

Clone the repo, then use Python 3.12. Windows:
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```
Linux/macOS:
```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
```

Copy `.env.example` to `.env` and fill both values with 32 random hex chars. **Never commit `.env`.**
- Windows: `py -c "import secrets;print(secrets.token_hex(16))"`
- Linux/macOS: `python3 -c "import secrets;print(secrets.token_hex(16))"`

Run it once for `BVL_TOKEN` and once for `BVL_SALT`.

Start the backend in sim mode (no hardware needed; the default mode is `live`):
```powershell
$env:BVL_START_MODE = "sim"
.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --port 8000
```
Linux/macOS: `BVL_START_MODE=sim .venv/bin/python -m uvicorn app:app --app-dir backend --port 8000`

Open the dashboard at http://localhost:8000/?dev=1 (`?dev=1` adds a panel with a button per scenario). http://localhost:8000/api/health should return `{"ok":true,"mode":"sim",...}`.

Run a scenario from a second terminal. `inject.py` reads the token from `.env`:
```powershell
.venv\Scripts\python.exe tools\inject.py --list-scenarios
.venv\Scripts\python.exe tools\inject.py --scenario tailgate
```
The names are `normal`, `tailgate`, `empty_room`, `ghost_usb`, `blind`, `exfil` and `radio`, in the order of the table above.

To switch a running backend to another mode (`live`, `replay` or `sim`; `replay` also needs `"file"`, a path under `recordings/`), use the mode drop-down on the dashboard or:
```powershell
$BASE = "http://localhost:8000"
$BVL_TOKEN = (Select-String -Path .env -Pattern '^BVL_TOKEN=(.+)').Matches[0].Groups[1].Value
Invoke-RestMethod -Method Post -Uri "$BASE/api/control/mode" -Headers @{Authorization = "Bearer $BVL_TOKEN"} -ContentType "application/json" -Body '{"mode":"sim"}'
```
Linux/macOS:
```bash
BASE=http://localhost:8000; BVL_TOKEN=$(grep '^BVL_TOKEN=' .env | cut -d= -f2)
curl -s -X POST "$BASE/api/control/mode" -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"mode":"sim"}'
```

## Tests

From the repo root:
```powershell
.venv\Scripts\python.exe -m pytest
node --test dashboard/tests
```

Before every PR run `tools\check.ps1` (Linux/macOS: `tools/check.sh`): the same checks as CI (pytest, pins, contract, ruff, dashboard JS, sim scenarios). Needs `pip install ruff` once; node is optional locally.

## Docs

- Demo scenarios: [contract §2](docs/00-SHARED-CONTRACT.md#2-demo-scenarios-the-whole-system-exists-to-make-these-work)
- Architecture: [contract §5](docs/00-SHARED-CONTRACT.md#5-architecture)
- Legal and safety guardrails: [contract §18](docs/00-SHARED-CONTRACT.md#18-legal-and-safety-guardrails-owner-d-non-negotiable-everyone-follows)
- Operator demo script: [contract §20](docs/00-SHARED-CONTRACT.md#20-demo-script-operator-view)
- Honest limits for the judges: [docs/pitch-limits.md](docs/pitch-limits.md)
- Privacy note: [docs/privacy.md](docs/privacy.md)
- Team git workflow: [docs/WORKFLOW.md](docs/WORKFLOW.md)
- Firmware build and flash, hardware bring-up: [docs/bringup.md](docs/bringup.md)

## Security notes

- Demo-grade HTTP on an isolated LAN. The token is injected into the dashboard page.
- In production we would use TLS and mutual auth for the agents (contract section 17).
- The repo is public. Never commit `.env`, tokens or salts.

## Team

- [@Cosma06](https://github.com/Cosma06)
- [@mnaomii](https://github.com/mnaomii)
- [@MatenciucSebastian](https://github.com/MatenciucSebastian)
- [@MogaVlad](https://github.com/MogaVlad)
