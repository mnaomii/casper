# Role D: Cyber, physical, radio & governance 🛡

> Give your AI this file **and** `00-SHARED-CONTRACT.md`. The contract wins if anything here disagrees with it. You own contract §18 (legal and safety guardrails) and §24 (NIST CSF 2.0 mapping; C reviews it).
> Note to the AI: firmware is **ESP-IDF v5.x, C**; laptops are **Windows 10/11, Python 3.12**. Library/API names here are from memory: check the installed versions. Respect the guardrails (§18) in everything you build: this role is the one most likely to break a law by accident.

## Mission

You make the system **detect at the physical, USB and radio edge**, and you own its **governance** story:
1. **RFID badge layer:** RC522 reader on node 0 → `badge.swipe` events.
2. **Badge-vs-Body rules:** tailgating, ghosts (body without badge), denied badges, lingering in the restricted zone, after-hours presence.
3. **USB-vs-Body:** a USB monitor module in C's desk agent + a rule that locks DESK-01 when a stick is plugged in and nobody with a badge is at the desk.
4. **Radio watchdog:** deauth-flood detection on the ESP32s and rogue-AP / evil-twin detection on the SOC laptop.
5. **Privacy:** salted hashing of bystander MACs, badge UIDs and USB volume serials, retention purge.
6. **NIST CSF 2.0:** the `csf.py` module, tag table (contract §24) and coverage document.

Brief mapping: "securing physical and radio interfaces (USB, BLE, NFC/RFID)" is literally your role.

## What you own
- `firmware/components/bvl_badge/`, `firmware/components/bvl_radiowatch/` (you write them; A integrates them into `main`; you never edit `firmware/main/`)
- `agent/modules/usb_monitor.py` (plugs into C's agent module interface, C1.11)
- `backend/bvl/rules/badge_vs_body.py`, `usb_vs_body.py`, `radio.py`
- `backend/bvl/privacy.py`, `backend/bvl/csf.py`, `tools/purge.py`, `tools/radio_replay.py`
- `radio/ap_scanner.py`
- `docs/csf-coverage.md`, `docs/privacy.md`
- `config/badges.yaml`, `config/radio.yaml`
- Contract §18 and §24

## Dependencies
- **A** integrates your firmware components and routes `BADGE`/`MGMT`/`MGMTSUM` records to your hooks. The names are fixed in contract §10.4: `bvl.rules.badge_vs_body.handle_badge_record(rec, emit)`, `bvl.rules.radio.handle_mgmt_record(rec, emit)`, `bvl.rules.radio.handle_mgmtsum_record(rec, emit)`.
- **B** gives you the rule engine, `/api/events`, sim mode (B owns `sim.py`; agree the `ghost_usb` scenario with B) and `tools/inject.py`. Build rules against sim mode first.
- **C** gives you the agent module plug-in point (C1.11) for the USB monitor, and reviews your CSF mapping.

---

## D-0. Phase 0 (first hour)

| ID | Task | Priority |
|---|---|---|
| D0.1 | Install ESP-IDF (same version as A) | must |
| D0.2 | Check the RC522 module, tags/cards (at least 3: Ana, Bogdan, one "unknown"), jumper wires. If there is no RC522: fallback is a "badge" button on B's dev panel; say so to the team | must |
| D0.3 | Read §18 guardrails with the whole team; print the "you are being sensed" sign | must |

---

## D-1. RFID badge reader (`firmware/components/bvl_badge/`)

| ID | Task | Priority | Done when |
|---|---|---|---|
| D1.1 | Wiring (classic ESP32 example, configurable via Kconfig `BVL_BADGE_PIN_*`): RC522 SDA/SS→GPIO5, SCK→18, MOSI→23, MISO→19, RST→22, **3.3 V (never 5 V)**, GND. For S3/C3/C6 pick free GPIOs and note them in `docs/hardware.md` | must | Module detected |
| D1.2 | Use the ESP Component Registry RC522 driver (`abobija/rc522`; `idf.py add-dependency "abobija/rc522"`). **Its API changed between major versions: follow the README of the version you install** | must | UID printed on tag |
| D1.3 | `bvl_badge_start()`: on card detected → `bvl_out_line("BADGE,<node>,<ts_us>,<UID>")`; debounce the same UID for 2 s; SPI on its own task, never blocking Wi-Fi | must | Lines appear through A's backend |
| D1.4 | Standalone test app `firmware/tools/badge_test/` so you can develop on a spare board without A's firmware | should | |
| D1.5 | Collect the real UIDs → `config/badges.yaml` | must | |

`config/badges.yaml`:
```yaml
badges:
  - uid: "04A1B2C3"     # real UID read from the card
    holder: "Ana"
    authorized: true
    zones: [door, desk]
  - uid: "93F00A11"
    holder: "Bogdan"
    authorized: true
    zones: [door, desk, rack]
  # any UID not listed = unknown → alert.badge_denied
```

Cyber talking point (for the pitcher, not to build): cheap 13.56 MHz cards such as MIFARE Classic can be cloned, so a badge alone proves little. Badge-vs-Body adds a second, physical factor: a cloned badge still has to bring a body through the door, and two bodies on one badge are caught.

---

## D-2. Badge-vs-Body rules (`backend/bvl/rules/badge_vs_body.py`)

`handle_badge_record(rec, emit)`: hash UID (`privacy.hash_id(uid)`), look up holder → emit `badge.swipe {uid_hash, holder, authorized, known}`. Unknown or unauthorized → also `alert.badge_denied` (medium, CSF `PR.AA-06`, `DE.CM-02`).

Rule logic (thresholds in `config/rules.yaml` → `badge_vs_body`):

| Alert | Condition | Severity | Explanation example |
|---|---|---|---|
| `alert.tailgate` | After one authorized swipe, **2 or more** `door.cross in` within `tailgate_window_s` (8 s), or one `door.cross in` with `data.long_crossing=true` | high | "One badge (Ana) opened the door but two people entered." |
| `alert.ghost` | `door.cross in` (or first `zone.enter` while occupancy was 0) with **no authorized swipe** in the previous `badge_window_s` (10 s) | high | "Someone entered without badging in." |
| `alert.linger` | `st.body_in("rack")` continuously > `linger_s` (45 s) and the last badge holder isn't authorized for `rack` | medium | "Person in the restricted rack zone for 45 s without rack access." |
| `alert.after_hours` | `state.armed` and any `door.cross in` or `zone.enter` | high | "Movement in the lab while the alarm is armed." |

- Keep a small "who is inside" ledger: each authorized swipe followed by an IN adds the holder; ghosts add `"unknown"`. Expose it via an event/state field so the USB-vs-Body rule and C's exfil rule can ask "is there an unbadged person in the room?" → helper `badge_ledger.has_unbadged_inside()`. Agree with B where it lives (suggest `RoomState.extras["badge_ledger"]`).
- **Do not depend on event order:** a person's `zone.enter` can arrive before their `door.cross in` (contract §11.2). The ghost-via-zone path waits `order_grace_s` (2 s) for a matching `door.cross in` before alerting, and one entry is counted once in the ledger whichever event comes first.
- Every alert: `related` = the swipe and crossing events; `csf` = `PR.AA-06`, `DE.CM-02`, `DE.AE-03` (contract §24.2).
- Use `ctx.cooldown` so one tailgate = one alert.
- Unit tests `backend/tests/test_rules_d.py` with injected event sequences: normal entry (no alert), tailgate, ghost, unknown badge, linger, and each of these with `zone.enter` arriving before `door.cross in`.
- Rule registration: each rule PR adds only its own line to the rule table in `backend/bvl/rules/__init__.py` (contract §13.1); B resolves conflicts there.

---

## D-3. USB-vs-Body

The brief names USB explicitly. Story: a stick plugged into a desk computer by someone who never badged in is an intrusion, not a user.

| ID | Task | Priority |
|---|---|---|
| D3.1 | **USB monitor module** `agent/modules/usb_monitor.py` implementing C's `AgentModule` (C1.11), see below | must |
| D3.2 | **USB-vs-Body rule** `backend/bvl/rules/usb_vs_body.py`, see below | must |
| D3.3 | **Sim support**: `usb.inserted` injectable with `py tools\inject.py usb.inserted --host DESK-01 --data "{...}"`; a scripted sim scenario `ghost_usb` (coordinate with B, who owns `sim.py`) | must |
| D3.4 | **Block USB storage**: module commands `usb_block` / `usb_unblock` via `commands()`, see below. Needs the elevated agent. Verify on the laptop | stretch |

### D3.1 USB monitor module (`agent/modules/usb_monitor.py`), must
- Defines `MODULE = UsbMonitor` (class implementing C's `AgentModule`, C1.11). Enabled with `modules: [usb_monitor]` in `agent/agent.yaml`.
- Every `tick()`: `psutil.disk_partitions(all=False)`. A partition whose `opts` contains `removable` and that was not present at the previous tick → emit `usb.inserted {drive, kind: "storage", volume_label, volume_serial_hash}`; one that disappeared → emit `usb.removed {drive}` (contract §11.2).
- Volume label and serial via `ctypes.windll.kernel32.GetVolumeInformationW`. Serial hashed like `bvl.privacy` (salted sha256, first 8 hex chars); the module reads `BVL_SALT` from the environment / `.env`.
- Drives present at agent start are recorded as baseline and **not** reported.
- **Verify on the real Windows laptop** that `opts` contains `removable` for a USB stick.

### D3.2 USB-vs-Body rule (`backend/bvl/rules/usb_vs_body.py`), must
- Class `UsbVsBodyRule`, subscribes `usb.inserted`. Look up the host's zone (`config/hosts.yaml`).
- If `badge_ledger.has_unbadged_inside()` **or** `not st.body_in(zone)` → `ctx.alert("alert.usb_intrusion", severity="high", ...)`, explanation e.g. *"A USB drive was plugged into DESK-01 while nobody with a badge was at the desk. Laptop locked."*, and `ctx.command(host, "lock")` if config `usb_vs_body.lock_on_intrusion` is true.
- Otherwise emit `usb.allowed {host, drive, holder}` titled "USB drive inserted by badged user at desk" (contract §11.2; no alert).
- Cooldown per host 30 s. `related` = the `usb.inserted` event (+ the ghost/door events if any). CSF: `DE.CM-02`, `DE.CM-09`, `DE.AE-03` (contract §24.2); response `RS.MI-01`.
- Unit tests in `backend/tests/test_rules_d.py`: badged user at desk (no alert), empty desk (alert + lock), unbadged person inside (alert + lock), cooldown.

### D3.4 Block USB storage, stretch
- Module commands `usb_block` / `usb_unblock` via `commands()`: set registry `HKLM\SYSTEM\CurrentControlSet\Services\USBSTOR` value `Start` to `4` (block) / `3` (allow).
- Save the previous value to `agent/state.json` first; `agent\release.ps1` also restores it.
- Affects newly inserted sticks only. Needs the elevated agent. Verify on the laptop.

**Guardrail:** USB tests only on our own laptop with our own stick (§18).

---

## D-4. Radio watchdog

### D4.1 Deauth/disassoc watcher, firmware (`firmware/components/bvl_radiowatch/`), should
- Enable promiscuous mode with a filter for **management frames only** (`WIFI_PROMIS_FILTER_MASK_MGMT`); in the callback read **only the 802.11 header**: frame control (subtype 12 = deauthentication, 10 = disassociation), addr1/addr2/addr3, and the 2-byte reason code right after the 24-byte header. Never look at payloads.
- Output `MGMT` lines (contract §10.2), rate-limited to 20/s, and `MGMTSUM` every 5 s with counts and dropped lines.
- Same queue rule as A: no printing in the callback; use `bvl_out_line`.
- **Coexistence test with A** (A1.9): promiscuous mode + ESP-NOW + CSI on the same node. If it breaks probes, enable radiowatch on only one node.
- Limit to state honestly: nodes listen only on the sensing channel, so they see deauths on that channel only.

### D4.2 Radio rule (`backend/bvl/rules/radio.py`), should
- `handle_mgmt_record(rec, emit)`: hash `addr1/addr2/addr3` with `privacy.hash_mac()` (our own devices from `config/radio.yaml` are shown by name instead); count per BSSID hash in a sliding window.
- ≥ `deauth_threshold` (30) deauth/disassoc frames in `deauth_window_s` (5 s) → `radio.deauth_burst` + `alert.deauth_flood` high: "Deauthentication flood detected on channel 11: someone may be trying to knock devices off Wi-Fi."
- On `radio.rogue_ap` events from the scanner → `alert.rogue_ap` high.
- CSF: `DE.CM-01`, `DE.AE-02`.

### D4.3 Rogue AP / evil-twin scanner (`radio/ap_scanner.py`, runs on SOC), should
- Use `pywifi` (or ctypes `wlanapi.dll`: `WlanScan` + `WlanGetNetworkBssList`) to trigger a scan and list BSSIDs every 10 s. **Don't parse `netsh` text**: it is translated on non-English Windows.
- **Windows 11 (24H2+) requires Location services to be enabled** for apps to read Wi-Fi scan results. Check this on the SOC laptop first (Settings → Privacy & security → Location).
- `config/radio.yaml`:
  ```yaml
  protected_ssids:
    - ssid: "BVL-Corp"
      known_bssids: ["aa:bb:cc:dd:ee:ff"]     # our real hotspot's BSSID
      security: "WPA2-Personal"
  own_devices:                                 # shown by name instead of hash
    - {name: "N0", mac: "..."}
  ```
- Same SSID with an unknown BSSID, or same SSID with weaker security (e.g. open) → `POST /api/events` `radio.rogue_ap` (BSSID hashed). Send the AP summary for the state's `radio.aps` with `POST /api/radio/aps {aps: [...]}` (contract §12.1).
- Demo: a teammate turns on a **phone hotspot named `BVL-Corp`**, our own made-up SSID. That's legal (it's just a network name we own) and shows the evil-twin detection.

### D4.4 Radio replay (`tools/radio_replay.py`), should
- The **only allowed live deauth test** is at home/before the event, against **our own hotspot and our own phone**. Record the raw `MGMT` lines while doing it (A's `record_raw.py`).
- Recordings are **not committed** (contract §7: `recordings/` is gitignored, shared via the team drive); radio recordings hold raw MACs.
- On stage: replay that recording through `POST /api/ingest/lines` with `origin: "replay"` → same code path. The dashboard must show REPLAY. If no recording exists, generate clearly labelled synthetic lines (`--synthetic`) and say so.
- **Never transmit deauth frames at the venue.** (§18)

---

## D-5. Privacy (`backend/bvl/privacy.py`, `tools/purge.py`), must

| ID | Task |
|---|---|
| D5.1 | `hash_mac(mac) -> str` and `hash_id(uid) -> str`: `sha256(BVL_SALT + normalised value)[:8]`. Called **at ingestion**, before anything is stored or shown. Unit test: raw MACs never appear in `data/*.jsonl` (grep test) |
| D5.2 | Own devices (`config/radio.yaml` `own_devices`) displayed by name |
| D5.3 | `tools/purge.py --days 30`: delete event/recording files older than N days |
| D5.4 | `docs/privacy.md` (1 page, for the pitcher): what is collected (presence per zone, counts, badge holder, hashed radio ids, hashed USB volume serials), what isn't (no images, no identities from radio, no gait/breathing ID, no emotion inference, EU AI Act Art. 5), retention, on-site processing, GDPR proportionality argument, employee information sign |

---

## D-6. NIST CSF 2.0 ownership (`backend/bvl/csf.py`, `docs/csf-coverage.md`, contract §24)

C may review this work after it merges (optional, card C6.5). It never blocks a merge.

| ID | Task | Priority |
|---|---|---|
| D6.1 | **Verify** every id in contract §24.2 against the official CSF 2.0 Core (nist.gov/cyberframework, the CSF 2.0 reference tool / core spreadsheet). Fix the table in the contract if anything is wrong, and tell the team | must |
| D6.2 | `csf.py`: `FUNCTIONS = {"GV": "Govern", ...}`, `CATEGORIES = {"PR.IR": "<official name>", "RC.RP": ..., "RS.CO": ...}`, `SUBCATEGORIES = {"DE.CM-02": "<official title>", ...}` (only verified ids), `def check(ids) -> None` raising on unknown ids and **accepting category-level ids** (`PR.IR`, `RC.RP`, `RS.CO`, contract §24.2) (used by B's `validate_event`). Endpoint `GET /api/csf` returns `as_dict()` (contract §12.1; B mounts it) | must |
| D6.3 | Make sure every alert/response produced by **all** rules (A, B, C, D) carries the right `csf` list | must |
| D6.4 | `docs/csf-coverage.md`: table subcategory → what implements it → how it was tested → limits. Plus a short paragraph per Function. The pitcher uses this for the CSF slide (give the pitcher the slide content) | should |
| D6.5 | Coverage tab on the dashboard (give B the data; B or you add the tab) | stretch |

---

## Checkpoints for you

| Checkpoint | You must have |
|---|---|
| **C1 (H+4)** | RC522 reads UIDs on a test board; `privacy.py`; USB monitor prototype detects a stick on a laptop |
| **C2 (H+9)** | `bvl_badge` component delivered to A; badge-vs-body + usb-vs-body rules pass their tests; scenarios 2 and 4 work in **sim** mode; `csf.py` with verified ids |
| **C3 (H+14)** | Live badge swipes on the dashboard; scenario 4 works live; radiowatch component delivered (or a decision to skip it); AP scanner working |
| **Sun 10:00** | Radio replay recording + rogue-AP demo rehearsed; `docs/privacy.md`; `docs/csf-coverage.md`; guardrail check with the whole team |

## When you are blocked
- RC522 not detected → re-check 3.3 V, SPI pins, try a lower SPI clock; still nothing → dashboard "badge" button (B's dev panel) and say on stage that the reader is simulated.
- Promiscuous mode breaks CSI → drop the ESP32 deauth watcher; keep the rogue-AP scanner and the replay.
- `pywifi` fails on Windows → `wlanapi.dll` via ctypes, or `netsh` parsing limited to an English-language Windows install.
- USB module not ready → demo scenario 4 with `tools/inject.py usb.inserted` in sim mode and say so.
