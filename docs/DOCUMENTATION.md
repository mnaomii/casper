# Body-vs-Logs: project documentation

This document explains **what Body-vs-Logs is, why it exists, how every part works, and how the parts fit together**. It is written for anyone: a judge, a new teammate, a reviewer, or one of us six months from now. You should be able to read it top to bottom without opening the code. When you want the details, every section names the files to look at.

Other documents and what they are for:

| Document | Use it for |
|---|---|
| This file | Understanding the whole system in depth |
| [`README.md`](../README.md) | Installing and starting things, fast |
| [`00-SHARED-CONTRACT.md`](00-SHARED-CONTRACT.md) | The binding agreement between the four roles: exact formats, names, ports, APIs. If this file and the contract disagree on a format, the contract wins |
| `01..04-ROLE-*.md` | Each role's plan and background |
| [`tasks/*.md`](tasks/) | The task cards (one per GitHub issue) |
| [`WORKFLOW.md`](WORKFLOW.md) | Git workflow |
| [`threat-model.md`](threat-model.md), [`pitch-limits.md`](pitch-limits.md) | Security of our own system, honest answers for judges |
| [`privacy.md`](privacy.md), [`csf-coverage.md`](csf-coverage.md) | Privacy note, NIST CSF 2.0 coverage |
| [`hardware.md`](hardware.md), [`bringup.md`](bringup.md) | Boards, cables, first-day bring-up |

State of the code described here: `main` on 2026-12-05 (hackathon day 1). Section 20 lists what is not done yet.

---

## Contents

1. [The idea](#1-the-idea)
2. [Glossary](#2-glossary)
3. [The demo scenarios](#3-the-demo-scenarios)
4. [Architecture](#4-architecture)
5. [Physical layer: sensing people with Wi-Fi](#5-physical-layer-sensing-people-with-wi-fi)
6. [The backend platform](#6-the-backend-platform)
7. [Detection rules](#7-detection-rules)
8. [The desk agent (endpoint)](#8-the-desk-agent-endpoint)
9. [The CorpAI portal (protected AI system)](#9-the-corpai-portal-protected-ai-system)
10. [Badges, USB and radio](#10-badges-usb-and-radio)
11. [The dashboard](#11-the-dashboard)
12. [Attack simulation tools](#12-attack-simulation-tools)
13. [Security of our own system](#13-security-of-our-own-system)
14. [Privacy, legal and safety guardrails](#14-privacy-legal-and-safety-guardrails)
15. [NIST CSF 2.0 mapping](#15-nist-csf-20-mapping)
16. [Configuration reference](#16-configuration-reference)
17. [Running the system](#17-running-the-system)
18. [Testing and CI](#18-testing-and-ci)
19. [Team, ownership and workflow](#19-team-ownership-and-workflow)
20. [Status and known gaps](#20-status-and-known-gaps)
21. [Where to find what](#21-where-to-find-what)

---

## 1. The idea

### 1.1 The problem

Security tools trust logs. A login log says "Ana logged in". A badge log says "Ana's card opened the door". A USB log says "a drive was plugged into DESK-01". Each log is believed on its own, so an attacker only has to make **one** log look normal:

- a stolen password produces a perfectly normal login record, even when Ana is at home;
- one badge swipe can let two people in (tailgating);
- someone who walks in behind a colleague never swiped at all, but can still plug a USB stick into a desk PC;
- malware on a desk PC can upload data while nobody is sitting there.

What is missing is a **second, independent witness**: is there actually a human body where the logs say one is?

### 1.2 Our answer

Body-vs-Logs adds that witness. ESP32 boards at the corners of a room exchange small Wi-Fi packets. A human body changes how those packets travel (it absorbs and reflects 2.4 GHz energy), and the ESP32 can measure this change as **CSI (Channel State Information)**. From that we know, roughly and without cameras, **which zone of the room is occupied and when someone walks through the door**.

A backend then **cross-checks the physical picture against the digital and radio logs**:

| The logs say | The room says | Verdict |
|---|---|---|
| Ana logged in on the portal | Nobody is at Ana's desk | Stolen credentials: deny the login, lock the desk PC |
| One badge swipe | Two people crossed the door | Tailgating |
| A USB stick was plugged into DESK-01 | Nobody who badged in is at the desk | Intrusion: lock the PC |
| DESK-01 is uploading 50 MB to an unknown host | Nobody is at the desk | Malware / remote attacker: suspend the process, isolate the PC |

When the room and the logs disagree, the system raises an **alert** with a one-sentence explanation, and where it is safe it also **acts**: denies a login, locks a Windows session, suspends a process, or isolates a laptop from the network.

### 1.3 Why it fits the hackathon theme

The theme is multi-layered security. Here one layer (**physical**: bodies in a room) protects another (**digital**: logins, endpoints, data, and the "AI system" we protect, the CorpAI portal). The sensor itself is also defended: covering or unplugging a sensing node is detected and treated as an attack (scenario 5).

Every alert and every response is tagged with **NIST CSF 2.0** ids, so the product can be explained in the framework judges and enterprise buyers already know (section 15).

### 1.4 What we deliberately do not do

- No cameras, no audio, no identification of people. Presence and counts only (section 14).
- No x/y tracking: four named zones plus door crossings are enough for every scenario.
- No attacking anything: radio "attacks" in the demo are replays of recordings made against our own equipment.
- No honeypots or deception (team decision). The system detects and blocks.

---

## 2. Glossary

| Term | Meaning |
|---|---|
| **CSI** | Channel State Information: for each received Wi-Fi packet, the amplitude and phase of each OFDM subcarrier. Bodies change it |
| **Node** | One ESP32 sensing board. `N0`..`N3`, ids `0`..`3`. N0 is the door node and carries the badge reader |
| **Link** | A pair of nodes, written smaller id first: `0-1`, `1-2`, `2-3`, `0-3`, `0-2`, `1-3`. Four sides and two diagonals. The **door link is `0-3`** |
| **Probe** | A small ESP-NOW broadcast packet a node sends so the others can measure CSI on it |
| **Zone** | One of four triangles of the room: `door`, `desk`, `workbench`, `rack` |
| **Occupied / presumed** | `occupied` = motion in the zone now. `presumed` = no motion now, but the person who was last seen there has not left (sitting still). Rules treat **occupied or presumed** as "a body is there" |
| **Body check** | The backend's note on every digital event: which zone is bound to it and whether a body is there right now |
| **Event** | One immutable fact, as a JSON object (section 6.1). Everything in the system is an event |
| **Rule** | A Python class that reads events and room state and raises alerts, sends commands or answers login checks |
| **Alert** | An event of type `alert.*`: severity, explanation, what was done, CSF tags |
| **Response** | An event of type `response.*`: the result of a command (lock, isolate, ...) |
| **SOC** | The laptop that runs the backend, portal and dashboard ("security operations centre") |
| **DESK-01** | The desk laptop in the room, running the desk agent |
| **ATTACKER** | The laptop that runs the attack simulations |
| **Desk agent** | Our Python program on DESK-01: reports lock/unlock, logons, uploads and USB drives; executes lock/isolate/suspend |
| **CorpAI portal** | The web app we protect: a fake internal "AI assistant" with a login page |
| **Sim mode** | Backend mode where sensing is ignored and zone/door events are injected by hand or by scripts |
| **Replay mode** | Raw serial recordings played back through the real pipeline (the stage fallback) |
| **Live mode** | Real sensors |
| **Fail closed** | When the safety check itself fails, deny (for logins) |

---

## 3. The demo scenarios

The whole system exists to make these seven scenarios work. The room has a door on the left side, a desk zone at the top bound to DESK-01 and user `ana`, a workbench on the right, and a restricted server rack at the bottom.

| # | Scenario | What happens | What the system does | Priority |
|---|---|---|---|---|
| 1 | **Normal** | Ana swipes, walks in, sits at the desk, unlocks DESK-01, logs into the portal | No alert. Timeline: badge OK, door in, desk zone, unlock, `auth.verified` "Login verified by physical presence" | must |
| 2 | **Tailgate** | Ana swipes once; two people walk in | `alert.tailgate` (high) | must |
| 3 | **Login without a body** | Room empty. Ana's stolen password is used on the portal from the ATTACKER laptop | Login denied, DESK-01 locked, `alert.login_no_body` (high) | must |
| 4 | **Ghost + USB** | Someone walks in without badging, goes to DESK-01, plugs in a USB stick | `alert.ghost`, then `alert.usb_intrusion` (high), DESK-01 locked | must |
| 5 | **Blinding** | A node is wrapped in tin foil or unplugged | `alert.sensing_blinded` (high) | must |
| 6 | **Exfiltration** | Desk empty; a script on DESK-01 uploads a large file to the ATTACKER laptop | `alert.exfiltration` (critical), process suspended, DESK-01 isolated; operator releases | should |
| 7 | **Radio attack (replay)** | A recorded deauth flood is replayed; a phone hotspot clones our SSID | `alert.deauth_flood`, `alert.rogue_ap` | should |

### 3.1 Scenario 3, end to end

This is the flagship scenario, so here is every step and which component does it.

```mermaid
sequenceDiagram
    participant Att as ATTACKER laptop<br/>tools/attack/remote_login.py
    participant P as CorpAI portal :8100
    participant B as Backend :8000<br/>(bus + rule engine)
    participant R as LoginVsBodyRule
    participant A as Desk agent on DESK-01
    Att->>P: POST /login ana / correct password
    P->>P: PBKDF2 check: password OK
    P->>B: POST /api/events auth.attempt (password_ok true)
    B->>B: body_check enrichment: zone desk, body false
    P->>B: POST /api/auth/check {user: ana, source_ip}
    B->>R: on_auth_check
    R->>R: zone(ana)=desk, sensing ok, nobody at desk
    R->>B: alert.login_no_body (high) + command lock DESK-01
    R-->>B: Decision deny "No one is physically at DESK-01"
    B->>B: auth.login (deny) + response.deny_login
    B-->>P: {decision: deny}
    P-->>Att: 403 "physical presence could not be verified"
    B->>A: ws cmd lock
    A->>A: LockWorkStation()
    A-->>B: cmd_result ok
    B->>B: response.lock (ok true)
```

If the backend is down or slow, the portal denies anyway (fail closed, section 9.3). If the room sensing itself is broken (uncalibrated or blinded), the rule allows the login but raises a medium warning: we chose availability over security for that case and say so in the pitch (section 7.5).

### 3.2 The other scenarios in one line each

- **2 Tailgate:** the badge rule remembers the last authorized swipe; the first `door.cross in` uses it; a second `in` within `tailgate_window_s` (8 s) of the swipe is a tailgate.
- **4 Ghost + USB:** a `door.cross in` with no swipe in the last `badge_window_s` (10 s), or a `zone.enter` in an empty room that no door crossing explains, is a ghost; the badge ledger now holds an "unknown" person. The desk agent's USB module reports `usb.inserted`; the USB rule sees an unbadged person inside (or nobody at the desk) and locks DESK-01.
- **5 Blinding:** the tamper rule notices a node that went silent, or whose three links all collapsed in packet rate or signal strength (foil), and raises `alert.sensing_blinded`.
- **6 Exfiltration:** the desk agent measures upload rate every second; 3 s above 2 MB/s to a non-allowlisted address gives `net.upload_spike`; the exfil rule classifies it by who is at the desk and sends suspend + isolate.
- **7 Radio:** deauth frames seen by the radio watcher are counted per access point; 30 in 5 s is a flood. A separate AP scanner flags our SSID broadcast from an unknown BSSID or with weaker security.

---

## 4. Architecture

### 4.1 Machines and network

Three Windows laptops and the ESP32 boards.

| Machine | Runs | Where |
|---|---|---|
| **SOC** | Backend (FastAPI, port 8000) with the dashboard, CorpAI portal (port 8100), AP scanner, serial connection to the ESP32s | Outside the room, on the projector |
| **DESK-01** | Desk agent (elevated PowerShell) with the USB module, a browser to the portal | In the desk zone |
| **ATTACKER** | Attack simulations, exfil sink server on port 9000 | Outside the room |

All laptops join one private hotspot named **`BVL-Corp`** (never the venue Wi-Fi). The ESP32s do **not** join any network: they talk only ESP-NOW on a fixed sensing channel and deliver their data over USB serial. IPs live in `config/hosts.yaml`.

### 4.2 Data flow

```mermaid
flowchart LR
    subgraph Room
        N[ESP32 nodes<br/>ESP-NOW probes + CSI<br/>badge reader, radio watcher]
        D[DESK-01<br/>desk_agent.py<br/>+ usb_monitor module]
    end
    subgraph SOC[SOC laptop: backend process :8000]
        S[Serial source / replay] --> I[Ingest pipeline<br/>parser + decoder]
        I -->|CSI, HB| SE[Sensing engine<br/>scores, zones, door, occupancy]
        I -->|BADGE, MGMT| H[D's hooks<br/>badge.swipe, radio.deauth_burst]
        SE -->|zone.*, door.cross| BUS
        H --> BUS
        BUS[Event bus<br/>enrich, remember, record] --> ENG[Rule engine<br/>7 rules]
        BUS --> REC[(Recorder<br/>hash-chained JSONL)]
        BUS --> UI["/ws/ui stream"]
        ENG -->|alert.*| BUS
        ENG -->|commands| HUB["Agent hub /ws/agent"]
        HUB -->|response.*| BUS
        ST[Room state] -.-> ENG
    end
    N -->|"USB serial lines"| S
    D <-->|"events / commands"| HUB
    P["CorpAI portal :8100"] -->|"auth.attempt, /api/auth/check"| BUS
    SCAN["AP scanner"] -->|"radio.rogue_ap, AP list"| BUS
    UI --> DASH[Dashboard in a browser]
```

Key properties of this design:

- **One process, one event bus.** Everything that happens becomes an event on the bus. The bus enriches it, stores it in memory, writes it to disk, shows it on the dashboard, and hands it to the rules. Rules can only act through the bus and the command channel, so every decision is visible and recorded.
- **Producers never talk to rules directly.** Sensing, the agent, the portal and the scanner only produce events. This is what let four people build in parallel against a fixed contract.
- **Time is the backend's receive time.** Every event gets `ts` when it reaches the backend; rules compare only these. Clocks of different machines are never compared.
- **Sim mode replaces the sensors, not the logic.** In sim mode the same rules run on hand-made `zone.*` and `door.cross` events, which is how the logic was tested before hardware existed.

### 4.3 Inside the backend process

`backend/app.py` builds everything at start-up, in this order: load `.env` and the YAML configs, create the event bus and room state, add the body-check enricher, create the recorder (hash chain on), the agent hub, A's sensing engine, the ingest glue, the rules (`bvl.rules.RULES`) and the rule engine. Then FastAPI routes are mounted, and the dashboard folder is served as static files at `/`.

Background loops (asyncio tasks):

| Every | Loop | What it does |
|---|---|---|
| continuous | `engine.run()` | Takes events from the engine queue, calls each subscribed rule |
| 0.2 s | engine tick | `on_tick(now)` on every rule (timers: grace periods, linger, tamper) |
| 0.1 s | sensing tick | Runs the zone classifier, door state machine and occupancy |
| 0.2 s | state broadcast | Sends the room state to all dashboards (5 Hz) |
| 1.0 s | recorder flush | Flushes the JSONL log to disk |

Serial ports are read in their own threads (`bvl.ingest.serial_source`) and handed to the asyncio loop thread-safely. The backend refuses to start without `BVL_TOKEN` in `.env`. `BVL_START_MODE=sim` starts it in sim mode.

---

## 5. Physical layer: sensing people with Wi-Fi

Owner: role A. Code: `firmware/`, `backend/bvl/ingest/`, `backend/bvl/sensing/`, `backend/bvl/rules/tamper.py`.

### 5.1 Why Wi-Fi can see a body

Wi-Fi (802.11 OFDM) splits a channel into many narrow **subcarriers**. To decode a packet, the receiver estimates how the channel changed each subcarrier's amplitude and phase; this estimate is the CSI. The human body is mostly water, which absorbs and reflects 2.4 GHz energy. When a person stands in or near the straight line between two nodes, or moves nearby, the multipath pattern changes, and the CSI amplitudes **fluctuate**. A still, empty room gives stable CSI; movement gives variance.

We do not try to recognise anyone from the signal. We only measure **how much each link is disturbed**, then ask: which combination of disturbed links matches which zone, and did the door link fire before the inside links (someone came in) or after (someone left)?

### 5.2 Geometry

```
        x→
  y  N0 (0,0) ──────── side 0-1 ──────── N1 (3,0)
  ↓   │╲              DESK              ╱│
      │  ╲        (top triangle)      ╱  │
 door │    ╲                        ╱    │  side 1-2
 side │ DOOR ╲   diagonals 0-2, 1-3╱ WORKBENCH
 0-3  │ (left) ╳     (centre)         (right)
      │      ╱  ╲                  ╱  ╲  │
      │    ╱       RACK (bottom, restricted)
     N3 (0,3) ──────── side 2-3 ──────── N2 (3,3)
```

A 3 m square, nodes at the corners, 6 links. The physical door gap is on the left side, so people entering first disturb link `0-3`, then the inside links. Zones are the four triangles between the centre and each side (`config/room.yaml`).

### 5.3 Firmware

ESP-IDF v5.4 (C). `firmware/main/main.c` only starts two components:

- **`bvl_io`** (A): a thread-safe output queue. Wi-Fi callbacks must never print, so every line is queued with `bvl_out_line()` and written by a dedicated task. It also reads commands from the serial port.
- **`bvl_csi`** (A): Wi-Fi in station mode but **never connected** to an access point; ESP-NOW broadcast **probes** on a fixed channel at a fixed PHY rate (HT20, MCS0) so CSI is comparable packet to packet; CSI capture filtered to our own probes (a `"BVL1"` magic in the payload); a MAC-to-node table; a 1 Hz heartbeat.

D's two components are compiled in by Kconfig switches: **`bvl_badge`** (RC522 RFID reader on node 0, emits `BADGE` lines, 2 s debounce per card) and **`bvl_radiowatch`** (promiscuous capture of **management frame headers only**: deauth/disassoc, rate-limited to 20 lines/s per node, plus a 5 s summary).

**Serial line protocol** (full spec: contract §10). ASCII, comma-separated, one record per line, 921600 baud:

| Record | Content |
|---|---|
| `CSI` | receiving node, transmitting node, seq, RSSI, noise floor, PHY fields, timestamp, length, raw CSI bytes in hex (128 bytes = 64 subcarrier positions by default) |
| `HB` | heartbeat once per second: uptime, free heap, TX ok/fail, probes received, channel, chip, firmware version |
| `BADGE` | badge UID (node 0) |
| `MGMT` / `MGMTSUM` | one deauth/disassoc frame header / a 5 s count |
| `MMW` | optional mmWave radar (stretch, not built) |
| `LOG` | human-readable firmware log; also `ACK`/`NAK` for commands |

**Commands** the backend can send: `ID <n>` (store node id), `CH <c>` (switch channel), `RATE <hz>` (probe rate, default 50), `PING`, `REBOOT`. Boards are identified by the `node` field, never by COM port.

**Three delivery modes**, all producing the same lines so the backend does not care:

| Mode | How | Notes |
|---|---|---|
| USB hub | All four nodes on USB to the SOC laptop | The development default |
| Relay (`BVL_RELAY_MODE`) | Nodes 1..3 on power banks send their lines to node 0 over ESP-NOW (CSI in compact binary form); node 0 rebuilds the exact text line and prints it. Node 0 forwards `CH`/`RATE` to the others | Needs `RATE` ≤ 25 (20 used) to fit the serial budget |
| External transmitters (`BVL_EXT_TX_MODE`) | One ESP32 receives; a phone hotspot and laptops act as transmitters. `SEEN` lists nearby MACs, `TX <slot> <mac>` binds a device to source slot 1..3 so its CSI appears as `CSI,<node>,<slot>,...` | Built because only one ESP32 was available at the hackathon. Classic ESP32 gets CSI only from legacy frames, so laptop Wi-Fi adapters must be set to 802.11a/b/g. Gives ~6 lines/s per source |

### 5.4 Ingest

`backend/bvl/ingest/`:

- **`serial_source.py`** reads every ESP32 serial port in its own thread, reconnects when a cable is pulled, and sends commands.
- **`parser.py`** turns each line into a typed record (`CsiRecord`, `HbRecord`, `BadgeRecord`, ...). Lines that are not ours (boot messages, ESP-IDF logs) are ignored and counted; malformed lines are counted, never fatal.
- **`csi_decode.py`** decodes the hex buffer into **52 subcarrier amplitudes**: bytes are int8 (imaginary, real) pairs; positions 0 (DC) and 27..37 (guard band) are dropped. Only the classic ESP32/S3 layout is supported.
- **`pipeline.py`** routes records: CSI/HB/MMW to the sensing engine; `BADGE` to D's badge hook; `MGMT`/`MGMTSUM` to D's radio hooks; `LOG` to the logger. Nothing raised by a hook or the sensing engine escapes: ingest must never die.
- **`recorder.py`** (raw recorder) and **`replay_source.py`**: every raw line can be saved with its receive time to `recordings/<scenario>-<HHMMSS>.jsonl` and played back later through the **same** pipeline. This is the stage fallback (section 17.4).

### 5.5 From CSI to "someone is at the desk"

`backend/bvl/sensing/`. Every step takes time from the caller and never reads the wall clock, so the whole chain is replayable and testable.

```mermaid
flowchart LR
    A[52 amplitudes per packet] --> B[Normalise by mean<br/>optional Hampel filter]
    B --> C[Link score:<br/>mean over subcarriers of<br/>std over the last 1 s]
    C --> D[z-score vs empty-room<br/>baseline: median, 1.4826·MAD]
    D --> E[Hysteresis:<br/>active if z above 5 for 0.3 s<br/>inactive if z below 3 for 1.5 s]
    E --> F[Zone classifier]
    E --> G[Door state machine]
    F --> H[Occupancy + presumed]
    G --> H
    H --> I[zone.enter / zone.exit / door.cross events]
```

1. **Link score** (`csi.py`). For each direction of each link, every packet is normalised by its mean amplitude (removes automatic gain jumps), optionally Hampel-filtered, and kept for `window_s` (1 s). The score is the mean, over subcarriers, of each subcarrier's standard deviation over time. The link score is the mean of its two directions. Packet rate and RSSI per link and receive rate per node are tracked too.
2. **Calibration and z-score** (`calibration.py`). During a 30 s **empty-room calibration** the scores of every link are collected; the baseline is the median and the spread is 1.4826 × MAD (a robust standard deviation that ignores spikes). Afterwards each score becomes `z = (score − baseline) / max(spread, eps)`. Calibration is saved to `data/calibration.json`.
3. **Hysteresis.** A link becomes **active** when `z > z_on` (5) for `z_on_s` (0.3 s), and inactive when `z < z_off` (3) for `z_off_s` (1.5 s). Two thresholds and two timers stop flicker.
4. **Zone classifier** (`zones.py`), kept simple and explainable. The feature vector is the six z-scores clipped to [0, 20]. If their sum is below `zone_gate_sum` (8) there is no motion. Otherwise the nearest **template** by cosine similarity wins; below `zone_min_similarity` (0.7) the answer is "uncertain". A zone must win for `zone_hold_s` (0.5 s) before it is confirmed. Default templates come from geometry: the side link next to a zone weighs 1.0, both diagonals 0.6, the other sides 0.1. A **zone calibration** (a person walks inside one zone for 20 s) learns a real template for that zone.
5. **Door state machine** (`door.py`). Per tick: *outside* = only the door link `0-3` active; *inside* = any other link active; *quiet* = nothing active. **IN** = the outside signature, then inside activity within 3 s, confirmed when the door link goes quiet. **OUT** = the door link rises while inside activity is recent, then everything goes quiet within 4 s. A crossing on which the door link stayed active longer than 2.5 s is marked `long_crossing` (maybe two people). Known limit: someone standing in the door and then everything going quiet can look like an OUT.
6. **Occupancy** (`occupancy.py`). `count` = people inside, from door crossings, never below 0. `occupied[zone]` = the classifier confirms the zone now. `presumed[zone]` = this was the last zone with motion, `count > 0`, and the motion was at most `presume_hold_s` (120 s) ago. This is how a person sitting still at the desk still counts as a body. A zone becoming present emits `zone.enter`; becoming absent emits `zone.exit`.

`engine.py` (`SensingEngine`) ties it together and also produces the sensing part of the room state: per-link z, active flag, rate and RSSI; per-node online flag, chip, firmware, channel; calibration time.

Debug tools: `dashboard/sensing.html` (live per-link charts, calibration wizard) and the WebSocket `/ws/sensing?link=0-1` (52 normalised amplitudes at 10 Hz). `tools/eval/` measures zone and door accuracy from labelled recordings for the pitch numbers.

### 5.6 The sensor defends itself: tamper rule

`backend/bvl/rules/tamper.py`. Losing the sensor is itself a security event (scenario 5).

| Condition | Event |
|---|---|
| A node sent no line for `silent_s` (2 s) | `alert.node_offline` (medium) |
| Two or more nodes silent at once, or one silent while the room is armed | `alert.sensing_blinded` (high), reason `silent` |
| A node still talks, but all three of its links collapsed (packet rate below 20 % of normal, or RSSI down 15 dB) for `shield_s` (2 s): the foil case | `alert.sensing_blinded` (high), reason `shielded` |
| No silent or shielded node for `restore_s` (5 s) afterwards | `system.sensing_restored` (info, suggests recalibration) |

While blinded, the room state reports `sensing: "blinded"`, and the login rule knows presence cannot be trusted.

---

## 6. The backend platform

Owner: role B. Code: `backend/app.py`, `backend/bvl/core/`.

### 6.1 Events

Every fact is an event (`bvl/core/events.py`):

```json
{
  "id": "e_3f9a1c2b7d10",
  "ts": 1765011234.512,
  "source_ts": null,
  "type": "alert.login_no_body",
  "layer": "digital",
  "severity": "high",
  "source": "rule:login_vs_body",
  "title": "Login for ana denied: nobody at DESK-01",
  "zone": "desk",
  "host": "DESK-01",
  "data": {"explanation": "...", "response": "login denied, DESK-01 locked", "csf": ["PR.AA-03", "DE.CM-03", "DE.AE-03"]},
  "related": ["e_a8d261dab507"]
}
```

- `id` and `ts` are set by the backend. External producers send events without them; `complete_incoming()` validates and fills them, and invalid events are rejected.
- `layer` (`physical` / `digital` / `radio` / `response` / `system`) drives the timeline colour.
- `severity`: `info`, `low`, `medium`, `high`, `critical`. Every alert is at least `medium`.
- `related` lists the evidence: an alert points at the events that caused it, so the incident report can rebuild the story.
- Every `alert.*` carries `data.explanation` (one sentence a judge understands), `data.response` (what the system did, or `"alert only"`) and `data.csf`.

The full event catalogue (about 40 types) is in contract §11.2. The families:

| Family | Examples | Producer |
|---|---|---|
| Physical | `zone.enter`, `zone.exit`, `door.cross`, `badge.swipe`, `sensing.calibrated` | sensing (A), badge hook (D) |
| Digital | `auth.attempt`, `auth.login`, `auth.lock`, `auth.unlock`, `auth.verified`, `net.upload_spike`, `usb.inserted`, `usb.removed`, `usb.allowed` | agent, portal (C), USB module (D), engine |
| Radio | `radio.deauth_burst`, `radio.rogue_ap` | radio hooks, AP scanner (D) |
| Response | `response.lock`, `.isolate`, `.release`, `.suspend`, `.deny_login`, `.failed` | engine / agent hub |
| Alerts | `alert.tailgate`, `.ghost`, `.badge_denied`, `.linger`, `.after_hours`, `.usb_intrusion`, `.deauth_flood`, `.rogue_ap`, `.login_no_body`, `.unlock_no_body`, `.exfiltration`, `.bruteforce`, `.sensing_blinded`, `.node_offline` | rules |
| System | `system.mode`, `system.armed`, `system.agent`, `system.rule_error`, `system.auth_failure`, `system.sensing_restored` | backend, tamper rule |

### 6.2 The event bus

`bvl/core/bus.py`. `publish(ev)` does, in order and without ever blocking:

1. **Enrich.** Every event with layer `digital` gets `data.body_check = {zone, body, sensing}`: the zone bound to the event's host or user (`config/hosts.yaml`), whether a body is in it right now, and the sensing state. This is what makes "Logs vs Body" visible for every login, USB and upload event.
2. **Remember** it in a ring buffer of the last 5000 events (with an id index), used by `GET /api/events` and by rules through `ctx.recent()`.
3. **Listeners**: the room state applies it (lock flags, armed flag, sim zones).
4. **Record** it to disk.
5. Put it on the **rule engine queue**.
6. Put it on every **dashboard** queue.

A failing step is logged and skipped; it never stops the others. Full queues drop and count (`dropped_ui`, `dropped_engine`) instead of blocking.

### 6.3 Room state

`bvl/core/state.py` (`RoomState`). What rules read and what the dashboard draws at 5 Hz: mode, armed flag, sensing state, occupancy, the four zones (occupied, presumed, last motion, score), links, nodes, connected agents (connected, locked, isolated, suspended pids), calibration, the AP list and the last badge. Helpers for rules: `body_in(zone)` (occupied or presumed), `zone_empty`, `zone_for(host or user)`, `occupancy`. In live mode the sensing parts come from A's engine; in sim mode they come from injected events. `extras` is a scratch area other roles use for shared objects (the badge ledger, the `blinded` flag); it is never sent to the dashboard.

### 6.4 The rule engine

`bvl/core/engine.py`. A rule is a plain class:

```python
class Rule:
    name = "base"
    subscribes = ()                          # event types; "alert." style prefixes allowed
    def on_event(self, ev, st, ctx): ...     # an event arrived
    def on_tick(self, now, st, ctx): ...     # every 200 ms
    def on_auth_check(self, req, st, ctx): ...  # synchronous login decision -> Decision or None
```

What a rule may do, through `ctx` (`RuleContext`): `now()`, `emit(...)`, `alert(...)` (rejects unknown CSF ids), `command(host, cmd, args)` (send to an agent), `recent(type_prefix, within_s, **match)` (search recent events), `config(name)` (its block of `config/rules.yaml`), `cooldown(key, seconds)` (one alert per situation, not fifty).

Engine guarantees:

- Rules run **one at a time** under a lock, so rule code needs no thread safety.
- A rule that throws is caught and reported as `system.rule_error` (at most once per 5 s per error); the backend keeps running.
- Rules are loaded from a **guarded table** in `bvl/rules/__init__.py`: a rule that fails to import is logged and skipped. Order: `tamper`, `badge_vs_body`, `usb_vs_body`, `radio`, `login_vs_body`, `exfil`, `bruteforce`. `GET /api/health` lists the loaded ones.

**Login decisions** (`POST /api/auth/check`): the engine calls `on_auth_check` on every rule in a worker thread with a **300 ms** timeout. Any `deny` wins; otherwise allow. If the engine throws or times out, the answer is **deny** ("policy engine error"). The engine then publishes `auth.login` with the decision and, for a deny, `response.deny_login`.

### 6.5 The agent hub and commands

`bvl/core/agents.py`. The desk agent connects to `/ws/agent` and must send `hello` with the token as its first message (wrong token: close code 4401 and a `system.auth_failure` event). After `welcome`, the agent sends events, a ping every 5 s and command results; the backend sends commands.

`ctx.command(host, "lock")` gets a `cmd_id`, sends `{"kind": "cmd", "cmd_id", "cmd", "args"}`, and waits. The agent's `cmd_result` becomes the matching `response.*` event (`response.lock`, `response.isolate`, `response.release`, `response.suspend`) with `ok` and `detail`, and updates the agent flags in the room state. No answer within **5 s**, or no agent connected, gives `response.failed`. Commands only ever flow backend → agent over this authenticated connection; the agent accepts no inbound connections.

### 6.6 Recorder and audit chain

`bvl/core/recorder.py`. Every event is appended to `data/events-YYYYMMDD.jsonl`. Each line carries `prev_hash` and `hash = sha256(prev_hash + canonical event)`, so editing or deleting any past line breaks the chain. `GET /api/audit/verify` walks the file and reports the first bad line. (Raw sensor recordings are separate, under `recordings/`.)

### 6.7 API

Full table: contract §12. The important ones:

| Endpoint | Purpose | Token |
|---|---|---|
| `POST /api/events` | Any producer pushes an event | yes |
| `POST /api/ingest/lines` | Push raw serial lines (replay tools) | yes |
| `POST /api/auth/check` | The portal's synchronous login decision | yes |
| `GET /api/state`, `GET /api/events?since=&limit=` | Room state, recent events | no |
| `POST /api/control/{arm,disarm,calibrate_empty,calibrate_zone,reset_count,release,lock,mode,channel,record}` | Dashboard buttons | yes |
| `GET /api/sim/scenarios`, `POST /api/sim/scenario` | Scripted scenarios in sim mode | list: no / run: yes |
| `GET /api/report/{alert_id}` | Incident report (HTML, or `?format=md`) | no |
| `GET /api/audit/verify` | Check the hash chain | no |
| `GET /api/csf`, `GET /api/csf/coverage` | CSF reference data and coverage | no |
| `GET /api/preflight` | Stage readiness checks | no |
| `GET /api/health` | `{ok, mode, rules_loaded}` | no |
| `/ws/ui` | Dashboard stream: events + 5 Hz state | no |
| `/ws/agent` | Desk agent channel | token in `hello` |
| `/ws/sensing?link=` | Sensing debug stream | no |

Write endpoints check the token in constant time; failures give 401 and a rate-limited `system.auth_failure` event (at most one per 5 s per route and client).

### 6.8 Modes: live, sim, replay

- **live**: serial sources on, sensing drives zones and door.
- **sim**: sensing ignored; zone/door/occupancy come from injected events (`tools/inject.py zone.enter --zone desk`) or from scripted scenarios. `bvl/core/sim.py` has `normal`, `tailgate`, `empty_room`, `ghost_usb`, `blind`, `exfil` and `radio`; CI runs the first five on every PR.
- **replay**: a raw recording from `recordings/` goes through the real ingest and sensing pipeline, with a visible REPLAY badge.

Switch with `POST /api/control/mode`, the dashboard, or `BVL_START_MODE=sim` at start-up.

### 6.9 Incident report and preflight

- **Incident report** (`bvl/core/report.py`): one click on an alert card produces a printable page (or Markdown) of the alert, its evidence and the responses, grouped by CSF Function: Detect → Respond → Recover.
- **Preflight** (`bvl/core/preflight.py`, `dashboard/preflight.html`, `tools/preflight.ps1`): checks before going on stage. Token set, nodes online and on the right channel, same firmware on every ESP32, link rates ≥ 20 Hz (≥ 1 Hz for links to a phone or laptop transmitter), calibration fresh, agent connected, a real test lock round-trip, portal reachable, hosts ping, mode live, disk space, clock, and no laptop left isolated. Every check is isolated: one failing check never breaks the others.

---

## 7. Detection rules

All rules live in `backend/bvl/rules/`, read thresholds from `config/rules.yaml` (with the same defaults in code), and have unit tests in `backend/tests/`.

| Rule | Owner | Listens to | Raises | Acts |
|---|---|---|---|---|
| `tamper` | A | ticks (node state) | `alert.node_offline`, `alert.sensing_blinded`, `system.sensing_restored` | marks sensing blinded |
| `badge_vs_body` | D | `badge.swipe`, `door.cross`, `zone.enter`, ticks | `alert.tailgate`, `.ghost`, `.badge_denied`, `.linger`, `.after_hours` | keeps the badge ledger |
| `usb_vs_body` | D | `usb.inserted` | `alert.usb_intrusion` or `usb.allowed` | lock |
| `radio` | D | `radio.deauth_burst`, `radio.rogue_ap` | `alert.deauth_flood`, `alert.rogue_ap` | alert only |
| `login_vs_body` | C | `auth.attempt`, `auth.unlock`, ticks, login checks | `alert.login_no_body`, `alert.unlock_no_body`, `auth.verified` | deny login, lock |
| `exfil` | C | `net.upload_spike` | `alert.exfiltration` | suspend process, isolate host |
| `bruteforce` | C | `auth.attempt`, login checks | `alert.bruteforce` | deny the source IP |

### 7.1 Tamper (A)

See section 5.6.

### 7.2 Badge vs body (D)

`badge_vs_body.py`. A **badge ledger** (in `st.extras["badge_ledger"]`) tracks who is inside: an authorized swipe followed by a door crossing adds the holder; an unexplained entry adds `"unknown"`; an OUT crossing removes one.

- **Badge denied:** an unknown or unauthorized card → `alert.badge_denied` (medium).
- **Tailgate:** the first `door.cross in` after an authorized swipe uses the swipe; a second `in` within `tailgate_window_s` (8 s) of the swipe → `alert.tailgate` (high).
- **Ghost via door:** a `door.cross in` with no authorized swipe in the last `badge_window_s` (10 s) → `alert.ghost` (high).
- **Ghost via zone:** a `zone.enter` while the room count is 0, the ledger is empty, and no swipe or door crossing in the last 10 s is held back for `order_grace_s` (2 s), because the door event of the same person may arrive slightly later. If nothing explains it by then → `alert.ghost` with `via: "zone"`. Rules must not depend on the order of `zone.enter` and `door.cross`.
- **Linger:** a body in the restricted `rack` zone for more than `linger_s` (45 s), when the last badge holder has no rack access in `config/badges.yaml` → `alert.linger` (medium).
- **After hours:** while the room is armed (or `after_hours: true`), any entry or zone motion → `alert.after_hours` (high).

### 7.3 USB vs body (D)

`usb_vs_body.py`. On `usb.inserted`: if an **unbadged** person is inside, or **nobody** is at the desk zone of that host → lock the host and raise `alert.usb_intrusion` (high), linking any ghost or tailgate alert from the last 2 minutes as evidence. Otherwise emit `usb.allowed` (info, with the badge holder). One alert per host per 30 s.

### 7.4 Radio (D)

`radio.py`. The **ingest hooks** count deauth/disassoc frames per access point (hashed BSSID) in a sliding window; `deauth_threshold` (30) frames within `deauth_window_s` (5 s) emits `radio.deauth_burst`. The 5 s summary lines are checked the same way, in case individual lines were rate-limited away. The **rule** turns bursts into `alert.deauth_flood` and scanner findings into `alert.rogue_ap`, both high, alert only (we never transmit).

### 7.5 Login vs body (C)

`login_vs_body.py`. Users are bound to a desk by `config/portal_users.yaml` and `config/hosts.yaml` (ana → DESK-01 → zone `desk`).

- **Portal login** (`on_auth_check`): nobody at the user's desk → deny "No one is physically at DESK-01", `alert.login_no_body` (high), and lock the desk (`lock_on_deny`). A body is there → allow and emit `auth.verified` "Login verified by physical presence" (scenario 1's green story).
- **Sensing unavailable** (uncalibrated or blinded): allow, but raise `alert.login_no_body` with severity **medium** and `degraded: true`. Policy choice: a broken sensor must not lock everyone out; the gap is said out loud in the pitch.
- **Windows unlock without a body:** `auth.unlock` on a desk that stays empty for `unlock_grace_s` (2 s) → `alert.unlock_no_body` and lock again.
- **Windows logon without a body** (from the Security log, RDP included, section 8.6): a successful logon on an empty desk → `alert.login_no_body` and lock (containment: the logon already happened).

### 7.6 Exfiltration (C)

`exfil.py`. On a non-allowlisted `net.upload_spike`, the upload is classified by who is at the desk:

| Who is at the desk | Classification | Severity |
|---|---|---|
| Nobody | `remote_malware` (remote attacker or malware) | critical |
| Someone, and an unbadged person is inside | `physical_intruder` | critical |
| A badged person | `insider` (insider or user action) | high |

In every case: `alert.exfiltration` with the process, bytes and destination in the explanation, then **suspend** the process (stops the upload without killing evidence) and **isolate** the host. One alert and one containment per host per 60 s.

### 7.7 Brute force (C)

`bruteforce.py`. `max_failures` (5) wrong passwords from one source IP within `window_s` (60 s) → `alert.bruteforce` (high), and `on_auth_check` denies that IP for `block_s` (300 s), even with the right password. The portal also rate-limits on its own (section 9.2): defence in depth.

### 7.8 How to write a new rule

1. A class with `name`, `subscribes` and the hooks you need, in `backend/bvl/rules/<file>.py`.
2. Thresholds in your block of `config/rules.yaml`, with defaults in code.
3. Use `ctx.cooldown` for every alert, list evidence in `related`, tag CSF ids from `bvl/csf.py`.
4. Never sleep or block; use `on_tick` and event timestamps.
5. Add **one** line to the table in `bvl/rules/__init__.py` and the expected name in `backend/tests/test_rules_registry.py`.
6. Unit tests with the fake state and context helpers (`backend/tests/fakes_*.py`). Also test against the real `RoomState` (`backend/tests/test_state.py` shows how): a fake that has an attribute the real class lacks once hid a crash in production.

---

## 8. The desk agent (endpoint)

Owner: role C (USB module: role D). Code: `agent/`. Setup and the full command and event list: [`agent/README.md`](../agent/README.md).

### 8.1 What it is

`agent/desk_agent.py`, a Python program started from an **elevated PowerShell of the logged-in user** on DESK-01 (not a Windows service: locking the session must run in the user's session). It connects out to the backend's `/ws/agent`, says hello with the token and its capabilities, pings every 5 s, and reconnects with exponential backoff (max 10 s) when the backend restarts. Monitors run as **tickers** independently of the connection; events produced while disconnected are buffered (up to 200).

### 8.2 Commands

| Command | Implementation | Safety |
|---|---|---|
| `lock` | `LockWorkStation()` (fallback: `rundll32 user32.dll,LockWorkStation`) | |
| `suspend {pid}` / `resume {pid}` | `agent/procctl.py`: psutil suspend/resume | Refuses pid < 10, its own pid and protected system processes (`lsass`, `csrss`, `winlogon`, ...) |
| `isolate` | `agent/isolation.py` (section 8.3) | SOC always reachable, automatic rollback, 10 min failsafe |
| `release` | Restore the saved firewall state, then verify | Idempotent |
| `usb_block` / `usb_unblock` | D's module: USBSTOR driver `Start` = 4 / 3 | Stretch |

Command names are registered before modules load, so a module can never replace a built-in command.

### 8.3 Isolation, carefully

Isolating a laptop through its own firewall can easily cut off the very agent that must later release it. `isolation.py` does it in a safe order:

1. Refuse if already isolated.
2. **Save** the current firewall profiles (enabled flag, default outbound action) to `agent/state.json`.
3. Enable the firewall, add the rule **`BVL-allow-soc`** (outbound allow to the SOC IP), and **only then** set default outbound to Block.
4. **Verify**: the SOC must be reachable, the internet probe (1.1.1.1:443) must not be.
5. If anything fails, **roll back** to the saved state.

Every value that reaches PowerShell is a validated IPv4 address or one of a few whitelisted words, so nothing from the state file or the command arguments can inject script.

**Speed.** The backend gives the agent 5 s to answer (contract §12.2); a late answer is dropped and the dashboard shows `response.failed`. A fresh `powershell.exe` with the firewall module takes 2-5 s, and isolate and release each needed two, so on a Windows 11 test VM they took 7-10 s and were reported as failed although they had worked. The scripts now run in **one warm `powershell.exe`** (`PsWorker` in `isolation.py`), started with the agent and warmed up with read-only cmdlets (nothing is changed at start: the laptop may already be isolated). Measured on the same VM: isolate 0.6-2.1 s, release 0.8-1.4 s. A stuck or dead worker is killed and replaced on the next command.

Three ways back:

- `release` from the dashboard: restore the saved profiles, remove the BVL rules, verify.
- The **failsafe**: after `isolation_failsafe_min` (10 min) the agent releases itself and reports `response.release` with `by: "failsafe"`. A failed failsafe is retried every 60 s.
- `agent\release.ps1`, run locally as admin, works even if Python is broken.

### 8.4 Session monitor

`session_monitor.py` checks twice per second whether `LogonUI.exe` is running (the Windows lock screen). A change that lasts 1 s becomes `auth.lock` or `auth.unlock`. A lock within 3 s of a `lock` command is reported `by: "bvl"`, otherwise `by: "user"`.

### 8.5 Exfiltration monitor

`exfil_monitor.py`, every second:

1. Host upload rate from `psutil.net_io_counters`.
2. Established TCP connections to addresses **not** in `config/allowlist.yaml` (CIDRs, and domains resolved at start).
3. Connections to loopback addresses and the agent's own connections are never candidates.
4. The process is named from **bytes sent per connection**, read from Windows TCP extended statistics (`GetPerTcpConnectionEStats`, IPv4, needs the elevated agent): the pid whose untrusted connections send the most wins. If those connections together send less than half the threshold, the upload is going to a trusted destination (an allowlisted backup, Windows Update) and nothing is reported. A connection opened in the last second has no count yet; the monitor waits up to 3 s for it.
5. Without those statistics (agent not elevated, IPv6): the per-process I/O rate (`other_bytes`/`write_bytes`, read only for pids that have a connection), then the lowest pid with an untrusted connection. This fallback is weak: on Windows 11 the per-process counters show **no** socket traffic (measured on the test VM), so it named Defender, `svchost` and the agent itself before the statistics were added.
6. More than `min_rate_bps` (2 MB/s) for `sustain_s` (3 s) → `net.upload_spike` with pid, process, exe, remote address, rate and total bytes.

### 8.6 Windows Security log (optional)

`winlog.py`, when `windows_security_log: true` and the agent is elevated: reads new events 4624 (successful logon), 4625 (failed logon), 4800/4801 (workstation locked/unlocked) every 2 s, using XML fields (`TargetUserName`, `LogonType`), not the localized message text. Logon type 10 is RDP. The first read only sets a starting point: old logons are never reported as new.

### 8.7 Modules

`module_loader.py` loads optional modules from `agent/modules/<name>.py` listed in `agent.yaml`. A module can register commands and tickers. Names must match `[A-Za-z0-9_]`; a crashing module tick is caught. D's **`usb_monitor`** reports new removable drives as `usb.inserted` with a salted hash of the volume serial (the raw serial is never emitted, logged or stored) and `usb.removed` when they go. It needs `BVL_SALT` in `.env`.

---

## 9. The CorpAI portal (protected AI system)

Owner: role C. Code: `portal/`. Runs on the SOC laptop, port 8100.

### 9.1 What it is

A small FastAPI + Jinja2 web app that stands in for a company's internal AI assistant. After login, the chat page answers with **canned, keyword-matched replies** marked `[MOCK]`; no real AI model is called. What matters is the **login**, because that is what an attacker with stolen credentials targets.

### 9.2 Login flow

`POST /login`:

1. **Lockout check** (`ratelimit.py`): an IP with 5 failures in 60 s is locked out for 300 s → 429 with `Retry-After`, no password check and no event.
2. **Password check** (`users.py`): PBKDF2-SHA256, 200 000 iterations, per-user salt, constant-time comparison. Unknown users are checked against a dummy hash, so timing does not reveal which usernames exist. Usernames are lower-cased.
3. **`auth.attempt`** is posted to the backend (`password_ok` true or false), so failed passwords feed the brute-force rule and successful ones the login rule.
4. Wrong password → 401 and the failure is counted.
5. Right password → **`POST /api/auth/check`** to the backend. Only `allow` lets the user in: a session cookie (`HttpOnly`, `SameSite=Strict`, 1 h) and a redirect to `/chat`. Anything else → 403 "physical presence at your workstation could not be verified".

Every response carries an `X-CorpAI-Decision` header (`allow`, `deny`, `bad_password`, `locked_out`) so the attack scripts can print the decision without parsing HTML.

### 9.3 Fail closed

Any problem talking to the backend (down, timeout after 2 s, HTTP error, unexpected answer) is a **deny**. The portal never lets someone in because the security check could not run.

### 9.4 Users

`config/portal_users.yaml` holds display name, PBKDF2 hash, host and zone for each user (`ana` at DESK-01; `bogdan` with no desk). `portal/hashpw.py` prints a new entry; it never writes files. The demo passwords are fake and documented in the role C task cards.

---

## 10. Badges, USB and radio

Owner: role D. Code: `firmware/components/bvl_badge/`, `firmware/components/bvl_radiowatch/`, `backend/bvl/rules/{badge_vs_body,usb_vs_body,radio}.py`, `agent/modules/usb_monitor.py`, `radio/`, `backend/bvl/privacy.py`, `backend/bvl/csf.py`.

- **Badges.** An RC522 RFID reader on node 0 prints `BADGE,<node>,<ts>,<UID>`. The ingest hook hashes the UID immediately (`privacy.hash_id`), looks it up in `config/badges.yaml` (holder, authorized, allowed zones) and emits `badge.swipe` with only the hash and holder name. The raw UID never becomes an event.
- **USB.** See sections 7.3 and 8.7. Blocking USB storage (`usb_block`) is a stretch command.
- **Radio watchdog.** The firmware component reads only deauth/disassoc management frame **headers**; addresses are hashed on ingestion; our own devices (`config/radio.yaml` `own_devices`) are shown by name.
- **AP scanner** (`radio/ap_scanner.py`, runs on the SOC laptop; `radio/wlanapi_scan.py` is a native Windows fallback). It scans visible access points every 10 s (`--interval`). For each **protected SSID** in `config/radio.yaml` (`BVL-Corp`), an AP with that name but a BSSID not in `known_bssids` (`unknown_bssid`), or with weaker security than expected (`weaker_security`), is posted as `radio.rogue_ap` (an evil twin). The scanner also posts the current AP list for the dashboard. It never parses `netsh` text (language-dependent).
- **Privacy helpers** (`privacy.py`): see section 14.
- **CSF reference data** (`csf.py`): every CSF id we use with its official title, checked against NIST's published core. `ctx.alert` rejects any id not in it.

---

## 11. The dashboard

Owner: role B (sensing page: role A). Code: `dashboard/`. Plain HTML, CSS and JavaScript modules, no build step and no external URLs (the venue Wi-Fi may be down; CI checks this). The backend serves it at `/` and injects the API token into the page.

Main page (`index.html`, `app.js`, `js/*.js`), designed to be readable from 4 m on a projector:

| Part | File | Shows |
|---|---|---|
| Top bar | `topbar.js` | Mode badge (LIVE / SIM / REPLAY), sensing state, armed state, connection |
| Floor map | `map.js`, `door.js` | The square, zones lit when occupied, hatched when presumed, node and link status, DESK-01 laptop with lock/isolated overlays, occupancy count, door animation |
| Timeline | `timeline.js` | Every event, coloured by layer, newest first |
| Logs vs Body | `logsvsbody.js` | Each digital event next to its body check: the core idea, visible |
| Coverage tab | `logsvsbody.js` | Third tab beside Timeline and Logs vs Body: one row per CSF subcategory (Function, id and title, implementing rules, limits), loaded once from `GET /api/csf/coverage` |
| Alert card | `alertcard.js` | Current alert: explanation, response, CSF chips, link to the incident report |
| CSF strip | `csf.js` | Six Function tiles (GV ID PR DE RS RC) that light up as events in them happen |
| Controls | `controls.js` | Arm/disarm, calibrate, reset count, release, lock, mode, channel, record |
| Dev panel | `devpanel.js` | Sim scenarios and event injection (`?dev=1`) |
| Sound | `sound.js` | Alert sound |

Other pages: `preflight.html` (stage checks) and `sensing.html` (A's live sensing debug and calibration wizard).

---

## 12. Attack simulation tools

Owner: role C. Code: `tools/attack/`. Run from the ATTACKER laptop (the exfil script runs on DESK-01 as "pretend malware").

| Script | Scenario | What it does |
|---|---|---|
| `remote_login.py` | 3 | Logs into the portal with Ana's "stolen" password; prints the decision; exit code 0 allowed, 3 denied |
| `bruteforce.py` | brute force | Tries wrong passwords from `small.txt` until the portal locks it out |
| `exfil.py` | 6 | Uploads random bytes (generated with `os.urandom`, never real files) to the sink, prints its pid and progress |
| `sink_server.py` | 6 | HTTP sink on port 9000 that counts and discards uploads, prints the live rate |

**Guardrails built into every script** (`_safety.py`): the target must resolve to a **private** IP (`10.*`, `172.16-31.*`, `192.168.*`), otherwise the script refuses to run; each run first prints exactly what it is about to do. The sink accepts only private clients and requires `Content-Length`.

---

## 13. Security of our own system

A security product must not be the weakest link. What we do, and what we honestly do not:

| Area | What we do |
|---|---|
| API | Every write endpoint and the agent channel require `BVL_TOKEN` (constant-time compare). Failures are logged as `system.auth_failure` |
| Agent | Connects out only; accepts no inbound connections; commands only from the authenticated backend; isolation keeps the SOC reachable with rollback, failsafe and `release.ps1` |
| Portal | PBKDF2 hashes, dummy hash for unknown users, lockout, HttpOnly + SameSite=Strict cookies, fail closed |
| Rules | A crashing rule cannot stop the backend; login decisions fail closed on engine errors |
| Audit | Hash-chained event log with a verify endpoint |
| Secrets | `.env` is gitignored; a gitleaks job in CI scans for secrets; a test checks that no real token is committed |
| Supply chain | Every Python dependency is pinned (`==`) and audited with `pip-audit` in CI |

Honest limits (details and production answers: [`pitch-limits.md`](pitch-limits.md), full STRIDE table: [`threat-model.md`](threat-model.md)):

- Plain HTTP and `ws://` on a private hotspot; production uses TLS and mutual TLS for agents.
- The dashboard page contains the token, and read-only views are open on the demo network.
- The agent is an ordinary elevated process; an admin on DESK-01 can stop it (we see it disconnect). Production: a signed, self-protecting service.
- Isolation is a local firewall change; production isolates at the switch or VLAN.
- One backend process on one laptop is a single point of failure; the portal then fails closed.

---

## 14. Privacy, legal and safety guardrails

Full text: [`privacy.md`](privacy.md) and contract §18. In short:

- **Presence and count only.** No identification of people from radio, gait or breathing; no emotion or stress inference (prohibited at work under the EU AI Act, Art. 5). No images, no audio.
- **Identifiers are hashed at ingestion**: MACs, badge UIDs and USB volume serials become the first 8 hex characters of `sha256(BVL_SALT + normalised value)` before anything is stored or shown. The salt lives only in `.env`. Our own devices are shown by name.
- **Headers only** from other people's Wi-Fi; CSI only from our own probes.
- **Retention ≤ 30 days**: `tools/purge.py --days 30` deletes old event logs and recordings. Data stays on the SOC laptop, no cloud.
- **Recordings stay out of git** (the repo is public). The one committed CI fixture has every MAC replaced by its hash.
- **Detect only, never attack.** No jamming, no deauthing at the venue, no beacon floods. The radio demo is a replay of a recording against our own hotspot, announced as a replay.
- **Attack scripts only hit private IPs; exfil data is random; USB tests only on our own laptop with our own stick.**
- People in the demo room are told they are being sensed (a sign on the table).

`tools/guardrails_check.py` checks several of these automatically (no transmit code, headers only, no inference code, hashing used, recordings not committed, retention tool present).

---

## 15. NIST CSF 2.0 mapping

Every alert and response carries CSF 2.0 ids in `data.csf`; the dashboard shows them as chips and lights the six Function tiles. Ids and titles are verified against NIST CSWP 29 (`backend/bvl/csf.py`, [`csf-verification.md`](csf-verification.md)).

| Function | What Body-vs-Logs contributes |
|---|---|
| **GV** Govern | Policy as config (`rules.yaml`), privacy guardrails, legal limits |
| **ID** Identify | Inventory of nodes, hosts, badges, protected SSIDs; evaluation numbers |
| **PR** Protect | Presence-gated login (PR.AA-03), physical access monitoring (PR.AA-06), data-in-transit protection by exfil blocking (PR.DS-02), resilience of the sensor itself (PR.IR) |
| **DE** Detect | The core: physical environment monitoring (DE.CM-02), network (DE.CM-01), personnel activity (DE.CM-03), endpoint runtime (DE.CM-09), correlation of sources (DE.AE-03), incident declaration (DE.AE-08) |
| **RS** Respond | Lock, deny login, suspend, isolate (RS.MI-01); incident report (RS.AN-03, RS.CO) |
| **RC** Recover | Release, failsafe release, recalibration after tamper (RC.RP) |

Tag per alert:

| Event | CSF ids |
|---|---|
| `alert.tailgate`, `.ghost`, `.after_hours` | PR.AA-06, DE.CM-02, DE.AE-03 |
| `alert.badge_denied` | PR.AA-06, DE.CM-02 |
| `alert.linger` | DE.CM-02, DE.CM-03 |
| `alert.usb_intrusion` | DE.CM-02, DE.CM-09, DE.AE-03 |
| `alert.login_no_body`, `.unlock_no_body` | PR.AA-03, DE.CM-03, DE.AE-03 |
| `alert.bruteforce` | PR.AA-03, DE.CM-01, DE.AE-02 |
| `alert.exfiltration` | PR.DS-02, DE.CM-01, DE.CM-09, DE.AE-03, DE.AE-08 |
| `alert.deauth_flood`, `.rogue_ap` | DE.CM-01, DE.AE-02 |
| `alert.sensing_blinded`, `.node_offline` | DE.CM-02, PR.IR |
| `response.deny_login`, `.lock`, `.suspend`, `.isolate` | RS.MI-01 |
| `response.release` | RC.RP |

Coverage per subcategory, with the implementing rule and test: [`csf-coverage.md`](csf-coverage.md). The same data is served by `GET /api/csf/coverage` for the dashboard Coverage tab.

---

## 16. Configuration reference

| File | Owner | Holds |
|---|---|---|
| `.env` (never committed) | everyone | `BVL_TOKEN` (shared secret for API and agent), `BVL_SALT` (hashing salt). Same values on every laptop. Generate with `py -c "import secrets;print(secrets.token_hex(16))"` |
| `config/room.yaml` | A | Room size, node positions, links, door parameters, zone polygons, sensing parameters (channel, probe rate, z thresholds and timers, zone classifier thresholds, presume hold) |
| `config/hosts.yaml` | B | SOC IP, each host's IP, its zone and its users |
| `config/rules.yaml` | B (each owner edits their block) | Thresholds for all rules (table below) |
| `config/badges.yaml` | D | Badge UID → holder, authorized, allowed zones |
| `config/radio.yaml` | D | Protected SSIDs with known BSSIDs and expected security; own devices by name |
| `config/portal_users.yaml` | C | Portal users: display name, PBKDF2 hash, host, zone |
| `config/allowlist.yaml` | C | Upload destinations that never count as exfiltration (CIDRs, domains) |
| `agent/agent.yaml` | C | Backend URL, SOC IP, host and user, failsafe minutes, exfil thresholds, modules, Security log switch |

`config/rules.yaml` defaults:

| Rule | Keys |
|---|---|
| `tamper` | `silent_s` 2.0, `rate_drop_ratio` 0.2, `rssi_drop_db` 15, `shield_s` 2.0, `restore_s` 5.0 |
| `badge_vs_body` | `badge_window_s` 10, `tailgate_window_s` 8, `order_grace_s` 2.0, `linger_s` 45, `after_hours` false, `cooldown_s` 15 |
| `login_vs_body` | `lock_on_deny` true, `unlock_grace_s` 2.0, `cooldown_s` 30 |
| `exfil` | `min_rate_bps` 2 000 000, `sustain_s` 3, `cooldown_s` 60 |
| `bruteforce` | `max_failures` 5, `window_s` 60, `block_s` 300 |
| `radio` | `deauth_threshold` 30, `deauth_window_s` 5 |
| `usb_vs_body` | `lock_on_intrusion` true |

---

## 17. Running the system

Exact commands: [`README.md`](../README.md). Hardware bring-up: [`bringup.md`](bringup.md).

### 17.1 Setup (once per laptop)

1. Python venv: `py -3.12 -m venv .venv`, then `pip install -r backend\requirements.txt` (the desk agent also needs `agent\requirements.txt`).
2. Copy `.env.example` to `.env` and fill `BVL_TOKEN` and `BVL_SALT` (same values on every laptop).
3. Join the `BVL-Corp` hotspot, write the IPs into `config/hosts.yaml` and `agent/agent.yaml`.
4. On the SOC laptop, open ports 8000 and 8100 once (elevated): `New-NetFirewallRule -DisplayName "BVL inbound" -Direction Inbound -Protocol TCP -LocalPort 8000,8100 -Action Allow -Profile Any`. Remove it after the hackathon.

### 17.2 Start order

1. SOC: backend (`uvicorn app:app --app-dir backend --host 0.0.0.0 --port 8000`).
2. SOC: portal (`uvicorn portal:app --app-dir portal --host 0.0.0.0 --port 8100`).
3. SOC: AP scanner (`radio\ap_scanner.py`). `start_soc.ps1` opens 1-3 in their own windows.
4. DESK-01: desk agent, from an elevated PowerShell (`agent\desk_agent.py`).
5. Open `http://<soc_ip>:8000/`.
6. Preflight: `tools\preflight.ps1` or `/preflight.html`.
7. Empty-room calibration, last, with nobody near the square.

### 17.3 Working without hardware

Start the backend with `$env:BVL_START_MODE = "sim"`, open the dashboard with `?dev=1`, and either inject events (`tools\inject.py zone.enter --zone desk`) or run a scripted scenario (`tools\inject.py --scenario tailgate`). Every rule, the portal and the agent work in sim mode; only the zones and the door come from you instead of the sensors.

### 17.4 Stage fallbacks

| Risk | Fallback |
|---|---|
| Live CSI sensing unreliable (crowd, 2.4 GHz congestion, drift) | Small square, audience 1.5 m away, re-pick the channel, calibrate last; otherwise **replay mode** with recordings made that morning, with the REPLAY badge visible and said out loud |
| Door counting misfires | Choreography: second person 2 s behind, walk, don't stand in the door; replay if needed; known limit in the pitch |
| Windows/network glue | Preflight checks ports, IPs, token, agent and a test lock; isolation always keeps the SOC reachable; rehearse on the exact laptops |
| Only one ESP32 | External-transmitter mode (section 5.3) |

---

## 18. Testing and CI

**Tests.** pytest across `backend/tests`, `agent/tests`, `portal/tests` and `tools/tests` (over 1000 tests), plus Node tests for the dashboard logic (`dashboard/tests`). Rules are tested with fake state and context objects; the agent's Windows calls are behind injectable runners and probes so they are testable on Linux; the portal is tested with a fake backend; firmware helpers have host-side C tests.

**Local check before every PR:** `tools\check.ps1` / `tools/check.sh` (the same checks as CI).

**CI** (`.github/workflows/ci.yml`, on every PR and on `main`):

| Job | Checks |
|---|---|
| `test` | pytest |
| `lint` | `ruff check --select E9,F` |
| `dashboard` | no external URLs, `node --check` on every JS file, Node tests |
| `secrets` | gitleaks |
| `deps` | every requirement pinned; `pip-audit` |
| `windows-imports` | Windows-only modules import on a Windows runner |
| `contract` | code and contract agree: alert types, CSF ids, config keys |
| `scenarios` | starts a backend in sim mode and runs scenarios 1-5, asserting their alerts |
| `replay` | replays the committed fixture through a live backend and compares zone/door events |
| `smoke` | headless browser opens the dashboard; any console error fails |
| `ci-ok` | single required check that all of the above passed |

`firmware.yml` builds the firmware with ESP-IDF.

---

## 19. Team, ownership and workflow

| Role | Person | Owns |
|---|---|---|
| **A** Sensing engineer | @Cosma06 | Firmware (`bvl_io`, `bvl_csi`), ingest, sensing, tamper rule, sensing page, recording/replay, evaluation |
| **B** Platform engineer | @MatenciucSebastian | Backend core (events, bus, state, engine, API, agent hub, recorder, sim, report, preflight), dashboard, `inject.py`, CI |
| **C** Cyber: endpoint and digital access | @MogaVlad (team leader) | Desk agent, CorpAI portal, login / exfil / brute-force rules, attack tools, security of our own system |
| **D** Cyber: physical, radio and governance | @mnaomii (tech lead) | Badge reader and rules, USB module and rule, radio watchdog and AP scanner, privacy, NIST CSF mapping |

How we work ([`WORKFLOW.md`](WORKFLOW.md)): one GitHub issue per task card; one git worktree and branch per issue (`<issue#>-<ID>-<slug>`) from a fresh `origin/main`; a PR with `Closes #N`; CI must be green; squash merge with auto-merge. Shared files (the contract, `events.py`, `config/*.yaml`) are changed only by their owner. Each rule PR adds only its own line to the rule table. No AI tools are credited as authors.

Timeline: Phase 0 setup, then build against mocks, then checkpoints C1 (injected events on the dashboard, agent locks on click), C2 (scenarios 1-5 in sim mode), C3 (scenarios 1, 3, 5 live). Feature freeze Sunday 10:00, three dress rehearsals, demo Sunday 2026-12-06 at 13:00.

---

## 20. Status and known gaps

As of 2026-12-05.

**Working and tested in software:** the whole backend; all seven rules; sim scenarios 1-5 in CI; the portal with presence-gated login, lockout and fail-closed behaviour; the desk agent's commands, monitors, isolation and failsafe (unit-tested with fake runners); the attack tools; the dashboard; the firmware (built in CI; boot, commands, heartbeat and external-transmitter CSI tested on one real ESP32).

**Not done or not verified yet:**

- **Hardware.** Only one ESP32 is available, so the four-node square has not run. External-transmitter mode works on the board, but the backend's room config and dashboard still assume four ESP32 nodes; the star layout (1 receiver, 3 sources) is not wired into the sensing engine yet.
- **On-laptop checks (HUMAN steps).** Lock, isolate/release three times, failsafe, real exfil detection and the Windows Security log on DESK-01 (issues #134, #124, #135); real badge UIDs (#157); RC522 wiring (#151); foil test numbers (#28).
- **Pitch numbers** (contract §23): zone and door accuracy, time to detect blinding, USB-to-lock latency, bytes sent before containment, cost per room. Not measured yet; anything unmeasured is labelled "estimate".
- **Config placeholders** (`TODO(... HUMAN)`): real badge UIDs, the hotspot BSSID in `radio.yaml`, node MACs.
- **Small repo items:** `agent/state.json` is not in `.gitignore` yet (do not `git add -A` on DESK-01 after an isolate); the README still says the AP scanner is not on `main` (it is).

---

## 21. Where to find what

| I want to... | Look at |
|---|---|
| Change a threshold | `config/rules.yaml` (rules), `config/room.yaml` (sensing), `agent/agent.yaml` (exfil detection) |
| Understand an event type | Contract §11.2, `backend/bvl/core/events.py` |
| Add or change a rule | `backend/bvl/rules/`, section 7.8 |
| See how the backend is wired | `backend/app.py` |
| Change the dashboard | `dashboard/js/` |
| Change the firmware | `firmware/components/`, contract §10 |
| See how CSI becomes zones | `backend/bvl/sensing/`, section 5.5 |
| Change what the agent does | `agent/desk_agent.py` (`build_agent`), `agent/README.md` |
| Change the portal login | `portal/portal.py`, `portal/users.py`, `portal/ratelimit.py` |
| Run without hardware | Section 17.3, `tools/inject.py`, `backend/bvl/core/sim.py` |
| Record or replay a run | `tools/record_raw.py`, `tools/replay.py`, dashboard Record button |
| Prepare the stage | `tools/preflight.ps1`, contract §20 (demo script), §21 (risks) |
| Answer a judge's security question | [`pitch-limits.md`](pitch-limits.md), [`threat-model.md`](threat-model.md) |
| Check privacy | [`privacy.md`](privacy.md), `tools/guardrails_check.py`, `tools/purge.py` |
