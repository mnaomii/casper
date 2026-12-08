<p align="center"><img src="docs/img/casper-icon.svg" width="112" alt="Casper icon"></p>

<h1 align="center">Casper</h1>

<p align="center"><b>Knows who is in the room from Wi-Fi alone, and checks it against the badge reader.</b><br>
No cameras, no microphones. Built at PoliHack v20 (cybersecurity track) by Team Kalimera.</p>

<p align="center"><img src="docs/img/casper-map.gif" width="520" alt="Live room map: a person walks in and the Wi-Fi links between the boards light up"></p>

## In one minute

A badge log says who *should* be in a room. Casper tells you who *is* in it.

1. Small Wi-Fi boards in the room send packets to each other.
2. A person walking through the room changes those signals. An empty room keeps them steady.
3. From that, Casper works out: **is someone there, in which zone, how many people, and did someone just come through the door**.
4. It compares every door crossing with the badge swipes. If they don't match, you get an alert:
   - **Entry without badge:** someone came in and nobody swiped.
   - **Tailgating:** one swipe, two people came in.
   - **Badge denied:** a badge was refused, and someone came in anyway.

Casper is a proof of concept: one room, two ESP32 boards, a laptop and a phone.

## Demo

![Three steps from the demo: someone walks in, no badge swipe raises an alert, a denied badge followed by an entry raises another](docs/img/casper-demo-steps.png)

Full recording (1 min, captions, slow parts sped up): [docs/media/casper-demo.mp4](docs/media/casper-demo.mp4)

## How the sensing works

Every Wi-Fi packet carries **CSI** (channel state information): how strong the signal arrived on each of its subcarriers. The signal bounces off walls, furniture and people on its way. When someone moves, those paths change and the CSI wobbles. When the room is empty, it stays flat.

```
ESP32 boards ──serial──> parser ──> sensing ──> events ──> badge vs. body check ──> alerts
  (CSI lines)                      (score per link,       (zone enter/exit,                   │
                                    calibration, zones,    door crossing)                     v
                                    door, people count)                                   dashboard
```

| Step | What happens | Code |
|---|---|---|
| Score | For each radio link, how much the signal moves (1 s window) | `backend/bvl/sensing/csi.py` |
| Calibrate | 30 s of the empty room is the baseline. Anything far above it counts as movement | `calibration.py` |
| Zone | Which part of the room is moving, compared with a 20 s walk recorded in each zone | `zones.py` |
| Door | A small state machine turns door-link movement into "in" or "out" | `door.py` |
| Count | People inside. Someone who sits still is kept as "presumed" for up to 120 s | `occupancy.py` |
| Check | Door crossings vs. badge swipes: entry without badge, tailgating | `backend/bvl/rules/badge_vs_body.py` |

There is also an optional machine-learning layer (`backend/bvl/sensing/ml`, `tools/ml`). A model is only switched on where it beat the rules on recordings it was not trained on. See [Results](#results).

## Hardware

| Device | Role |
|---|---|
| ESP32-C6 Super Mini | receives, middle of the left wall |
| ESP32-CAM | receives, middle of the right wall |
| Laptop running `tools/ext_tx.py` | sends, on the wall opposite the door |
| iPhone hotspot | sends, in front of the door |

Cost for one room: **162.63 RON** ([docs/hardware.md](docs/hardware.md)). Radio: ESP-NOW, channel 6. Firmware: ESP-IDF v5.4.5. The room layout is in `config/room.yaml`.

## Try it without hardware

You need Python 3.12.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Copy `.env.example` to `.env`. Fill `BVL_TOKEN` and `BVL_SALT` with a random value each (**never commit `.env`**):

```powershell
py -c "import secrets;print(secrets.token_hex(16))"
```

Start the backend in **sim** mode (scripted events, no boards):

```powershell
$env:BVL_START_MODE = "sim"
.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --port 8000
```

Open http://localhost:8000/?dev=1 and run a scenario from a second terminal:

```powershell
.venv\Scripts\python.exe tools\inject.py --scenario normal     # one swipe, one person: no alert
.venv\Scripts\python.exe tools\inject.py --scenario tailgate   # one swipe, two people: tailgating alert
```

<details>
<summary>Linux / macOS</summary>

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
python3 -c "import secrets;print(secrets.token_hex(16))"   # once for BVL_TOKEN, once for BVL_SALT
BVL_START_MODE=sim .venv/bin/python -m uvicorn app:app --app-dir backend --port 8000
.venv/bin/python tools/inject.py --scenario tailgate
```
</details>

**Pages:** `/` live room, alerts and logs · `/sensing.html` per-link charts and the calibration wizard · `/badge.html` the emulated badge reader (tap a card to swipe).

**Modes:** `live` (the boards over serial, the default), `replay` (a recording from `recordings/`), `sim` (no hardware).

## With the real boards

Flashing the firmware and the first bring-up: [docs/bringup.md](docs/bringup.md). Then calibrate once with the room empty, from the wizard on `/sensing.html`.

Useful tools: `tools/record_raw.py` (record), `tools/replay.py` (play back), `tools/serial_stats.py` (check each link's rate), `tools/eval/` (label a session and score it).

## Results

The model in `models/real/` was tested on 6 real recorded sessions, each one left out of training while it was scored (macro-F1):

| Decision | Rules only | With the model |
|---|---|---|
| Is anyone there? | 78.9 % | **87.0 %** |
| How many (0 / 1 / 2+) | 37.4 % | **48.5 %** |

Presence uses the model. The count is shown on the dashboard but not used for alerts. Zones stay on the rules: the model did not beat them. These numbers come from the earlier layout (laptop at the door), not the current one. Full tables: [models/real/real_results.md](models/real/real_results.md).

## Tests

```powershell
.venv\Scripts\python.exe -m pytest
node --test dashboard/tests
```

`tools\check.ps1` (or `tools/check.sh`) runs the same checks as CI.

## Team Kalimera

| | Person | Role | What they built |
|---|---|---|---|
| A | [@Cosma06](https://github.com/Cosma06) | Sensing | The ESP32 firmware (CSI capture, ESP-NOW, laptop and phone as senders), the serial parser and the whole sensing pipeline: link score, calibration, zones, door, people count, motion track. Also the sensing debug page, the "where they went" path in the incident report, recording, replay and evaluation tools, the hardware and its cost, and the room layout. |
| B | [@MatenciucSebastian](https://github.com/MatenciucSebastian) | Platform | The backend core (events, rule engine, API, sim mode, audit log, incident report), the dashboard apart from the sensing page and the ML view, the CI jobs and the local checks. Also the room-scan proof of concept. |
| C | [@MogaVlad](https://github.com/MogaVlad) | ML | The machine-learning layer: room simulator, dataset and recording protocol, rules baseline, the presence, zone and count models and how the engine runs them, the dashboard's ML view and the demo-day re-fit tool. |
| D | [@mnaomii](https://github.com/mnaomii) | Badge, privacy and governance | The badge side: the emulated badge reader and the badge-vs-body check (entry without badge, tailgating, denied badge, lingering, after hours). Also privacy (salted hashing, data purge), the NIST CSF 2.0 mapping, the odd-behaviour score, the advisory intruder score (off by default), and evaluating and shipping the models in `models/` (training code is C's). They wrote the shared contract, the role docs and the 171 task issues, and merged 85 PRs. |

Each role's full plan is in `docs/`: [A](docs/01-ROLE-A-SENSING.md) · [B](docs/02-ROLE-B-PLATFORM.md) · [C](docs/03-ROLE-C-CYBER-ENDPOINT.md) · [D](docs/04-ROLE-D-CYBER-PHYSICAL-RADIO.md). The task cards behind them are in [docs/tasks/](docs/tasks/).

## More docs

- [docs/hardware.md](docs/hardware.md): boards, cables, cost
- [docs/bringup.md](docs/bringup.md): firmware build, flashing, first day
- [docs/ml-recording-protocol.md](docs/ml-recording-protocol.md): how the training sessions were recorded
- [docs/privacy.md](docs/privacy.md): what is stored and for how long
- [docs/00-SHARED-CONTRACT.md](docs/00-SHARED-CONTRACT.md): formats and interfaces shared by the four roles
