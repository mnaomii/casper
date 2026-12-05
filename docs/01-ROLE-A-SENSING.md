# Role A: Sensing engineer (ESP32 firmware + Python sensing pipeline)

> Give your AI this file **and** `00-SHARED-CONTRACT.md`. The contract wins if anything here disagrees with it.
> Note to the AI: ESP-IDF API names below are from memory; check them against the installed ESP-IDF version and Espressif's `esp-csi` examples before using them. Test everything on real boards.

## Mission

Turn four ESP32 boards into a reliable "who is where in the room" sensor, and make the rest of the system trust it. You own the whole path from radio to meaning:

```
ESP-NOW probes → CSI capture (firmware) → serial lines → parser → per-link motion score
→ calibration → zone classifier → door in/out + occupancy → zone/door events + room state
→ tamper detection → recordings/replay → accuracy numbers for the pitch
```

The firmware is only the first third of this role. Most of your hours go into **Python** (`backend/bvl/ingest/`, `backend/bvl/sensing/`, `backend/bvl/rules/tamper.py`, tools) and your own debug page (`dashboard/sensing.html`).

## What you own
- `firmware/` (ESP-IDF project), except `components/bvl_badge/` and `components/bvl_radiowatch/` (D writes those; you integrate them)
- `backend/bvl/ingest/`: serial/replay sources and the line parser
- `backend/bvl/sensing/`: CSI maths, calibration, zone classifier, door state machine, occupancy, link stats
- `backend/bvl/rules/tamper.py`: `alert.sensing_blinded`, `alert.node_offline`
- `dashboard/sensing.html`, `dashboard/sensing.js`: sensing debug page and calibration wizard
- `tools/record_raw.py`, `tools/replay.py`, `tools/eval/`
- `config/room.yaml`
- Contract §10 (serial protocol)

## Who depends on you
- **B** needs parsed lines and the sensing module's outputs (events + state fields) to wire into the bus. Agree the Python interface with B in the first hour (§A-4.1).
- **C and D** develop against injected zone/door events until yours are live; they need `st.body_in(zone)` to be meaningful by checkpoint C3.
- **D** gives you two firmware components to integrate (badge reader, radio watch).

---

## A-0. Phase 0 (first hour)

| ID | Task | Priority |
|---|---|---|
| A0.1 | Start the **ESP-IDF v5.3/5.4 Windows installer** immediately (large download). Also install USB-UART drivers if boards use CP210x or CH340 | must |
| A0.2 | Hardware inventory. For each board: chip type (`python -m esptool chip_id` or ESP-IDF monitor boot log), MAC, USB-UART or native USB, label it physically (N0..N3 + spare). Record in `docs/hardware.md` | must |
| A0.3 | Check cables and hub: 4 data-capable USB cables of 2–3 m, a **powered** USB hub. If cables are too short, note it for the C1 delivery decision | must |
| A0.4 | Clone Espressif `esp-csi` and build + flash its `get-started/csi_send` on one board and `csi_recv` on another. Confirm CSI prints. This proves toolchain, drivers and CSI on our chips before writing any code | must |
| A0.5 | Pick the sensing channel: on a laptop, list visible 2.4 GHz networks per channel (any Wi-Fi analyser app), choose the least crowded of 1/6/11. Write it to `config/room.yaml` | must |

If the chips are mixed: use 4 **identical** chips for the square. CSI layouts differ between chip families (classic/S3 vs C5/C6). If that is impossible, the parser must handle each layout (A2.3).

---

## A-1. Firmware

### Design
Every node runs the **same firmware**; behaviour depends on the node id stored in NVS.

- Wi-Fi in STA mode, **not connected** to any AP, power save off, fixed channel from NVS (default from Kconfig).
- ESP-NOW initialised; broadcast peer `FF:FF:FF:FF:FF:FF` added.
- **Probe TX:** each node broadcasts a small probe packet at `RATE` Hz (default 50).
- **CSI RX:** CSI callback enabled; only frames from known BVL node MACs are kept (guardrail §18.5).
- **Output:** all lines go through `bvl_out_line()` → FreeRTOS queue → one output task that writes to the console. **Never print inside Wi-Fi callbacks.**
- **Commands:** a console-read task parses `ID`, `CH`, `RATE`, `PING`, `REBOOT` (contract §10.3).

Probe payload (packed struct):
```c
typedef struct __attribute__((packed)) {
    char     magic[4];   // "BVL1"
    uint8_t  node_id;
    uint32_t seq;
    uint32_t cycle;      // for round-robin (A1.6); 0 if free-running
    uint8_t  flags;      // bit0 = sync master
} bvl_probe_t;
```

### Tasks

| ID | Task | Priority | Done when |
|---|---|---|---|
| A1.1 | Project skeleton `firmware/` with components `bvl_io`, `bvl_csi`, `main`. Kconfig options: `BVL_DEFAULT_CHANNEL`, `BVL_DEFAULT_RATE_HZ`, `BVL_CSI_OUT_BYTES` (default 128), `BVL_ENABLE_BADGE`, `BVL_ENABLE_RADIOWATCH`, `BVL_FW_VERSION` | must | Builds for the chip we have |
| A1.2 | `bvl_io`: `bvl_out_line()` with a queue (depth ~64 lines, drop + count when full), output task, console command task. `bvl_node_id()` reads NVS key `node_id` (default: last byte of MAC mod 4, printed with a warning) | must | `PING` → `PONG`; `ID 2` persists across reboot |
| A1.3 | Wi-Fi + ESP-NOW init on fixed channel. Set a fixed PHY rate for ESP-NOW (HT20 MCS0 long GI is a common choice for CSI). **Copy how `esp-csi`'s `csi_send` sets the rate; the API differs between IDF versions** (`esp_now_set_peer_rate_config` in newer IDF, `esp_wifi_config_espnow_rate` in older) | must | Two nodes exchange probes |
| A1.4 | CSI capture: CSI config (on classic/S3: LLTF on, HT-LTF on, STBC HT-LTF on, LTF merge on, channel filter off; on C5/C6 the config struct is different, copy from `esp-csi`), register the callback, enable CSI. In the callback: look up `info->mac` in the node MAC table; drop unknown MACs; copy rx_ctrl fields + first `BVL_CSI_OUT_BYTES` of `info->buf` into a queue item; return fast | must | `CSI,...` lines from all 3 peers on each node |
| A1.5 | Node MAC table: learned from received probes (the ESP-NOW receive callback gives src MAC + payload with `node_id`). Store `last_seq` per node so the CSI line can carry `seq` (may be off by one: acceptable, it's for loss stats) | must | `src` field is correct, never -1 after 1 s |
| A1.6 | **Transmit scheduling.** Start free-running: each node sends every `1000/RATE` ms with ±20 % random jitter (Wi-Fi CSMA handles collisions). Then, should: round-robin, where node 0 sends a probe with `flags.bit0=1` once per cycle and node k transmits `k × slot_ms` after hearing it (slot 5 ms); if no sync for 100 ms, fall back to free-running | must (free-running), should (round-robin) | Each directed link ≥ 40 packets/s with 4 nodes |
| A1.7 | `HB` line every 1 s (contract §10.2): uptime, free heap, tx ok/fail, rx probes, channel, chip name, fw version | must | Backend shows node online |
| A1.8 | `CH` command: change channel at runtime + store in NVS. Backend broadcasts it to all nodes | must | Switching channel on all 4 keeps links alive |
| A1.9 | Integrate D's `bvl_badge` (node 0) and `bvl_radiowatch` (one node, or all: test). **Test radiowatch's promiscuous mode alongside ESP-NOW + CSI**: if CSI starts firing for every frame on the channel, your MAC filter must still hold; if probes break, run radiowatch only on one node | must (badge), should (radiowatch) | `BADGE` lines from node 0; `MGMTSUM` lines appear |
| A1.10 | Throughput check: 4 nodes × 3 peers × 50 Hz = 600 CSI lines/s in total, ~150/s per board at ~300 chars ≈ 45 KB/s per serial port. At 921600 baud (~92 KB/s) this fits. If you see drops, lower `RATE` to 30. Do **not** lower `BVL_CSI_OUT_BYTES`: the decoder (A2.3) needs all 128 bytes | must | Backend reports `rate_hz` per link close to RATE |
| A1.11 | **Delivery option (b), relay**: corner nodes send their output lines to node 0 over ESP-NOW unicast (chunked, payload ≤ 250 bytes; send a compact binary CSI summary, not hex), node 0 re-emits them on serial unchanged in format. The relay cannot carry 50 Hz: **relay mode requires `RATE` ≤ 25** (20 recommended; 12 streams × RATE × ~300 chars must fit node 0's ~92 KB/s serial port). Only if the team chose (b) at C1 | stretch / depends on C1 | Corner boards on power banks, all lines arrive |
| A1.12 | LD2410 mmWave on the desk-side node over UART (256000 baud), emit `MMW` lines | stretch | `MMW` lines show still presence at desk |

**Pitfalls**
- Printing from the Wi-Fi task causes dropped packets and watchdog resets. Queue everything.
- `first_word_invalid` = 1 means the first 4 bytes of CSI are garbage; keep the flag in the line and let Python drop them.
- Classic ESP32 boards with CH340 sometimes fail at 921600; try 460800 + lower rate.
- Brown-outs on a weak hub reset the boards randomly. Use a powered hub.
- Keep the 4 nodes at the **same height** (≈1 m, on chairs/stands), antennas unobstructed, not on the floor.

---

## A-2. Ingestion (Python, `backend/bvl/ingest/`)

| ID | Task | Priority |
|---|---|---|
| A2.1 | `parser.py`: `parse_line(str) -> Record | None` with dataclasses `CsiRecord`, `HbRecord`, `BadgeRecord`, `MgmtRecord`, `MgmtSumRecord`, `MmwRecord`, `LogRecord`. Unknown/garbled lines → `None` + debug counter. Unit tests with real captured lines | must |
| A2.2 | `serial_source.py`: auto-discover COM ports (`serial.tools.list_ports`), open each at 921600, one **thread** per port reading lines, push `(recv_ts, port, line)` to the asyncio loop with `loop.call_soon_threadsafe`. Map port → node id from the first parsed line. Reconnect when a port disappears (board unplugged = tamper test!). Send commands to all ports (`broadcast_command("CH 11")`) | must |
| A2.3 | CSI decode: hex → `np.int8` array → complex per subcarrier. For classic ESP32/S3 the LLTF part is 64 subcarriers, pairs are (imag, real), order 0..31 then −32..−1. **Keep subcarrier indices 1–26 and 38–63** (52 useful; drop DC and guard bands). If `first_word_invalid`, also drop indices 0–1. Verify against `esp-csi` docs for our chips and against a plot (A5.1): guard subcarriers look flat/near zero | must |
| A2.5 | `replay_source.py`: read a raw recording (A6.1) and feed lines into the same pipeline at real speed (or ×2 for testing). Used by `/api/control/mode` with `mode=replay` | must |
| A2.6 | `BADGE` and `MGMT*` records are not yours to interpret: hand them to the hooks D provides, with the names fixed in contract §10.4: `bvl.rules.badge_vs_body.handle_badge_record(rec, emit)`, `bvl.rules.radio.handle_mgmt_record(rec, emit)`, `bvl.rules.radio.handle_mgmtsum_record(rec, emit)` | must |

---

## A-3. Sensing pipeline (Python, `backend/bvl/sensing/`)

### A-3.1 Per-link motion score (`csi.py`)
For each **directed** link (src → node):
1. Take the 52 useful subcarriers → amplitude `|h|`.
2. **Normalise per packet:** `a = |h| / mean(|h|)`. This removes automatic gain control jumps.
3. Optional: Hampel/median filter per subcarrier over the last 5 packets to drop spikes.
4. Keep a ring buffer of the last `window_s` (1.0 s ≈ 50 packets).
5. Every 100 ms: `score = mean over subcarriers of std over time(a)`. A still room gives a low, stable score; movement in or near the link raises it.
6. Combine the two directions of an undirected link (`0-1` = 0→1 and 1→0): mean of those available.
7. Also track per link: packet rate (Hz), mean RSSI.

### A-3.2 Calibration (`calibration.py`)
- **Empty-room calibration** (`POST /api/control/calibrate_empty`, 30 s, nobody inside the square, people outside standing still): per link, baseline median `b` and robust spread `s = 1.4826 × MAD` of the score. Store in `data/calibration.json` with timestamp.
- **z-score** per link: `z = (score − b) / max(s, ε)`.
- **Hysteresis:** link becomes `active` when `z > z_on` (5.0) for 0.3 s; inactive when `z < z_off` (3.0) for 1.5 s. Values in `room.yaml`.
- `sensing` state = `uncalibrated` until the first calibration; `calibrating` during it.

### A-3.3 Zone classifier (`zones.py`): the "AI" part, keep it simple and explainable
- Feature vector = z-scores of the 6 links, clipped to [0, 20], order fixed by `room.yaml` `links`.
- **Activity gate:** if the sum of positive z-scores < threshold → no motion.
- **Zone templates** (nearest centroid / cosine similarity):
  - **Default templates from geometry** (before zone calibration): for the zone adjacent to side link L: weight 1.0 on L, 0.6 on both diagonals, 0.1 on the other sides. Door zone uses side `0-3`.
  - **Learned templates** (`POST /api/control/calibrate_zone {zone}`): a person walks around inside that zone for 20 s; the mean normalised feature vector becomes the template. Saved in `data/calibration.json`.
- Classify: cosine similarity of the current normalised vector with each template; take the best if similarity ≥ 0.7 (config), else `uncertain` (shown but does not emit zone events).
- Smooth: a zone must win for 0.5 s before `zone.enter` is emitted.
- Stretch: train a small scikit-learn classifier (logistic regression or kNN) on recorded labelled windows from `tools/eval/`; compare its accuracy against the centroid method and keep whichever is better. Only if the numbers say so.

### A-3.4 Door state machine (`door.py`)
The door is on side link `0-3`; people approach from outside the square on the left.
- Signature "**at the door from outside**": `0-3` active, all other links quiet.
- Signature "**inside**": any other link active (or zone classifier says door/desk/workbench/rack).
- **IN:** `outside-signature` followed within 3 s by `inside` activity → `door.cross {direction:"in"}`, occupancy += 1.
- **OUT:** `inside` activity, then `0-3` active, then everything quiet within 3 s → `door.cross {direction:"out"}`, occupancy −= 1 (never below 0).
- Confidence = how cleanly the pattern matched (0–1). Emit anyway; rules decide.
- **Two people (tailgate):** after an IN, if the door link goes quiet → active again from outside within `tailgate_window_s` → a second IN. Additionally, flag `data.long_crossing=true` if `0-3` stays active > 2.5 s (two people back-to-back). D's tailgate rule uses both. Measure how well this works (A7) and be honest about it.

### A-3.5 Occupancy and "presumed" (`occupancy.py`)
- `zones[z].occupied` = classifier currently says z.
- `zones[z].presumed` = z was the last zone with motion **and** `occupancy > 0` **and** no OUT since, held up to `presume_hold_s` (120 s), cleared when motion appears in another zone or occupancy hits 0. This is how a person sitting still at the desk still counts as "a body is there".
- Expose `st.body_in(zone)` (B implements it on RoomState from your fields).
- Emit `zone.enter` / `zone.exit` (exit only when neither occupied nor presumed).
- `POST /api/control/reset_count` sets occupancy to 0 (operator fix during the demo).

### A-3.6 Interface with B (agree in hour 1)
```python
class SensingEngine:
    def __init__(self, room_cfg: dict, emit: Callable[[dict], None]): ...
    def on_record(self, rec, recv_ts: float) -> None   # CSI/HB/MMW records
    def tick(self, now: float) -> None                  # called every 100 ms
    def state_fragment(self) -> dict                    # zones, links, nodes, occupancy, sensing, calibration (contract §14)
    async def calibrate_empty(self, seconds: int) -> dict
    async def calibrate_zone(self, zone: str, seconds: int) -> dict
    def reset_count(self) -> None
```
`emit` takes an event dict without id/ts (B fills them).

---

## A-4. Tamper rule (`backend/bvl/rules/tamper.py`)

Implements the contract `Rule` interface (§13).

| Condition | Result |
|---|---|
| No line at all from a node for `silent_s` (2 s) | `alert.node_offline` (medium). If ≥ 2 nodes offline at once, or the room is armed → `alert.sensing_blinded` (high) `reason: "silent"` |
| All links touching a node drop to < `rate_drop_ratio` (20 %) of their calibrated packet rate, **or** their RSSI drops by > `rssi_drop_db` (15 dB) vs calibration, for 2 s | `alert.sensing_blinded` (high) `reason: "shielded"`: the foil case |
| Everything back to normal for `restore_s` (5 s) | `system.sensing_restored {nodes, suggestion}` (contract §11.2) + suggest recalibration on the dashboard |

The rule also sets `st.extras["blinded"]` (`True` on `alert.sensing_blinded`, `False` on `system.sensing_restored`). B's `RoomState.snapshot()` reports `sensing: "blinded"` from that flag (contract §14); the sensing engine itself never sets `blinded`.

CSF tags (contract §24): `DE.CM-02`, `PR.IR`. Explanation example: *"Node N2 stopped hearing its neighbours: someone may be covering or jamming the sensor. Losing visibility is treated as an intrusion signal."*
**Test it with real foil** (A0 boards): measure how many dB the foil removes and set the threshold from the measurement. A partly wrapped node may still get through; wrap fully.

---

## A-5. Sensing debug page (`dashboard/sensing.html`, `sensing.js`)

Your own page, served by B's backend at `/sensing.html`, using the same `/ws/ui` state stream. Plain HTML/JS/SVG, no build step. It's for you during tuning **and** it's a good "under the hood" view for judges.

| ID | Feature | Priority |
|---|---|---|
| A5.1 | Per-link live chart of z-score (last 30 s) with the z_on/z_off lines; packet rate and RSSI per link | must |
| A5.2 | Calibration wizard: "Empty room (30 s)" button with countdown; then "Walk in zone X (20 s)" for each zone, showing progress and the learned template as a small bar chart | must |
| A5.3 | Subcarrier heatmap for one selected link (amplitude over time × 52 subcarriers). Needs a debug stream: `/ws/sensing?link=0-1` (contract §12.2; you write the handler, B mounts it) sending downsampled amplitudes at 10 Hz | should |
| A5.4 | Live confusion view during evaluation (A7) | stretch |

---

## A-6. Recording and replay (the stage fallback)

| ID | Task | Priority |
|---|---|---|
| A6.1 | `tools/record_raw.py` (or a backend switch): write every raw serial line as JSONL `{"t": recv_ts, "port": "COM5", "line": "CSI,..."}` to `recordings/<scenario>-<HHMMSS>.jsonl`. Dashboard button "Record" via B's `POST /api/control/record` (contract §12.1). `recordings/` is **not in git** (contract §7): share it via the team drive | must |
| A6.2 | `tools/replay.py`: CLI to replay a recording into a running backend via `POST /api/ingest/lines` in batches at real speed (`--speed 1.0`). Same data path as live, so replay proves the pipeline really works | must |
| A6.3 | Make one good recording of **every scenario** (contract §20) on Saturday evening and again on Sunday morning in the demo spot. Name them clearly; copy them to the team drive. Commit only the CI fixture `backend/tests/fixtures/replay/s1-normal.jsonl` (+ `.expected.json`): ≤ 1 MB, every MAC address replaced by its `hash_mac` value (contract §7) | must |
| A6.4 | Replays must set mode `replay` so the dashboard shows the REPLAY badge. Never present a replay as live | must |

---

## A-7. Evaluation for the pitch (`tools/eval/`)

| ID | Task | Priority |
|---|---|---|
| A7.1 | `label_session.py`: operator presses keys (`1` door, `2` desk, `3` workbench, `4` rack, `0` empty, `i`/`o` door in/out, `t` tailgate, `f` foil on, `r` foil removed, `b` badge tap; `--unattended --label 0 --hours N`, default 2, for empty-room runs up to 2 h) while someone walks; labels saved with timestamps next to a raw recording. Label names: `door`, `desk`, `workbench`, `rack`, `empty`, `in`, `out`, `tailgate`, `foil_on`, `foil_off`, `badge` | should |
| A7.2 | `evaluate.py`: replay labelled recordings through the pipeline, compute zone accuracy, a confusion matrix, door in/out precision/recall, detection latency; write `docs/eval-results.md` + a PNG chart | should |
| A7.3 | Run: 10 walk-ins per zone, 20 single door crossings, 10 paired (tailgate) crossings, 5 foil tests. Report honestly, including failures | should |
| A7.4 | Hardware cost per room with real prices (boards, cables/hub or power banks, RC522) | should |

---

## Checkpoints for you

| Checkpoint | You must have |
|---|---|
| **C1 (H+4)** | ≥ 2 boards sending `CSI` + `HB` lines through the parser into the backend; delivery-option decision made with the team |
| **C2 (H+9)** | 4 nodes live; link z-scores on `sensing.html`; empty calibration works; tamper rule fires on unplug |
| **C3 (H+14)** | Zones and door crossings from live CSI; zone calibration; foil test fires `alert.sensing_blinded`; first raw recordings of scenarios 1, 3, 5 |
| **Sun 10:00** | Recordings of every scenario in the demo spot; eval numbers in `docs/eval-results.md` |

## When you are blocked
- Toolchain broken → use `esp-csi` examples unchanged and only change the output format; the backend can adapt.
- CSI too noisy for zones → fall back to **link-level** sensing (which side is disturbed) and map sides to zones directly; it's less clever but still works.
- Door direction unreliable → keep occupancy from IN events only + operator reset button; say so.
