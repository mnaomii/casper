# Body-vs-Logs: shared contract (every team member reads this)

> **How to use these files**
> Each person gives their own AI **two files**: this one (`00-SHARED-CONTRACT.md`) and their role file:
> - `01-ROLE-A-SENSING.md`: ESP32 firmware + CSI processing (sensing engineer)
> - `02-ROLE-B-PLATFORM.md`: backend core, rule engine, dashboard, replay (platform engineer)
> - `03-ROLE-C-CYBER-ENDPOINT.md`: **cybersecurity**: endpoint agent (+ module plug-in point), login gate, exfiltration detection and isolation, attack simulation
> - `04-ROLE-D-CYBER-PHYSICAL-RADIO.md`: **cybersecurity**: RFID badge layer, USB-vs-Body, radio watchdog, privacy, NIST CSF 2.0 mapping
>
> This file is the **contract between the four of you**. Formats, names, ports and APIs defined here must not be changed by one person alone. If a change is needed, the owner of that section (see §3) changes it, tells the team in the group chat, and merges the updated file through a PR (§7).
>
> **Note to every AI reading this:** API names for ESP-IDF, Windows and libraries were written from memory and may differ in the version installed. Verify against the installed version and official examples before relying on them. Do not invent behaviour; test it.

---

## 1. What we are building (one paragraph)

Four ESP32 boards sit at the corners of a square "room". They send small ESP-NOW packets to each other and record **Wi-Fi CSI** (Channel State Information: how each received Wi-Fi packet was distorted by the room). A human body crossing a link between two boards changes the CSI, so we know roughly **which zone of the room people are in** and **when someone walks through the door**. A Python backend cross-checks that physical picture against **digital and radio events**: RFID badge swipes, logins, USB drive insertions, network uploads, deauth frames, rogue access points. When the room disagrees with the logs, the system responds with **alerts** or **blocks** (locks a session, denies a login, isolates a computer). One layer (physical) protects another (digital/AI): that is the "multi-layered" hackathon theme.

**Deadline:** Sunday 2026-12-06, 13:00 Romania time. Judged on pitch + live demo; the demo must actually work.

---

## 2. Demo scenarios (the whole system exists to make these work)

| # | Scenario | What happens physically / digitally | Expected system response | Priority |
|---|---|---|---|---|
| 1 | **Normal** | Ana swipes her badge, walks in, goes to the desk zone, unlocks DESK-01 and logs into the CorpAI portal | All green. Timeline: badge ✓ → door in → desk zone → login verified by presence | must |
| 2 | **Tailgate** | Ana swipes, two people walk in on one swipe | `alert.tailgate` (high) | must |
| 3 | **Login without a body** | Room empty. Ana's stolen password is used on the CorpAI portal from the ATTACKER laptop | Portal login **denied**, DESK-01 **locked**, `alert.login_no_body` (high) | must |
| 4 | **Ghost + USB** | Someone walks in **without badging**, goes to DESK-01 and plugs in a USB stick | `alert.ghost`, then `alert.usb_intrusion` (high), `response.lock` DESK-01 | must |
| 5 | **Blinding** | A node is wrapped in tin foil (or unplugged) | `alert.sensing_blinded` (high): losing the sensor is itself a security event | must |
| 6 | **Exfiltration** | With the desk zone empty, a script on DESK-01 uploads a large file to an unknown host (ATTACKER laptop) | Upload detected, process **suspended**, DESK-01 **isolated**, `alert.exfiltration` (critical, "remote/malware: nobody at the desk") | should |
| 7 | **Radio attack (replay)** | Recorded deauth flood replayed into the pipeline; teammate's phone hotspot clones our SSID | `alert.deauth_flood`, `alert.rogue_ap` | should |

Target demo length: ~3 minutes for scenarios 1–5, +1 minute if 6–7 are ready.

---

## 3. Roles, ownership and the two cybersecurity roles

| Role | Person | Owns (folders) | Core responsibility |
|---|---|---|---|
| **A: Sensing engineer** (hardware + Python) | @Cosma06 | `firmware/` (main app, `bvl_io`, `bvl_csi` components), `backend/bvl/ingest/`, `backend/bvl/sensing/`, `backend/bvl/rules/tamper.py`, `dashboard/sensing.html` + `dashboard/sensing.js`, `tools/record_raw.py`, `tools/replay.py`, `tools/eval/` | ESP32 firmware (ESP-NOW + CSI), serial protocol, **Python** CSI pipeline (link scores → zone classifier → door crossings → occupancy), calibration, sensor-tamper rule, raw recording + replay (the stage fallback), sensing debug page, accuracy evaluation for the pitch. Firmware is only the first part of this role |
| **B: Platform engineer** | @MatenciucSebastian | `backend/app.py`, `backend/bvl/core/`, `dashboard/` (except `sensing.*`), `tools/inject.py`, `tools/preflight.ps1` | Event bus, room state, rule engine, REST/WebSocket API, agent command channel, event recorder, sim mode, main dashboard, incident report export |
| **C: Cyber, endpoint & digital access** 🛡 | @MogaVlad (team leader) | `agent/` (except `agent/modules/usb_monitor.py`), `portal/`, `backend/bvl/rules/login_vs_body.py`, `backend/bvl/rules/exfil.py`, `backend/bvl/rules/bruteforce.py`, `tools/attack/`, `config/portal_users.yaml`, `config/allowlist.yaml` | Windows desk agent (session events, lock, exfil detection, isolation, process suspension, module plug-in point), CorpAI portal with presence-gated login, Login-vs-Body, exfiltration and brute-force rules, attack simulation scripts; reviews D's CSF mapping |
| **D: Cyber, physical, radio & governance** 🛡 | @mnaomii | `firmware/components/bvl_badge/`, `firmware/components/bvl_radiowatch/`, `radio/`, `agent/modules/usb_monitor.py`, `backend/bvl/rules/badge_vs_body.py`, `backend/bvl/rules/usb_vs_body.py`, `backend/bvl/rules/radio.py`, `backend/bvl/privacy.py`, `backend/bvl/csf.py`, `docs/csf-coverage.md`, `docs/privacy.md`, `tools/purge.py`, `tools/radio_replay.py`, `config/badges.yaml`, `config/radio.yaml` | RC522 badge reader component, Badge-vs-Body rules, USB monitor module + USB-vs-Body rule, radio watchdog (deauth + rogue AP), MAC/UID hashing and retention, NIST CSF 2.0 mapping |

**Section owners for this contract:** §10 serial protocol → A. §11–§14 event model, API, rule API, state → B. §15 config files → owner listed per file. §17 security of our own system → C. §18 guardrails → D. §24 NIST CSF 2.0 mapping → D (C reviews).

**Who integrates firmware:** A owns the firmware build. D writes two ESP-IDF components (`bvl_badge`, `bvl_radiowatch`) with the interfaces in §10.4 and gives them to A to wire into `main`. D never edits `firmware/main/`.

---

## 4. Decisions

### 4.1 Locked (do not reopen)
- **Topology:** 4 ESP32s at the corners of a square → 6 links (4 sides + 2 diagonals).
- **Radio protocol:** ESP-NOW broadcast on a **fixed 2.4 GHz channel**. Not ESP-WIFI-MESH. Nodes are not connected to any access point.
- **Resolution:** 4 named zones + door crossings. No x/y tracking.
- **People counting:** at the door (in/out), not inside the room.
- **Badge reader:** RC522 RFID on node 0 (the door node).
- **All laptops run Windows 10/11.** Everything on laptops is Python 3.12.
- **Exfiltration detection + isolation:** in scope as **should** (role C).
- **No deception/honeypots (team decision):** the system detects and blocks.
- **Fallback sensor:** HLK-LD2410 mmWave, **stretch** only (role A).
- **Security framework: NIST CSF 2.0.** Every rule and alert is tagged with the CSF 2.0 Function/Category/Subcategory it implements (§24). The dashboard shows the tags and a coverage strip of the six Functions (Govern, Identify, Protect, Detect, Respond, Recover). The pitch explains the product through CSF.

### 4.2 Open: decide at the checkpoints below
| Decision | Options | Who decides | Deadline |
|---|---|---|---|
| **How ESP32s deliver data** | (a) all 4 on USB to a powered hub on the SOC laptop, **default for development, keep it if cables reach**; (b) corner nodes on power banks relay lines over ESP-NOW to node 0 on USB. The relay cannot carry 50 Hz: **(b) requires `RATE` ≤ 25** (20 recommended). There is no Wi-Fi/UDP option: the ESP32s never join any network (§6.2) | A, with the team | Checkpoint **C1** |
| **ESP32 models** | Unknown/mixed. Phase 0 inventory. Prefer 4 identical chips for the square | A | Phase 0 |
| **Sensing channel** | 1, 6 or 11, whichever is least busy at the venue | A | Phase 0, re-check Sunday morning |

The serial line format (§10) is the same whichever delivery option is chosen, so the backend does not care.

---

## 5. Architecture

```
  ┌──────────── ROOM (≈3 m × 3 m) ─────────────┐
  │  N0 ●────────────────────────● N1          │   ESP-NOW probes on fixed channel
  │  (door,RC522)  desk zone                   │   every node TX + RX, records CSI
  │  │ ╲                        ╱ │            │
  │ door ╲                    ╱   │            │
  │ zone   ╲   (center)    ╱ workbench zone    │
  │  │       ╱            ╲       │            │
  │  │     ╱    rack zone    ╲    │            │
  │  N3 ●────────────────────────● N2          │
  └────────────────────────────────────────────┘
        │USB serial lines (CSI / HB / BADGE / MGMT)
        ▼
 ┌──────────────────────── SOC laptop (Windows) ──────────────────────────┐
 │ backend (FastAPI, port 8000)                                           │
 │  ingest (A) → sensing (A) → event bus (B) → rule engine (B) ──┐        │
 │                     ▲            │            rules (A,B,C,D) │        │
 │   POST /api/events  │            ├─► recorder (JSONL)         │        │
 │   /ws/agent ◄───────┼────────────┼─► WebSocket /ws/ui ─► dashboard (B) │
 │   /api/auth/check   │            └─► command dispatcher ──────┘        │
 │ AP scanner (D)                                                         │
 └──────────▲───────────────────────────────────────────▲─────────────────┘
            │ auth check / events                       │ WS events + commands
   ┌────────┴──────────┐                       ┌────────┴─────────────┐
   │ CorpAI portal (C) │                       │ DESK-01 laptop       │
   │ :8100 (on SOC)    │                       │ desk_agent.py (C)    │
   └───────────────────┘                       │ + usb_monitor (D)    │
            ▲                                  │ lock/isolate/exfil   │
            │ stolen-creds login               └──────────┬───────────┘
   ┌────────┴─────────┐                                   │ exfil upload (scenario 6)
   │ ATTACKER laptop  │◄──────────────────────────────────┘
   │ tools/attack/*(C)│  exfil sink :9000
   └──────────────────┘
```

---

## 6. Machines, network, ports

### 6.1 Machines (3 laptops)
| Name | Runs | Physical place in demo |
|---|---|---|
| **SOC** | backend :8000, portal :8100, AP scanner, dashboard on projector, USB hub with ESP32s | Outside the room, facing judges |
| **DESK-01** | `desk_agent.py` (elevated, with the `usb_monitor` module), browser to portal | In the desk zone |
| **ATTACKER** | `tools/attack/*`: remote login, exfil sink server, brute force | Outside the room, operated by a teammate |

### 6.2 Demo LAN
- **Do not use the venue Wi-Fi for demo traffic.** Use one phone hotspot (or a cheap travel router) called **`BVL-Corp`** that all three laptops join. This is also the "protected SSID" for the rogue-AP check.
- Write each laptop's IP into `config/hosts.yaml` after joining (they change if the hotspot restarts; re-check Sunday morning).
- The ESP32s do **not** join this network. They only use ESP-NOW on the sensing channel.
- On the SOC laptop, Windows will mark the hotspot as a *Public* network and block inbound connections. One-time, elevated PowerShell (team decision, it opens ports on that laptop while the rule exists):
  ```powershell
  New-NetFirewallRule -DisplayName "BVL inbound" -Direction Inbound -Protocol TCP -LocalPort 8000,8100 -Action Allow -Profile Any
  ```
  Remove after the hackathon: `Remove-NetFirewallRule -DisplayName "BVL inbound"`.

### 6.3 Ports
| Port | Service | Owner |
|---|---|---|
| 8000 | Backend API + dashboard + WebSockets | B |
| 8100 | CorpAI portal (protected "AI system") | C |
| 9000 | Attacker exfil sink (on ATTACKER laptop) | C |

---

## 7. Repository

The existing GitHub repo **`polihack-v20`** (no separate repo). Everyone works in **their own folders** (§3) to avoid merge conflicts. Shared files (`backend/bvl/core/events.py`, this contract, `config/*.yaml`) are changed only by their owner.

**Git workflow (everyone): full version with commands in [`docs/WORKFLOW.md`](WORKFLOW.md).**
1. Claim the issue: move its card to **In Progress** on the board.
2. One **git worktree + branch per task**: `git worktree add ../wt/<task-id> -b <issue#>-<task-id>-<slug> origin/main` (e.g. `12-A2.1-parser`).
3. Small commits: `feat(<task-id>): <what>`.
4. Before pushing: `git rebase origin/main`, then the local checks `tools/check.ps1` / `tools/check.sh` (B6.4); until they exist, `pytest`.
5. PR body contains `Closes #<issue>`; CI must be green. No mandatory approval, except a human read-through of AI-written security logic.
6. Squash merge, delete the branch, remove the worktree. Never commit directly to `main`.
7. **Rule registration:** each rule PR adds **only its own one line** to `backend/bvl/rules/__init__.py` (the rule table, §13.1) and changes nothing else in that file. Merge conflicts in that file are resolved by B.
8. **No AI co-authors, anywhere.** AI agents never add themselves as an author or co-author: no `Co-Authored-By: Claude …` (or any other AI) trailer in commit messages, and no "Generated with Claude Code" or other AI attribution line in PR descriptions, issue bodies or comments. Commits and PRs are authored only by the human teammate. Put this rule in your AI's instructions (e.g. the repo `CLAUDE.md`) so it carries over to every session.

```
polihack-v20/
├─ README.md                       how to run everything (B writes, all update)
├─ docs/                           these plan files
├─ config/
│  ├─ room.yaml                    A   geometry, zones, sensing params
│  ├─ hosts.yaml                   B   laptop names, IPs, zone bindings
│  ├─ rules.yaml                   B   thresholds for all rules (each rule owner edits own block)
│  ├─ badges.yaml                  D
│  ├─ portal_users.yaml            C
│  ├─ allowlist.yaml               C   exfil upload allowlist
│  └─ radio.yaml                   D   protected SSIDs / BSSIDs
├─ .env.example                    B   BVL_TOKEN=..., BVL_SALT=...
├─ firmware/                       A (ESP-IDF project)
│  ├─ main/                        A
│  └─ components/
│     ├─ bvl_io/                   A   thread-safe line output + command input
│     ├─ bvl_csi/                  A   ESP-NOW probes + CSI capture
│     ├─ bvl_badge/                D   RC522 reader
│     └─ bvl_radiowatch/           D   promiscuous mgmt-frame watcher
├─ backend/
│  ├─ app.py                       B
│  ├─ requirements.txt             B (others add their deps)
│  └─ bvl/
│     ├─ core/                     B   events, bus, state, engine, api, recorder, agents
│     ├─ ingest/                   A   serial/replay sources, line parser
│     ├─ sensing/                  A   csi math, calibration, zone classifier, door, occupancy, link stats
│     ├─ rules/                    A/C/D (one file per rule group, see §3)
│     ├─ csf.py                    D   NIST CSF 2.0 ids + titles used for tagging
│     └─ privacy.py                D
├─ dashboard/                      B   index.html, app.js, style.css (no build step)
│  ├─ sensing.html / sensing.js    A   live sensing debug page (links, z-scores, calibration wizard)
├─ agent/                          C   desk_agent.py, agent.yaml, release.ps1
│  └─ modules/                     C   plug-in modules (C1.11); usb_monitor.py is D's
├─ portal/                         C   portal.py, templates/
├─ radio/                          D   ap_scanner.py
├─ tools/
│  ├─ inject.py                    B   CLI: push any event into the backend
│  ├─ record_raw.py                A   save raw serial lines with timestamps
│  ├─ replay.py                    A   replay raw recordings through the real pipeline
│  ├─ eval/                        A   accuracy test harness + reports for the pitch
│  ├─ preflight.ps1                B   checks everything before the demo
│  ├─ check.ps1 / check.sh         B   local mirror of CI (B6.4)
│  ├─ purge.py                     D   retention purge
│  ├─ radio_replay.py              D   replays recorded MGMT lines
│  └─ attack/                      C   remote_login.py, exfil.py, sink_server.py, bruteforce.py
├─ recordings/                     raw serial + events from good runs (fallback!). NOT in git: shared via the team drive
└─ data/                           runtime logs (gitignored)
```

`.gitignore`: `.venv/`, `data/`, `.env`, `recordings/`, `firmware/build/`, `__pycache__/`, `*.pyc`, `firmware/sdkconfig.old`.

**Recordings stay out of git** (the repo is public; raw recordings are large and `MGMT` lines hold bystanders' raw MAC addresses). The team shares `recordings/` through a shared drive. The **only** committed recording is one small CI fixture for the replay regression test (B6.11): `backend/tests/fixtures/replay/s1-normal.jsonl` + `s1-normal.expected.json` (≤ 1 MB, cut from a scenario 1 recording by A6.3, every MAC address replaced by its `bvl.privacy.hash_mac` value).

---

## 8. Tech stack

| Area | Choice | Notes |
|---|---|---|
| Firmware | **ESP-IDF v5.x** (5.3 or 5.4), C | Start from Espressif's `esp-csi` repo examples `csi_send` / `csi_recv` (Apache-2.0, free to use). Install the ESP-IDF Windows installer **immediately**; it is a large download |
| Backend | Python 3.12, FastAPI, uvicorn, pyserial, numpy, pyyaml, httpx | Single asyncio process |
| Dashboard | Plain HTML + CSS + JavaScript modules + inline SVG, served by FastAPI | No npm, no build step: fewer things to break |
| Agent | Python 3.12, psutil, websockets | Runs elevated on DESK-01; optional modules (C1.11) |
| Portal | FastAPI + Jinja2 templates | |
| Radio scanner | `pywifi` (or ctypes `wlanapi.dll`) | Do not parse `netsh` text output (language-dependent) |

Python environments on Windows (avoids PowerShell activation-policy issues):
```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000
```

**ESPectre** (GPL-3.0, github.com/francescopace/espectre) may be read for ideas about CSI motion detection. **Do not copy its code** unless the team agrees to license the repo GPL-3.0.

---

## 9. Room geometry and zone names

Coordinates in metres, origin at N0, x to the right, y downwards. Default square side 3.0 m (A adjusts after measuring the real space; keep sides ≤ 4 m).

```
        x→
  y  N0 (0,0) ─────── side 0-1 ─────── N1 (3,0)
  ↓   │╲                                ╱│
      │  ╲          DESK              ╱  │
 door │    ╲      (top triangle)    ╱    │
 side │      ╲                    ╱      │
 0-3  │ DOOR   ╲   diag 0-2,1-3 ╱  WORK- │ side 1-2
      │ (left)   ╳ (center)       BENCH  │
      │        ╱                  ╲      │
      │      ╱       RACK           ╲    │
      │    ╱    (bottom triangle)     ╲  │
      │  ╱      restricted zone         ╲│
     N3 (0,3) ─────── side 2-3 ─────── N2 (3,3)

  The physical door / entrance gap is on the LEFT side, between N0 and N3.
  People approach from outside the square on the left.
```

| Zone id | Label on dashboard | Polygon | Meaning |
|---|---|---|---|
| `door` | Entrance | (0,0) (1.5,1.5) (0,3) | Just inside the door |
| `desk` | Desk (DESK-01) | (0,0) (3,0) (1.5,1.5) | Bound to host DESK-01 and user `ana` |
| `workbench` | Workbench | (3,0) (3,3) (1.5,1.5) | Neutral zone, no special rules |
| `rack` | Server rack (restricted) | (0,3) (3,3) (1.5,1.5) | Linger alerts |

Link ids are always written **smaller node first**: `0-1`, `1-2`, `2-3`, `0-3`, `0-2`, `1-3`. The **door link is `0-3`**.

---

## 10. Serial line protocol (firmware → backend), owner A

### 10.1 Transport
- ASCII, one record per line, terminated by `\n`. Fields separated by `,`. No spaces. First field = record type.
- USB-UART boards: **921600 baud, 8N1**. Boards with native USB (USB-Serial-JTAG): baud ignored.
- Lines that do not start with a known record type (boot messages, ESP-IDF logs) are **ignored** by the parser and logged at debug level. Firmware should disable normal `ESP_LOG` output in release builds or keep it below WARN.
- The backend identifies a board by the `node` field, **never by COM port number** (COM numbers change).
- If option (b) relay is chosen, the **same lines** are carried unchanged; `node` is always the node that produced the record. Relay mode runs at `RATE` ≤ 25 (§4.2).

### 10.2 Records (firmware → backend)

**`CSI`**, one per received probe packet:
```
CSI,<node>,<src>,<seq>,<rssi>,<noise_floor>,<rate>,<sig_mode>,<mcs>,<cwb>,<channel>,<ts_us>,<first_word_invalid>,<len>,<hex>
```
| Field | Type | Meaning |
|---|---|---|
| node | int 0–3 | Receiving node |
| src | int 0–3, or -1 | Transmitting node (from MAC → id table), -1 if unknown |
| seq | uint32, or -1 | Sender's probe sequence number if known, else -1 |
| rssi | int dBm | `rx_ctrl.rssi` |
| noise_floor | int dBm | `rx_ctrl.noise_floor` |
| rate, sig_mode, mcs, cwb, channel | int | From `rx_ctrl` (for debugging and filtering; may be 0 on chips that lack a field) |
| ts_us | uint32 | `rx_ctrl.timestamp` (node-local µs; do **not** compare across nodes) |
| first_word_invalid | 0/1 | From `wifi_csi_info_t` |
| len | int | Number of CSI **bytes** in `hex` |
| hex | hex string | Raw CSI buffer bytes, 2 hex chars per byte, int8 two's complement. Pairs are **(imaginary, real)** per subcarrier on classic ESP32/S3; A documents the actual layout for the chips we have |

By default firmware sends only the first **128 bytes** (64 LLTF subcarriers), set by Kconfig `BVL_CSI_OUT_BYTES`, to keep the serial bandwidth manageable.

**`HB`**, heartbeat, once per second per node:
```
HB,<node>,<ts_us>,<uptime_s>,<free_heap>,<tx_ok>,<tx_fail>,<rx_probe>,<channel>,<chip>,<fw>
```
`chip` = `esp32` / `esp32s3` / `esp32c3` / `esp32c6` / ...; `fw` = firmware version string, e.g. `0.3.1`.

**`BADGE`**, RFID swipe (node 0 only, produced by D's component):
```
BADGE,<node>,<ts_us>,<uid_hex>
```
`uid_hex` uppercase, no separators, e.g. `04A1B2C3`. Same UID is debounced for 2 s in firmware.

**`MGMT`**, deauth/disassoc frame seen (D's component):
```
MGMT,<node>,<ts_us>,<subtype>,<rssi>,<addr1>,<addr2>,<addr3>,<reason>
```
`subtype` = `DEAUTH` or `DISASSOC`. Addresses as `aa:bb:cc:dd:ee:ff` (**raw**; the backend hashes them on ingestion, §18). Rate-limited to 20 lines/s per node; overflow is counted in `MGMTSUM`.

**`MGMTSUM`**, every 5 s:
```
MGMTSUM,<node>,<ts_us>,<deauth>,<disassoc>,<dropped>
```

**`MMW`**, stretch, LD2410 radar on a node:
```
MMW,<node>,<ts_us>,<state>,<move_cm>,<move_energy>,<still_cm>,<still_energy>
```
`state`: 0 none, 1 moving, 2 still, 3 both.

**`LOG`**, human-readable:
```
LOG,<node>,<level>,<text without commas>
```
`level` = `I`, `W`, `E`.

### 10.3 Commands (backend → firmware)
Plain text lines ending in `\n`. Firmware answers `LOG,<node>,I,ACK <command>` or `LOG,<node>,E,NAK <command> <reason>`.

| Command | Effect |
|---|---|
| `ID <n>` | Store node id `n` in NVS, reboot |
| `CH <c>` | Switch sensing channel to `c` (1–13), store in NVS. Backend sends it to all nodes |
| `RATE <hz>` | Probe transmit rate per node (default 50) |
| `PING` | Answer `LOG,<node>,I,PONG` |
| `REBOOT` | Restart |

### 10.4 Firmware component interfaces (A ↔ D)
A provides in `bvl_io`:
```c
// Thread-safe. Copies the line into a queue; a dedicated task writes it to the console.
// Never call printf from Wi-Fi callbacks; call this instead.
void bvl_out_line(const char *line);   // line WITHOUT trailing '\n'
uint8_t bvl_node_id(void);
```
D provides:
```c
// bvl_badge
esp_err_t bvl_badge_start(void);   // pins from Kconfig; emits BADGE lines via bvl_out_line

// bvl_radiowatch
esp_err_t bvl_radiowatch_start(void); // enables mgmt-frame capture; emits MGMT/MGMTSUM lines
```
`main` calls `bvl_badge_start()` only when Kconfig `BVL_ENABLE_BADGE=y` (node 0's build or runtime check `bvl_node_id()==0`), and `bvl_radiowatch_start()` when `BVL_ENABLE_RADIOWATCH=y`.

**Python record hooks (A's ingest → D's code).** A's `IngestPipeline` hands records it does not interpret to these functions (agreed names; `on_badge_record` is an old name, do not use it):
```python
bvl.rules.badge_vs_body.handle_badge_record(rec: BadgeRecord, emit) -> None     # BADGE lines
bvl.rules.radio.handle_mgmt_record(rec: MgmtRecord, emit) -> None               # MGMT lines
bvl.rules.radio.handle_mgmtsum_record(rec: MgmtSumRecord, emit) -> None         # MGMTSUM lines
```
`emit` takes an event dict without `id`/`ts` (§11). Record dataclasses come from A's parser (`backend/bvl/ingest/parser.py`).

---

## 11. Event model, owner B

Every fact in the system is an **event**. Events are JSON objects, immutable, appended to a log, broadcast to the dashboard and fed to the rules.

### 11.1 Schema
```json
{
  "id": "e_3f9a1c2b7d10",
  "ts": 1765011234.512,
  "source_ts": 1765011234.498,
  "type": "zone.enter",
  "layer": "physical",
  "severity": "info",
  "source": "sensing",
  "title": "Movement in Desk zone",
  "zone": "desk",
  "host": null,
  "data": { "confidence": 0.82 },
  "related": []
}
```
| Field | Rule |
|---|---|
| `id` | Set by backend: `e_` + 12 hex chars |
| `ts` | **Backend receive time** (`time.time()`). All rules use `ts`. Never compare clocks of different machines |
| `source_ts` | Producer's own time, optional, for display only |
| `type` | From the catalogue below. Dotted lowercase |
| `layer` | `physical` / `digital` / `radio` / `response` / `system`. Drives timeline colour |
| `severity` | `info` / `low` / `medium` / `high` / `critical` |
| `source` | `sensing`, `badge`, `agent:DESK-01`, `portal`, `radio`, `engine`, `rule:<name>`, `operator`, `ml` (advisory ML output) |
| `title` | Short human sentence for the timeline (≤ 80 chars) |
| `zone`, `host` | Optional, null if not applicable |
| `data` | Type-specific fields (see catalogue) |
| `related` | Ids of events this one is derived from (alerts list their evidence) |

Producers outside the backend send events **without** `id` and `ts`; the backend fills them.

**Body-check enrichment (backend, owner B).** Every event with `layer: "digital"` (e.g. `auth.*`, `net.*`, `usb.*`) gets `data.body_check` added by the backend on arrival, before rules or the dashboard see it:
```json
"body_check": {"zone": "desk", "body": false, "sensing": "ok"}
```
- `zone`: the zone bound to the event's `host`, or to `data.user` via `config/hosts.yaml`; `null` if none.
- `body`: `st.body_in(zone)` at that moment; `null` if `zone` is `null`.
- `sensing`: the room's `sensing` state at that moment (`ok` / `blinded` / `uncalibrated` / ...).

Producers never set this field. The dashboard's **Logs vs Body** view (role B, B2.12) reads it.

### 11.2 Catalogue

**Physical (sensing, producer A unless noted)**
| type | data | notes |
|---|---|---|
| `zone.enter` | `{confidence, ml_count?}` | Motion appears in a zone. `ml_count` (`"0"`/`"1"`/`"2+"`): ML5 head count, only with `sensing.ml` shadow / auto |
| `zone.exit` | `{duration_s}` | Zone no longer occupied or presumed |
| `door.cross` | `{direction: "in"\|"out", confidence, occupancy_after, long_crossing?, ml_count?}` | Door tripwire. `ml_count` as in `zone.enter`. **No ordering guarantee:** the `zone.enter` of a person walking in can arrive **before** their `door.cross in`. Rules must not depend on the order of these two |
| `sensing.calibrated` | `{kind: "empty"\|"zone", zone?, seconds, inactive_links?}` | severity `info`, or `low` when `inactive_links` (ext links with too few scores, no baseline) is set |
| `sensing.link_stats` | **not an event**, sent on the state channel (§14) | |
| `badge.swipe` | `{uid_hash, holder, authorized, known}` | Producer D (from `BADGE` line). `holder` is the name from `badges.yaml` or `"unknown"` |
| `mmw.presence` | `{state, still_cm}` | stretch |

**Digital (producer C unless noted)**
| type | data |
|---|---|
| `auth.unlock` | `{user}`: Windows session unlocked on host |
| `auth.lock` | `{user, by: "user"\|"bvl"}` |
| `auth.attempt` | `{user, source_ip, kind: "web"\|"api"\|"windows", password_ok, event_id?, logon_type?}`: `event_id` / `logon_type` only for `kind: "windows"` (Windows Security log, C1.10; `logon_type` 10 = RDP) |
| `auth.login` | `{user, source_ip, kind, decision: "allow"\|"deny", reason}` |
| `auth.api_call` | `{key_id, source_ip, endpoint}`: `key_id` = first 8 chars of sha256(key) |
| `auth.verified` | `{user, host, zone}`: severity info, producer C's Login-vs-Body rule (source `rule:login_vs_body`). "Login verified by physical presence" (scenario 1's green story) |
| `net.upload_spike` | `{pid, process, exe, remote_ip, remote_port, rate_bps, bytes_total, allowlisted}` |
| `usb.inserted` | `{drive, kind: "storage", volume_label, volume_serial_hash}`: producer D's agent module `usb_monitor`, source `agent:<host>`, `host` set. `volume_serial_hash` = salted sha256, first 8 hex chars |
| `usb.removed` | `{drive}`: producer D's agent module `usb_monitor`, source `agent:<host>`, `host` set |
| `usb.allowed` | `{host, drive, holder}`: severity info, producer D's USB-vs-Body rule (source `rule:usb_vs_body`). "USB drive inserted by badged user at desk" (no alert) |

**Radio (producer D)**
| type | data |
|---|---|
| `radio.deauth_burst` | `{count, window_s, node, bssid_hash, target_hash, reasons}` |
| `radio.ap_seen` | **not an event**, scanner summary on the state channel |
| `radio.rogue_ap` | `{ssid, bssid_hash, channel, security, expected_bssids}` |

**Response (producer: backend command dispatcher, B; triggered by rules)**
| type | data |
|---|---|
| `response.lock` | `{host, ok, detail, cmd_id}` |
| `response.isolate` | `{host, ok, detail, cmd_id}` |
| `response.release` | `{host, ok, detail, cmd_id, by: "operator"\|"rule"\|"failsafe"}`. `by: "failsafe"` = the desk agent's 10-minute auto-release (§17): the **agent** emits this event itself over `/ws/agent` with `cmd_id: null`, source `agent:<host>`, `data.csf: ["RC.RP"]`; B's hub then sets `isolated: false` for that host |
| `response.suspend` | `{host, pid, process, ok, detail}` |
| `response.deny_login` | `{user, source_ip, reason}` |
| `response.failed` | `{cmd, host, error}` |

**Alerts (producers: rules)**. All `alert.*` events have `severity` ≥ `medium`, plus:
- `data.explanation`: one sentence a judge understands
- `data.response`: what the system did, or `"alert only"`
- `data.csf`: list of NIST CSF 2.0 subcategory ids (§24), e.g. `["DE.CM-02", "DE.AE-03"]`

`response.*` events also carry `data.csf` (Respond/Recover ids).

| type | rule owner | default severity |
|---|---|---|
| `alert.tailgate` | D | high |
| `alert.ghost` | D | high |
| `alert.badge_denied` | D | medium |
| `alert.linger` | D | medium |
| `alert.after_hours` | D | high |
| `alert.usb_intrusion` | D | high |
| `alert.deauth_flood` | D | high |
| `alert.rogue_ap` | D | high |
| `alert.login_no_body` | C | high |
| `alert.unlock_no_body` | C | high |
| `alert.exfiltration` | C | critical |
| `alert.bruteforce` | C | high |
| `alert.sensing_blinded` | A | high |
| `alert.node_offline` | A | medium |

**Advisory ML (producer D, ML9 #383; never an alert, rules don't subscribe)**
| type | data |
|---|---|
| `ml.intruder` | `{score, level: "low"\|"elevated"\|"high", prev_level, reasons: [{case, contribution, text, fading?}], badged, suspects, advisory: true}`: source `ml`, layer `physical`, severity `info` (low) or `low` (elevated / high). Emitted only when the intruder-score level changes, only with `room.yaml` `ml_intruder.mode: shadow`. `case` is `ghost` / `excess` / `desk` / `anomaly`. Advisory: the rule engine stays the decision-maker |

**System**
| type | data |
|---|---|
| `system.mode` | `{mode: "live"\|"replay"\|"sim"}` |
| `system.armed` | `{armed: bool, by}` |
| `system.agent` | `{host, connected: bool}` |
| `system.rule_error` | `{rule, error}` |
| `system.auth_failure` | `{where, client}`: severity medium, producer B (source `engine`). Bad or missing `BVL_TOKEN` on a write API (`where` = route) or on `/ws/agent` (`where: "ws/agent"`); `client` = remote IP. At most one per 5 s per `(where, client)` (§17) |
| `system.sensing_restored` | `{nodes, suggestion: "recalibrate_empty"}`: severity info, producer A's tamper rule (source `rule:tamper`). All nodes back to normal for `restore_s` after `alert.sensing_blinded` / `alert.node_offline`; `nodes` = ids that were down |

---

## 12. Backend API, owner B

All write endpoints require header `Authorization: Bearer <BVL_TOKEN>` (from `.env`). The dashboard gets the token injected by the backend when served from `/` (demo-grade; see §17).

### 12.1 REST
| Method & path | Body → response | Used by |
|---|---|---|
| `POST /api/events` | Event without `id`/`ts` → `{id}` | portal, AP scanner, `tools/inject.py` |
| `POST /api/ingest/lines` | `{"lines": ["CSI,...", ...], "origin": "replay"}` → `{accepted}` | replay tools, radio replay (D) |
| `POST /api/auth/check` | `{user, source_ip, kind, host_hint?}` → `{decision: "allow"\|"deny", reason, alert_id?}` | portal (C). Synchronous policy decision, see §13.3 |
| `GET /api/state` | → room state (§14) | debugging, preflight |
| `GET /api/events?since=<ts>&limit=200` | → list of events | dashboard on reload |
| `POST /api/control/arm` / `disarm` | → state | dashboard |
| `POST /api/control/calibrate_empty` | `{seconds: 30}` → `{ok}` | dashboard (A's sensing implements) |
| `POST /api/control/calibrate_zone` | `{zone, seconds: 20}` → `{ok}` | dashboard (A) |
| `POST /api/control/reset_count` | → state | dashboard |
| `POST /api/control/release` | `{host}` → `{cmd_id}` | dashboard "Release" button |
| `POST /api/control/lock` | `{host}` → `{cmd_id}` | dashboard (manual test) |
| `POST /api/control/mode` | `{mode: "live"\|"replay"\|"sim", file?}` | dashboard |
| `POST /api/control/channel` | `{channel}` | dashboard: sends `CH` to all nodes |
| `GET /api/preflight` | → `{checks: [{name, ok, detail}]}` | preflight page |
| `GET /api/health` | no token → `{ok: true, mode, rules_loaded: [rule names]}` | CI, preflight, README check |
| `POST /api/control/record` | `{action: "start", scenario}` or `{action: "stop"}` → `{ok, file}`. `scenario` matches `^[a-z0-9-]{1,40}$`; 503 if A's raw recorder is missing | dashboard **Record** button (A's `RawRecorder` writes `recordings/<scenario>-<HHMMSS>.jsonl`) |
| `POST /api/radio/aps` | `{aps: [{ssid, bssid_hash, known, channel}]}` → `{ok}`; replaces `state.radio.aps` | AP scanner summary (D), every scan |
| `GET /api/csf` | no token → `{functions, categories, subcategories}` = `bvl.csf.as_dict()` | dashboard CSF strip (B), D's coverage |
| `GET /api/csf/coverage` | no token → `bvl.csf_coverage.as_coverage_dict()` (stretch, D6.5) | coverage tab |
| `GET /api/config/room` | no token → `config/room.yaml` as JSON; 404 if missing | floor map, sensing page |
| `GET /api/sim/scenarios` | no token → `{scenarios: [{name, description, duration_s}]}` | dev panel, CI |
| `POST /api/sim/scenario` | `{name}` → `{started, duration_s}`; 404 unknown name, 409 if not in sim mode or one is running | dev panel, `tools/inject.py --scenario`, CI (B6.5) |
| `GET /api/report/{alert_id}` | no token → printable HTML; `?format=md` → Markdown; 404 unknown id (should) | alert card "Incident report" |
| `GET /api/audit/verify` | no token → `{ok, checked, first_bad_line, file}` (stretch) | dashboard audit indicator |

### 12.2 WebSockets
**`/ws/ui`** (dashboard). Server → client messages:
```json
{"kind": "event", "event": { ...event... }}
{"kind": "state", "state": { ...room state... }}      // 5 Hz
{"kind": "hello", "mode": "live", "server_time": 1765011234.5}
```

**`/ws/agent`** (desk agent, C). Client first message:
```json
{"kind": "hello", "host": "DESK-01", "token": "<BVL_TOKEN>", "agent_version": "0.2.0", "capabilities": ["lock","isolate","release","suspend","resume"]}
```
`capabilities` also lists the commands added by loaded agent modules (role C, C1.11), e.g. `usb_block` / `usb_unblock` from D's `usb_monitor` (stretch).
Server replies `{"kind":"welcome"}` or closes with code 4401 on bad token.
Then:
- Agent → server: `{"kind": "event", "event": {...}}`, `{"kind": "ping"}` every 5 s, `{"kind": "cmd_result", "cmd_id": "...", "ok": true, "detail": "..."}`
- Server → agent: `{"kind": "cmd", "cmd_id": "c_ab12", "cmd": "lock"|"isolate"|"release"|"suspend"|"resume", "args": {...}}`, `{"kind": "pong"}`
- If no `cmd_result` within 5 s → backend emits `response.failed`.

**`/ws/sensing?link=<id>`** (A's sensing debug page, read-only, no token): `<id>` is one of the 6 link ids, else close code 4400. Server → client every 100 ms: `{"link": "0-1", "t": <ts>, "amps": [52 floats]}`. A provides the handler (`bvl.sensing.debug_ws.make_sensing_ws`); B mounts it.

---

## 13. Rule engine API, owner B (all rule writers follow this)

### 13.1 Interface (Python, `backend/bvl/core/engine.py`)
```python
class Rule:
    name: str = "base"
    subscribes: tuple[str, ...] = ()        # event types; prefix match allowed: "alert." or "zone."

    def on_event(self, ev: dict, st: "RoomState", ctx: "RuleContext") -> None: ...
    def on_tick(self, now: float, st: "RoomState", ctx: "RuleContext") -> None: ...   # every 200 ms
    def on_auth_check(self, req: dict, st: "RoomState", ctx: "RuleContext") -> "Decision | None": ...
```
Rules are plain classes registered in `backend/bvl/rules/__init__.py`. B4.1 turns the file into a guarded loader with one table line per rule, in this order:
```python
_RULE_TABLE = [
    ("tamper", "TamperRule"),             # A
    ("badge_vs_body", "BadgeVsBodyRule"),   # D
    ("usb_vs_body", "UsbVsBodyRule"),       # D
    ("radio", "RadioRule"),                 # D
    ("login_vs_body", "LoginVsBodyRule"),   # C
    ("exfil", "ExfilRule"),                 # C
    ("bruteforce", "BruteforceRule"),       # C
]
RULES = [...]   # built from the table; a rule that fails to import is logged and skipped
```
**Each rule PR adds only its own one table line** and changes nothing else in this file. B resolves merge conflicts in it (§7).

### 13.2 `RuleContext` (what a rule may do)
```python
ctx.now() -> float
ctx.emit(type, *, severity, title, layer=None, zone=None, host=None, data=None, related=()) -> dict  # returns event
ctx.alert(type, *, severity, title, explanation, response, csf, zone=None, host=None, data=None, related=()) -> dict  # csf: list of ids from bvl/csf.py; engine rejects unknown ids
ctx.command(host, cmd, args=None, reason="") -> str            # returns cmd_id; produces response.* event when acked
ctx.recent(type_prefix, within_s, **match) -> list[dict]       # events in the last N seconds, e.g. ctx.recent("badge.swipe", 10, data__authorized=True)
ctx.config(rule_name) -> dict                                   # block from config/rules.yaml
ctx.cooldown(key, seconds) -> bool                              # True if allowed now; prevents alert spam
```

### 13.3 Auth decisions
`POST /api/auth/check` calls `on_auth_check` on every rule. Result merging: any `deny` → deny; else allow. A rule returns `Decision("deny", "No one is physically at the desk")` or `None` (no opinion). Engine timeout 300 ms. **If the engine throws, the decision is `deny` (fail closed)** with reason `"policy engine error"`.

### 13.4 Rule writing rules
- Never block or sleep inside a rule; use `on_tick` and timestamps.
- Every alert uses `ctx.cooldown` so one situation produces one alert, not fifty.
- Every alert lists its evidence in `related`.
- Thresholds go in `config/rules.yaml`, not hard-coded.
- A crashing rule is caught by the engine and reported as `system.rule_error`; it must not take the backend down.
- Each rule file has unit tests in `backend/tests/` that feed fake events and check alerts (pytest).

---

## 14. Room state, owner B (A writes the sensing parts)

Sent at 5 Hz on `/ws/ui` and returned by `GET /api/state`:
```json
{
  "ts": 1765011234.5,
  "mode": "live",
  "armed": false,
  "sensing": "ok",
  "occupancy": 1,
  "zones": {
    "desk":  {"occupied": true,  "presumed": false, "last_motion": 1765011233.9, "score": 0.81},
    "door":  {"occupied": false, "presumed": false, "last_motion": 1765011201.2, "score": 0.05},
    "workbench": {"occupied": false, "presumed": false, "last_motion": null,     "score": 0.02},
    "rack":  {"occupied": false, "presumed": false, "last_motion": null,         "score": 0.03}
  },
  "links": {
    "0-1": {"z": 7.2, "active": true,  "rate_hz": 48.1, "rssi": -41},
    "0-2": {"z": 3.1, "active": false, "rate_hz": 47.5, "rssi": -49}
  },
  "nodes": {
    "0": {"online": true, "last_seen": 1765011234.4, "chip": "esp32", "fw": "0.3.1", "rx_rate": 98.0, "port": "COM5", "channel": 11, "kind": "esp32"}
  },
  "agents": {"DESK-01": {"connected": true, "locked": false, "isolated": false, "suspended_pids": []}},
  "calibration": {"empty_at": 1765010900.0, "zones": ["desk","door","workbench","rack"], "inactive_links": []},
  "radio": {"aps": [{"ssid": "BVL-Corp", "bssid_hash": "a1b2c3d4", "known": true, "channel": 6}]},
  "last_badge": {"ts": 1765011190.1, "holder": "Ana", "authorized": true}
}
```
- `occupied` = motion detected now. `presumed` = no motion now, but the person is assumed still there (sat down) based on "last seen" memory and door count (A defines the logic). **Rules treat `occupied OR presumed` as "a body is there".** Helper: `st.body_in(zone) -> bool`.
- `sensing` = `ok` / `calibrating` / `uncalibrated` / `blinded` / `replay`. A's sensing engine never sets `blinded` itself: A's tamper rule sets `st.extras["blinded"] = True` on `alert.sensing_blinded` and back to `False` on `system.sensing_restored`; B's `RoomState.snapshot()` reports `sensing: "blinded"` while that flag is true (in every mode).
- `ml_intruder` (ML9 #383, D) is present **only** when `room.yaml` `ml_intruder.mode` is `shadow`: `{"mode": "shadow", "ts", "score": 0-1, "level": "low"|"elevated"|"high", "reasons": [...], "target", "evidence": {ghost, excess, desk, anomaly}, "badged", "suspects"}`. Advisory only (same `reasons` as the `ml.intruder` event). ML5's `ml` key (#371) is separate.
- `nodes[n].channel` = the channel from the node's last `HB` line (`null` before the first one). Preflight checks that every node is on `room.yaml` `sensing.channel`.

---

## 15. Config files (examples, owners in brackets)

`config/room.yaml` [A]
```yaml
room: {name: "Demo Lab", side_m: 3.0}
nodes:
  0: {name: "C6",     pos: [0.0, 0.0], door_node: true}     # ESP32-C6 mini, NW (name = device, shown by the dashboards)
  1: {name: "Laptop", pos: [3.0, 0.0], kind: ext}           # ext slot 1, NE
  2: {name: "Phone",  pos: [3.0, 3.0], kind: ext}           # ext slot 2 (phone hotspot), SE
  3: {name: "CAM",    pos: [0.0, 3.0]}                      # ESP32-CAM, SW
links: ["0-1", "2-3", "0-3", "0-2", "1-3"]                   # no 1-2: both ends are transmitters
door: {link: "0-3", side: "left"}
zones:
  door:  {label: "Entrance",          polygon: [[0,0],[1.5,1.5],[0,3]]}
  desk:  {label: "Desk (DESK-01)",    polygon: [[0,0],[3,0],[1.5,1.5]]}
  workbench: {label: "Workbench",     polygon: [[3,0],[3,3],[1.5,1.5]]}
  rack:  {label: "Server rack",       polygon: [[0,3],[3,3],[1.5,1.5]], restricted: true}
sensing:
  channel: 6
  probe_rate_hz: 50
  window_s: 1.0
  max_window_s: 5.0
  min_floor: 4
  z_on: 5.0
  z_off: 3.0
  presume_hold_s: 120
  ml: {mode: "auto", model: data/ml/sensing_model.joblib, baseline: data/ml/empty_baseline.json,
       presence_clear_p: 0.8, presence_clear_s: 3.0, zone_min_p: 0.5}   # ML5 (owner C), see below
ml_intruder:                   # ML9 (#383, owner D): advisory intruder score, never raises alert.*
  mode: "off"                  # "off" (default) | "shadow": state["ml_intruder"] + ml.intruder on level changes
  badge_window_s: 10.0
  empty_reset_s: 3.0
  presumed_evidence: 0.7
  zone_excess_evidence: 0.5
  long_crossing_evidence: 0.5
  anomaly_p0: 0.95             # only when no ML8 k-of-n alarm is given (live and eval give it)
  anomaly_model: null          # ML8 model path, e.g. data/ml/anomaly_model.npz; null = no anomaly term
  anomaly_baseline: data/ml/anomaly_empty_baseline.json   # ML8 empty-room baseline, refitted at each empty calibration
  rise_tau_s: 0.3
  decay_half_life_s: 5.0
  levels: {elevated: 0.4, high: 0.7}
  weights: {ghost: 0.9, excess: 0.8, desk: 0.95, anomaly: 0.75}   # score = 1 - prod(1 - w_i * e_i)
```
`sensing.ml` (ML5, owner C, in A's file): `off` (also when missing) | `shadow` | `auto`. With `shadow` / `auto` the state (§14) has `ml: {mode, presence, zone, count, count_mismatch, model_date, baseline, infer_ms, error}`; each of `presence` / `zone` / `count` is `{label, p, used, adopted}` (`label` null when there is no prediction; `presence` `empty`/`occupied`, `zone` a zone id or `uncertain`, `count` `0`/`1`/`2+`). `adopted`: the model beat the rule baseline on held-out sessions; `used`: it changes what the engine does (`auto` + adopted; zone and presence only, never the count). Without a model file the models stay idle and the rules decide.

`ml_intruder` (owner D, in A's file): quote `"off"` (bare `off` is a YAML boolean, also read as off). Every key has the same default in `bvl/sensing/ml/intruder.py`. The anomaly term is the ML8 model's own `k` of `n` alarm (the rule its false-alarm rate was tuned with), scored every 0.1 s of record time. ML5 presence / count count only for a decision whose model was adopted (`state.ml.<decision>.adopted`).

`nodes.<id>.kind` is `esp32` (default) or `ext`. An `ext` node is a phone or laptop that only appears as a CSI source (an ext slot, card A1.13): it has no port, no `HB`, and it counts as online while its CSI arrives. In the §14 state its `chip`, `fw`, `channel` and `last_seen` are `null`, so the tamper silent check covers ESP32s only. The 4-ESP32 square (all six links, no `kind`) is still valid.

`config/hosts.yaml` [B]
```yaml
soc_ip: 192.168.43.10
hosts:
  DESK-01: {ip: 192.168.43.21, zone: desk, users: [ana]}
  ATTACKER: {ip: 192.168.43.23}
```

`config/rules.yaml` [B, each rule owner edits own block]
```yaml
tamper:        {silent_s: 2.0, rate_drop_ratio: 0.2, rssi_drop_db: 15, shield_s: 2.0, restore_s: 5.0}
badge_vs_body: {badge_window_s: 10, tailgate_window_s: 8, order_grace_s: 2.0, linger_s: 45, after_hours: false, cooldown_s: 15}
login_vs_body: {lock_on_deny: true, unlock_grace_s: 2.0, cooldown_s: 30}
exfil:         {min_rate_bps: 2000000, sustain_s: 3, cooldown_s: 60}
bruteforce:    {max_failures: 5, window_s: 60, block_s: 300}
radio:         {deauth_threshold: 30, deauth_window_s: 5}
usb_vs_body:   {lock_on_intrusion: true}
```
This is the complete key set. Every rule also has the same defaults in code (`cfg.get(key, default)`), so a missing key never crashes a rule. Cooldowns not listed here are fixed constants in the rule code: `tamper` 30 s per node, `badge_denied` 10 s per badge, `linger` 60 s, `usb_vs_body` 30 s per host, `radio` 30 s per key. `exfil.min_rate_bps` / `sustain_s` are also read by the desk agent from `agent/agent.yaml`.

`config/badges.yaml`, `config/radio.yaml`: D (see role D). `config/portal_users.yaml`, `config/allowlist.yaml`: C (see role C).

`.env` (never committed)
```
BVL_TOKEN=<32 random hex chars, generate with: py -c "import secrets;print(secrets.token_hex(16))">
BVL_SALT=<another 32 random hex chars, for MAC/UID/USB-serial hashing>
```

---

## 16. Time

- All rule logic uses backend `ts`. Agents and services may send `source_ts` but it is display-only.
- ESP32 `ts_us` values are node-local and only used for packet-interval maths inside one node's stream.
- Timeline shows local time `HH:MM:SS`.

---

## 17. Security of our own system (owner C; judges in a cyber track will ask)

- Every write API and the agent channel require `BVL_TOKEN`. Bad token → 401 / WebSocket close 4401, and an event `system.auth_failure` (severity medium).
- Commands to the agent only come from the backend over the authenticated WebSocket. The agent accepts no inbound connections.
- The agent's isolation always keeps an allow rule to the SOC so we never lose control of an isolated machine, and it auto-releases after 10 minutes as a failsafe (also `agent\release.ps1` locally). The failsafe release emits `response.release` with `by: "failsafe"` (§11.2), so the timeline and the dashboard's `isolated` flag stay true to reality.
- Portal passwords stored as PBKDF2-SHA256 hashes, not plaintext. Session cookies `HttpOnly`, `SameSite=Strict`.
- Event log is append-only JSONL; stretch: hash-chained (each record carries `prev_hash`) so tampering is detectable.
- Honest limits to say out loud if asked: demo-grade TLS-less HTTP on an isolated LAN; in production we would use TLS + mutual auth for agents.

---

## 18. Legal and safety guardrails (owner D, non-negotiable, everyone follows)

1. **Detect only, never attack.** No jamming (illegal everywhere). No deauthing anyone's devices at the venue.
2. **Blinding demo** = wrap a node in tin foil. Transmit nothing.
3. **Deauth demo** = replay of a recording made beforehand against **our own** hotspot and **our own** phone, or clearly labelled simulated lines. Say "replay" on stage.
4. **No Flipper / BLE spam / beacon floods** at the venue.
5. CSI only from **our own** ESP-NOW probes (firmware filters by our node MACs). Management-frame watcher reads **headers only**, never payloads.
6. **Presence and count only.** No identifying people by gait or breathing, no emotion/stress inference (prohibited at work under the EU AI Act Art. 5).
7. Bystander MAC addresses are **hashed with a salt on ingestion** and never stored raw. Our own devices are allowlisted by name. Retention ≤ 30 days (`tools/purge.py`).
8. Tell the people in the demo room they are being sensed (a small sign on the table is enough).
9. Attack scripts refuse to run against any non-private IP address (`10.*`, `172.16–31.*`, `192.168.*` only).
10. Exfil test data is randomly generated, never real files.
11. **USB tests only on our own laptop with our own stick.**

---

## 19. Timeline and checkpoints

`H0` = the moment you start working after reading this. Absolute anchors on Sunday are fixed.

| When | Everyone | Gate |
|---|---|---|
| **H0 → H+1** (Phase 0) | Folder tree in the existing `polihack-v20` repo (B), everyone clones. Install ESP-IDF (A, D) and Python 3.12 venv (all). **Hardware inventory** (A): count boards, read chip type of each (`esptool.py chip_id`), USB cables/hub, RC522 + tags (D), LD2410?, power banks. Pick sensing channel. Fill names into §3. Generate `.env` | Everyone can run `hello world` in their area |
| **H+1 → H+4** (Phase 1: build against mocks) | A: CSI lines from 2 boards. B: backend + event bus + `/api/events` + `/ws/ui` + bare dashboard timeline + `tools/inject.py`. C: agent connects, `lock` works. D: RC522 reads UIDs on a test board; USB monitor prototype; `privacy.py` | **C1 (H+4):** injected events appear on the dashboard; agent locks DESK-01 on a dashboard click; CSI lines from ≥2 boards visible; **decide ESP32 delivery option** |
| **H+4 → H+9** (Phase 2) | A: 4 nodes, link z-scores live on dashboard, empty calibration. B: state, rule engine, sim mode, recorder. C: portal + auth check + Login-vs-Body rule + attack scripts. D: badge rules, USB-vs-Body rule, `csf.py`, radio component | **C2 (H+9):** scenarios 1–5 work end-to-end in **sim mode** (zone/door events injected by hand) |
| **H+9 → H+14** (Phase 3) | A: zones + door from live CSI, zone calibration, tamper rule, raw recording + replay. B: dashboard polish, CSF strip, incident report. C: exfil + isolation. D: radio watchdog + AP scanner, CSF coverage | **C3 (H+14):** scenarios 1, 3, 5 work **live**; first full recordings saved |
| Night | Sleep in shifts; nobody below 4 h. Leave a note in the chat of what is broken | |
| **Sun 07:30 → 10:00** | Fix the top issues from C3. Record good runs of every scenario (`recordings/`, copied to the team drive; never committed, §7) | |
| **Sun 10:00** | **Feature freeze.** Only bug fixes after this | |
| **Sun 10:00 → 12:00** | 3 full dress rehearsals with timing, in the real demo spot if possible. Run `tools/preflight.ps1` before each | |
| **Sun 12:00 → 13:00** | Set up on stage, re-check channel, **empty-room calibration last**, preflight, breathe | |

Checkpoint ritual (10 minutes): each person says what works, what's blocked, what they'll cut. Cut stretch items first, then should items.

---

## 20. Demo script (operator view)

| Step | Who does what | Dashboard should show |
|---|---|---|
| 0 | SOC operator: preflight green, empty calibration done, mode LIVE | All nodes green, occupancy 0, sensing OK |
| 1 Normal | Ana swipes badge at N0, walks in, sits at desk, unlocks DESK-01, logs into portal | badge ✓ (Ana) → door in → desk zone lit → `auth.unlock` → portal login **allow** "presence verified" |
| 2 Tailgate | Ana goes out (door out). Ana swipes; Ana + Bogdan walk in ~2 s apart | `alert.tailgate`, occupancy 2 |
| 3 No body | Everyone leaves (occupancy 0). Attacker laptop runs `remote_login.py` with Ana's password | Portal **deny**, `alert.login_no_body`, `response.lock` DESK-01 ✓ |
| 4 Ghost + USB | Attacker walks in **without badge** → goes to DESK-01 → plugs in a USB stick | `alert.ghost` → `alert.usb_intrusion` → `response.lock` DESK-01 ✓ |
| 5 Blind | Wrap N2 in foil | `alert.sensing_blinded` within ~3 s, node N2 red |
| 6 Exfil (should) | Room empty. Operator starts `exfil.py` on DESK-01 (pretend malware) | `alert.exfiltration` "remote: nobody at desk", `response.suspend` + `response.isolate`; then operator clicks **Release** |
| 7 Radio (should) | Replay deauth recording; teammate turns on phone hotspot named `BVL-Corp` | `alert.deauth_flood` (badge "REPLAY"), `alert.rogue_ap` |

---

## 21. Top demo risks and fallbacks

| # | Risk | Likelihood / impact | Fallback |
|---|---|---|---|
| 1 | **Live CSI sensing is unreliable on stage** (crowd moving near the square, venue 2.4 GHz congestion, baseline drift) | High / high | (a) Keep the square small (≤3 m) and the audience ≥1.5 m away from it; (b) re-pick the channel Sunday morning; (c) empty-room calibration as the very last setup step; (d) **replay mode**: real recordings of every scenario made Sunday morning, replayed through the same pipeline, with a visible "REPLAY" badge. Say it out loud: honesty beats a failed demo |
| 2 | **Door counting / tailgating misfires** (two people close together look like one; a still person fades out) | High / medium | Choreograph: second person enters 2 s after the first; people walk, don't stand in the door. "Presumed" occupancy holds a seated person. If counting still fails live, show scenario 2 from replay and explain the limit (it is in the pitch as a known limit with mmWave as the fix) |
| 3 | **Windows/network glue fails**: agent not elevated, firewall blocks ports, hotspot changes IPs, LockWorkStation fails, isolation cuts the agent off | Medium / high | `tools/preflight.ps1` checks ports, IPs, token, agent connection and does a test lock; IPs re-checked Sunday morning; isolation always keeps an allow rule to the SOC + 10 min auto-release + `release.ps1`; rehearse 3× on the exact laptops |

Other risks: one ESP32 dies → buy/bring spares, keep a flashed spare with id stored by `ID` command; mixed chip models give different CSI layouts → identify in Phase 0 and use 4 identical chips for the square; serial bandwidth too high → lower `RATE` (30 Hz on USB, ≤ 25 Hz in relay mode). Do not lower `BVL_CSI_OUT_BYTES` below 128: the decoder needs all 128 bytes.

---

## 22. Definition of done for the demo

- [ ] Scenarios 1–5 run live end-to-end 3 times in a row without code changes.
- [ ] A replay recording exists for each of scenarios 1–7.
- [ ] Preflight script passes on the stage setup.
- [ ] Dashboard readable on the demo laptop (2048×1280 at 125 %) and in the pitch screenshots, "REPLAY"/"SIM" badge clearly visible when not live.
- [ ] Every alert shows an explanation sentence and what the system did.
- [ ] Release/unlock path tested: no laptop is left isolated.

## 23. Numbers for the pitch (collect them, don't invent them)

| Metric | How | Owner |
|---|---|---|
| Zone accuracy | 10 walk-ins per zone, count correct zone / total; confusion matrix | A |
| Door in/out accuracy | 20 single crossings, 10 paired crossings | A |
| Time to detect blinding | Stopwatch from foil to alert, 5 tries | A |
| Login-gate latency | Portal login → decision, from logs | C |
| USB insert → lock latency | Stopwatch / logs from stick insert to `response.lock`, 5 tries | D |
| Exfil: bytes sent before containment | From agent logs | C |
| Hardware cost per room | Real receipts / links | A |

Anything without a measurement is labelled "estimate" on slides.

---

## 24. NIST CSF 2.0 mapping (owner D, reviewed by C)

**Why:** CSF 2.0 (NIST CSWP 29, February 2024) is the framework judges and enterprise buyers recognise. Tagging every alert and response with CSF ids makes the product easy to understand ("we strengthen Detect and Respond, and add physical evidence to Protect"), and it fits the NIS2 compliance story.

> **Before anything goes on a slide:** check every id below against the official CSF 2.0 Core (nist.gov/cyberframework). These were written from memory. `backend/bvl/csf.py` must contain only ids that were checked, with their official titles.

### 24.1 The six Functions and where we act

| Function | What it means | What Body-vs-Logs contributes |
|---|---|---|
| **GV Govern** | Strategy, policy, roles, legal requirements | Policies as config (`rules.yaml`), privacy guardrails (§18), GDPR / EU AI Act limits (GV.OC: legal and regulatory requirements understood) |
| **ID Identify** | Assets, risks, improvement | Inventory of nodes, hosts, badges, protected SSIDs (ID.AM); each alert explains the risk; evaluation numbers feed improvement (ID.IM) |
| **PR Protect** | Safeguards | Presence-gated login (PR.AA: access control); physical access monitoring with badges (PR.AA-06); log generation (PR.PS-04); exfil blocking protects data in transit (PR.DS) |
| **DE Detect** | Find and analyse adverse events | **Core of the product.** Physical environment monitoring (DE.CM-02), network monitoring (DE.CM-01), personnel/technology activity monitoring (DE.CM-03), endpoint runtime monitoring (DE.CM-09), correlation of multiple sources (DE.AE-03), incident declaration (DE.AE-08) |
| **RS Respond** | Act on a detected incident | Lock session, deny login, suspend process, isolate host (RS.MI: mitigation and containment); incident timeline and report (RS.AN, RS.CO) |
| **RC Recover** | Restore normal operations | Release isolation, unlock, recalibrate sensing, tamper recovery (RC.RP) |

### 24.2 Tag table (use exactly these in `data.csf`)

| Event | CSF ids |
|---|---|
| `alert.tailgate`, `alert.ghost`, `alert.after_hours` | `PR.AA-06`, `DE.CM-02`, `DE.AE-03` |
| `alert.badge_denied` | `PR.AA-06`, `DE.CM-02` |
| `alert.linger` | `DE.CM-02`, `DE.CM-03` |
| `alert.usb_intrusion` | `DE.CM-02`, `DE.CM-09`, `DE.AE-03` |
| `alert.login_no_body`, `alert.unlock_no_body` | `PR.AA-03`, `DE.CM-03`, `DE.AE-03` |
| `alert.bruteforce` | `PR.AA-03`, `DE.CM-01`, `DE.AE-02` |
| `alert.exfiltration` | `PR.DS-02`, `DE.CM-01`, `DE.CM-09`, `DE.AE-03`, `DE.AE-08` |
| `alert.deauth_flood`, `alert.rogue_ap` | `DE.CM-01`, `DE.AE-02` |
| `alert.sensing_blinded`, `alert.node_offline` | `DE.CM-02`, `PR.IR` (resilience of the monitoring itself) |
| `response.deny_login`, `response.lock` | `RS.MI-01` |
| `response.suspend`, `response.isolate` | `RS.MI-01` |
| `response.release`, `sensing.calibrated` (after tamper) | `RC.RP` |
| incident report export | `RS.AN-03`, `RS.CO` |

`PR.IR`, `RC.RP` and `RS.CO` are **category-level** ids (no `-NN` suffix). They are valid tags: `bvl.csf` keeps them in `CATEGORIES`, and `bvl.csf.check()` accepts any id found in `SUBCATEGORIES` **or** `CATEGORIES`.

### 24.3 Where CSF shows up in the product
- **Dashboard** (B): each alert card shows its CSF chips; a strip of six Function tiles (GV ID PR DE RS RC) lights up when an event in that Function happens. Clicking a chip shows the official subcategory title.
- **Incident report** (B, should): one-click export of an incident (alert + related evidence + responses) as Markdown/HTML, grouped by CSF Function: Detect → Respond → Recover.
- **Coverage page** (D, should): `docs/csf-coverage.md` + a dashboard tab with a table of every subcategory we touch, which rule implements it, and how it was tested.
- **Pitch**: one slide with the six Functions and our coverage; one line per scenario saying which Function it demonstrates.
