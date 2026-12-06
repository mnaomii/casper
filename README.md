<p align="center"><img src="docs/img/casper-icon.svg" width="128" alt="Casper icon"></p>

# Casper

Knows who is in the room from Wi-Fi alone: presence, door crossings and a head count, with no cameras.

![Casper dashboard in sim mode with the alarm armed: a tailgating alert, one badge swipe but two people through the door](docs/img/dashboard.png)

The screenshot is a sim run on the diamond layout with the alarm armed. That is why a second alert, "Movement while alarm armed", shows up next to the tailgate.

## What it does

- **Presence by zone.** Which part of the room has someone moving in it.
- **Door crossings.** Someone came in, or went out.
- **People count.** How many are inside, including a still person who is "presumed" to be there.
- **Badge cross-check.** An emulated badge reader is matched against the door crossings:
  - **Tailgate:** one swipe, two people came in.
  - **Ghost:** someone came in without a swipe.

## How the sensing works

Radios in the room send packets to each other. Each received packet carries CSI (channel state information): the amplitude and phase of the signal on each subcarrier. The signal reaches the receiver along many paths (walls, furniture, bodies). A moving body changes those paths, so the CSI amplitude fluctuates. An empty room is steady. No cameras, no microphones ([docs/privacy.md](docs/privacy.md)).

## Hardware

Two ESP32 boards and two ordinary devices that only transmit ("ext" mode). Costs are in [docs/hardware.md](docs/hardware.md): 172.62 RON in total, but that figure includes an RC522 reader (9.99 RON) the project no longer uses, so the real total is 162.63 RON.

| Node ID | Device | Role |
|---|---|---|
| 0 | ESP32-C6 Super Mini | receives, middle of the left wall |
| 3 | ESP32-CAM (ESP32-D0WD-V3) | receives, middle of the right wall |
| slot 1 | Laptop running `tools/ext_tx.py` | transmitter, on the wall opposite the door |
| slot 2 | iPhone hotspot | transmitter, in front of the door |

- **Links:** five, `0-1`, `2-3`, `0-3`, `0-2`, `1-3`. There is no `1-2`: both ends only transmit.
- **Layout (diamond, since 2026-12-05):** the phone sits in front of the door, the laptop on the opposite wall facing it, the C6 and the CAM mid-wall left and right. The door is the two phone links (`0-2` and `2-3`) together. `0-3` cuts the room in half. The geometry is in `config/room.yaml`.
- **Radio:** ESP-NOW probes (magic `BVL1`), channel 6, HT20. Serial at 921600 baud. Firmware is ESP-IDF v5.4.5.

## Pipeline

```
ESP32 boards --serial--> ingest --> sensing --> events --> badge vs body rule --> alerts
 (CSI, HB, LOG)         parser.py   csi, calibration,   zone.enter/exit,                |
                                    zones, door,        door.cross,                     v
                                    occupancy           sensing.calibrated         dashboard
```

- `firmware/`: ESP-NOW probes and CSI capture (components `bvl_io`, `bvl_csi`).
- Serial lines: `CSI`, `HB`, `LOG`. Format in [contract section 10](docs/00-SHARED-CONTRACT.md#10-serial-line-protocol-firmware--backend-owner-a). Parsed by `backend/bvl/ingest/parser.py`.
- `backend/bvl/sensing/`:
  - `csi.py`: per-link score = mean over subcarriers of the standard deviation over time. Window 1 s, widened up to 5 s for slow links.
  - `calibration.py`: 30 s empty-room baseline, then a median/MAD z-score per link, with on/off hysteresis (`z_on`, `z_off` in `config/room.yaml`).
  - `zones.py`: nearest template by cosine similarity. Each zone has a template from a 20 s walk.
  - `door.py`: door state machine (in, out). Also flags a second IN within a few seconds.
  - `occupancy.py`: the count, plus "presumed" still people for up to 120 s.
  - `engine.py`: ties these together and emits the events.
- `backend/bvl/rules/badge_vs_body.py`: matches badge swipes to door crossings and raises the tailgate and ghost alerts.
- `dashboard/`: vanilla JS, no build step, served by the backend.

### Optional ML layer

`backend/bvl/sensing/ml` and `tools/ml`: small scikit-learn MLPs for presence, zone and count. Modes are `off`, `shadow` (runs, output only published) and `auto`. A model is used only where it beat the rules on held-out sessions. The shipped model is in `models/real/`: pretrained on simulated sessions, then fine-tuned on real recordings, and it runs in `auto` mode. `models/sim/` is a simulation-only reference that is never adopted. Numbers: [Results and next steps](#results-and-next-steps). Recording protocol: [docs/ml-recording-protocol.md](docs/ml-recording-protocol.md).

## Dashboard

- `/`: room map, door, timeline, alerts.
- `/sensing.html`: per-link z charts, RSSI and packet rate, calibration wizard, heatmap.
- `/badge.html`: the emulated badge reader. Tap a demo card to swipe.

## Modes

| Mode | Input |
|---|---|
| `live` | the boards on serial (the default) |
| `replay` | a recorded JSONL file under `recordings/` |
| `sim` | scripted events, no hardware. The sensing and badge scenarios are `normal` and `tailgate` |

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
.venv\Scripts\python.exe tools\inject.py --scenario normal
.venv\Scripts\python.exe tools\inject.py --scenario tailgate
```
`normal` is one swipe and one person in: no alert. `tailgate` is one swipe and two people in: `alert.tailgate`.

With the real boards, building and flashing the firmware and the first day of bring-up are in [docs/bringup.md](docs/bringup.md).

## Calibrate and record

Calibrate with the room empty, once per setup. From the wizard on `/sensing.html`, or over HTTP (token from `.env`):
```bash
BASE=http://localhost:8000; BVL_TOKEN=$(grep '^BVL_TOKEN=' .env | cut -d= -f2)
curl -s -X POST "$BASE/api/control/calibrate_empty" -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"seconds":30}'
curl -s -X POST "$BASE/api/control/calibrate_zone" -H "Authorization: Bearer $BVL_TOKEN" -H "Content-Type: application/json" -d '{"zone":"desk","seconds":20}'
```
The first call takes the 30 s empty-room baseline. The second records a 20 s walk in one zone, to build that zone's template.

| Tool | What it does |
|---|---|
| `tools/record_raw.py` | records raw serial lines to `recordings/` |
| `tools/replay.py` | replays a recording into a running backend |
| `tools/serial_stats.py` | checks per-link line rates |
| `tools/ext_tx.py` | keeps the laptop transmitting so the boards can read its CSI |
| `tools/eval/label_session.py`, `tools/eval/evaluate.py` | label a session with keys, then score the system against the labels |
| `tools/ml/*` | build datasets, train and compare the optional ML models |

## Tests

From the repo root:
```powershell
.venv\Scripts\python.exe -m pytest
node --test dashboard/tests
```

Before every PR run `tools\check.ps1` (Linux/macOS: `tools/check.sh`): the same checks as CI. Needs `pip install ruff` once; node is optional locally.

## Results and next steps

The model in `models/real/` was fine-tuned on 6 labelled real sessions: an empty room (twice), one person walking through the zones, two people, an unbadged entry and tailgating. Each session was scored while it was held out of training (macro-F1):

| Decision | Rules only | With the ML model |
|---|---|---|
| Presence | 78.9 % | **87.0 %** |
| People count (0 / 1 / 2+) | 37.4 % | **48.5 %** |

A model output is adopted only where it beat the rules on held-out sessions. Presence and count did. Zones did not, so they stay on the rules. Full tables: [models/real/real_results.md](models/real/real_results.md).

**Design choices**
- **One room, fixed nodes.** Casper watches a single secured room, such as a server room or a lab. Another room means another set of nodes with its own calibration.
- **Still people stay in the count.** CSI reacts mostly to movement, so a person who sits still is kept as "presumed" for up to 120 s instead of dropping out of the count.
- **Accuracy comes from real data only.** Sim mode is for demos and tests. Every number above comes from real recordings.
- **Radio setup** (the laptop's Wi-Fi mode, re-binding the hotspot after a restart) is covered step by step in [docs/bringup.md](docs/bringup.md).

**Next**
- Record labelled sessions in the current diamond layout (the numbers above come from the earlier laptop-at-door layout), then publish the full evaluation in [docs/eval-results.md](docs/eval-results.md).
- Remove the code left over from the earlier cyber-security scope (portal, desk agent, log and network rules, radio watcher).

## Docs

- Hardware, boards and cost: [docs/hardware.md](docs/hardware.md)
- Firmware build and flash, bring-up: [docs/bringup.md](docs/bringup.md)
- Sensing role: [docs/01-ROLE-A-SENSING.md](docs/01-ROLE-A-SENSING.md)
- Serial protocol: [contract section 10](docs/00-SHARED-CONTRACT.md#10-serial-line-protocol-firmware--backend-owner-a)
- ML recording protocol: [docs/ml-recording-protocol.md](docs/ml-recording-protocol.md)
- Evaluation results: [docs/eval-results.md](docs/eval-results.md)
- ML results on real sessions: [models/real/real_results.md](models/real/real_results.md)
- Privacy note: [docs/privacy.md](docs/privacy.md)
- Team git workflow: [docs/WORKFLOW.md](docs/WORKFLOW.md)

## Team

- [@Cosma06](https://github.com/Cosma06)
- [@mnaomii](https://github.com/mnaomii)
- [@MatenciucSebastian](https://github.com/MatenciucSebastian)
- [@MogaVlad](https://github.com/MogaVlad)
