# Role D task cards: Cyber, physical, radio & governance

> How to use: read `docs/00-SHARED-CONTRACT.md`, `docs/04-ROLE-D-CYBER-PHYSICAL-RADIO.md` and the card; follow the pickup protocol in `docs/tasks/README.md`.
> One card = one worktree `../wt/<ID>` = one branch `<issue#>-<ID>-<slug>` = one PR with `Closes #<issue#>`, squash merge (`docs/WORKFLOW.md`). Each rule PR adds only its own line to the rule table in `backend/bvl/rules/__init__.py` (contract §13.1).
> Shared conventions for every D card: tests live in `backend/tests/`, `agent/tests/`, `tools/tests/` (R3); Python modules must import on Linux (touch `ctypes.windll` / `winreg` only inside functions); the repo is PUBLIC (R4): never commit `.env`, salts, tokens, real MACs of other people.
> Shared test helper: `backend/tests/fakes_d.py` (created by D2.1) provides `FakeState` and `FakeCtx`; the rule tests of cards D2.x, D3.x, D4.2x use it. Records from A's parser (`BadgeRecord`, `MgmtRecord`, `MgmtSumRecord`) are read by attribute or key through a small `_field(rec, *names)` helper, so tests can use `types.SimpleNamespace`.
> Firmware cards (D1.x, D4.1x) have an **agent part** (write code, host test with `gcc`, `idf.py build`) and **HUMAN steps** (wire, flash, tap cards). If `idf.py` or `gcc` is missing where you run, finish the code and mark that step HUMAN.
> Windows commands for ESP-IDF (run in the "ESP-IDF 5.x PowerShell"): `idf.py set-target <chip>` (once), `idf.py build`, `idf.py -p COM5 flash monitor` (exit with `Ctrl+]`).

## Index

| ID | Title | Priority | Size | Milestone | Depends on | Hardware? |
|---|---|---|---|---|---|---|
| D0.1 | Phase 0: ESP-IDF, RC522 kit check, sensing sign | must | S | C1 | none | yes |
| D5.1 | `privacy.py`: hash_mac, hash_id, own devices, `config/radio.yaml` | must | M | C1 | B0.1 | no |
| D2.1 | Rule skeletons, `BadgeLedger`, `fakes_d.py` test helpers | must | M | C1 | B0.1, B1.5 (or local fallback `Rule`), D5.1 | no |
| D1.2 | `bvl_badge` component (RC522 driver + `bvl_badge_start`) | must | L | C1 | D0.1, A1.2 (or stub `bvl_io` from D1.4) | no (build) |
| D1.4 | Standalone `badge_test` app + stub `bvl_io` | should | M | C1 | D1.2 | no (build) |
| D1.1 | HUMAN: wire RC522, flash `badge_test`, tap cards | must | S | C1 | D1.4 | yes |
| D3.1 | USB monitor module `agent/modules/usb_monitor.py` | must | M | C1 | C1.11 (or fake `emit`), D5.1 | partly |
| D6.1 | CSF: verify ids against official Core, write `csf.py` data | must | M | C2 | none | no |
| D6.2 | `csf.py`: `check()`, helpers, `as_dict()`, `/api/csf` shape | must | S | C2 | D6.1 | no |
| D2.2 | Badge hook `handle_badge_record` + `config/badges.yaml` loader + `alert.badge_denied` | must | M | C2 | D2.1, D5.1, D6.2 | no |
| D1.5 | HUMAN: collect real UIDs into `config/badges.yaml` | must | S | C2 | D1.1, D2.2 | yes |
| D2.3 | Badge-vs-Body rule: tailgate + ghost + ledger upkeep | must | L | C2 | D2.2 | no |
| D2.4 | Badge-vs-Body rule: linger + after-hours | must | M | C2 | D2.3 | no |
| D3.2 | `UsbVsBodyRule` | must | M | C2 | D2.1, D3.1 (event shape), D6.2 | no |
| D3.3 | Sim support: inject `usb.inserted`, `ghost_usb` hand-off + scenario test | must | S | C2 | D2.3, D3.2, B1.9 | partly |
| D4.1a | `bvl_radiowatch` component (promiscuous mgmt watcher) | should | L | C3 | D0.1, A1.2 (or stub) | no (build) |
| D4.1b | `radiowatch_test` app + HUMAN coexistence test with A | should | M | C3 | D4.1a, D1.4, A1.9 | yes |
| D4.2a | Radio hooks `handle_mgmt_record` / `handle_mgmtsum_record` (deauth burst) | should | M | C3 | D5.1, D2.1 | no |
| D4.2b | `RadioRule`: `alert.deauth_flood`, `alert.rogue_ap` | should | S | C3 | D4.2a, D6.2 | no |
| D4.3a | AP scanner `radio/ap_scanner.py` (pywifi) + rogue logic | should | L | C3 | D5.1, B1.7 | partly |
| D4.3b | AP scanner fallback: ctypes `wlanapi.dll` | should | L | C3 | D4.3a | partly |
| D3.4 | USB storage block/unblock + `usb_monitor_release.ps1` | stretch | M | C3 | D3.1, C1.11, C1.7 | yes |
| D4.4 | `tools/radio_replay.py` (+ `--synthetic`) | should | M | SUN10 | B1.7 | no |
| D5.3 | `tools/purge.py --days 30` | must | S | SUN10 | none | no |
| D5.4 | `docs/privacy.md` | must | S | SUN10 | D5.1, D5.3 | no |
| D6.3 | CSF tag audit test over all rules | must | M | SUN10 | D6.2, D2.4, D3.2, D4.2b | no |
| D6.4 | `docs/csf-coverage.md` + slide content | should | M | SUN10 | D6.3 | no |
| D6.5 | CSF coverage data for the dashboard tab | stretch | M | SUN10 | D6.4, B2.8 | no |
| D7.1 | Guardrail check script + team walkthrough (contract §18) | must | M | SUN10 | D4.4, D5.3, D5.4, D1.2, D4.1a | partly |

---

## D0.1 · Phase 0: ESP-IDF, RC522 kit check, sensing sign
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** S · **Milestone:** C1 · **Hardware:** yes
**Depends on:** none · **Blocks:** D1.2, D1.4, D1.1, D4.1a
**Covers (old IDs):** D0.1, D0.2, D0.3
**Read first:** contract §8 (stack), §18 (guardrails); role D section D-0

### Goal
You can build ESP-IDF projects, you know what RC522 hardware you have, and a "you are being sensed" sign exists. Everything is human work; the agent only supplies commands and text.

### Files
- Create: none (optional: append a section "D: RC522 kit" to `docs/hardware.md`, which A creates in A0.2; if the file does not exist yet, skip)
- Modify: none
- Do NOT touch: `firmware/main/`, anything else

### Interface (exact)
No code. Sign text (print on A4, put on the table in the demo room, contract §18.8):
```
NOTICE: this room uses Wi-Fi sensing (Body-vs-Logs demo).
It detects presence and counts only (no cameras, no images, no identification,
no emotion or behaviour analysis). Radio addresses are hashed. Data stays on this laptop
and is deleted after 30 days. Questions: ask any team member.
```

### Steps
1. HUMAN: install ESP-IDF v5.3 or v5.4 (the SAME version as role A; ask A which). Windows: use the "ESP-IDF Tools Installer" from docs.espressif.com. Then open "ESP-IDF PowerShell" and run `idf.py --version`.
2. HUMAN: build the hello world: `cd %IDF_PATH%\examples\get-started\hello_world` then `idf.py set-target esp32` (use the chip you own: `esp32`, `esp32s3`, `esp32c3`, `esp32c6`) then `idf.py build`.
3. HUMAN: check the kit: 1 RC522 module (with its pin header soldered), at least 3 cards/tags (name them Ana, Bogdan, Unknown; stick a label on each), at least 7 female-female jumper wires, 1 spare ESP32 board that is NOT one of A's four square nodes (for `badge_test`).
4. HUMAN: if there is no RC522: tell the team in the group chat; fallback = B's dev panel "badge" button (B2.9 injects `badge.swipe`), and the pitch says the reader is simulated.
5. HUMAN: print the sign text above; read contract §18 aloud with the team.

### Acceptance criteria (all must pass)
- [ ] `idf.py --version` prints `ESP-IDF v5.3.x` or `v5.4.x` and `idf.py build` of hello_world finishes with "Project build complete".
- [ ] Group chat message lists: chip type of spare board, number of cards, RC522 present yes/no.
- [ ] Sign printed and placed (photo or confirmation in chat).

### How to test without hardware
Not applicable (human task).

### HUMAN steps (if any)
All steps above. Expected observation: hello_world build succeeds; kit counts reported.

### Out of scope
Wiring (D1.1), writing firmware (D1.2).

### Gotchas
ESP-IDF install is a large download: start it first. Use the same IDF version as A or components may not build in A's project.

### If blocked
No RC522: see step 4. IDF install fails: ask A for a working install or use the same laptop A uses.

### Definition of done
No PR needed unless `docs/hardware.md` was edited; then follow docs/WORKFLOW.md: worktree `../wt/D0.1`, branch `<issue#>-D0.1-phase0`, local checks green, PR with `Closes #<issue#>`, squash merge. Otherwise close the issue with the chat message pasted as a comment.

---

## D5.1 · `privacy.py`: hash_mac, hash_id, own devices, `config/radio.yaml`
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** no
**Depends on:** B0.1 (repo tree, `.env.example`, `pytest.ini`) · **Blocks:** D2.1, D2.2, D4.2a, D3.1, D4.3a
**Covers (old IDs):** D5.1, D5.2
**Read first:** contract §15 (`.env`, `radio.yaml` mention), §18.7; role D section D-5

### Goal
One module that every D component uses to turn raw MACs / badge UIDs / USB serials into short salted hashes, and own devices into names, so raw identifiers never reach events or logs.

### Files
- Create: `backend/bvl/privacy.py`, `backend/tests/test_privacy.py`, `config/radio.yaml`
- Modify: none
- Do NOT touch: `.env`, `.env.example` (B owns), `backend/bvl/core/`

### Interface (exact)
```python
# backend/bvl/privacy.py
def get_salt() -> str
    # os.environ["BVL_SALT"]; if unset/empty, parse <repo_root>/.env (lines KEY=VALUE, ignore # comments);
    # still missing -> raise RuntimeError("BVL_SALT not set")
def normalise_mac(mac: str) -> str
    # accepts "AA:BB:CC:DD:EE:FF", "aa-bb-cc-dd-ee-ff", "aabbccddeeff"; returns lowercase colon-separated "aa:bb:cc:dd:ee:ff"
    # raises ValueError if not exactly 12 hex digits after removing ":" "-" " "
def normalise_uid(uid: str) -> str
    # strip, remove ":" "-" " ", uppercase hex, e.g. "04:a1:b2:c3" -> "04A1B2C3"; ValueError if empty or non-hex
def hash_mac(mac: str) -> str      # sha256((get_salt() + normalise_mac(mac)).encode("utf-8")).hexdigest()[:8]
def hash_id(value: str) -> str     # sha256((get_salt() + normalise_uid(value)).encode("utf-8")).hexdigest()[:8]
def load_own_devices(path: str | None = None) -> dict[str, str]
    # reads config/radio.yaml (default path = <repo_root>/config/radio.yaml) key own_devices: list of {name, mac}
    # returns {normalised_mac: name}; missing file/key -> {}
def display_name(mac: str, own: dict[str, str] | None = None) -> str
    # "broadcast" for ff:ff:ff:ff:ff:ff; own-device name if known; else hash_mac(mac). own=None -> load_own_devices()
def find_raw_macs(text: str) -> list[str]
    # regex (?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}; returns all matches except ff:ff:ff:ff:ff:ff (used by tests and D7.1)
```
Module constant `REPO_ROOT = Path(__file__).resolve().parents[2]` (monkeypatched by tests; `get_salt` and `load_own_devices` use it, never a hard-coded path). Used by D2.2, D3.1 (same algorithm, own copy), D4.2a, D4.3a, D5.4, D7.1.

`config/radio.yaml` (create exactly this skeleton; D4.3a fills real values):
```yaml
protected_ssids:
  - ssid: "BVL-Corp"
    known_bssids: ["aa:bb:cc:dd:ee:ff"]   # TODO(D4.3a HUMAN): replace with the real hotspot BSSID
    security: "WPA2-Personal"             # one of: Open, WPA-Personal, WPA2-Personal, WPA3-Personal
own_devices:                              # shown by name instead of hash
  - {name: "N0", mac: "aa:bb:cc:00:00:00"}   # TODO(A): replace with node MACs
```

### Steps
1. Create `backend/bvl/privacy.py` with the functions above, using only the standard library plus `yaml` (PyYAML, already in `backend/requirements.txt`).
2. Create `config/radio.yaml` with the skeleton above.
3. Write `backend/tests/test_privacy.py`. At the top: `os.environ["BVL_SALT"] = "testsalt"` (before importing privacy functions is not required since the salt is read at call time, but set it in a fixture `monkeypatch.setenv("BVL_SALT","testsalt")` used by each test).
4. Tests (exact vectors, salt `testsalt`): `hash_mac("AA:BB:CC:DD:EE:FF") == "2d15081b"`; `hash_mac("aa-bb-cc-dd-ee-ff") == "2d15081b"`; `hash_mac("aabbccddeeff") == "2d15081b"`; `hash_id("04A1B2C3") == "29d6b821"`; `hash_id("04:a1:b2:c3") == "29d6b821"`; `hash_id("0A1B2C3D") == "e0c9e1f8"`; `display_name("ff:ff:ff:ff:ff:ff") == "broadcast"`; `display_name("AA:BB:CC:DD:EE:FF", own={"aa:bb:cc:dd:ee:ff": "N0"}) == "N0"`; `display_name("11:22:33:44:55:66", own={})` equals `hash_mac(...)` and is 8 hex chars.
5. Tests for errors: `hash_mac("xyz")` raises `ValueError`; with env `BVL_SALT` removed and no `.env` (use `monkeypatch.delenv` and `monkeypatch.setattr(privacy, "REPO_ROOT", tmp_path)`; define module constant `REPO_ROOT = Path(__file__).resolve().parents[2]` and use it inside `get_salt`/`load_own_devices`) `get_salt()` raises `RuntimeError`.
6. Test `load_own_devices(tmp_yaml)` with a yaml written to `tmp_path` returns `{"aa:bb:cc:00:00:00": "N0"}`; missing file returns `{}`.
7. Test `find_raw_macs("x de:ad:be:ef:00:01 y ff:ff:ff:ff:ff:ff")` returns `["de:ad:be:ef:00:01"]`.
8. Grep test `test_no_raw_macs_in_data_files`: for every `data/*.jsonl` that exists in the repo root (`REPO_ROOT / "data"`), assert `find_raw_macs(file_text) == []`. Passes trivially when `data/` is absent. (B's recorder writes there; this test is the guard required by D5.1.)

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_privacy.py -q` → all pass, including the vectors in step 4.
- [ ] `python -c "import sys; sys.path.insert(0,'backend'); import bvl.privacy"` works on Linux without `BVL_SALT` set (salt is read lazily).
- [ ] `config/radio.yaml` parses with `python -c "import yaml;print(yaml.safe_load(open('config/radio.yaml')))"`.
- [ ] `pytest` (whole repo) still passes.

### How to test without hardware
Pure Python; the vectors above are computed with `sha256("testsalt" + normalised)`.

### HUMAN steps (if any)
none

### Out of scope
Purge (D5.3), the privacy doc (D5.4), real values in `radio.yaml` (D4.3a, A).

### Gotchas
- Never log or print the salt. Never hash before normalising (otherwise `AA:..` and `aa:..` differ).
- Raw MACs must never be returned by `display_name`; own devices are shown by name only.
- `broadcast` is not a bystander, so it is not hashed.

### If blocked
If `backend/bvl/` does not exist yet (B0.1 pending), create the folder with an empty `__init__.py` only if it is missing, and note it in the PR.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D5.1`, branch `<issue#>-D5.1-privacy`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "salted hashing helpers + radio.yaml skeleton", "look at normalisation and test vectors".

---

## D2.1 · Rule skeletons, `BadgeLedger`, `fakes_d.py` test helpers
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** no
**Depends on:** B0.1, B1.5 (rule engine; if not merged, use the local fallback `Rule` described in step 1), D5.1 · **Blocks:** D2.2, D2.3, D2.4, D3.2, D4.2a, D4.2b
**Covers (old IDs):** D-2 ledger part (R5); also creates the importable skeletons that B's `RULES` list needs
**Read first:** contract §13 (rule API), §14 (state); role D section D-2; resolutions R1, R5

### Goal
B can import `BadgeVsBodyRule`, `UsbVsBodyRule`, `RadioRule` from day one, the ledger API (R5) exists, and all D rule tests share one fake engine context.

### Files
- Create: `backend/bvl/rules/badge_vs_body.py`, `backend/bvl/rules/usb_vs_body.py`, `backend/bvl/rules/radio.py`, `backend/tests/fakes_d.py`, `backend/tests/test_badge_ledger.py`
- Modify: none (do NOT edit `backend/bvl/rules/__init__.py` here: the skeletons do nothing yet. D2.3, D3.2 and D4.2b each add their own one rule-table line, contract §13.1)
- Do NOT touch: `backend/bvl/core/`

### Interface (exact)
`backend/bvl/rules/badge_vs_body.py` (skeleton now, filled by D2.2-D2.4):
```python
class BadgeLedger:
    def add(self, holder: str) -> None            # append holder name ("unknown" for unbadged people)
    def remove_one(self) -> None                  # remove the OLDEST entry (FIFO); no-op if empty
    def inside(self) -> list[str]                 # copy of the list, oldest first
    def has_unbadged_inside(self) -> bool         # "unknown" in the list
    def reset(self) -> None
def handle_badge_record(rec, emit) -> None        # R1 hook; body is `pass` until D2.2
class BadgeVsBodyRule(Rule):
    name = "badge_vs_body"
    subscribes = ("badge.swipe", "door.cross", "zone.enter")
```
`usb_vs_body.py`: `class UsbVsBodyRule(Rule): name = "usb_vs_body"; subscribes = ("usb.inserted",)` (methods `pass`).
`radio.py`: `def handle_mgmt_record(rec, emit) -> None`, `def handle_mgmtsum_record(rec, emit) -> None` (both `pass`), `class RadioRule(Rule): name = "radio"; subscribes = ("radio.deauth_burst", "radio.rogue_ap")`.
Import `Rule` with `from bvl.core.engine import Rule`. If B1.5 is not merged yet, use `try: from bvl.core.engine import Rule` / `except ImportError:` define a minimal `class Rule: name="base"; subscribes=(); def on_event(self, ev, st, ctx): pass; def on_tick(self, now, st, ctx): pass; def on_auth_check(self, req, st, ctx): return None` with comment `# TODO remove when B1.5 is merged`.

`backend/tests/fakes_d.py` (exact behaviour, used by many cards):
```python
T0 = 1000.0
class FakeState:
    def __init__(self, occupancy: int = 0, armed: bool = False, occupied=()): ...
        # ALL attributes are per-instance (set in __init__), never class-level, so tests cannot leak state:
        # self.occupancy = occupancy; self.armed = armed; self.occupied = set(occupied)  # zones with a body
        # self.extras = {}                       # same role as RoomState.extras (R5)
    def body_in(self, zone) -> bool; def zone_empty(self, zone) -> bool
class FakeCtx:
    def __init__(self, cfg: dict | None = None)      # cfg = {"badge_vs_body": {...}, "usb_vs_body": {...}} used by config(name)
    t: float                                          # starts at T0
    events: list[dict]                                # every event fed, emitted or alerted, in order (each has id, ts, type, data, host, zone)
    alerts: list[dict]                                # events created via alert()
    emitted: list[dict]                               # events created via emit()
    commands: list[tuple]                             # (host, cmd) via command(); returns "c_<n>"
    def now(self) -> float; def config(self, name) -> dict      # copy of cfg.get(name, {})
    def cooldown(self, key, seconds) -> bool          # True and records ts if not in cooldown at self.t, else False
    def emit(self, type, *, severity="info", title="", layer=None, zone=None, host=None, data=None, related=()) -> dict
    def alert(self, type, *, severity, title, explanation, response, csf, zone=None, host=None, data=None, related=()) -> dict
        # merges explanation/response/csf into data; calls bvl.csf.check(csf) if bvl.csf is importable
    def recent(self, type_prefix, within_s, **match) -> list[dict]   # ts >= t-within_s, type startswith, data__field=value filters
    def feed(self, rule, st, type, *, at=None, host=None, zone=None, data=None) -> dict
        # if at is not None: self.t = T0 + at; builds event {id:"e_<n>", ts:self.t, type, host, zone, data}; appends to events; calls rule.on_event(ev, st, self); returns ev
    def tick(self, rule, st, at) -> None              # self.t = T0 + at; rule.on_tick(self.t, st, self)
```
Event ids are `"e_" + 12-digit counter` so `related` lists are comparable.

### Steps
1. Create the three rule files with the skeletons above.
2. Implement `BadgeLedger` (a plain list inside).
3. Create `backend/tests/fakes_d.py` exactly as specified (no pytest dependency inside).
4. Write `backend/tests/test_badge_ledger.py`: `add("Ana"); add("unknown")` → `inside()==["Ana","unknown"]`, `has_unbadged_inside()` True; `remove_one()` → `["unknown"]` (FIFO removes Ana); `reset()` → `[]` and False; `remove_one()` on empty does not raise; `inside()` returns a copy (mutating it does not change the ledger).
5. Add a FakeCtx self-test in the same file: `cooldown("k",10)` True then False, True again after `ctx.t += 11`; `feed` with a dummy rule records an event with ts `1000.0 + at`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_badge_ledger.py -q` → all pass.
- [ ] `python -c "import sys; sys.path[:0]=['backend']; from bvl.rules.badge_vs_body import BadgeVsBodyRule, BadgeLedger; from bvl.rules.usb_vs_body import UsbVsBodyRule; from bvl.rules.radio import RadioRule"` exits 0.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Pure Python.

### HUMAN steps (if any)
none

### Out of scope
Any rule logic (D2.2-D2.4, D3.2, D4.2x).

### Gotchas
- Ledger API names are law (R5): `add`, `remove_one`, `inside`, `has_unbadged_inside`, `reset`.
- Rules reach the ledger with `st.extras.setdefault("badge_ledger", BadgeLedger())` (B1.4 adds `extras: dict` to `RoomState`). Other rules use `st.extras.get("badge_ledger")` and treat a missing ledger as "no unbadged person".

### If blocked
B1.4 / B1.5 not merged: use the local `Rule` fallback and `FakeState`; tests do not need B's code.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D2.1`, branch `<issue#>-D2.1-skeletons`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "skeleton rules + ledger + fake ctx", "check ledger FIFO semantics and `FakeCtx` API".


---

## D1.2 · `bvl_badge` component (RC522 driver + `bvl_badge_start`)
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** L · **Milestone:** C1 · **Hardware:** no (build and host test only)
**Depends on:** D0.1, A1.2 (provides `bvl_io`; if not merged, D1.4 supplies a stub) · **Blocks:** D1.4, D1.1, A1.9
**Covers (old IDs):** D1.2, D1.3
**Read first:** contract §10.2 (`BADGE` line), §10.4 (component interfaces); role D §D-1

### Goal
An ESP-IDF component `bvl_badge` that, when `bvl_badge_start()` is called, reads RC522 cards on its own SPI/driver task and emits `BADGE,<node>,<ts_us>,<UID>` lines through `bvl_out_line`, debounced 2 s per UID.

### Files
- Create (all under `firmware/components/bvl_badge/`):
  - `CMakeLists.txt`, `Kconfig`, `idf_component.yml`
  - `include/bvl_badge.h`, `include/bvl_badge_util.h`
  - `src/bvl_badge.c` (ESP-IDF + RC522 glue), `src/bvl_badge_util.c` (pure C, no ESP-IDF includes)
  - `test_host/test_util.c` (host test of the pure functions)
- Modify: none
- Do NOT touch: `firmware/main/`, `firmware/components/bvl_io/` (A owns them)

### Interface (exact)
`include/bvl_badge.h` (contract §10.4, do not rename):
```c
#include "esp_err.h"
esp_err_t bvl_badge_start(void);   // pins from Kconfig; emits BADGE lines via bvl_out_line; second call returns ESP_ERR_INVALID_STATE
```
`include/bvl_badge_util.h` (pure, host-testable):
```c
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#define BVL_BADGE_UID_MAX 10                       /* RC522 UIDs are 4, 7 or 10 bytes */
int  bvl_badge_uid_to_hex(const uint8_t *uid, size_t len, char *out, size_t out_sz);
        /* uppercase hex, no separators; returns chars written (2*len) or -1 if len==0, len>10 or out_sz < 2*len+1 */
int  bvl_badge_format_line(char *out, size_t out_sz, uint8_t node, int64_t ts_us, const uint8_t *uid, size_t len);
        /* "BADGE,<node>,<ts_us>,<UIDHEX>" (no newline); returns length or -1 */
typedef struct { char last_uid[2 * BVL_BADGE_UID_MAX + 1]; int64_t last_ts_us; bool have_last; } bvl_badge_debounce_t;
void bvl_badge_debounce_init(bvl_badge_debounce_t *d);
bool bvl_badge_debounce_allow(bvl_badge_debounce_t *d, const char *uid_hex, int64_t now_us, int64_t window_us);
        /* false only if uid_hex equals the last ALLOWED uid and now_us - last_ts_us < window_us; when true, remembers uid and now_us */
```
`Kconfig` (exact symbols; the component is named `bvl_badge`, so they appear as `CONFIG_BVL_BADGE_*`):
```
menu "BVL badge reader (RC522)"
    config BVL_BADGE_PIN_SS
        int "RC522 SDA/SS GPIO"
        default 5
    config BVL_BADGE_PIN_SCK
        int "RC522 SCK GPIO"
        default 18
    config BVL_BADGE_PIN_MOSI
        int "RC522 MOSI GPIO"
        default 23
    config BVL_BADGE_PIN_MISO
        int "RC522 MISO GPIO"
        default 19
    config BVL_BADGE_PIN_RST
        int "RC522 RST GPIO"
        default 22
    config BVL_BADGE_SPI_HOST
        int "SPI host id (1 = SPI2_HOST, 2 = SPI3_HOST)"
        default 2 if IDF_TARGET_ESP32
        default 1
    config BVL_BADGE_SPI_CLOCK_HZ
        int "SPI clock in Hz (lower it to 1000000 if the reader is not detected)"
        default 5000000
    config BVL_BADGE_DEBOUNCE_MS
        int "Ignore the same UID again for this many ms"
        default 2000
endmenu
```
`CMakeLists.txt`:
```cmake
idf_component_register(
    SRCS "src/bvl_badge.c" "src/bvl_badge_util.c"
    INCLUDE_DIRS "include"
    REQUIRES bvl_io esp_timer
    PRIV_REQUIRES driver esp_event log)
```
`idf_component.yml`:
```yaml
version: "0.1.0"
description: "RC522 RFID badge reader for Body-vs-Logs (emits BADGE lines)"
dependencies:
  idf: ">=5.3"
  abobija/rc522: "<X.Y.Z>"      # EXACT pinned version, no ^ or ~ (see step 1)
```
`bvl_out_line(const char *line)` and `bvl_node_id()` come from A's `bvl_io` (contract §10.4); include them with `#include "bvl_io.h"` (A1.2 defines that header; if the name differs, use A's name and note it in the PR).

### Steps
1. Open `https://components.espressif.com/components/abobija/rc522`, pick the latest stable **3.x** version, write it as exact `<X.Y.Z>` in `idf_component.yml`, and copy the version into the comment at the top of `src/bvl_badge.c` ("built against abobija/rc522 X.Y.Z"). The API changed between major versions: follow **that version's README** (after D1.4 builds, the README is in `firmware/tools/badge_test/managed_components/abobija__rc522/README.md`). From memory, 3.x looks like this (verify, do not trust): `rc522_spi_config_t` (fields `host_id`, `bus_config` with `miso_io_num`/`mosi_io_num`/`sclk_io_num`, `dev_config` with `spics_io_num` and `clock_speed_hz`, `rst_io_num`), `rc522_spi_create(&cfg, &driver)`, `rc522_driver_install(driver)`, `rc522_create(&{.driver = driver}, &scanner)`, `rc522_register_events(scanner, RC522_EVENT_PICC_STATE_CHANGED, handler, NULL)`, `rc522_start(scanner)`; in the handler the event data is `rc522_picc_state_changed_event_t` with `picc->state == RC522_PICC_STATE_ACTIVE` and `picc->uid.value[]` / `picc->uid.length`. Version 2.x used `rc522_config_t`, `RC522_EVENT_TAG_SCANNED` and a `uint64_t serial_number` (do not use 2.x).
2. Write `src/bvl_badge_util.c` implementing the four functions above. No ESP-IDF includes; only `<stdio.h>`, `<string.h>`.
3. Write `src/bvl_badge.c`: `bvl_badge_start()` configures the driver from the `CONFIG_BVL_BADGE_*` symbols, registers the card handler, starts the scanner, and returns `ESP_OK` (or the driver's error code, never abort). Keep a file-static `bvl_badge_debounce_t` and a static `started` flag.
4. Card handler: on a newly active card: `bvl_badge_uid_to_hex` → `bvl_badge_debounce_allow(&deb, hex, esp_timer_get_time(), CONFIG_BVL_BADGE_DEBOUNCE_MS * 1000LL)` → if allowed: `bvl_badge_format_line(buf, sizeof buf, bvl_node_id(), esp_timer_get_time(), uid, len)` → `bvl_out_line(buf)` (`char buf[48]`). No `printf` in the handler; use `ESP_LOGD` for debug only, `ESP_LOGW` for errors.
5. Write `test_host/test_util.c` (plain `main`, `assert`, prints `ALL TESTS PASSED`) with the vectors below.
6. Do not call `bvl_badge_start()` from anywhere: A calls it from `main` (A1.9) when `CONFIG_BVL_ENABLE_BADGE=y`.

Host test vectors (exact):
- `bvl_badge_uid_to_hex({0x04,0xA1,0xB2,0xC3}, 4)` → `"04A1B2C3"`; `len == 0` → `-1`; `len == 11` → `-1`; `out_sz == 8` for 4 bytes → `-1`.
- `bvl_badge_format_line(node=0, ts_us=1234567, uid 04A1B2C3)` → `"BADGE,0,1234567,04A1B2C3"`.
- Debounce with `window_us = 2000000`: allow(`"04A1B2C3"`, 0) → true; allow(same, 1999999) → false; allow(same, 2000000) → true; allow(`"93F00A11"`, 2100000) → true; allow(`"04A1B2C3"`, 2500000) → true (different UID was last).

### Acceptance criteria (all must pass)
- [ ] Layout exists exactly as listed under Files.
- [ ] `gcc -Wall -Werror -Ifirmware/components/bvl_badge/include firmware/components/bvl_badge/src/bvl_badge_util.c firmware/components/bvl_badge/test_host/test_util.c -o /tmp/bvl_badge_test && /tmp/bvl_badge_test` prints `ALL TESTS PASSED` (on Windows without gcc: HUMAN step, or use WSL).
- [ ] `grep -n "printf" firmware/components/bvl_badge/src/bvl_badge.c` finds no `printf`/`puts` calls (only `ESP_LOG*`).
- [ ] `idf_component.yml` pins an exact version (no `^`, `~`, `*`, `>`).
- [ ] The full ESP-IDF build of this component is proven by D1.4 (`idf.py build` of `badge_test`); note that in the PR.

### How to test without hardware
The host test above covers format, hex and debounce. The RC522 glue is only proven by D1.4 (build) and D1.1 (hardware).

### HUMAN steps (if any)
none (hardware part is D1.1)

### Out of scope
Wiring and flashing (D1.1), the test app (D1.4), `config/badges.yaml` (D2.2 / D1.5), anything in `firmware/main/`.

### Gotchas
- The RC522 is a **3.3 V** device: never wire it to 5 V (D1.1).
- Card library API differs between major versions: README of the pinned version wins over the memory sketch above.
- Hold a card on the reader and most libraries report it once; remove and re-tap reports it again. The 2 s debounce is for double reads.
- Never print from the card callback with `printf`; use `bvl_out_line` only (contract §10.4).
- Classic ESP32: SPI2 = HSPI (`SPI2_HOST`), SPI3 = VSPI (`SPI3_HOST`). The default pins are the VSPI pins, hence host id 2.

### If blocked
RC522 library will not compile: pin another 3.x version, or as last resort write a minimal MFRC522 UID-read over `spi_master` yourself (REQA + anticollision) behind the same `bvl_badge_start()`. No RC522 hardware at all: the fallback is B's dev-panel badge button (B2.9); this card can still be finished and built.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D1.2`, branch `<issue#>-D1.2-badge-component`, local checks green (+ the host test), PR with `Closes #<issue#>`, squash merge. 2 lines: "bvl_badge component: RC522 -> BADGE lines, 2 s debounce", "check pinned rc522 version and the host test".

---

## D1.4 · Standalone `badge_test` app + stub `bvl_io`
**Role:** D (Cyber/physical/radio) · **Priority:** should · **Size:** M · **Milestone:** C1 · **Hardware:** no (build)
**Depends on:** D1.2 · **Blocks:** D1.1, D4.1b
**Covers (old IDs):** D1.4
**Read first:** contract §10.4; role D §D-1 (D1.4); card D1.2

### Goal
A tiny ESP-IDF project that builds `bvl_badge` against a stub `bvl_io`, so D can develop and test the reader on a spare board without A's firmware. The stub is also reused by `radiowatch_test` (D4.1b).

### Files
- Create:
  - `firmware/tools/badge_test/CMakeLists.txt`, `firmware/tools/badge_test/sdkconfig.defaults`, `firmware/tools/badge_test/.gitignore`
  - `firmware/tools/badge_test/main/CMakeLists.txt`, `firmware/tools/badge_test/main/main.c`
  - `firmware/tools/stubs/bvl_io/CMakeLists.txt`, `firmware/tools/stubs/bvl_io/include/bvl_io.h`, `firmware/tools/stubs/bvl_io/src/bvl_io_stub.c`
- Modify: none (if the pin version in `firmware/components/bvl_badge/idf_component.yml` fails to resolve, fix it there and say so in the PR)
- Do NOT touch: `firmware/main/`, `firmware/components/bvl_io/`

### Interface (exact)
`firmware/tools/stubs/bvl_io/include/bvl_io.h` (same signatures as contract §10.4):
```c
#pragma once
#include <stdint.h>
void bvl_out_line(const char *line);   // stub: prints the line + "\n" to the console and flushes
uint8_t bvl_node_id(void);             // stub: returns 0
```
`firmware/tools/badge_test/CMakeLists.txt`:
```cmake
cmake_minimum_required(VERSION 3.16)
set(EXTRA_COMPONENT_DIRS
    ${CMAKE_CURRENT_LIST_DIR}/../../components/bvl_badge
    ${CMAKE_CURRENT_LIST_DIR}/../stubs/bvl_io)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(badge_test)
```
(Do NOT add `../../components` as a whole: it contains A's real `bvl_io` and would clash with the stub.)
`main/CMakeLists.txt`: `idf_component_register(SRCS "main.c" INCLUDE_DIRS "." REQUIRES bvl_badge bvl_io)`.
`main/main.c`: `app_main` calls `bvl_out_line("LOG,0,I,badge_test start")`, then `ESP_ERROR_CHECK(bvl_badge_start())`, then loops `vTaskDelay(pdMS_TO_TICKS(1000))` forever.
`sdkconfig.defaults`: `CONFIG_LOG_DEFAULT_LEVEL_WARN=y` and `CONFIG_ESP_CONSOLE_UART_BAUDRATE=921600`.
`.gitignore` (inside `badge_test/`): `build/`, `managed_components/`, `sdkconfig`, `sdkconfig.old`. (Commit `dependencies.lock` so the rc522 version stays pinned.)

### Steps
1. Create the stub component and the project files above.
2. In an ESP-IDF PowerShell (Windows): `cd firmware\tools\badge_test`, `idf.py set-target esp32` (use the chip of the spare board, from D0.1), `idf.py build`. Expected last line: `Project build complete.`
3. If the build fails on the rc522 API, open `managed_components\abobija__rc522\README.md` (version in `idf_component.yml`) and fix `firmware/components/bvl_badge/src/bvl_badge.c` (that file is D1.2's; fixing it here is allowed).
4. If `idf.py` is not installed where you run: finish the files, state "build not run" in the PR, and mark the build as a HUMAN step for D.

### Acceptance criteria (all must pass)
- [ ] The files above exist; `grep -n "bvl_badge" firmware/tools/badge_test/main/main.c` shows the `bvl_badge_start()` call.
- [ ] `idf.py build` in `firmware/tools/badge_test` ends with `Project build complete.` (or the PR says "build not run: HUMAN" and D confirms it before merge).
- [ ] `git status` shows no `build/`, `managed_components/` or `sdkconfig` files staged.

### How to test without hardware
Build only. Behaviour is checked in D1.1 (HUMAN).

### HUMAN steps (if any)
Running `idf.py build` if the agent has no ESP-IDF. Expected: `Project build complete.`

### Out of scope
Flashing and wiring (D1.1), the radiowatch test app (D4.1b).

### Gotchas
- The stub `bvl_io` exists only for this tool project; A's real `bvl_io` is never copied or edited.
- `EXTRA_COMPONENT_DIRS` paths are relative to the project's `CMakeLists.txt`.
- If the chip is not classic ESP32, the Kconfig pin defaults may be invalid: D1.1 sets them in `idf.py menuconfig` (`BVL badge reader (RC522)`).

### If blocked
No ESP-IDF on the machine: ask A for their install, or do D0.1 first.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D1.4`, branch `<issue#>-D1.4-badge-test-app`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "badge_test app + shared stub bvl_io", "check the build log and that nothing generated is committed".

---

## D1.1 · HUMAN: wire RC522, flash `badge_test`, tap cards
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** S · **Milestone:** C1 · **Hardware:** yes
**Depends on:** D1.4 · **Blocks:** D1.5
**Covers (old IDs):** D1.1
**Read first:** role D §D-1 (D1.1); card D1.2 (Kconfig pins)

### Goal
The RC522 is wired to the spare ESP32 and each demo card prints a `BADGE,0,<ts_us>,<UID>` line exactly once per tap.

### Files
- Create: none
- Modify: `docs/hardware.md` (A creates it in A0.2): add section "RC522 wiring" with the pin table below (and the S3/C3/C6 pins if you used another chip). If the file does not exist, put the table in the PR description instead.
- Do NOT touch: firmware sources (if a code fix is needed, open an issue against D1.2)

### Interface (exact)
Wiring, classic ESP32 (Kconfig defaults of D1.2). **Power the RC522 from 3V3, never 5 V.** Leave IRQ unconnected.

| RC522 pin | ESP32 pin | Kconfig symbol |
|---|---|---|
| SDA (SS) | GPIO5 | `BVL_BADGE_PIN_SS` |
| SCK | GPIO18 | `BVL_BADGE_PIN_SCK` |
| MOSI | GPIO23 | `BVL_BADGE_PIN_MOSI` |
| MISO | GPIO19 | `BVL_BADGE_PIN_MISO` |
| RST | GPIO22 | `BVL_BADGE_PIN_RST` |
| 3.3V | 3V3 | none |
| GND | GND | none |

Other chips (S3/C3/C6): pick free GPIOs that are not strapping, USB or flash pins (check the board's pinout), set them with `idf.py menuconfig` → `BVL badge reader (RC522)`, and write the choice in `docs/hardware.md`. Example for ESP32-S3: SS=10, SCK=12, MOSI=11, MISO=13, RST=14 (verify on your board).

### Steps
1. HUMAN: with the board unplugged, connect the 7 wires from the table (female-female jumpers).
2. HUMAN: in ESP-IDF PowerShell: `cd firmware\tools\badge_test`, `idf.py set-target <chip>`, (other chip only: `idf.py menuconfig` and set pins), `idf.py -p COM5 flash monitor` (replace COM5; exit with `Ctrl+]`).
3. HUMAN: tap the card labelled **Ana**; then **Bogdan**; then **Unknown**; then hold Ana's card on the reader for 5 s; then tap Ana's card twice within 1 s.
4. HUMAN: write the three UIDs in the group chat (demo cards only; the repo is public so do not commit other people's cards).
5. HUMAN: add the wiring table to `docs/hardware.md` (per docs/WORKFLOW.md: worktree `../wt/D1.1`, branch `<issue#>-D1.1-rc522-wiring`).

### Acceptance criteria (all must pass)
- [ ] Console shows `LOG,0,I,badge_test start` after reset.
- [ ] Each of the 3 cards prints exactly one line of the form `BADGE,0,<number>,<HEX>` where `<HEX>` is 8, 14 or 20 uppercase hex chars with no separators, e.g. `BADGE,0,5123456,04A1B2C3`.
- [ ] Holding one card for 5 s prints one line (not several); tapping the same card twice within 1 s prints one line.
- [ ] Three UIDs posted in chat.

### How to test without hardware
Not applicable (HUMAN card).

### HUMAN steps (if any)
All steps above. Expected observation: one `BADGE` line per tap.

### Out of scope
Putting UIDs into `config/badges.yaml` (D1.5), integrating into A's firmware (A1.9).

### Gotchas
- RC522 not detected / no lines: re-check 3.3 V and GND, swap MISO/MOSI if reversed, set `BVL_BADGE_SPI_CLOCK_HZ` to `1000000`, try another module.
- Shared GPIOs: on some boards GPIO5/18/19/23 are fine; on boards with an SD slot or PSRAM they may not be.
- Do not tap two cards at once: the reader may read neither.

### If blocked
RC522 not working after the checks above: use the dashboard dev-panel "badge" button (B2.9, injects `badge.swipe`) and say on stage that the reader is simulated (role D "When you are blocked").

### Definition of done
Chat message with the UIDs and a photo or paste of the serial output. PR only if `docs/hardware.md` was edited; then follow docs/WORKFLOW.md: worktree `../wt/D1.1`, branch `<issue#>-D1.1-rc522-wiring`, local checks green, PR with `Closes #<issue#>`, squash merge.

---

## D3.1 · USB monitor module `agent/modules/usb_monitor.py`
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** M · **Milestone:** C1 · **Hardware:** partly (Windows laptop to verify)
**Depends on:** C1.11 (AgentModule loader; or develop against the interface below with a fake `emit`), D5.1 (same hashing algorithm, own copy) · **Blocks:** D3.2 (event shape), D3.4
**Covers (old IDs):** D3.1
**Read first:** contract §11.2 (`usb.inserted`, `usb.removed`), §15 (`.env`), §18 item 11; role C §C-1.3 (module interface); role D §D3.1

### Goal
The desk agent on DESK-01 reports every new removable drive as `usb.inserted` (with a hashed volume serial) and every vanished one as `usb.removed`, without crashing when run on Linux.

### Files
- Create: `agent/modules/usb_monitor.py`, `agent/tests/test_usb_monitor.py`
- Modify: none (the agent's `agent/agent.yaml` already lists `modules: [usb_monitor]`, C owns it)
- Do NOT touch: `agent/desk_agent.py`, `agent/modules/__init__.py` or any other agent file (C owns them)

### Interface (exact)
C's module contract (C1.11): `MODULE = <ClassName>`; the agent calls `MODULE(host, cfg, emit)`, then `tick()` every 1.0 s (must return within 100 ms; exceptions are caught by the agent), and `commands()` once for extra capabilities. `emit(event)` takes an event dict **without** `id`/`ts`.
```python
# agent/modules/usb_monitor.py
import hashlib, os, sys
from pathlib import Path
from typing import Callable
REPO_ROOT = Path(__file__).resolve().parents[2]      # monkeypatched by tests

def get_salt() -> str
    # os.environ["BVL_SALT"]; else parse REPO_ROOT/".env" (KEY=VALUE lines, # comments); else raise RuntimeError("BVL_SALT not set")
def hash_serial(serial) -> str
    # serial: int | str | None. int -> f"{serial:08X}"; str -> strip, remove "-" and " ", uppercase; None/"" -> "UNKNOWN"
    # return sha256((get_salt() + normalised).encode("utf-8")).hexdigest()[:8]     (same algorithm as bvl.privacy.hash_id)
def list_removable_drives() -> dict[str, str]
    # psutil.disk_partitions(all=False); keep partitions whose .opts contains "removable" (case-insensitive);
    # returns {drive: mountpoint}, drive = mountpoint[:2] e.g. "E:" (Windows). Imports psutil inside the function.
def get_volume_info(drive: str) -> tuple[str, int | None]
    # Windows: ctypes.windll.kernel32.GetVolumeInformationW(drive + "\\", label_buf, 261, byref(serial), None, None, fs_buf, 261)
    #          returns (label, serial.value). Any failure or non-Windows -> ("", None). Touch ctypes.windll ONLY inside this function.

class UsbMonitor:
    name = "usb_monitor"
    def __init__(self, host: str, cfg: dict, emit: Callable[[dict], None]) -> None
        # calls get_salt() (raises if missing); self._known = baseline of list_removable_drives() keys (NOT reported)
    def tick(self) -> None
    def commands(self) -> dict      # returns {} in this card (D3.4 adds usb_block / usb_unblock)
MODULE = UsbMonitor
```
Events emitted (contract §11.2, exact):
```python
{"type": "usb.inserted", "layer": "digital", "severity": "info", "source": f"agent:{host}", "host": host,
 "title": f"USB drive {drive} inserted on {host}",
 "data": {"drive": "E:", "kind": "storage", "volume_label": "DEMO_STICK", "volume_serial_hash": "d2b7d9cb"}}
{"type": "usb.removed", "layer": "digital", "severity": "info", "source": f"agent:{host}", "host": host,
 "title": f"USB drive {drive} removed from {host}", "data": {"drive": "E:"}}
```
`volume_serial_hash` is hashed with the salt; the raw serial is never emitted, logged or stored.

### Steps
1. Write the module as specified. In `tick()`: `current = list_removable_drives()`; for each drive in `current` not in `self._known` → read `get_volume_info(drive)` once → emit `usb.inserted`; for each drive in `self._known` not in `current` → emit `usb.removed`; then `self._known = set(current)`. Never read volume info for drives already known (it can block).
2. Wrap nothing in try/except except `get_volume_info` (return `("", None)` on error); the agent already catches `tick()` exceptions.
3. Write `agent/tests/test_usb_monitor.py` (works on Linux; use `monkeypatch.setenv("BVL_SALT","testsalt")`, `monkeypatch.setattr(usb_monitor, "list_removable_drives", fake)` and `monkeypatch.setattr(usb_monitor, "get_volume_info", fake)`; import with `sys.path.insert(0, <repo>/agent)` then `from modules import usb_monitor`, or use `importlib` on the file path).
4. Tests: (a) `hash_serial(0x1A2B3C4D) == "d2b7d9cb"` and `hash_serial("1a2b-3c4d") == "d2b7d9cb"`; `hash_serial(None) == hash_serial("UNKNOWN")`. (b) Baseline: fake returns `{"E:": "E:\\"}` at construction → first `tick()` with the same drives emits nothing. (c) Fake returns `{}` then `{"F:": "F:\\"}` → one `usb.inserted` with `data == {"drive":"F:","kind":"storage","volume_label":"DEMO","volume_serial_hash":hash_serial(0x1A2B3C4D)}` and `host == "DESK-01"`; second identical tick emits nothing. (d) Drive disappears → one `usb.removed` with `data == {"drive":"F:"}`. (e) Missing salt (`monkeypatch.delenv`, `monkeypatch.setattr(usb_monitor, "REPO_ROOT", tmp_path)`) → constructor raises `RuntimeError`. (f) `UsbMonitor("DESK-01", {}, lambda e: None).commands() == {}`. (g) No emitted event contains the substring `"1A2B3C4D"`.
5. HUMAN verification on DESK-01 (below).

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_usb_monitor.py -q` → all pass on Linux (tests a-g).
- [ ] `python -c "import sys; sys.path.insert(0,'agent'); from modules.usb_monitor import MODULE; print(MODULE.name)"` prints `usb_monitor` on Linux without `BVL_SALT`.
- [ ] `pytest` (whole repo) still passes.
- [ ] HUMAN: on DESK-01, own stick plugged in: `usb.inserted` appears in the dashboard timeline (or in the agent's console) with `drive` equal to the real letter and a non-empty 8-hex `volume_serial_hash`; unplugging gives `usb.removed`.

### How to test without hardware
The fakes in step 3. Before C1.11 exists: construct `UsbMonitor` yourself in the test and collect events with `events = []; UsbMonitor("DESK-01", {}, events.append)`. Dashboard side (sim): `py tools\inject.py usb.inserted --host DESK-01 --data "{\"drive\":\"E:\",\"kind\":\"storage\",\"volume_label\":\"KINGSTON\",\"volume_serial_hash\":\"x\"}"`.

### HUMAN steps (if any)
On DESK-01 (Windows, **our own laptop, our own stick**, contract §18.11):
1. Run `py -c "import psutil; print(psutil.disk_partitions(all=False))"` with the stick plugged in. Expected: one entry whose `opts` contains `removable` (e.g. `opts='rw,removable'`). If a stick shows as fixed, tell D (the module then needs a fallback: compare `fstype`/drive type via `GetDriveTypeW`).
2. Start the agent elevated (C's command) with `modules: [usb_monitor]`, `BVL_SALT` set in `.env`; plug the stick; watch for `usb.inserted`.

### Out of scope
Blocking USB storage (D3.4), the rule (D3.2), editing the agent loader (C1.11).

### Gotchas
- Salt must match the backend's `.env` (same repo `.env`); a different salt only changes the hash, it does not break anything.
- `ctypes.windll` does not exist on Linux: use it only inside `get_volume_info` (R3).
- `tick()` must finish within 100 ms: never call `get_volume_info` for already-known drives and never run a subprocess.
- `psutil.disk_partitions(all=False)` can skip empty card-reader slots: that is fine.

### If blocked
Module loader (C1.11) not ready: finish and test against fakes, and say so in the PR. USB module not working on stage: demo scenario 4 with `tools/inject.py usb.inserted` in sim mode and say so (role D "When you are blocked").

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D3.1`, branch `<issue#>-D3.1-usb-monitor`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "usb_monitor agent module + tests", "check event fields against contract 11.2 and the hash vectors".

---

## D6.1 · CSF: verify ids against the official Core, write `csf.py` data
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** none · **Blocks:** D6.2
**Covers (old IDs):** D6.1
**Read first:** contract §24 (all three subsections); role D §D-6

### Goal
Every CSF 2.0 id the product tags with is checked against the official NIST CSF 2.0 Core, and the verified ids with their **official titles** exist as Python data in `backend/bvl/csf.py`. Nothing is taken from memory.

### Files
- Create: `backend/bvl/csf.py` (data constants only in this card), `docs/csf-verification.md`
- Modify: contract `docs/00-SHARED-CONTRACT.md` §24.2 **only if an id is wrong** (D owns §24; do it in a separate small PR and tell the team in the group chat)
- Do NOT touch: any rule file

### Interface (exact)
```python
# backend/bvl/csf.py  (this card: data only; D6.2 adds the functions below the data)
FUNCTIONS: dict[str, str]        # {"GV": "Govern", "ID": "Identify", "PR": "Protect", "DE": "Detect", "RS": "Respond", "RC": "Recover"}
CATEGORIES: dict[str, str]       # category id -> official category name, e.g. "PR.IR": "<official name>"
SUBCATEGORIES: dict[str, str]    # subcategory id -> official outcome text, e.g. "DE.CM-02": "<official text>"
```
Only ids that were verified go into `CATEGORIES` / `SUBCATEGORIES`. Titles are copied **verbatim** from the official source.

Ids to verify (everything the contract uses):
- Subcategories: `PR.AA-03`, `PR.AA-06`, `PR.DS-02`, `PR.PS-04`, `DE.CM-01`, `DE.CM-02`, `DE.CM-03`, `DE.CM-09`, `DE.AE-02`, `DE.AE-03`, `DE.AE-08`, `RS.MI-01`, `RS.AN-03`.
- Categories (used by the contract as bare category ids): `GV.OC`, `ID.AM`, `ID.IM`, `PR.AA`, `PR.DS`, `PR.PS`, `PR.IR`, `DE.CM`, `DE.AE`, `RS.MI`, `RS.AN`, `RS.CO`, `RC.RP`.

### Steps
1. Get the official source (pick the first that works): (a) NIST CSF 2.0 Core in the NIST **CPRT** catalogue (`https://csrc.nist.gov/projects/cprt`, framework "CSF 2.0", export JSON/XLSX), (b) "CSF 2.0 Core" / "CSF 2.0 Reference Tool" on `https://www.nist.gov/cyberframework`, (c) the PDF of NIST CSWP 29 (February 2024), appendix A. Save the file locally (do not commit it).
2. For each id in the list above, find it in the source and copy its title. Write one row per id in `docs/csf-verification.md`: `| id | official title (verbatim) | source + page/URL | status |` with status `ok` or `fixed: <what was wrong in the contract>` or `NOT FOUND`. Put today's date and the source name at the top.
3. Ids NOT FOUND or wrong: do **not** put them in `csf.py`. Find the right id (e.g. a different subcategory number), list the correction in `docs/csf-verification.md`, and fix contract §24.2 in a separate PR (also fix any rule card text that used the wrong id: tell the owners in the group chat).
4. Write `backend/bvl/csf.py` with the three dicts. Hints from memory (VERIFY, do not copy blindly): `PR.AA-06` "Physical access to assets is managed, monitored, and enforced commensurate with risk"; `DE.CM-02` "The physical environment is monitored to find potentially adverse events"; `DE.CM-01` "Networks and network services are monitored to find potentially adverse events"; `DE.CM-03` "Personnel activity and technology usage are monitored to find potentially adverse events"; `DE.CM-09` "Computing hardware and software, runtime environments, and their data are monitored to find potentially adverse events"; `DE.AE-03` "Information is correlated from multiple sources"; `RS.MI-01` "Incidents are contained".
5. Add a plain module docstring at the top: source name, date verified, "titles are verbatim from NIST CSF 2.0".

### Acceptance criteria (all must pass)
- [ ] `docs/csf-verification.md` has one row for each of the 13 subcategory ids and 13 category ids listed above, each with a source reference.
- [ ] `python -c "import sys; sys.path.insert(0,'backend'); from bvl.csf import FUNCTIONS, CATEGORIES, SUBCATEGORIES; print(len(FUNCTIONS), len(CATEGORIES), len(SUBCATEGORIES))"` prints `6 13 13` (smaller numbers only if an id could not be verified; `docs/csf-verification.md` must then say which and why).
- [ ] Every key in `SUBCATEGORIES` matches regex `^(GV|ID|PR|DE|RS|RC)\.[A-Z]{2}-\d{2}$`, every key in `CATEGORIES` matches `^(GV|ID|PR|DE|RS|RC)\.[A-Z]{2}$`.
- [ ] The group chat was told the result (all ok, or the list of corrections).

### How to test without hardware
Pure documentation + data. (The regex check can be a throwaway command; the permanent tests are in D6.2.)

### HUMAN steps (if any)
none (reading the official site is the agent's task; if the agent cannot reach nist.gov, a human downloads the Core file and puts its path in the issue).

### Out of scope
`check()` and helpers (D6.2), the coverage document (D6.4), tagging rules (D6.3).

### Gotchas
- Ids from the CSF 1.1 era (`PR.AC-...`, `DE.CM-7`) are **not** valid in 2.0; the 2.0 ids have a two-digit suffix.
- The contract uses some bare category ids (`PR.IR`, `RS.CO`, `RC.RP`); these must be in `CATEGORIES`, and D6.2's `check()` accepts both levels.
- Never paraphrase titles: judges will compare them with the NIST site.

### If blocked
No internet: ask a teammate to download the CSF 2.0 Core spreadsheet and drop it in the repo's scratch folder (not committed); mark unverified ids as `UNVERIFIED` in `docs/csf-verification.md` and keep them OUT of `csf.py` (so `check()` rejects them) until verified.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D6.1`, branch `<issue#>-D6.1-csf-verify`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "verified CSF 2.0 ids + official titles in csf.py", "look at docs/csf-verification.md for any id that changed".

---

## D6.2 · `csf.py`: `check()`, helpers, `as_dict()`, `/api/csf` shape
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** no
**Depends on:** D6.1 · **Blocks:** D2.2, D3.2, D4.2b, D6.3, D6.5 (and B1.2 `validate_event`, B2.8 CSF strip)
**Covers (old IDs):** D6.2
**Read first:** contract §13.2 (`ctx.alert` csf rule), §24; card D6.1

### Goal
`bvl.csf` can validate tag lists (`check`), look up titles, and serialise itself for `GET /api/csf`, so B's `validate_event` and the dashboard CSF strip have one source of truth.

### Files
- Create: `backend/tests/test_csf.py`
- Modify: `backend/bvl/csf.py` (add functions under the data from D6.1)
- Do NOT touch: `backend/app.py` / `backend/bvl/core/api.py` (B mounts the route, see below)

### Interface (exact)
```python
def check(ids) -> None
    # ids: iterable of str (a bare str is treated as [str]). Every id must be a key of SUBCATEGORIES or CATEGORIES.
    # Unknown ids -> raise ValueError("unknown CSF id(s): ['X.Y-99', ...]") listing ALL unknown ids (sorted).
    # Empty iterable -> raises ValueError("csf list is empty")  (every alert must carry at least one id)
def function_of(csf_id: str) -> str
    # "DE.CM-02" -> "DE"; ValueError if the prefix is not in FUNCTIONS
def title_of(csf_id: str) -> str
    # official title from SUBCATEGORIES or CATEGORIES; KeyError if unknown
def as_dict() -> dict
    # {"functions": FUNCTIONS, "categories": CATEGORIES, "subcategories": SUBCATEGORIES}   (plain copies, JSON-serialisable)
```
**`GET /api/csf` (agreed shape, B mounts it):** response body = `as_dict()`, i.e.
```json
{"functions": {"GV": "Govern", "...": "..."}, "categories": {"PR.IR": "<official name>"}, "subcategories": {"DE.CM-02": "<official text>"}}
```
B's route: `@router.get("/api/csf") def csf(): return bvl.csf.as_dict()` (no auth needed, read-only). B2.8 (hover titles) and B1.2 (`validate_event`) call `bvl.csf.check` / read this JSON.

### Steps
1. Add the four functions to `backend/bvl/csf.py`.
2. Write `backend/tests/test_csf.py`: `check(["DE.CM-02","PR.AA-06"])` returns `None`; `check(["PR.IR"])` (category) returns `None`; `check(["DE.CM-02","XX.YY-99","DE.CM-77"])` raises `ValueError` whose message contains both `XX.YY-99` and `DE.CM-77`; `check([])` raises `ValueError`; `check("DE.CM-02")` works; `function_of("DE.CM-02") == "DE"`; `function_of("ZZ.AA-01")` raises `ValueError`; `title_of("DE.CM-02")` equals `SUBCATEGORIES["DE.CM-02"]`; `json.dumps(as_dict())` works and `set(as_dict()["functions"]) == {"GV","ID","PR","DE","RS","RC"}`; **contract coverage test**: parse `docs/00-SHARED-CONTRACT.md` for every backticked token matching `` `((?:GV|ID|PR|DE|RS|RC)\.[A-Z]{2}(?:-\d{2})?)` `` inside the section starting at `## 24.` and assert `check([token])` passes for each (path from `Path(__file__).resolve().parents[2] / "docs" / "00-SHARED-CONTRACT.md"`).
3. Send B a one-line note (PR description or group chat): "mount `GET /api/csf` returning `bvl.csf.as_dict()`".

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_csf.py -q` → all pass (includes the contract coverage test).
- [ ] `python -c "import sys; sys.path.insert(0,'backend'); import bvl.csf as c; c.check(['DE.CM-02'])"` exits 0; with `['NOPE']` exits non-zero with `ValueError`.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Pure Python.

### HUMAN steps (if any)
none

### Out of scope
Mounting the route (B), tagging rules (D6.3), coverage data (D6.5).

### Gotchas
- `FakeCtx.alert` (D2.1) calls `check` when `bvl.csf` is importable: keep `check` free of side effects and fast.
- The contract coverage test will fail if §24.2 contains an unverified id: that is intended; fix the contract (D6.1 step 3).
- Keep the module free of imports from `bvl.core` (circular imports).

### If blocked
D6.1 unfinished: write the functions against the dicts as they are and extend the tests later; do not invent ids.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D6.2`, branch `<issue#>-D6.2-csf-check`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "csf.check + helpers + /api/csf shape", "check error messages and the contract coverage test".

---

## D2.2 · Badge hook `handle_badge_record`, `config/badges.yaml` loader, `alert.badge_denied`
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** D2.1, D5.1, D6.2 · **Blocks:** D1.5, D2.3, D2.4, D3.3
**Covers (old IDs):** D-2 hook part (R1) and the `config/badges.yaml` skeleton + loader (no role-file ID)
**Read first:** contract §10.2 (`BADGE`), §11.2 (`badge.swipe`, alerts), §13.2, §24.2; role D §D-1 (`badges.yaml`), §D-2; resolutions R1, R5

### Goal
A `BADGE` record from A's parser becomes a `badge.swipe` event (UID hashed, holder looked up), and an unknown or unauthorized swipe produces `alert.badge_denied`.

### Files
- Create: `config/badges.yaml`, `backend/tests/test_badge_hook.py`
- Modify: `backend/bvl/rules/badge_vs_body.py` (fill `handle_badge_record`, add loader, add `on_event` for `badge.swipe`)
- Do NOT touch: `backend/bvl/ingest/` (A calls the hook), `backend/bvl/rules/__init__.py`

### Interface (exact)
`config/badges.yaml` (create exactly; these are **demo** cards, repo is public, R4; D1.5 replaces the UIDs):
```yaml
badges:
  - uid: "04A1B2C3"        # TODO(D1.5 HUMAN): replace with the real UID printed by badge_test
    holder: "Ana"
    authorized: true
    zones: [door, desk]
  - uid: "93F00A11"        # TODO(D1.5 HUMAN)
    holder: "Bogdan"
    authorized: true
    zones: [door, desk, rack]
# any UID not listed = unknown -> alert.badge_denied
```
In `backend/bvl/rules/badge_vs_body.py` add:
```python
BADGES_PATH = REPO_ROOT / "config" / "badges.yaml"      # tests monkeypatch this; REPO_ROOT = Path(__file__).resolve().parents[3]
CSF_TAGS = {                                             # contract §24.2, exact
    "alert.tailgate":     ["PR.AA-06", "DE.CM-02", "DE.AE-03"],
    "alert.ghost":        ["PR.AA-06", "DE.CM-02", "DE.AE-03"],
    "alert.after_hours":  ["PR.AA-06", "DE.CM-02", "DE.AE-03"],
    "alert.badge_denied": ["PR.AA-06", "DE.CM-02"],
    "alert.linger":       ["DE.CM-02", "DE.CM-03"],
}
def load_badges(path=None) -> dict[str, dict]
    # {normalised UID (privacy.normalise_uid): {"holder": str, "authorized": bool, "zones": list[str]}}; missing file -> {}
def lookup_badge(uid: str) -> dict | None            # entry for normalise_uid(uid), or None (reads BADGES_PATH each call)
def handle_badge_record(rec, emit) -> None           # R1 hook
```
`rec` is A's `BadgeRecord` (A2.1) or any object/dict with the fields `node` (int), `ts_us` (int), `uid` (str, uppercase hex; accept the alias `uid_hex`). Read fields with a helper `_field(rec, *names)` that tries `getattr`, then `rec[name]`.

`handle_badge_record` emits (via `emit`, no `id`/`ts`):
```python
{"type": "badge.swipe", "layer": "physical", "severity": "info", "source": "badge", "zone": "door",
 "title": f"Badge swipe: {holder}",
 "data": {"uid_hash": hash_id(uid), "holder": holder, "authorized": authorized, "known": known}}
```
- UID in `badges.yaml`: `holder` = its holder, `authorized` = its `authorized` flag, `known` = `True`.
- UID not listed: `holder = "unknown"`, `authorized = False`, `known = False`.
- The raw UID is never emitted.

`BadgeVsBodyRule.on_event` for `badge.swipe` with `data.authorized == False` (cooldown key `f"badge_denied:{uid_hash}"`, 10 s) → 
```python
ctx.alert("alert.badge_denied", severity="medium", zone="door",
          title="Badge denied" ,                      # f"Badge denied: {holder}"
          explanation=<template below>, response="alert only", csf=CSF_TAGS["alert.badge_denied"],
          data={"uid_hash": uid_hash, "holder": holder, "known": known}, related=[ev["id"]])
```
Explanation templates: unknown card: `"An unknown badge (id {uid_hash}) was presented at the door."`; known but not authorized: `"The badge of {holder} is not authorized."`

(Role file says the hook itself emits the alert; this card moves the alert into the rule so that `related` can point to the stored swipe event id. The hook emits only `badge.swipe`.)

### Steps
1. Add the constants and functions to `badge_vs_body.py` (import `normalise_uid`, `hash_id` from `bvl.privacy`; `yaml.safe_load`).
2. Implement `BadgeVsBodyRule.on_event` for the `badge.swipe` case only (tailgate/ghost come in D2.3, linger/after-hours in D2.4); keep an `else: pass` for the other types.
3. Create `config/badges.yaml` exactly as above.
4. Write `backend/tests/test_badge_hook.py` (fixture `monkeypatch.setenv("BVL_SALT","testsalt")`; `monkeypatch.setattr(bvb, "BADGES_PATH", <tmp yaml copy of the file above>)`; collect events with `events = []; handle_badge_record(rec, events.append)`; `rec = types.SimpleNamespace(node=0, ts_us=1, uid="04A1B2C3")`):
   - Known authorized: one event, `type == "badge.swipe"`, `data == {"uid_hash": "29d6b821", "holder": "Ana", "authorized": True, "known": True}`.
   - Lowercase/colon input `uid="04:a1:b2:c3"` gives the same `uid_hash`.
   - Unknown UID `"0A1B2C3D"`: `data == {"uid_hash": "e0c9e1f8", "holder": "unknown", "authorized": False, "known": False}`.
   - `json.dumps(event)` of every emitted event contains neither `04A1B2C3` nor `0A1B2C3D`.
   - Known but `authorized: false` entry (write a third entry in the tmp yaml): `known True, authorized False`.
   - Rule test with `FakeCtx`/`FakeState` (D2.1): feed `badge.swipe` `{"uid_hash":"e0c9e1f8","holder":"unknown","authorized":False,"known":False}` at 0 s → exactly one alert `alert.badge_denied`, `severity == "medium"`, `data["csf"] == ["PR.AA-06","DE.CM-02"]`, `related == [ev["id"]]`, explanation `"An unknown badge (id e0c9e1f8) was presented at the door."`; feed it again at 5 s → no second alert (cooldown 10 s); at 11.5 s → second alert. Authorized swipe → no alert.
   - `load_badges` on a missing file returns `{}`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_badge_hook.py -q` → all pass.
- [ ] `python -c "import yaml;d=yaml.safe_load(open('config/badges.yaml'));print([b['holder'] for b in d['badges']])"` prints `['Ana', 'Bogdan']`.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Fake record objects as above. Through the live pipeline in sim mode: `py tools\inject.py badge.swipe --data "{\"holder\":\"unknown\",\"authorized\":false,\"known\":false,\"uid_hash\":\"x\"}"` shows `alert.badge_denied` on the dashboard.

### HUMAN steps (if any)
none

### Out of scope
Tailgate, ghost, ledger upkeep (D2.3), linger and after-hours (D2.4), real UIDs (D1.5).

### Gotchas
- The ledger and zone rules never run on the hook; the hook only turns a record into an event.
- `hash_id` normalises first (`04:a1:b2:c3` equals `04A1B2C3`): call it with the raw string.
- Do not cache `badges.yaml` forever: D1.5 edits it while the backend may be running; reading per swipe is fine (rare events).
- Swipes injected by `tools/inject.py` have no `known` field: in the rule use `data.get("known", True)`.

### If blocked
A's parser not merged: the tests use `SimpleNamespace`; field names to agree with A (A2.1 `BadgeRecord`): `node`, `ts_us`, `uid`. Write the mismatch into the PR and fix `_field` aliases, not A's code.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D2.2`, branch `<issue#>-D2.2-badge-hook`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "badge hook + loader + badge_denied", "check hash vectors and that no raw UID leaves the hook".

---

## D1.5 · HUMAN: collect real UIDs into `config/badges.yaml`
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** yes
**Depends on:** D1.1, D2.2 · **Blocks:** D3.3 (live demo scenarios 1, 2, 4)
**Covers (old IDs):** D1.5
**Read first:** role D §D-1 (`badges.yaml`); card D2.2

### Goal
`config/badges.yaml` holds the real UIDs of the team's demo cards (Ana, Bogdan), and the Unknown card is deliberately not in it.

### Files
- Create: `backend/tests/test_badges_yaml.py`
- Modify: `config/badges.yaml`
- Do NOT touch: the loader in `badge_vs_body.py`

### Interface (exact)
Same schema as D2.2. Rules the test enforces: every `uid` matches `^[0-9A-F]{8}$|^[0-9A-F]{14}$|^[0-9A-F]{20}$`; UIDs unique; each entry has `holder` (non-empty str), `authorized` (bool), `zones` (list, subset of `door, desk, workbench, rack`); holders `Ana` and `Bogdan` present; Ana's zones do **not** contain `rack` (needed for the linger demo).

### Steps
1. HUMAN: use the UIDs from D1.1 (Ana, Bogdan cards). If lost: flash `badge_test` again (D1.1 step 2) and tap.
2. Edit `config/badges.yaml`: replace the two TODO UIDs; remove the `TODO(D1.5 HUMAN)` comments; keep the Unknown card out.
3. Write and run `backend/tests/test_badges_yaml.py` implementing the rules above (reads the real `config/badges.yaml`).
4. HUMAN (when A's firmware is integrated, A1.9): swipe each card on node 0 and check the dashboard shows `badge.swipe` with holder `Ana` / `Bogdan` / `unknown`. If the integration is not ready yet, do this at C3.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_badges_yaml.py -q` → pass.
- [ ] `grep -n "TODO(D1.5" config/badges.yaml` returns nothing.
- [ ] HUMAN: the Unknown card produces `alert.badge_denied` in sim or live mode.

### How to test without hardware
The pytest above; for the hook use `pytest backend/tests/test_badge_hook.py`.

### HUMAN steps (if any)
Steps 1 and 4. Expected observation: `BADGE,0,...,<UID>` line per card; dashboard shows holder names.

### Out of scope
Changing the schema, adding people, committing a third real card.

### Gotchas
- Real card UIDs of the demo cards are acceptable in the public repo (R4: demo badges only); never commit anyone's real employee badge.
- UIDs are uppercase hex with no separators (contract §10.2).

### If blocked
No reader working: keep the placeholder UIDs; the dev panel injects `badge.swipe` events directly, so the rules still work.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D1.5`, branch `<issue#>-D1.5-badges-yaml`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "real demo UIDs in badges.yaml + validity test", "check no TODO left and Ana has no rack access".

---

## D2.3 · Badge-vs-Body rule: tailgate + ghost + ledger upkeep
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** L · **Milestone:** C2 · **Hardware:** no
**Depends on:** D2.2 · **Blocks:** D2.4, D3.2, D3.3
**Covers (old IDs):** D-2 (tailgate, ghost, ledger)
**Read first:** contract §11.2 (`door.cross`), §13, §15 (`badge_vs_body`), §24.2; role D §D-2; resolution R5

### Goal
Scenario 2 (tailgate) and the first half of scenario 4 (ghost) work: `alert.tailgate` and `alert.ghost` fire exactly once per situation, and the `BadgeLedger` always knows who is inside.

### Files
- Create: `backend/tests/test_rules_badge.py`
- Modify: `backend/bvl/rules/badge_vs_body.py` (`BadgeVsBodyRule.on_event`, door/zone handling)
- Modify: `backend/bvl/rules/__init__.py`: add **only** the line `("badge_vs_body", "BadgeVsBodyRule"),` to the rule table (contract §13.1); nothing else in that file (B resolves conflicts)
- Do NOT touch: `config/rules.yaml` (keys are listed in contract §15; defaults live in code, see below)

### Interface (exact)
Config `ctx.config("badge_vs_body")`, read with `.get(key, default)`: `badge_window_s` = 10, `tailgate_window_s` = 8, `order_grace_s` = 2.0, `cooldown_s` = 15, `linger_s` = 45 and `after_hours` = false (D2.4) (contract §15 key set). All times use event `ts` (contract §16).

Rule state (instance attributes, set in `__init__`): `self._swipe: dict | None` = `{"ts", "holder", "id", "used": bool, "first_cross_id": str | None}` for the last **authorized** swipe; `self._zone_pending: dict | None` = `{"id", "ts"}` (a zone-ghost candidate waiting for its door event); `self._zone_ghost_ts: float | None` (time of the last ghost raised via zone).

**Event order is not guaranteed** (contract §11.2): a person's `zone.enter` can arrive **before** their `door.cross in`. The rule must give the same result for both orders: the zone path waits `order_grace_s` for the door event, and one entry is added to the ledger once.

Rule behaviour:
1. `badge.swipe` with `data.authorized == True`: set `self._swipe = {ts, holder, id, used=False, first_cross_id=None}`. (Unauthorized swipes: handled by D2.2; they create no swipe credit.)
2. `door.cross` with `data.direction == "out"`: `ledger.remove_one()`.
3. `door.cross` with `direction == "in"` at time `t = ev["ts"]`; first, if `self._zone_pending` is set, clear it (this crossing belongs to that zone event; the door path below decides). `swipe = self._swipe if self._swipe and t - self._swipe["ts"] <= badge_window_s else None`:
   - **no swipe, but a ghost via zone fired for this entry** (`self._zone_ghost_ts` is not None and `t - self._zone_ghost_ts <= badge_window_s`): same person, already counted → clear `self._zone_ghost_ts`, no `ledger.add`, no alert.
   - **no swipe** → ghost: `ledger.add("unknown")`; `ctx.cooldown("ghost", cooldown_s)` then `alert.ghost`.
   - **swipe, not used** → first entry: `swipe["used"]=True`, `swipe["first_cross_id"]=ev["id"]`, `ledger.add(holder)`; if `ev["data"].get("long_crossing")` is true → `tailgate` (one door crossing detected as two people), `ledger.add("unknown")` as well.
   - **swipe, already used** → second entry: `ledger.add("unknown")`; if `t - swipe["ts"] <= tailgate_window_s` → `tailgate`. (Between 8 and 10 s no alert: known gap, say so in the pitch if asked.)
4. `zone.enter` while `st.occupancy == 0` and the ledger is empty and no authorized swipe within `badge_window_s` and no `door.cross` `in` within `badge_window_s` (`ctx.recent("door.cross", badge_window_s, data__direction="in")` is empty) → **do not alert yet**: `self._zone_pending = {"id": ev["id"], "ts": t}` (keep the first one).
   `on_tick(now, st, ctx)`: if `self._zone_pending` and `now - pending["ts"] >= order_grace_s` → ghost via zone (body appeared without passing the door sensor): `ledger.add("unknown")`, `alert.ghost` (`related = [pending id]`, `data.via = "zone"`), `self._zone_ghost_ts = pending["ts"]`, clear `self._zone_pending`. (D2.4 adds the linger logic to the same `on_tick`.)
5. Ledger: `ledger = st.extras.setdefault("badge_ledger", BadgeLedger())` at the top of every `on_event` (R5).

Alerts (all via `ctx.alert`, `layer` is inferred by B, `zone="door"`, cooldown via `ctx.cooldown(key, cooldown_s)` checked **before** alerting):

| Alert | key | severity | explanation (exact) | response | related | csf |
|---|---|---|---|---|---|---|
| `alert.tailgate` | `"tailgate"` | high | `f"One badge ({holder}) opened the door but two people entered."` | `"alert only"` | `[swipe id, first_cross_id (if any), this crossing id]` | `CSF_TAGS["alert.tailgate"]` |
| `alert.ghost` | `"ghost"` | high | `"Someone entered without badging in."` | `"alert only"` | `[this event id]` | `CSF_TAGS["alert.ghost"]` |

`data` for tailgate: `{"holder": holder, "people": 2}`; for ghost: `{"via": "door" | "zone"}`. Title: `"Tailgating at the door"` / `"Entry without badge"`. Use `csf=CSF_TAGS[...]` (a constant), never an inline list (D6.3 relies on that).

### Steps
1. Implement the on_event logic above in `BadgeVsBodyRule` (D2.2 left the `badge.swipe` branch for denied badges: keep it and add the swipe-credit bookkeeping in the same branch).
2. Write `backend/tests/test_rules_badge.py` using `FakeState`, `FakeCtx(cfg={"badge_vs_body": {"badge_window_s": 10, "tailgate_window_s": 8, "cooldown_s": 15}})` and `rule = BadgeVsBodyRule()`. Each test below is `ctx.feed(rule, st, type, at=<seconds>, zone=..., data=...)` with `st = FakeState()`; get the ledger with `st.extras["badge_ledger"]` after the first feed:
   - **normal**: swipe at 0 `{"holder":"Ana","authorized":True,"uid_hash":"29d6b821","known":True}`; door.cross at 2 `{"direction":"in"}`; (set `st.occupancy = 1`); zone.enter at 5 `zone="desk"` → no alerts at all; `ledger.inside() == ["Ana"]`.
   - **tailgate (two crossings)**: swipe at 0; door.cross in at 2; door.cross in at 4 → exactly one alert `alert.tailgate`, `severity == "high"`, `related == [swipe id, cross1 id, cross2 id]` (order exact), explanation `"One badge (Ana) opened the door but two people entered."`, csf `["PR.AA-06","DE.CM-02","DE.AE-03"]`; no ghost; `ledger.inside() == ["Ana","unknown"]`. A third crossing at 5 → no second alert (cooldown) but `ledger.inside()` grows by `"unknown"`.
   - **tailgate (long crossing)**: swipe at 0; one door.cross in at 2 with `{"direction":"in","long_crossing":True}` → one `alert.tailgate`; ledger `["Ana","unknown"]`.
   - **late second entry**: swipe at 0; cross in at 2; cross in at 9.5 → no alert; ledger `["Ana","unknown"]` (documents the 8-10 s gap).
   - **ghost (door)**: door.cross in at 0 with no swipe → exactly one `alert.ghost`, `severity == "high"`, explanation `"Someone entered without badging in."`, `related == [cross id]`; `ledger.has_unbadged_inside()` is True; door.cross out at 20 → `ledger.inside() == []`.
   - **ghost (stale swipe)**: swipe at 0; door.cross in at 11 → ghost (swipe older than 10 s).
   - **ghost (via zone)**: `st.occupancy = 0`, zone.enter desk at 0, no swipe, no crossing; tick at 1.9 → no alert; tick at 2.0 → one `alert.ghost` with `data["via"] == "zone"`; a door.cross in at 3 afterwards raises no second alert and `ledger.inside() == ["unknown"]` (counted once).
   - **order: zone before door, badged**: swipe at 0; zone.enter desk at 1.5 (`st.occupancy = 0`); door.cross in at 2; ticks to 5 → no alerts at all; `ledger.inside() == ["Ana"]`.
   - **order: zone before door, no badge**: zone.enter desk at 0; door.cross in at 0.8; ticks to 3 → exactly one `alert.ghost` with `data["via"] == "door"`; `ledger.inside() == ["unknown"]`.
   - **order: tailgate with zone first**: swipe at 0; zone.enter desk at 1; door.cross in at 2; door.cross in at 4 → exactly one `alert.tailgate`, no ghost (same result as the door-only order).
   - **unknown badge then entry**: unauthorized swipe at 0 (`authorized False`) → one `alert.badge_denied` (D2.2) then door.cross in at 2 → `alert.ghost` (no credit from a denied badge).
   - **cooldown**: ghost at 0, door.cross out at 5, ghost again at 10 → still one alert; ghost at 16 → second alert.
   - Every alert passes `bvl.csf.check` (FakeCtx.alert calls it).
3. Run `pytest backend/tests/test_rules_badge.py -q`; fix.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_rules_badge.py -q` → all scenarios above pass.
- [ ] `grep -n "csf=\[" backend/bvl/rules/badge_vs_body.py` finds nothing (constants only).
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
`FakeCtx` event sequences above. With the sim: `py tools\inject.py --scenario tailgate` (B1.9) should raise `alert.tailgate` once the rule is registered in B's `RULES`.

### HUMAN steps (if any)
none

### Out of scope
Linger and after-hours (D2.4), USB (D3.2).

### Gotchas
- The rule must never sleep or block (contract §13.4): everything is evaluated when the event arrives.
- Door crossings are inferred from CSI (A) and can be wrong; the rule trusts them and the pitch states the limit.
- `door.cross` events carry `data.direction` `"in"` or `"out"` only.
- Never assume `door.cross in` comes before `zone.enter` (contract §11.2): A's door state machine emits the crossing only after it has seen inside activity, so the zone event is often first.

### If blocked
Tests cannot import `Rule` (B1.5 pending): D2.1's fallback class covers it. Counting wrong live: demo from replay (contract §21 risk 2).

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D2.3`, branch `<issue#>-D2.3-tailgate-ghost`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "tailgate + ghost + ledger in BadgeVsBodyRule", "check the related order and cooldown behaviour".

---

## D2.4 · Badge-vs-Body rule: linger + after-hours
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** D2.3 · **Blocks:** D6.3
**Covers (old IDs):** D-2 (linger, after-hours)
**Read first:** contract §14 (`body_in`, `armed`), §15 (`badge_vs_body`), §24.2; role D §D-2

### Goal
`alert.linger` (someone sits in the restricted rack zone without rack access) and `alert.after_hours` (movement while the alarm is armed) work and are tested with timestamped sequences.

### Files
- Create: `backend/tests/test_rules_badge_time.py`
- Modify: `backend/bvl/rules/badge_vs_body.py` (`on_tick`, after-hours branch in `on_event`, `_holder_zones`)
- Do NOT touch: `config/rules.yaml`, other rules

### Interface (exact)
Config keys (`ctx.config("badge_vs_body")`, with `.get(key, default)`): `linger_s` = 45, `after_hours` = false (forces after-hours mode even when not armed), `cooldown_s` = 15. Constant `LINGER_COOLDOWN_S = 60`.

New instance attributes: `self._rack_since: float | None = None`, `self._rack_enter_id: str | None = None`.

`def _holder_zones(self, holder: str) -> list[str]`: scans `load_badges().values()` (D2.2) for the entry whose `holder == holder`, returns its `zones`, else `[]`.

`on_tick(now, st, ctx)`:
```
if st.body_in("rack"):
    if self._rack_since is None: self._rack_since = now
    elif now - self._rack_since > linger_s and "rack" not in self._holder_zones(<holder of self._swipe, else None>)
         and ctx.cooldown("linger", LINGER_COOLDOWN_S): alert.linger
else: self._rack_since = None; self._rack_enter_id = None
```
(`holder of self._swipe` = the last authorized swipe's holder, regardless of age; no swipe at all counts as "not authorized".) `on_event` for `zone.enter` with `ev["zone"] == "rack"` stores `self._rack_enter_id = ev["id"]`.

Alerts (via `ctx.alert`):

| Alert | severity | zone | title | explanation (exact) | response | related | csf |
|---|---|---|---|---|---|---|---|
| `alert.linger` | medium | `"rack"` | `"Lingering in restricted rack zone"` | `f"Person in the restricted rack zone for {int(now - since)} s without rack access."` | `"alert only"` | `[swipe id (if any), rack zone.enter id (if any)]` | `CSF_TAGS["alert.linger"]` = `["DE.CM-02","DE.CM-03"]` |
| `alert.after_hours` | high | `ev["zone"]` | `"Movement while alarm armed"` | `"Movement in the lab while the alarm is armed."` | `"alert only"` | `[ev["id"]]` | `CSF_TAGS["alert.after_hours"]` = `["PR.AA-06","DE.CM-02","DE.AE-03"]` |

`alert.after_hours` condition: `(st.armed or cfg.get("after_hours", False))` and the event is `door.cross` with `direction == "in"` or any `zone.enter`; cooldown `ctx.cooldown("after_hours", cooldown_s)`; evaluated **after** the tailgate/ghost logic of D2.3 in the same `on_event` call (so a ghost at an armed time yields `alert.ghost` first, then `alert.after_hours`). `data` = `{"trigger": ev["type"]}`.

### Steps
1. Implement `on_tick`, the `zone.enter` bookkeeping and the after-hours branch.
2. Write `backend/tests/test_rules_badge_time.py`. Fixture: `monkeypatch.setattr(bvb, "BADGES_PATH", tmp_path / "badges.yaml")` with Ana (`zones: [door, desk]`) and Bogdan (`zones: [door, desk, rack]`), `authorized: true`. `ctx = FakeCtx(cfg={"badge_vs_body": {"linger_s": 45}})`.
3. Linger tests (use `ctx.feed` for events and `ctx.tick(rule, st, at=...)` for ticks; `st.occupied` is set by the test):
   - **linger fires**: swipe Ana at 0 `{"holder":"Ana","authorized":True,"uid_hash":"29d6b821","known":True}`; zone.enter `zone="rack"` at 9; `st.occupied = {"rack"}`; ticks at 10 (timer starts), 55 (45.0 s elapsed: **no** alert, needs `>`), 55.2 → exactly one `alert.linger`, `severity == "medium"`, explanation `"Person in the restricted rack zone for 45 s without rack access."`, `related == [swipe id, rack zone.enter id]`, csf `["DE.CM-02","DE.CM-03"]`. Tick at 70 → no new alert (cooldown 60 s). Tick at 116 → second alert.
   - **authorized for rack**: same but the swipe is Bogdan (`uid_hash` any) → ticks up to 100 s give no alert.
   - **timer resets**: occupied rack ticks at 10 and 30; `st.occupied = set()` tick at 35; `st.occupied = {"rack"}` tick at 40; tick at 80 (40 s since restart) → no alert.
   - **no swipe at all**: rack occupied, ticks at 10 and 56 → one alert, `related` has only the rack-enter id if one was fed (or `[]`).
4. After-hours tests: (a) `st.armed = True`, swipe Ana at 0, door.cross in at 2 → exactly one alert, `alert.after_hours`, high, explanation `"Movement in the lab while the alarm is armed."`, `related == [cross id]`. (b) `st.armed = True`, door.cross in at 0 with no swipe → alert types in order `["alert.ghost", "alert.after_hours"]`. (c) `st.armed = False`, cfg `after_hours` false, zone.enter at 0 → no alert from this rule (ghost may fire if `occupancy == 0`: set `st.occupancy = 1` first). (d) `st.armed = False`, cfg `{"after_hours": True}` → alert. (e) armed, zone.enter at 0 and again at 5 → one alert (cooldown 15); again at 16 → second alert. (f) armed, `door.cross` with direction `out` → no after-hours alert.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_rules_badge_time.py -q` → all pass.
- [ ] `pytest backend/tests/test_rules_badge.py -q` (D2.3) still passes.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
`FakeCtx.tick` and `FakeState.occupied` as above. In sim mode: `py tools\inject.py zone.enter --zone rack` then wait 50 s with the engine ticking, after swiping as Ana via `badge.swipe`.

### HUMAN steps (if any)
none

### Out of scope
Registering the rule (B), arming UI (B), USB (D3.2).

### Gotchas
- `on_tick` runs every 200 ms: keep it O(1) and never block.
- "Continuously" means `st.body_in("rack")` stayed true on every tick; one false tick resets the timer.
- `presumed` occupancy counts as a body (`body_in`), so a person who stopped moving still lingers.

### If blocked
No rack zone detection live (zone classifier weak): demo linger in sim/replay; the rule is tested anyway.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D2.4`, branch `<issue#>-D2.4-linger-afterhours`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "linger and after-hours alerts", "check the 45.0 s boundary test and cooldowns".

---

## D3.2 · `UsbVsBodyRule`
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** M · **Milestone:** C2 · **Hardware:** no
**Depends on:** D2.1 (ledger, fakes), D3.1 (event shape), D6.2 · **Blocks:** D3.3, D6.3
**Covers (old IDs):** D3.2
**Read first:** contract §11.1 (`body_check`), §11.2 (`usb.inserted`, `usb.allowed`), §13.2, §15 (`usb_vs_body`), §24.2; role D §D3.2; resolutions R5, R6

### Goal
A USB stick inserted into DESK-01 while nobody with a badge is at the desk raises `alert.usb_intrusion` and locks DESK-01; with a badged user at the desk it only produces an info event.

### Files
- Create: `backend/tests/test_rules_usb.py`
- Modify: `backend/bvl/rules/usb_vs_body.py`; `backend/bvl/rules/__init__.py`: add **only** the line `("usb_vs_body", "UsbVsBodyRule"),` to the rule table (contract §13.1; B resolves conflicts)
- Do NOT touch: `badge_vs_body.py` (only read its ledger through `st.extras`)

### Interface (exact)
```python
# backend/bvl/rules/usb_vs_body.py
HOSTS_PATH = REPO_ROOT / "config" / "hosts.yaml"        # REPO_ROOT = Path(__file__).resolve().parents[3]; tests monkeypatch
CSF_TAGS = {"alert.usb_intrusion": ["DE.CM-02", "DE.CM-09", "DE.AE-03"]}
COOLDOWN_S = 30
def zone_for_host(host: str) -> str | None       # hosts.yaml -> hosts[host]["zone"]; None if missing file/host
class UsbVsBodyRule(Rule):
    name = "usb_vs_body"; subscribes = ("usb.inserted",)
    def on_event(self, ev, st, ctx) -> None
```
Config `ctx.config("usb_vs_body")`: `lock_on_intrusion` (default **True** if the key is missing).

`on_event` for `usb.inserted` (`host = ev["host"]`, `data = ev["data"]`):
1. `zone` = `data["body_check"]["zone"]` if present and not None, else `ev["zone"]`, else `zone_for_host(host)`, else `"desk"`.
2. `ledger = st.extras.get("badge_ledger")`; `unbadged = ledger.has_unbadged_inside() if ledger else False` (R5: missing ledger = no unbadged person).
3. If `unbadged or not st.body_in(zone)` → **intrusion**:
   - If `not ctx.cooldown(f"usb_intrusion:{host}", COOLDOWN_S)` → return (no alert, no second lock).
   - `locked = cfg.get("lock_on_intrusion", True)`; if locked: `ctx.command(host, "lock", reason="usb_intrusion")`.
   - `ctx.alert("alert.usb_intrusion", severity="high", zone=zone, host=host, title=f"USB drive plugged into {host} with nobody badged at the desk", explanation=f"A USB drive was plugged into {host} while nobody with a badge was at the desk." + (" Laptop locked." if locked else ""), response=(f"Locked {host}" if locked else "alert only"), csf=CSF_TAGS["alert.usb_intrusion"], data={"drive": data.get("drive"), "volume_serial_hash": data.get("volume_serial_hash"), "unbadged_inside": unbadged, "body_in_zone": st.body_in(zone)}, related=[ev["id"]] + [ids of ctx.recent("alert.ghost", 120) and ctx.recent("alert.tailgate", 120), oldest first])`.
4. Else (badged user present) → `ctx.emit("usb.allowed", severity="info", layer="digital", zone=zone, host=host, title="USB drive inserted by badged user at desk", data={"host": host, "drive": data.get("drive"), "holder": holder}, related=[ev["id"]])` where `holder` = `holder` of the newest event from `ctx.recent("badge.swipe", 86400, data__authorized=True)` (last element), or `"unknown"` if none. **No alert.** (`usb.allowed {host, drive, holder}` is in contract §11.2.)

### Steps
1. Implement as above (cooldown is checked only on the intrusion path).
2. Write `backend/tests/test_rules_usb.py` with `FakeState`, `FakeCtx(cfg={"usb_vs_body": {"lock_on_intrusion": True}})`, `rule = UsbVsBodyRule()`, `monkeypatch.setattr(usb_vs_body, "HOSTS_PATH", tmp_path/"hosts.yaml")` (write `hosts: {DESK-01: {zone: desk}}`). USB event data used everywhere: `USB = {"drive":"E:","kind":"storage","volume_label":"DEMO","volume_serial_hash":"d2b7d9cb","body_check":{"zone":"desk","body":<bool>,"sensing":"ok"}}`; feed with `ctx.feed(rule, st, "usb.inserted", at=<s>, host="DESK-01", zone="desk", data=USB)`.
   - **badged user at desk**: first `ctx.feed(BadgeVsBodyRule(), st, "badge.swipe", at=0, data={"holder":"Ana","authorized":True,"uid_hash":"29d6b821","known":True})`; `st.occupied = {"desk"}`; usb at 20 → no `alert.*`; `ctx.emitted` has one `usb.allowed` with `data == {"host":"DESK-01","drive":"E:","holder":"Ana"}`; `ctx.commands == []`.
   - **empty desk**: `st.occupied = set()`, usb at 20 → one `alert.usb_intrusion`, high; explanation `"A USB drive was plugged into DESK-01 while nobody with a badge was at the desk. Laptop locked."`; response `"Locked DESK-01"`; csf `["DE.CM-02","DE.CM-09","DE.AE-03"]`; `ctx.commands == [("DESK-01", "lock")]`; `related == [usb event id]`.
   - **unbadged person inside**: body at desk (`st.occupied = {"desk"}`) but the ghost path ran first: `ctx.feed(BadgeVsBodyRule(), st, "door.cross", at=0, data={"direction":"in"})` (creates `alert.ghost` and ledger `["unknown"]`), usb at 5 → intrusion + lock; `related == [usb id, ghost alert id]`.
   - **cooldown**: empty desk, usb at 0 → alert; usb at 10 (same host) → no second alert and `len(ctx.commands) == 1`; usb at 31 → second alert.
   - **lock disabled**: cfg `{"lock_on_intrusion": False}` → alert with explanation without `" Laptop locked."`, response `"alert only"`, `ctx.commands == []`.
   - **missing ledger**: `st.extras = {}`, body at desk → `usb.allowed`, no alert.
   - **zone resolution**: event with `zone=None`, `data` without `body_check`, hosts.yaml says `desk` → uses `desk` (assert `alert["zone"] == "desk"`); host missing in hosts.yaml and no hint → `"desk"`.
   - **another host**: `host="DESK-02"` within the cooldown of DESK-01 still alerts (cooldown is per host).

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_rules_usb.py -q` → all pass.
- [ ] Every alert passes `bvl.csf.check` (FakeCtx does it).
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
`FakeCtx` as above. Live pipeline in sim mode: `py tools\inject.py usb.inserted --host DESK-01 --data "{\"drive\":\"E:\",\"kind\":\"storage\",\"volume_label\":\"KINGSTON\",\"volume_serial_hash\":\"x\"}"` with the desk empty → `alert.usb_intrusion` and (if an agent is connected) `response.lock`.

### HUMAN steps (if any)
none (live stopwatch measurement is in D3.3)

### Out of scope
The monitor module (D3.1), blocking USB (D3.4), sim scenario (D3.3).

### Gotchas
- A rule never blocks: the lock is `ctx.command` (async dispatch by B).
- The backend already adds `data.body_check` to digital events (B1.10); do not recompute presence differently: use `st.body_in(zone)` for the decision, `body_check.zone` only to pick the zone.
- Guardrail: USB tests only with our own stick on our own laptop (contract §18.11).

### If blocked
Engine API differences: the card follows contract §13.2; if B's `ctx.command` signature differs, adapt the call and note it in the PR.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D3.2`, branch `<issue#>-D3.2-usb-vs-body`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "UsbVsBodyRule alert + lock + usb.allowed", "check ledger interplay and the per-host cooldown".

---

## D3.3 · Sim support: inject `usb.inserted`, `ghost_usb` hand-off + scenario test
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** S · **Milestone:** C2 · **Hardware:** partly (live latency measurement at C3)
**Depends on:** D2.3, D3.2, B1.9 · **Blocks:** D6.3 (indirect), D7.1
**Covers (old IDs):** D3.3
**Read first:** contract §20 (scenarios 1, 2, 4), §23 (USB insert to lock latency); role B §B1.9; role D §D3.3

### Goal
D's three scenarios (`normal`, `tailgate`, `ghost_usb`) are fixed as exact event sequences, shared with B for `sim.py`, and proven against D's rules in a test. `usb.inserted` can be injected by hand.

### Files
- Create: `backend/tests/test_scenarios_d.py`
- Modify: none. (`backend/bvl/core/sim.py` and `tools/inject.py` are B's: D hands over the sequences below in the PR description and in the group chat.)
- Do NOT touch: `sim.py`, `inject.py`

### Interface (exact)
Canonical sequences (time in seconds from scenario start; events are what B's `sim.py` must inject, in this order, with these `data`; `uid_hash` of Ana = `29d6b821` with salt `testsalt`, any string works in sim):

| Scenario | t | type | zone / host | data |
|---|---|---|---|---|
| `normal` | 0 | `badge.swipe` | zone `door` | `{"holder":"Ana","authorized":true,"uid_hash":"29d6b821","known":true}` |
| `normal` | 2 | `door.cross` | zone `door` | `{"direction":"in","confidence":0.9,"occupancy_after":1}` |
| `normal` | 5 | `zone.enter` | zone `desk` | `{"confidence":0.8}` |
| `tailgate` | 0 | `badge.swipe` | zone `door` | same as normal |
| `tailgate` | 2 | `door.cross` | zone `door` | `{"direction":"in","confidence":0.9,"occupancy_after":1}` |
| `tailgate` | 4 | `door.cross` | zone `door` | `{"direction":"in","confidence":0.8,"occupancy_after":2}` |
| `ghost_usb` | 0 | `door.cross` | zone `door` | `{"direction":"in","confidence":0.8,"occupancy_after":1}` |
| `ghost_usb` | 2 | `zone.enter` | zone `desk` | `{"confidence":0.8}` |
| `ghost_usb` | 5 | `usb.inserted` | host `DESK-01`, zone `desk` | `{"drive":"E:","kind":"storage","volume_label":"DEMO_STICK","volume_serial_hash":"d2b7d9cb"}` |

Expected rule outputs: `normal` → no alerts; `tailgate` → exactly `alert.tailgate`; `ghost_usb` → exactly `["alert.ghost", "alert.usb_intrusion"]` in this order, and `ctx.commands == [("DESK-01", "lock")]`.

### Steps
1. Write `backend/tests/test_scenarios_d.py`: a helper `run(steps, rules, st)` that for each `(t, type, zone, host, data)` applies the **state change the sim would apply** (`door.cross in` → `st.occupancy += 1`; `zone.enter` → `st.occupied.add(zone)`) *after* feeding the event, feeds the event to every rule (`ctx.feed(rule, st, type, at=t, zone=..., host=..., data=...)`), where `rules = [BadgeVsBodyRule(), UsbVsBodyRule()]` and a shared `FakeState` and `FakeCtx(cfg={"badge_vs_body": {"badge_window_s": 10, "tailgate_window_s": 8}, "usb_vs_body": {"lock_on_intrusion": True}})`. The rules reading `ctx.recent` need all events appended to `ctx.events`: `FakeCtx.feed` already does this; if the same event is fed to two rules call `feed` once and then call `rule.on_event(ev, st, ctx)` directly for the second rule.
2. One test per scenario with the expected outputs above (`[a["type"] for a in ctx.alerts]`).
3. Add a test that the `usb.inserted` data of `ghost_usb` has exactly the keys `{"drive","kind","volume_label","volume_serial_hash"}` (contract §11.2).
4. Post the table above to B (PR description + group chat) so `sim.py` matches. If B's `sim.py` already exists, compare and ask B to fix differences.
5. Optional integration check when B1.9 and `RULES` registration are merged: start the backend in sim mode and run `py tools\inject.py --scenario ghost_usb`, then `curl.exe -s "http://localhost:8000/api/events?since=0&limit=200"` and look for `alert.ghost` then `alert.usb_intrusion`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_scenarios_d.py -q` → 4 tests pass.
- [ ] `pytest` (whole repo) passes.
- [ ] HUMAN (C3, live agent): five insertions of our own stick on DESK-01 with the desk empty; for each, the seconds from `usb.inserted` to `response.lock` (event `ts` difference from `GET /api/events`) are written into the PR description (contract §23 "USB insert to lock latency"); median reported.

### How to test without hardware
The pytest above; manual injection command (B1.9): `py tools\inject.py usb.inserted --host DESK-01 --data "{\"drive\":\"E:\",\"kind\":\"storage\",\"volume_label\":\"DEMO_STICK\",\"volume_serial_hash\":\"d2b7d9cb\"}"`.

### HUMAN steps (if any)
Latency measurement (above) with the real agent, our own laptop and our own stick (§18.11). Expected: a few seconds at most; if more than 5 s, tell C (command path) and A (door timing is separate).

### Out of scope
Editing `sim.py`/`inject.py` (B), live door tests (A).

### Gotchas
- Sim mode applies state from injected events; unit tests must apply the same state changes by hand (step 1).
- Do not move event types or fields: B's dashboard dev panel uses the same names.

### If blocked
B's sim not ready: the unit test is enough for C2; do the integration check later.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D3.3`, branch `<issue#>-D3.3-scenario-handoff`, local checks green, PR with `Closes #<issue#>`, squash merge. PR body also has the table sent to B. 2 lines: "scenario sequences + rule-level scenario tests", "confirm B's sim.py matches the table".

---

## D4.1a · `bvl_radiowatch` component (promiscuous mgmt-frame watcher)
**Role:** D (Cyber/physical/radio) · **Priority:** should · **Size:** L · **Milestone:** C3 · **Hardware:** no (build + host test)
**Depends on:** D0.1, A1.2 (`bvl_io`; or the stub from D1.4) · **Blocks:** D4.1b, A1.9, D7.1
**Covers (old IDs):** D4.1 (firmware component part)
**Read first:** contract §10.2 (`MGMT`, `MGMTSUM`), §10.4, §18 items 1, 5; role D §D4.1

### Goal
An ESP-IDF component `bvl_radiowatch` that, once `bvl_radiowatch_start()` is called, reports deauthentication/disassociation frames seen on the node's channel as `MGMT` lines (max 20/s) and a `MGMTSUM` line every 5 s, reading **only the 802.11 header and reason code**.

### Files
- Create (under `firmware/components/bvl_radiowatch/`):
  - `CMakeLists.txt`, `Kconfig`, `idf_component.yml`
  - `include/bvl_radiowatch.h`, `include/bvl_rw_util.h`
  - `src/bvl_radiowatch.c` (ESP-IDF glue), `src/bvl_rw_util.c` (pure C)
  - `test_host/test_util.c`
- Modify: none
- Do NOT touch: `firmware/main/`, `firmware/components/bvl_io/`, `firmware/components/bvl_csi/`

### Interface (exact)
`include/bvl_radiowatch.h` (contract §10.4):
```c
#include "esp_err.h"
esp_err_t bvl_radiowatch_start(void);   // precondition: Wi-Fi already initialised and started by main (A). Second call -> ESP_ERR_INVALID_STATE
```
`include/bvl_rw_util.h` (pure C, no ESP-IDF includes):
```c
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
typedef enum { BVL_RW_NONE = 0, BVL_RW_DEAUTH, BVL_RW_DISASSOC } bvl_rw_kind_t;
typedef struct { bvl_rw_kind_t kind; uint8_t addr1[6]; uint8_t addr2[6]; uint8_t addr3[6]; uint16_t reason; } bvl_rw_frame_t;
bool bvl_rw_parse(const uint8_t *frame, size_t len, bvl_rw_frame_t *out);
    /* true only if len >= 26, frame-control type bits (fc0 >> 2) & 3 == 0 (management) and subtype (fc0 >> 4) == 12 (DEAUTH) or 10 (DISASSOC).
       addr1 = bytes 4..9, addr2 = 10..15, addr3 = 16..21, reason = byte 24 | byte 25 << 8 (little endian). Reads nothing beyond byte 25. */
int bvl_rw_format_mgmt(char *out, size_t out_sz, uint8_t node, int64_t ts_us, int rssi, const bvl_rw_frame_t *f);
    /* "MGMT,<node>,<ts_us>,<DEAUTH|DISASSOC>,<rssi>,<addr1>,<addr2>,<addr3>,<reason>" (lowercase colon MACs, reason decimal); returns length or -1 */
int bvl_rw_format_sum(char *out, size_t out_sz, uint8_t node, int64_t ts_us, uint32_t deauth, uint32_t disassoc, uint32_t dropped);
    /* "MGMTSUM,<node>,<ts_us>,<deauth>,<disassoc>,<dropped>" */
typedef struct { int64_t window_start_us; uint32_t count; uint32_t limit_per_s; } bvl_rw_ratelimit_t;
void bvl_rw_ratelimit_init(bvl_rw_ratelimit_t *r, uint32_t limit_per_s);
bool bvl_rw_ratelimit_allow(bvl_rw_ratelimit_t *r, int64_t now_us);
    /* fixed 1 s windows: first call opens a window; up to limit_per_s true per window; the next window starts when now_us - window_start_us >= 1000000 */
```
`Kconfig` (symbols appear as `CONFIG_BVL_RADIOWATCH_*`):
```
menu "BVL radio watchdog"
    config BVL_RADIOWATCH_RATE_LIMIT_PER_S
        int "Max MGMT lines per second"
        default 20
    config BVL_RADIOWATCH_SUMMARY_S
        int "MGMTSUM period in seconds"
        default 5
endmenu
```
`CMakeLists.txt`:
```cmake
idf_component_register(
    SRCS "src/bvl_radiowatch.c" "src/bvl_rw_util.c"
    INCLUDE_DIRS "include"
    REQUIRES bvl_io esp_timer
    PRIV_REQUIRES esp_wifi esp_event log)
```
`idf_component.yml`: `version: "0.1.0"`, `description: "Deauth/disassoc watcher (headers only) for Body-vs-Logs"`, `dependencies: {idf: ">=5.3"}`.

### Steps
1. Write `src/bvl_rw_util.c` and `test_host/test_util.c` (plain `main`, `assert`, prints `ALL TESTS PASSED`) with the vectors below.
2. Write `src/bvl_radiowatch.c`:
   - `bvl_radiowatch_start()`: `wifi_promiscuous_filter_t f = { .filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT };` `esp_wifi_set_promiscuous_filter(&f)`; `esp_wifi_set_promiscuous_rx_cb(&rw_cb)`; `esp_wifi_set_promiscuous(true)`; create a periodic `esp_timer` (period `CONFIG_BVL_RADIOWATCH_SUMMARY_S` s, callback dispatches in the esp_timer task) that formats and sends the `MGMTSUM` line and resets the counters; return the first error code, never abort. **Never** use `WIFI_PROMIS_FILTER_MASK_DATA` or `_ALL`.
   - `rw_cb(void *buf, wifi_promiscuous_pkt_type_t type)`: return immediately unless `type == WIFI_PKT_MGMT`. `wifi_promiscuous_pkt_t *p = buf;` call `bvl_rw_parse(p->payload, p->rx_ctrl.sig_len, &f)` (sig_len = frame length incl. FCS); if `BVL_RW_NONE` return. Increment the deauth or disassoc counter (volatile 32-bit counters guarded by a spinlock or `atomic` ops). If `bvl_rw_ratelimit_allow` is true: format with `bvl_rw_format_mgmt(buf, sizeof buf, bvl_node_id(), esp_timer_get_time(), p->rx_ctrl.rssi, &f)` (`char buf[96]`) and call `bvl_out_line(buf)`; else increment the dropped counter. **No `printf`, no `ESP_LOG*` in the callback** (contract §10.4: queue through `bvl_out_line` only).
   - Never read `p->payload` beyond byte 25: do not log, copy or hash anything after the reason code (contract §18.5).
3. Document in a comment at the top of `bvl_radiowatch.c`: "sees only the channel the radio is on (the sensing channel)".
4. Run the host test.

Host test vectors (exact):
- Deauth frame bytes (30 bytes): `C0 00 3A 01 | FF FF FF FF FF FF | AA BB CC DD EE FF | AA BB CC DD EE FF | 10 00 | 07 00 | 00 00 00 00` → `bvl_rw_parse` true, kind `BVL_RW_DEAUTH`, reason 7; `bvl_rw_format_mgmt(node=1, ts_us=1234567, rssi=-52)` → `"MGMT,1,1234567,DEAUTH,-52,ff:ff:ff:ff:ff:ff,aa:bb:cc:dd:ee:ff,aa:bb:cc:dd:ee:ff,7"`.
- Same frame with first byte `A0` → kind `BVL_RW_DISASSOC`, line contains `DISASSOC`.
- First byte `80` (beacon) → false; first byte `08` (data) → false; length 25 → false.
- `bvl_rw_format_sum(node=1, ts_us=5000000, 12, 3, 4)` → `"MGMTSUM,1,5000000,12,3,4"`.
- Rate limit with `limit_per_s=20`: calls at `t = 0, 1000, ..., 19000` us → 20 true; the 21st at `t = 20000` → false; a call at `t = 1000000` → true (new window); with the limit 20 and 25 calls in one window, exactly 20 are true.

### Acceptance criteria (all must pass)
- [ ] `gcc -Wall -Werror -Ifirmware/components/bvl_radiowatch/include firmware/components/bvl_radiowatch/src/bvl_rw_util.c firmware/components/bvl_radiowatch/test_host/test_util.c -o /tmp/bvl_rw_test && /tmp/bvl_rw_test` prints `ALL TESTS PASSED` (no gcc: HUMAN step / WSL).
- [ ] `grep -nE "printf|ESP_LOG|puts" firmware/components/bvl_radiowatch/src/bvl_radiowatch.c` finds only lines outside `rw_cb` (the callback body has none).
- [ ] `grep -n "WIFI_PROMIS_FILTER_MASK" firmware/components/bvl_radiowatch/src/bvl_radiowatch.c` shows only `WIFI_PROMIS_FILTER_MASK_MGMT`.
- [ ] The component builds inside `radiowatch_test` (proved by D4.1b).

### How to test without hardware
Host test above. The rest needs D4.1b and a board.

### HUMAN steps (if any)
none (hardware test is D4.1b)

### Out of scope
The Python side (D4.2a/b), integration into `firmware/main` and the coexistence decision (A1.9, D4.1b), transmitting any frame (never; contract §18.1).

### Gotchas
- Listening is limited to the channel the node is on: say it honestly in the pitch ("nodes see deauths on the sensing channel only").
- `payload` in `wifi_promiscuous_pkt_t` is a flexible array: the frame header is `payload[0..23]`, the deauth reason is `payload[24..25]`.
- Beacons and probes also arrive with the management filter: reject them in the first byte check, cheaply.
- The ESP-IDF API names are from memory: verify against the installed version (`esp_wifi_types.h`, `esp_wifi.h`).

### If blocked
Promiscuous mode breaks CSI/ESP-NOW (found in D4.1b): enable radiowatch on one node only, or drop the firmware watcher and keep the AP scanner + replay (role D "When you are blocked").

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D4.1a`, branch `<issue#>-D4.1a-radiowatch-component`, local checks green (+ the host test), PR with `Closes #<issue#>`, squash merge. 2 lines: "bvl_radiowatch: headers-only MGMT/MGMTSUM lines, rate limited", "check the callback has no printing and the frame offsets".

---

## D4.1b · `radiowatch_test` app + HUMAN coexistence test with A
**Role:** D (Cyber/physical/radio) · **Priority:** should · **Size:** M · **Milestone:** C3 · **Hardware:** yes
**Depends on:** D4.1a, D1.4 (stub `bvl_io`), A1.9 (integration, for the coexistence step) · **Blocks:** D7.1 (indirect)
**Covers (old IDs):** D4.1 (standalone app + coexistence test)
**Read first:** contract §10.2, §18; role D §D4.1; card D4.1a

### Goal
A standalone app proves `bvl_radiowatch` works on a spare board, and the team knows whether promiscuous mode breaks A's ESP-NOW + CSI (and on which nodes it runs).

### Files
- Create: `firmware/tools/radiowatch_test/CMakeLists.txt`, `firmware/tools/radiowatch_test/sdkconfig.defaults`, `firmware/tools/radiowatch_test/.gitignore`, `firmware/tools/radiowatch_test/main/CMakeLists.txt`, `firmware/tools/radiowatch_test/main/main.c`, `firmware/tools/radiowatch_test/main/Kconfig.projbuild`
- Modify: `docs/hardware.md` (a "Radiowatch coexistence" section with the result)
- Do NOT touch: `firmware/main/`, A's components

### Interface (exact)
`CMakeLists.txt` (like D1.4): `EXTRA_COMPONENT_DIRS` = `../../components/bvl_radiowatch` and `../stubs/bvl_io`; `project(radiowatch_test)`. `.gitignore` and `sdkconfig.defaults` as in D1.4.
`main/Kconfig.projbuild`: `config RW_TEST_CHANNEL int "Wi-Fi channel to listen on" default 11` (range 1-13).
`main/main.c` `app_main`: `nvs_flash_init()`, `esp_netif_init()`, `esp_event_loop_create_default()`, `wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT(); esp_wifi_init(&cfg)`, `esp_wifi_set_storage(WIFI_STORAGE_RAM)`, `esp_wifi_set_mode(WIFI_MODE_STA)`, `esp_wifi_start()`, `esp_wifi_set_channel(CONFIG_RW_TEST_CHANNEL, WIFI_SECOND_CHAN_NONE)`, `bvl_out_line("LOG,0,I,radiowatch_test start")`, `ESP_ERROR_CHECK(bvl_radiowatch_start())`, then idle loop.
Expected serial lines: `MGMT,0,<ts_us>,DEAUTH,<rssi>,<addr1>,<addr2>,<addr3>,<reason>` (at most 20 per second) and `MGMTSUM,0,<ts_us>,<deauth>,<disassoc>,<dropped>` every 5 s.

### Steps
1. Create the files; `cd firmware\tools\radiowatch_test`, `idf.py set-target <chip>`, `idf.py build` → `Project build complete.` (no ESP-IDF: HUMAN).
2. HUMAN (spare board): `idf.py -p COM5 flash monitor`. Expected: `MGMTSUM,0,...,0,0,0` every 5 s. (The `MGMT` lines need a deauth on the same channel.)
3. HUMAN, **legal natural deauth only** (contract §18.1 and §18.3: we never transmit deauth): at home or in our own room, set the **own phone** hotspot to the test channel (Android: hotspot settings, AP band 2.4 GHz and channel if selectable; otherwise set `RW_TEST_CHANNEL` to the channel the hotspot uses, found with the AP scanner in D4.3a or a Wi-Fi analyser app), connect **own laptop** to it, then **switch the hotspot off**: the AP sends deauth/disassoc frames to its client. Expected: one or a few `MGMT` lines with the phone's MAC as `addr2`/`addr3`, and the next `MGMTSUM` shows `deauth+disassoc >= 1`. (Raw MACs appear in these serial lines by design; do not paste them publicly: the backend hashes them, contract §18.7.)
4. HUMAN, coexistence with A (after A1.9 integrated both components into `firmware/main`): enable radiowatch on **one** node (Kconfig `BVL_ENABLE_RADIOWATCH=y`, build for that node). Run 60 s with radiowatch **off** and 60 s **on**: read the `HB` lines of that node (`rx_probe` per second, `tx_fail`) and the dashboard's `rx_rate` for its links. Pass if the probe rate with radiowatch on is within 10 % of the rate off, and `src` fields of `CSI` lines stay valid (not `-1`). If it fails, try radiowatch on a different node; if it fails everywhere, drop radiowatch from the firmware (keep scanner + replay).
5. HUMAN: write the decision in `docs/hardware.md` and tell A: "radiowatch enabled on node(s): <list>" or "radiowatch disabled: <reason>".

### Acceptance criteria (all must pass)
- [ ] `idf.py build` of `radiowatch_test` → `Project build complete.`
- [ ] HUMAN: step 2 shows `MGMTSUM` lines every 5 s.
- [ ] HUMAN: step 3 yields at least one `MGMT` line with `DEAUTH` or `DISASSOC` after the own-hotspot switch-off, with 9 comma-separated fields.
- [ ] HUMAN: step 4 result (pass/fail with the two probe rates) is written in `docs/hardware.md` and announced to A.

### How to test without hardware
Build only; behaviour needs a board.

### HUMAN steps (if any)
Steps 2-5. We never transmit deauth or jam; the phone hotspot shut-off is a normal AP behaviour.

### Out of scope
The stage demo (it uses replay, D4.4), changing A's firmware.

### Gotchas
- Wi-Fi must be started and on the right channel before `bvl_radiowatch_start()`.
- If A's firmware sets a fixed PHY rate or channel, promiscuous mode on the same radio must not change them: after enabling it, check `HB` `channel` is unchanged.
- Venue rule: no deauth transmission at the event, ever.

### If blocked
No second board: do step 4 only. Coexistence failure everywhere: follow the D4.1a "If blocked".

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D4.1b`, branch `<issue#>-D4.1b-radiowatch-test`, local checks green, PR with `Closes #<issue#>`, squash merge. The result lines go into `docs/hardware.md` in the same PR. 2 lines: "radiowatch_test app + coexistence result", "check the build and the recorded probe rates".

---

## D4.2a · Radio hooks `handle_mgmt_record` / `handle_mgmtsum_record` (deauth burst)
**Role:** D (Cyber/physical/radio) · **Priority:** should · **Size:** M · **Milestone:** C3 · **Hardware:** no
**Depends on:** D5.1, D2.1 · **Blocks:** D4.2b, D4.4
**Covers (old IDs):** D4.2 (hook + burst counting)
**Read first:** contract §10.2 (`MGMT`, `MGMTSUM`), §11.2 (`radio.deauth_burst`), §15 (`radio`), §18.7; resolution R1; role D §D4.2

### Goal
`MGMT` records are hashed, counted per BSSID in a sliding window, and a flood becomes one `radio.deauth_burst` event. No raw MAC ever leaves the hook.

### Files
- Create: `backend/tests/test_radio_hooks.py`
- Modify: `backend/bvl/rules/radio.py` (fill the two hooks)
- Do NOT touch: `backend/bvl/ingest/`, `backend/bvl/privacy.py`

### Interface (exact)
```python
# backend/bvl/rules/radio.py
import time
_clock = time.time                                   # tests monkeypatch radio._clock
DEFAULTS = {"deauth_threshold": 30, "deauth_window_s": 5}
RULES_YAML = REPO_ROOT / "config" / "rules.yaml"     # REPO_ROOT = Path(__file__).resolve().parents[3]; block "radio"; missing -> DEFAULTS
def reset_state() -> None                            # clears the module-level windows (tests call it in a fixture)
def handle_mgmt_record(rec, emit) -> None            # R1 hook
def handle_mgmtsum_record(rec, emit) -> None         # R1 hook
```
`rec` fields (A2.1 `MgmtRecord`): `node`, `ts_us`, `subtype` (`"DEAUTH"`/`"DISASSOC"`), `rssi`, `addr1`, `addr2`, `addr3`, `reason` (int). `MgmtSumRecord`: `node`, `ts_us`, `deauth`, `disassoc`, `dropped`. Read with `_field(rec, *names)` (attribute, then key).

`handle_mgmt_record` algorithm:
1. `bssid_hash = display_name(addr3)`, `target_hash = display_name(addr1)` (from `bvl.privacy`: own devices by name, broadcast as `"broadcast"`, others salted hash).
2. Append `(now, reason)` to the deque of `bssid_hash` where `now = _clock()`; drop entries older than `deauth_window_s`.
3. If `len(deque) >= deauth_threshold` and no burst was emitted for this `node` in the last `deauth_window_s` seconds: `emit(...)` and remember `now` for the node.

Emitted event (exact, no `id`/`ts`):
```python
{"type": "radio.deauth_burst", "layer": "radio", "severity": "medium", "source": "radio",
 "title": f"Deauth burst: {count} frames in {window_s} s",
 "data": {"count": count, "window_s": window_s, "node": node, "bssid_hash": bssid_hash,
          "target_hash": target_hash, "reasons": sorted({reason of entries in the window})}}
```
`handle_mgmtsum_record` (fallback when MGMT lines are rate-limited or lost): if `deauth + disassoc >= deauth_threshold` and no burst for this node in the last `deauth_window_s` s → emit the same event type with `count = deauth + disassoc`, `window_s = 5`, `bssid_hash = "unknown"`, `target_hash = "unknown"`, `reasons = []`, title `f"Deauth burst: {count} frames in 5 s (summary)"`. Otherwise do nothing.

Config: threshold and window from `config/rules.yaml` block `radio` (`deauth_threshold` 30, `deauth_window_s` 5), re-read on each call is NOT needed: read once per process on first use; tests monkeypatch `radio.DEFAULTS` or `RULES_YAML`.

### Steps
1. Implement as above (stdlib only plus `bvl.privacy` and `yaml`).
2. Write `backend/tests/test_radio_hooks.py` (fixture: `monkeypatch.setenv("BVL_SALT","testsalt")`, `radio.reset_state()`, `monkeypatch.setattr(radio, "_clock", fake_clock)` where `fake_clock` returns a mutable `t[0]`, `monkeypatch.setattr(privacy, "load_own_devices", lambda path=None: {"aa:bb:cc:00:00:00": "N0"})` or pass the own map via a tmp `config/radio.yaml`; `emit` collects into a list; `rec = SimpleNamespace(node=1, ts_us=0, subtype="DEAUTH", rssi=-50, addr1="ff:ff:ff:ff:ff:ff", addr2="aa:bb:cc:dd:ee:ff", addr3="aa:bb:cc:dd:ee:ff", reason=7)`):
   - 29 frames at `t = 0, 0.1, ..., 2.8` → no event. The 30th frame (t = 2.9) → exactly one event with `data["count"] == 30`, `data["bssid_hash"] == "2d15081b"`, `data["target_hash"] == "broadcast"`, `data["reasons"] == [7]`, `data["node"] == 1`, `data["window_s"] == 5`.
   - 31st and 32nd frames right after → no second event (same node, within window); after `t += 6` and another 30 frames → a second event.
   - 30 frames spread over 6 s (`t = 0, 0.2, ..., 5.8`) → no event (only 25 per 5 s window).
   - Mixed `DISASSOC` frames count together with `DEAUTH` (15 + 15 → one event).
   - Own device as target: `addr1="aa:bb:cc:00:00:00"` → `target_hash == "N0"`.
   - Different BSSIDs are counted separately (20 frames each from two BSSIDs → no event).
   - Privacy: for every emitted event `find_raw_macs(json.dumps(event)) == []` (D5.1 helper) and the raw string `"aa:bb:cc:dd:ee:ff"` does not appear.
   - Summary hook: `SimpleNamespace(node=2, ts_us=0, deauth=40, disassoc=5, dropped=25)` → one event with `count == 45`, `bssid_hash == "unknown"`; `deauth=5, disassoc=0` → no event; a second summary immediately after → no second event.
   - Threshold from config: monkeypatch `DEFAULTS` to `{"deauth_threshold": 5, "deauth_window_s": 5}` → 5 frames trigger.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_radio_hooks.py -q` → all pass.
- [ ] `pytest` (whole repo) passes.
- [ ] `grep -n "print(" backend/bvl/rules/radio.py` finds nothing.

### How to test without hardware
Fake records as above. Pipeline check (once A's ingest calls the hook): `py tools\radio_replay.py --synthetic` (D4.4).

### HUMAN steps (if any)
none

### Out of scope
The alert itself (D4.2b), the AP scanner (D4.3), the firmware (D4.1).

### Gotchas
- In a deauth frame `addr1` is the receiver, `addr2` the transmitter, `addr3` the BSSID. We key on `addr3` (the network under attack), because spoofed attackers vary `addr2`.
- Hashing is done here, at ingestion, before anything is stored or shown (contract §18.7). Never put a raw MAC in `title`, `data`, or logs.
- Use `_clock()` (receive time), not `rec.ts_us` (node-local clock, contract §16).
- State is process-wide; never let the dict grow forever: drop empty deques when you purge old entries.

### If blocked
`bvl.privacy` missing: D5.1 first. Hook name mismatch with A: R1 fixes the names `handle_mgmt_record` / `handle_mgmtsum_record`.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D4.2a`, branch `<issue#>-D4.2a-radio-hooks`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "MGMT/MGMTSUM hooks + sliding-window burst event", "check the 30-in-5-s boundary and no raw MAC in events".

---

## D4.2b · `RadioRule`: `alert.deauth_flood`, `alert.rogue_ap`
**Role:** D (Cyber/physical/radio) · **Priority:** should · **Size:** S · **Milestone:** C3 · **Hardware:** no
**Depends on:** D4.2a, D6.2 · **Blocks:** D6.3
**Covers (old IDs):** D4.2 (rule part)
**Read first:** contract §11.2 (`radio.*`, alerts), §24.2; role D §D4.2

### Goal
Radio events become judge-readable alerts: `radio.deauth_burst` → `alert.deauth_flood`, `radio.rogue_ap` → `alert.rogue_ap` (scenario 7).

### Files
- Create: `backend/tests/test_rules_radio.py`
- Modify: `backend/bvl/rules/radio.py` (`RadioRule`, `CSF_TAGS`, `_sensing_channel`); `backend/bvl/rules/__init__.py`: add **only** the line `("radio", "RadioRule"),` to the rule table (contract §13.1; B resolves conflicts)
- Do NOT touch: the hooks' logic (D4.2a)

### Interface (exact)
```python
CSF_TAGS = {"alert.deauth_flood": ["DE.CM-01", "DE.AE-02"], "alert.rogue_ap": ["DE.CM-01", "DE.AE-02"]}
ROOM_YAML = REPO_ROOT / "config" / "room.yaml"
def _sensing_channel() -> int | None          # yaml sensing.channel from ROOM_YAML; None if unreadable
class RadioRule(Rule):
    name = "radio"; subscribes = ("radio.deauth_burst", "radio.rogue_ap")
```
Alerts (cooldown via `ctx.cooldown(key, 30)` checked first):

| Trigger | Alert | severity | key | explanation (exact) | response | related | `data` |
|---|---|---|---|---|---|---|---|
| `radio.deauth_burst` | `alert.deauth_flood` | high | `f"deauth:{data['bssid_hash']}"` | `f"Deauthentication flood detected on channel {ch}: someone may be trying to knock devices off Wi-Fi."` where `ch` is `_sensing_channel()` or the text `"the sensing channel"` if None (then the sentence reads "...detected on the sensing channel: ...") | `"alert only"` | `[ev["id"]]` | copy of the burst `data` (`count`, `window_s`, `node`, `bssid_hash`, `target_hash`, `reasons`) |
| `radio.rogue_ap` | `alert.rogue_ap` | high | `f"rogue:{data['bssid_hash']}"` | `f"A network named {ssid} appeared from an unknown device ({bssid_hash}); it may be an evil twin of our Wi-Fi."` or, when `data.get("reason") == "weaker_security"`: `f"A network named {ssid} appeared with weaker security ({security}) than our own; it may be an evil twin."` | `"alert only"` | `[ev["id"]]` | copy of the rogue event `data` |

Titles: `"Deauthentication flood"` / `"Rogue access point"`. `csf=CSF_TAGS[...]` constants. `zone=None`.

### Steps
1. Implement `RadioRule.on_event` for the two types and `_sensing_channel`.
2. Write `backend/tests/test_rules_radio.py` (`FakeCtx`, `FakeState`, `monkeypatch.setattr(radio, "ROOM_YAML", tmp room.yaml with sensing: {channel: 11})`):
   - Burst event `{"count":30,"window_s":5,"node":1,"bssid_hash":"2d15081b","target_hash":"broadcast","reasons":[7]}` at 0 → one `alert.deauth_flood`, high, explanation exactly `"Deauthentication flood detected on channel 11: someone may be trying to knock devices off Wi-Fi."`, csf `["DE.CM-01","DE.AE-02"]`, `related == [ev["id"]]`.
   - Same bssid again at 10 → no second alert; at 31 → second alert; a different `bssid_hash` at 10 → alert.
   - Room yaml missing → explanation uses `"the sensing channel"`.
   - Rogue `{"ssid":"BVL-Corp","bssid_hash":"a1b2c3d4","channel":6,"security":"WPA2-Personal","expected_bssids":["2d15081b"],"reason":"unknown_bssid"}` → one `alert.rogue_ap`, high, explanation `"A network named BVL-Corp appeared from an unknown device (a1b2c3d4); it may be an evil twin of our Wi-Fi."`.
   - Rogue with `"reason":"weaker_security","security":"Open"` → explanation `"A network named BVL-Corp appeared with weaker security (Open) than our own; it may be an evil twin."`.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_rules_radio.py -q` → all pass.
- [ ] `pytest backend/tests/test_radio_hooks.py -q` still passes; `pytest` (whole repo) passes.

### How to test without hardware
`FakeCtx` as above. Sim: `py tools\inject.py radio.rogue_ap --data "{\"ssid\":\"BVL-Corp\",\"bssid_hash\":\"a1b2c3d4\",\"channel\":6,\"security\":\"WPA2-Personal\",\"expected_bssids\":[\"2d15081b\"],\"reason\":\"unknown_bssid\"}"`.

### HUMAN steps (if any)
none

### Out of scope
The scanner that produces `radio.rogue_ap` (D4.3a/b), replay (D4.4).

### Gotchas
- A replayed deauth must still raise the alert, and the dashboard shows REPLAY from the ingest origin (A6.4, B2.5); do not suppress alerts in replay.
- `radio.rogue_ap` events from the scanner carry the optional field `reason` (introduced in D4.3a); a missing `reason` is treated as `"unknown_bssid"`.

### If blocked
none expected.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D4.2b`, branch `<issue#>-D4.2b-radio-rule`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "RadioRule: deauth flood + rogue AP alerts", "check exact explanation strings and cooldown keys".

---

## D4.3a · AP scanner `radio/ap_scanner.py` (pywifi) + rogue logic
**Role:** D (Cyber/physical/radio) · **Priority:** should · **Size:** L · **Milestone:** C3 · **Hardware:** partly (Windows Wi-Fi adapter on the SOC laptop)
**Depends on:** D5.1, B1.7 (`POST /api/events`) · **Blocks:** D4.3b, D4.2b (live)
**Covers (old IDs):** D4.3 (scanner, rogue logic, `radio.yaml` real values)
**Read first:** contract §6.2 (`BVL-Corp`), §8 (do not parse `netsh`), §11.2 (`radio.rogue_ap`), §12.1; role D §D4.3

### Goal
The SOC laptop scans Wi-Fi every 10 s with `pywifi`, compares the access points with `config/radio.yaml`, and posts `radio.rogue_ap` when a protected SSID shows up with an unknown BSSID or weaker security. The rule logic is a pure function tested on Linux.

### Files
- Create: `radio/__init__.py` (empty), `radio/ap_scanner.py`, `backend/tests/test_ap_scanner.py`
- Modify: `config/radio.yaml` (real BSSID, HUMAN), `backend/requirements.txt` (append two lines, below)
- Do NOT touch: other requirements lines, `backend/bvl/core/`

### Interface (exact)
```python
# radio/ap_scanner.py  (run: .venv\Scripts\python.exe radio\ap_scanner.py [flags]; importable on Linux)
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))     # so `from bvl.privacy import ...` works
from dataclasses import dataclass

SECURITY_RANK = {"Open": 0, "WPA-Personal": 1, "WPA2-Personal": 2, "WPA3-Personal": 3}   # anything else ("Unknown") has no rank

@dataclass
class Ap:
    ssid: str; bssid: str; channel: int; security: str; rssi: int      # bssid normalised lowercase colon-separated (privacy.normalise_mac)

def freq_to_channel(freq: int) -> int
    # freq in kHz (pywifi) or MHz: if freq > 100000: freq //= 1000. 2412..2484 MHz -> (f-2407)//5 (2484 -> 14); 5000..5900 -> (f-5000)//5; else 0
def akm_to_security(akm: list[int]) -> str
    # pywifi constants: AKM_TYPE_NONE=0, WPA=1, WPAPSK=2, WPA2=3, WPA2PSK=4, UNKNOWN=5.
    # [] or [0] -> "Open"; contains 4 or 3 -> "WPA2-Personal"; contains 2 or 1 -> "WPA-Personal"; else "Unknown"
def evaluate_aps(aps: list[Ap], protected: list[dict]) -> list[dict]
    # protected = radio.yaml "protected_ssids" list of {ssid, known_bssids, security}. Returns one dict per rogue AP:
    # {"ssid", "bssid", "channel", "security", "reason", "expected_bssids"}  (raw values; hashing happens in to_event)
    # rule: for each ap whose ssid == a protected ssid (exact, case-sensitive):
    #   bssid not in the normalised known_bssids -> reason "unknown_bssid"
    #   elif both securities are ranked and SECURITY_RANK[ap.security] < SECURITY_RANK[expected] -> reason "weaker_security"
    #   else not rogue.   (Unknown BSSID wins when both apply.)
def to_event(rogue: dict) -> dict
    # {"type":"radio.rogue_ap","layer":"radio","severity":"medium","source":"radio","title":f"Possible rogue AP for {ssid}",
    #  "data":{"ssid","bssid_hash":hash_mac(bssid),"channel","security","expected_bssids":[hash_mac(b) for b in expected],"reason"}}
def to_summary(aps: list[Ap], protected: list[dict], own: dict) -> list[dict]
    # [{"ssid","bssid_hash","known": bool (ssid protected and bssid known),"channel"}] for contract §14 radio.aps
def scan_pywifi(wait_s: float = 4.0) -> list[Ap]        # imports pywifi INSIDE the function
def main(argv=None) -> int
```
CLI flags: `--backend {auto,pywifi,wlanapi}` (default `auto`: pywifi first, wlanapi (D4.3b) if pywifi raises or returns nothing twice in a row), `--interval 10` (seconds between scans), `--once`, `--url http://127.0.0.1:8000`, `--dry-run` (print events instead of POST), `--show-protected` (print the **raw** BSSID, channel and security of APs whose SSID is protected, for filling `radio.yaml`; local console only, never paste it publicly).

HTTP: `POST {url}/api/events` with header `Authorization: Bearer <BVL_TOKEN>` (token from env or `.env`, same parsing as `privacy.get_salt`, key `BVL_TOKEN`) and the event dict from `to_event`. Dedupe: post the same `bssid_hash` at most once per 60 s. **AP summary** for the state's `radio.aps`: the scanner sends `POST {url}/api/radio/aps` (contract §12.1, token required) with `{"aps": to_summary(...)}` every scan, and treats HTTP 404/405 as "not implemented yet" (log once at INFO, keep going) until B1.7b is merged.

`backend/requirements.txt`: append `pywifi==1.1.12` and `comtypes==1.4.8; sys_platform == "win32"` (pywifi needs comtypes on Windows). Verify both versions exist with `pip index versions <name>`; use the newest if these do not.

### Steps
1. Implement the pure functions and the loop. Importing `pywifi`/`comtypes` only inside `scan_pywifi`. Signal handling: `KeyboardInterrupt` exits 0.
2. `scan_pywifi`: `wifi = pywifi.PyWiFi(); iface = wifi.interfaces()[0]; iface.scan(); time.sleep(wait_s); results = iface.scan_results()`; each result has `.ssid`, `.bssid`, `.freq`, `.signal`, `.akm`. Skip entries with empty SSID or unparsable BSSID (`normalise_mac` raises `ValueError`). Verify the attribute names against the installed pywifi version.
3. Fill `config/radio.yaml` real values (HUMAN, step 6). Do not remove `own_devices`.
4. Write `backend/tests/test_ap_scanner.py` (import with `sys.path.insert(0, <repo>)`: `from radio import ap_scanner`; `monkeypatch.setenv("BVL_SALT","testsalt")`):
   - `freq_to_channel(2437000) == 6`, `freq_to_channel(2412) == 1`, `freq_to_channel(2462000) == 11`, `freq_to_channel(5180000) == 36`, `freq_to_channel(0) == 0`.
   - `akm_to_security([]) == "Open"`, `[4] == "WPA2-Personal"`, `[2] == "WPA-Personal"`, `[5] == "Unknown"`.
   - `protected = [{"ssid":"BVL-Corp","known_bssids":["AA:BB:CC:DD:EE:FF"],"security":"WPA2-Personal"}]`.
     - Our AP (bssid `aa:bb:cc:dd:ee:ff`, WPA2-Personal) → `[]`.
     - Same SSID, bssid `de:ad:be:ef:00:01`, WPA2-Personal → one rogue, `reason == "unknown_bssid"`.
     - Same SSID, our bssid, security `Open` → one rogue, `reason == "weaker_security"`.
     - Same SSID, other bssid, `Open` → one rogue, `reason == "unknown_bssid"`.
     - Other SSID `"Cafe"` any bssid → `[]`; SSID `"bvl-corp"` (different case) → `[]`.
     - Same SSID, our bssid, security `"Unknown"` → `[]` (cannot compare).
   - `to_event(rogue)` → `data["bssid_hash"] == hash_mac("de:ad:be:ef:00:01")`, `data["expected_bssids"] == ["2d15081b"]`, and `find_raw_macs(json.dumps(event)) == []`.
   - `to_summary` marks our AP `known True`, the clone `known False`, with hashed ids only.
   - `main(["--once","--dry-run","--backend","pywifi"])` with `monkeypatch.setattr(ap_scanner, "scan_pywifi", lambda wait_s=4.0: [clone_ap])` prints one event JSON line to stdout (use `capsys`) and returns 0.
5. HUMAN checks below.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_ap_scanner.py -q` → all pass on Linux.
- [ ] `python -c "import sys; sys.path.insert(0,'.'); import radio.ap_scanner"` works on Linux (no pywifi installed).
- [ ] `pytest` (whole repo) passes.
- [ ] HUMAN: on the SOC laptop, `.venv\Scripts\python.exe radio\ap_scanner.py --once --dry-run --show-protected` lists the real `BVL-Corp` hotspot with its BSSID; then with a teammate's phone hotspot also named `BVL-Corp`, a `radio.rogue_ap` line is printed for the clone only.
- [ ] HUMAN: `config/radio.yaml` `known_bssids` contains the real hotspot BSSID (placeholder `aa:bb:cc:dd:ee:ff` gone) and `own_devices` has the node MACs from A (or is left with a note if A has not provided them).

### How to test without hardware
The pure-function tests and the monkeypatched `main` test. Live pipeline in sim: inject `radio.rogue_ap` as in D4.2b.

### HUMAN steps (if any)
1. **Windows 11 (24H2 and later) needs Location services ON** for apps to read Wi-Fi scan results: Settings, Privacy & security, Location: turn on "Location services" and "Let desktop apps access your location". Without it the scan returns an empty list. Check this on the SOC laptop first.
2. `.venv\Scripts\python.exe -m pip install -r backend\requirements.txt`.
3. Join the laptops to the hotspot `BVL-Corp` (contract §6.2), run `radio\ap_scanner.py --once --dry-run --show-protected`, copy the BSSID into `config/radio.yaml` `known_bssids` (lowercase, colons), set `security` to what the hotspot really uses (usually `WPA2-Personal`).
4. Demo rehearsal: a teammate turns on **their own phone hotspot named `BVL-Corp`** (a made-up SSID we own; legal) and the scanner must flag it within 20 s. Re-check the BSSID after the hotspot restarts (phone hotspots can change it).

### Out of scope
The `wlanapi` fallback (D4.3b), the rule (D4.2b), the replay (D4.4), B's `radio.aps` endpoint.

### Gotchas
- Do **not** parse `netsh wlan show networks` (output is translated on non-English Windows, contract §8). `--show-protected` uses pywifi only.
- pywifi bssid strings can come without colons or in uppercase: always `normalise_mac`.
- `iface.scan()` is asynchronous: sleep `wait_s` before reading results; scanning too often disturbs the SOC's own Wi-Fi: keep 10 s.
- A venue Wi-Fi with the same SSID never matches (we only protect `BVL-Corp`).
- Raw BSSIDs are bystander MACs: they live only in memory and the local console, never in events or logs.

### If blocked
pywifi fails or returns nothing on the SOC laptop: D4.3b (`wlanapi` fallback). Still nothing: demo the rogue AP from sim (`tools/inject.py radio.rogue_ap`) and say so.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D4.3a`, branch `<issue#>-D4.3a-ap-scanner`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "ap_scanner (pywifi) + rogue/evil-twin logic + tests", "check the rule table and that no raw BSSID is emitted".

---

## D4.3b · AP scanner fallback: ctypes `wlanapi.dll`
**Role:** D (Cyber/physical/radio) · **Priority:** should · **Size:** L · **Milestone:** C3 · **Hardware:** partly (Windows only to run; parsing is tested on Linux)
**Depends on:** D4.3a · **Blocks:** none
**Covers (old IDs):** D4.3 (fallback)
**Read first:** contract §8; role D §D4.3, "When you are blocked"; card D4.3a

### Goal
If `pywifi` does not work on the SOC laptop, `ap_scanner.py --backend wlanapi` scans through the native Windows WLAN API (`WlanScan` + `WlanGetNetworkBssList`) with the same output type (`list[Ap]`).

### Files
- Create: `radio/wlanapi_scan.py`, `backend/tests/test_wlanapi_scan.py`
- Modify: `radio/ap_scanner.py` (add `scan_wlanapi` wrapper used by `--backend wlanapi` and the `auto` fallback)
- Do NOT touch: the rogue logic in `ap_scanner.py`

### Interface (exact)
```python
# radio/wlanapi_scan.py  (ctypes Structure definitions are fine on Linux; call windll/WinDLL ONLY inside scan())
import ctypes
from ctypes import Structure, c_ulong, c_ubyte, c_long, c_ushort, c_ulonglong, c_uint32, c_bool
class DOT11_SSID(Structure):  _fields_ = [("uSSIDLength", c_ulong), ("ucSSID", c_ubyte * 32)]
class WLAN_RATE_SET(Structure): _fields_ = [("uRateSetLength", c_ulong), ("usRateSet", c_ushort * 126)]
class WLAN_BSS_ENTRY(Structure):
    _fields_ = [("dot11Ssid", DOT11_SSID), ("uPhyId", c_ulong), ("dot11Bssid", c_ubyte * 6), ("dot11BssType", c_uint32),
                ("dot11BssPhyType", c_uint32), ("lRssi", c_long), ("uLinkQuality", c_ulong), ("bInRegDomain", c_bool),
                ("usBeaconPeriod", c_ushort), ("ullTimestamp", c_ulonglong), ("ullHostTimestamp", c_ulonglong),
                ("usCapabilityInformation", c_ushort), ("ulChCenterFrequency", c_ulong), ("wlanRateSet", WLAN_RATE_SET),
                ("ulIeOffset", c_ulong), ("ulIeSize", c_ulong)]
# followed in memory by WLAN_BSS_LIST: dwTotalSize (c_ulong), dwNumberOfItems (c_ulong), then dwNumberOfItems x WLAN_BSS_ENTRY
def parse_bss_list(buf: bytes) -> list[dict]
    # pure: reads dwNumberOfItems at offset 4 and the entries from offset 8 (use ctypes.sizeof(WLAN_BSS_ENTRY)); returns
    # [{"ssid": str (utf-8, errors="replace"), "bssid": "aa:bb:cc:dd:ee:ff", "rssi": int (lRssi), "freq_khz": int (ulChCenterFrequency),
    #   "privacy": bool (usCapabilityInformation & 0x0010)}]
def scan(wait_s: float = 4.0) -> list[dict]
    # Windows only: WlanOpenHandle(2, None, byref(negotiated), byref(handle)); WlanEnumInterfaces -> first interface GUID;
    # WlanScan(handle, byref(guid), None, None, None); time.sleep(wait_s);
    # WlanGetNetworkBssList(handle, byref(guid), None, 3 /*dot11_BSS_type_any*/, False, None, byref(pList));
    # copy ctypes.string_at(pList, size) where size = pList.dwTotalSize; parse_bss_list(copy); WlanFreeMemory; WlanCloseHandle.
    # Non-Windows: raise RuntimeError("wlanapi only on Windows")
```
`ap_scanner.scan_wlanapi(wait_s=4.0) -> list[Ap]`: calls `wlanapi_scan.scan`, converts each dict to `Ap` (`channel = freq_to_channel(freq_khz)`, `security = "Unknown-Secured"` if `privacy` else `"Open"`, skip entries with empty ssid). Because `WlanGetNetworkBssList` has no auth/cipher info, `"Unknown-Secured"` is **not ranked** (D4.3a rule treats unranked as "cannot compare"): this fallback detects **unknown BSSID** clones and **open** clones of a secured network, not a WPA2-to-WPA clone. State this limit in the module docstring.

### Steps
1. Write `radio/wlanapi_scan.py` (structures from memory: verify field order and sizes against Microsoft docs for `WLAN_BSS_ENTRY` / `WLAN_BSS_LIST`; do not trust the layout above blindly).
2. Add `scan_wlanapi` and wire the `auto`/`wlanapi` branches in `main` of `ap_scanner.py`.
3. Write `backend/tests/test_wlanapi_scan.py`: build a buffer in the test with `WLAN_BSS_ENTRY` instances filled by the test (`ssid b"BVL-Corp"`, bssid `de:ad:be:ef:00:01`, `lRssi=-55`, `ulChCenterFrequency=2437000`, `usCapabilityInformation=0x0431`) plus a second entry with capability `0x0401` (privacy bit clear, SSID `b"Cafe"`); header `dwTotalSize`, `dwNumberOfItems=2`; call `parse_bss_list(bytes(buf))`; assert both entries, `privacy` True/False, `bssid == "de:ad:be:ef:00:01"`, `freq_khz == 2437000`. Also: `scan()` on Linux raises `RuntimeError` (`@pytest.mark.skipif(sys.platform == "win32", ...)`), and a Windows-only smoke test `scan(wait_s=0.1)` returns a list (`@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")`).
4. HUMAN: on the SOC laptop `.venv\Scripts\python.exe radio\ap_scanner.py --backend wlanapi --once --dry-run --show-protected` lists the same hotspot as the pywifi run.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_wlanapi_scan.py -q` → pass on Linux (Windows test skipped).
- [ ] `python -c "import sys; sys.path.insert(0,'.'); import radio.wlanapi_scan"` works on Linux.
- [ ] HUMAN: the Windows run of step 4 prints at least the SOC's own hotspot; a clone with the same SSID and a different BSSID yields a `radio.rogue_ap` line.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
`parse_bss_list` on a synthetic buffer (above).

### HUMAN steps (if any)
Step 4; Location services must be on (D4.3a HUMAN step 1).

### Out of scope
Security-level detection beyond the privacy bit, `netsh` parsing (forbidden).

### Gotchas
- `WlanGetNetworkBssList` memory must be freed with `WlanFreeMemory`; always close the handle (try/finally).
- Use `ctypes.WinDLL("wlanapi.dll")` and set `argtypes`/`restype` for every call (64-bit pointers).
- Windows 11 24H2+ requires Location services (same as pywifi).
- The last resort named in the role file (`netsh` parsing limited to English Windows) is **not** part of this card; prefer the sim fallback.

### If blocked
Neither backend works: show the rogue AP from sim and say so.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D4.3b`, branch `<issue#>-D4.3b-wlanapi-fallback`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "wlanapi.dll fallback scanner + parser test", "check struct layout against MS docs".

---

## D3.4 · USB storage block/unblock + `usb_monitor_release.ps1`
**Role:** D (Cyber/physical/radio) · **Priority:** stretch · **Size:** M · **Milestone:** C3 · **Hardware:** yes (elevated DESK-01)
**Depends on:** D3.1, C1.11, C1.7 (state.json and `release.ps1`, R2) · **Blocks:** none
**Covers (old IDs):** D3.4
**Read first:** contract §12.2 (`capabilities`), §18.11; role D §D3.4; resolution R2; role C §C-1.3

### Goal
The `usb_monitor` module can switch the Windows USB mass-storage driver off and on (`usb_block` / `usb_unblock`), and a script restores it, so a blocked laptop never stays blocked.

### Files
- Create: `agent/modules/usb_monitor_release.ps1`
- Modify: `agent/modules/usb_monitor.py` (add commands), `agent/tests/test_usb_monitor.py` (add tests)
- Do NOT touch: `agent/release.ps1` (C owns it; it runs every `agent/modules/*_release.ps1`, R2), `agent/desk_agent.py`

### Interface (exact)
Registry: key `HKLM\SYSTEM\CurrentControlSet\Services\USBSTOR`, value `Start` (REG_DWORD): `3` = allow (default), `4` = disabled (blocks **newly inserted** sticks; already mounted ones keep working). Needs the elevated agent.
State file: `agent/state.json` (C also writes it; read-modify-write the whole JSON and keep other keys). Key written by D: `usbstor_start_prev` (int).
```python
STATE_PATH = Path(__file__).resolve().parents[1] / "state.json"     # tests monkeypatch
USBSTOR_KEY = r"SYSTEM\CurrentControlSet\Services\USBSTOR"
def _winreg(): import winreg; return winreg          # tests monkeypatch; import ONLY inside this function (Linux-safe)
def usb_block(args: dict) -> tuple[bool, str]
    # read current Start (default 3 if missing); if "usbstor_start_prev" not already in state.json: save it; set Start=4
    # return (True, "USBSTOR Start <old> -> 4: new USB storage blocked"); on OSError/PermissionError -> (False, f"cannot write registry: {e} (agent elevated?)")
def usb_unblock(args: dict) -> tuple[bool, str]
    # restore Start to state.json "usbstor_start_prev" (default 3), then delete that key from state.json
    # return (True, "USBSTOR Start restored to <n>"); errors as above
# UsbMonitor.commands() now returns {"usb_block": usb_block, "usb_unblock": usb_unblock}
```
`agent/modules/usb_monitor_release.ps1` (exact behaviour; run elevated; C's `release.ps1` calls it):
```powershell
$ErrorActionPreference = "Stop"
$statePath = Join-Path $PSScriptRoot "..\state.json"
$prev = 3
$state = $null
if (Test-Path $statePath) {
    $state = Get-Content $statePath -Raw | ConvertFrom-Json
    if ($null -ne $state.usbstor_start_prev) { $prev = [int]$state.usbstor_start_prev }
}
Set-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\USBSTOR" -Name "Start" -Value $prev -Type DWord
if ($null -ne $state -and $null -ne $state.usbstor_start_prev) {
    $state.PSObject.Properties.Remove("usbstor_start_prev")
    $state | ConvertTo-Json -Depth 10 | Set-Content $statePath
}
Write-Host "USBSTOR Start restored to $prev"
```

### Steps
1. Add the two functions and the `commands()` result; no `winreg` import at module top.
2. Tests (add to `agent/tests/test_usb_monitor.py`): a fake `winreg` object (class with `HKEY_LOCAL_MACHINE`, `KEY_READ`, `KEY_SET_VALUE`, `REG_DWORD`, `OpenKey` (context manager), `QueryValueEx`, `SetValueEx`, storing `Start` in a dict) via `monkeypatch.setattr(usb_monitor, "_winreg", lambda: fake)`; `monkeypatch.setattr(usb_monitor, "STATE_PATH", tmp_path/"state.json")` with initial content `{"other": 1}`:
   - Start=3: `usb_block({})` → `(True, ...)`, fake `Start == 4`, state.json has `usbstor_start_prev == 3` and still `other == 1`.
   - Calling `usb_block({})` twice keeps `usbstor_start_prev == 3` (does not overwrite with 4).
   - `usb_unblock({})` → `(True, ...)`, `Start == 3`, `usbstor_start_prev` removed, `other` kept.
   - `usb_unblock({})` with no state key → restores `3`.
   - A fake raising `PermissionError` → `(False, msg containing "elevated")`.
   - `UsbMonitor("H", {}, lambda e: None).commands().keys() == {"usb_block", "usb_unblock"}`.
3. Syntax-check the script if PowerShell is available: `pwsh -NoProfile -Command "$null = [scriptblock]::Create((Get-Content -Raw agent/modules/usb_monitor_release.ps1))"`; otherwise HUMAN.
4. HUMAN verification (below).

### Acceptance criteria (all must pass)
- [ ] `pytest agent/tests/test_usb_monitor.py -q` → all pass (old D3.1 tests included).
- [ ] `pytest` (whole repo) passes.
- [ ] HUMAN, on DESK-01 in an **elevated** PowerShell with **our own stick**: `Get-ItemProperty HKLM:\SYSTEM\CurrentControlSet\Services\USBSTOR -Name Start` prints `Start : 3`; after `py -c "import sys; sys.path.insert(0,'agent'); from modules.usb_monitor import usb_block; print(usb_block({}))"` it prints `Start : 4` and a **newly plugged** stick does not mount (no drive letter); after `agent\modules\usb_monitor_release.ps1` it prints `Start : 3` again and re-plugging mounts the stick; `agent\state.json` no longer has `usbstor_start_prev`.
- [ ] HUMAN: C's `agent\release.ps1` (once it exists) also restores it (R2).

### How to test without hardware
Fake `winreg` and `STATE_PATH` as above.

### HUMAN steps (if any)
Step 4 and the acceptance run on DESK-01. If the laptop is left blocked, run `agent\modules\usb_monitor_release.ps1` or: `Set-ItemProperty HKLM:\SYSTEM\CurrentControlSet\Services\USBSTOR -Name Start -Value 3`.

### Out of scope
Automatically calling `usb_block` from `UsbVsBodyRule` (not specified; the commands are available for manual/backend use), a dashboard button.

### Gotchas
- Blocking affects newly inserted sticks only; stick already mounted stays usable.
- Without elevation the registry write fails: return `(False, ...)`, never raise.
- Never leave DESK-01 blocked after tests (contract §22: no laptop left isolated/locked down).
- `winreg` exists only on Windows: keep the import inside `_winreg()`.

### If blocked
Skip (stretch): the demo works with `lock` only.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D3.4`, branch `<issue#>-D3.4-usb-block`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "usb_block/usb_unblock commands + release script", "check state.json handling and the release script on DESK-01".

---

## D4.4 · `tools/radio_replay.py` (+ `--synthetic`)
**Role:** D (Cyber/physical/radio) · **Priority:** should · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** B1.7 (`POST /api/ingest/lines`); A6.1 (recording format) for real recordings · **Blocks:** D7.1
**Covers (old IDs):** D4.4
**Read first:** contract §10.2, §12.1 (`/api/ingest/lines`), §18 items 1, 3; role D §D4.4; role A §A6.1

### Goal
Replay a recorded (or clearly labelled synthetic) deauth flood through the real pipeline, with `origin: "replay"` so the dashboard shows REPLAY, without transmitting anything.

### Files
- Create: `tools/radio_replay.py`, `tools/tests/test_radio_replay.py`
- Modify: none
- Do NOT touch: `tools/replay.py` (A), `tools/record_raw.py` (A)

### Interface (exact)
```
py tools\radio_replay.py --file recordings\radio-deauth.jsonl [--speed 1.0] [--url http://127.0.0.1:8000] [--batch 10] [--dry-run]
py tools\radio_replay.py --synthetic [--dry-run]
```
Recording format (A6.1): JSONL, one object per line `{"t": <recv_ts float>, "port": "COM5", "line": "MGMT,1,...."}`. Only objects whose `line` starts with `MGMT,` or `MGMTSUM,` (also `LOG,`) are replayed; others (CSI, HB) are skipped.
```python
def load_recording(path: str) -> list[tuple[float, str]]       # [(t, line)] for kept lines, sorted by t; skips blank/garbled JSON lines
def synthetic_lines(node: int = 1, count: int = 60, rate_hz: int = 20) -> list[tuple[float, str]]
    # [(offset_s, line)]: first (0.0, "LOG,<node>,I,synthetic radio replay (not a real attack)"), then `count` lines
    # (i/rate_hz, "MGMT,<node>,<ts_us>,DEAUTH,-50,ff:ff:ff:ff:ff:ff,02:00:00:00:00:02,02:00:00:00:00:02,7") with ts_us = 1_000_000 + i*50_000,
    # then (count/rate_hz + 0.1, "MGMTSUM,<node>,<ts_us>,<count>,0,0"). 60 lines at 20/s = 3 s: above the threshold 30 in 5 s.
def post_lines(url, token, lines, post=None) -> int
    # post defaults to httpx.post; calls post(f"{url}/api/ingest/lines", headers={"Authorization": f"Bearer {token}"},
    #   json={"lines": lines, "origin": "replay"}, timeout=5.0); returns resp.json()["accepted"]
def run(items, url, token, speed, batch, post=None, sleep=time.sleep, dry_run=False) -> int   # paces by timestamp deltas / speed, batches of `batch` lines; returns total accepted
def main(argv=None) -> int
```
Synthetic MACs use the locally-administered prefix `02:00:00:00:00:..` (no real device). Token from env/`.env` key `BVL_TOKEN` (same parser as `privacy.get_salt`; write a small local `_get_env_value(key)` helper in the tool, stdlib only). Exit code 2 and a message if neither `--file` nor `--synthetic` is given, or the file has no usable lines.

Console banner (always printed first): `REPLAY: sending <n> recorded radio lines to <url> (origin=replay). Nothing is transmitted over the air.` For `--synthetic`: `SYNTHETIC replay: generated lines, not a real attack. Say so on stage.`

### Steps
1. Implement with stdlib + `httpx` (already in requirements). `post` and `sleep` are injectable for tests; `--dry-run` prints each batch's lines instead of POSTing.
2. Tests `tools/tests/test_radio_replay.py` (pytest, no network):
   - `load_recording` on a tmp JSONL containing `CSI,...`, `HB,...`, two `MGMT` lines, one `MGMTSUM`, a blank line and a broken JSON line → returns only the 3 radio lines in `t` order.
   - `synthetic_lines()` has 1 + 60 + 1 entries; the 2nd entry equals `(0.0, "MGMT,1,1000000,DEAUTH,-50,ff:ff:ff:ff:ff:ff,02:00:00:00:00:02,02:00:00:00:00:02,7")`; offsets non-decreasing; all lines start with `LOG,`/`MGMT,`/`MGMTSUM,`.
   - `run` with a fake `post` capturing `(url, payload)` and `sleep` capturing delays: 25 synthetic lines with `batch=10` → 3 POSTs of sizes 10, 10, 5; every payload has `origin == "replay"`; `speed=2.0` halves the recorded delays (assert the sum of captured sleeps is about half of the span, tolerance 1e-6); with `dry_run=True` no `post` call.
   - `post_lines("http://x", "abc", ["L"], post=fake)` calls `fake` once with url `http://x/api/ingest/lines`, `headers == {"Authorization": "Bearer abc"}` and `json == {"lines": ["L"], "origin": "replay"}` (the fake returns an object whose `.json()` gives `{"accepted": 1}`).
   - `main(["--synthetic","--dry-run"])` returns 0 and prints the SYNTHETIC banner (`capsys`); `main([])` returns 2.
3. HUMAN (before the event, at home): record a real flood for the stage replay. **Legal and safety rule (§18.1, §18.3): never transmit deauth at the venue; the only allowed live deauth test is at home or before the event, against our own hotspot and our own phone.** If you do not run such a test, skip recording: the synthetic mode is the stage fallback and must be announced as simulated. Recording: run A's `tools\record_raw.py` while the (home) test happens, save as `recordings/radio-deauth.jsonl`; check it with `py tools\radio_replay.py --file recordings\radio-deauth.jsonl --dry-run`. The recording contains raw MACs: do not commit it unless it only has our own devices (own phone, own laptop); otherwise keep it local.
4. HUMAN, rehearsal (SOC laptop, backend in live mode): `py tools\radio_replay.py --synthetic`; expected: dashboard shows REPLAY badge, `radio.deauth_burst` and `alert.deauth_flood` within ~4 s.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_radio_replay.py -q` → all pass.
- [ ] `py tools\radio_replay.py --synthetic --dry-run` prints the SYNTHETIC banner and 62 lines, exit code 0.
- [ ] `grep -n "esp_wifi_80211_tx\|scapy\|Dot11Deauth\|aireplay\|mdk4" tools/radio_replay.py` finds nothing (replay never transmits).
- [ ] HUMAN: rehearsal step 4 shows `alert.deauth_flood` with the REPLAY badge on the dashboard (B2.5 and A6.4 provide the badge).

### How to test without hardware
Fully testable with fakes and `--dry-run`; end-to-end needs the running backend (HUMAN step 4) with A's hook calling `handle_mgmt_record` (R1).

### HUMAN steps (if any)
Steps 3 and 4. On stage say "replay" out loud (contract §18.3).

### Out of scope
Recording tool (A6.1), replaying CSI (A6.2), any radio transmission.

### Gotchas
- The recorded `MGMT` lines hold raw MACs; the backend hashes them on ingestion. Do not paste recordings in public places; never commit recordings: `recordings/` is gitignored and shared via the team drive (contract §7, R4, §18.7). Own phone and own hotspot only.
- `origin: "replay"` is mandatory for every POST, otherwise the dashboard would show live radio data.
- Pace by the recording's `t` deltas (receive time) divided by `--speed`; batch lines that share the same wait.

### If blocked
Backend not up: `--dry-run` for the tests, then the sim path (`tools/inject.py radio.deauth_burst`) to show the alert.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D4.4`, branch `<issue#>-D4.4-radio-replay`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "radio_replay: recording + synthetic replay via ingest/lines origin=replay", "check the banners and that nothing transmits".

---

## D5.3 · `tools/purge.py --days 30`
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** S · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** none (B's recorder writes `data/events-YYYYMMDD.jsonl`, A's recorder writes `recordings/*.jsonl`; the tool works on any files) · **Blocks:** D5.4, D7.1
**Covers (old IDs):** D5.3
**Read first:** contract §7 (`data/`, `recordings/`), §18.7 (retention <= 30 days)

### Goal
One command deletes event logs and recordings older than N days (default 30), with a dry run, so the retention promise of §18.7 is real.

### Files
- Create: `tools/purge.py`, `tools/tests/test_purge.py`
- Modify: none
- Do NOT touch: anything under `data/` or `recordings/` by hand

### Interface (exact)
```
py tools\purge.py --days 30            # delete *.jsonl older than 30 days in data/ and recordings/ (default dirs)
py tools\purge.py --days 30 --dry-run  # only list
py tools\purge.py --days 7 --dirs data # only these dirs (relative to --root)
py tools\purge.py --root C:\path\repo  # default: repo root = parent of tools/
```
```python
def purge(root: Path, days: int, dirs=("data", "recordings"), dry_run: bool = False, now: float | None = None) -> tuple[int, int]
    # walks root/<dir> recursively; candidates = files whose name ends with ".jsonl" and whose mtime < now - days*86400
    # deletes them unless dry_run; returns (file_count, byte_count). Missing dirs are skipped. Never touches other file types
    # (.gitkeep, .json, .yaml, ...) and never leaves `root` (resolve paths; skip symlinks).
def main(argv=None) -> int
```
Output: one line per candidate `purge <relative path> (<age> days old, <size> bytes)` (prefix `would purge` with `--dry-run`), then a final line `purged <n> file(s), <b> bytes` (dry run: `would purge <n> file(s), <b> bytes`). `--days` must be an integer >= 1 (argparse error, exit code 2, otherwise: `--days 0` would delete everything). Exit 0 otherwise.

### Steps
1. Implement with `argparse`, `pathlib`, `os`, `time`. Standard library only.
2. Tests (`tools/tests/test_purge.py`, using `tmp_path` and `os.utime`): create `data/events-20240101.jsonl` (mtime 40 days ago), `data/events-new.jsonl` (1 day ago), `recordings/old.jsonl` (31 days ago), `recordings/keep.jsonl` (29 days ago), `data/.gitkeep` (100 days ago), `data/notes.txt` (100 days ago): `purge(tmp_path, 30)` returns `(2, <sum of the two sizes>)`; the two old `.jsonl` files are gone; all others exist. With `dry_run=True` nothing is deleted but the return value is the same. A missing `recordings/` dir does not fail. `main(["--days","0"])` raises `SystemExit` with code 2. `main(["--root", str(tmp_path), "--days", "30"])` returns 0 and prints `purged 2 file(s)` (use `capsys`).

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_purge.py -q` → all pass.
- [ ] `py tools\purge.py --days 30 --dry-run` on the real repo exits 0 and lists nothing from files younger than 30 days.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
`tmp_path` tests above.

### HUMAN steps (if any)
Optional: before the demo, run `py tools\purge.py --days 30 --dry-run` on the SOC laptop and keep the output for the privacy slide.

### Out of scope
Scheduling the purge (run it by hand or at preflight), purging anything except `.jsonl`.

### Gotchas
- `recordings/` holds the stage fallback: a recording older than 30 days would be deleted: re-record before an event if the repo is older.
- `mtime` is the age; do not parse dates out of file names.
- On Windows, files open in another process cannot be deleted: catch `PermissionError`, print `skip <path>: in use` and continue (exit 0).

### If blocked
none expected.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D5.3`, branch `<issue#>-D5.3-purge`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "retention purge tool + tests", "check the dry run and that only .jsonl is touched".

---

## D5.4 · `docs/privacy.md`
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** S · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** D5.1, D5.3 · **Blocks:** D7.1
**Covers (old IDs):** D5.4
**Read first:** contract §18; card D5.1 (hashing), card D5.3 (purge); role D §D-5 (D5.4 line)

### Goal
A one-page privacy note the pitcher can read from, matching what the code really does.

### Files
- Create: `docs/privacy.md`, `backend/tests/test_privacy_doc.py`
- Modify: none
- Do NOT touch: contract §18

### Interface (exact)
`docs/privacy.md`, at most 70 lines, language: plain English, no marketing tone. Required headings, in this order (level-2):
1. `## What we collect`: presence per zone and a people count at the door; the holder name of a badge swipe (demo cards only); hashed radio addresses (MAC), hashed badge UIDs and hashed USB volume serials; events from our own laptops (login, lock, USB, upload spikes).
2. `## What we do not collect`: no images, no audio, no identification of people from Wi-Fi/radio, no gait or breathing identification, no emotion or stress inference (prohibited at work by the EU AI Act, Art. 5), no payloads of other people's Wi-Fi traffic (management-frame headers only, §18.5), no tracking of bystander devices over time.
3. `## How identifiers are protected`: `sha256(BVL_SALT + normalised value)` first 8 hex characters, done at ingestion (before storing or showing); MAC normalised to lowercase with colons, UID to uppercase hex; the salt lives in `.env`, never in git; own devices are shown by name (`config/radio.yaml`); the radio and badge hooks emit only hashes.
4. `## Retention`: at most 30 days; `py tools\purge.py --days 30` deletes event logs and recordings older than that.
5. `## Where the data lives`: on the SOC laptop only; processing on site; no cloud; the repo is public so it holds no personal data (only demo badges).
6. `## Legal basis and proportionality (GDPR)`: purpose limitation (physical-access and logical-access consistency check); data minimisation (counts and hashes, no identities from radio); storage limitation (30 days); transparency (the sign below); security (token auth, local network). One sentence each, no legal claims of compliance: say "designed to support".
7. `## Employee information sign`: the exact text from card D0.1 in a quote block.
8. `## Honest limits`: hashing with a short digest is pseudonymisation, not anonymisation; the salt must stay secret; a replayed recording is labelled REPLAY; recordings contain raw radio addresses and are kept local.

`backend/tests/test_privacy_doc.py`: the file exists; has at most 70 lines; contains all 8 headings in order; contains the strings `30 days`, `sha256`, `Art. 5`, `tools\purge.py`, `Wi-Fi sensing`; contains no match of `find_raw_macs` (no raw MAC examples: write hashes only); contains no email address (`@`).

### Steps
1. Write the doc from the facts above; if the code differs (e.g. different digest length), update the doc to match the code, not the other way round.
2. Write the test; run it.
3. Ask the pitcher to read it aloud once (HUMAN) and fix unclear sentences.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_privacy_doc.py -q` → pass.
- [ ] `pytest` (whole repo) passes.
- [ ] The pitcher confirms in chat that it fits in 60 seconds.

### How to test without hardware
The pytest above.

### HUMAN steps (if any)
Pitcher read-through (step 3).

### Out of scope
Legal advice, a full DPIA, the CSF slide (D6.4).

### Gotchas
- Never claim "anonymous" or "GDPR compliant": say "pseudonymised" and "designed to support".
- Do not copy real MACs/UIDs into the doc (public repo).

### If blocked
none expected.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D5.4`, branch `<issue#>-D5.4-privacy-doc`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "1-page privacy note + doc test", "check every statement matches the code (hashing, 30 days)".

---

## D6.3 · CSF tag audit test over all rules
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** D6.2, D2.4, D3.2, D4.2b · **Blocks:** D6.4
**Covers (old IDs):** D6.3
**Read first:** contract §11.2 (alert catalogue), §13.2, §24.2; card D6.2

### Goal
A test that fails whenever any rule (A, B, C or D) raises an alert without the CSF ids the contract prescribes, so tagging cannot drift.

### Files
- Create: `backend/tests/test_csf_tags.py`
- Modify: none (if another role's rule fails the audit, tell its owner in the group chat; do not edit their file)
- Do NOT touch: other roles' rule files

### Interface (exact)
`backend/tests/test_csf_tags.py` implements:
```python
RULES_DIR = Path(__file__).resolve().parents[1] / "bvl" / "rules"
CONTRACT = Path(__file__).resolve().parents[2] / "docs" / "00-SHARED-CONTRACT.md"
def contract_tags() -> dict[str, list[str]]
    # parse the table under "### 24.2" up to "### 24.3": for each row "| <events> | <ids> |", events = backticked tokens starting "alert." (skip rows without any),
    # ids = backticked tokens matching ^(GV|ID|PR|DE|RS|RC)\.[A-Z]{2}(-\d{2})?$ in order. Returns {"alert.tailgate": ["PR.AA-06","DE.CM-02","DE.AE-03"], ...}
def alert_calls(path: Path) -> list[tuple[int, str | None, ast.AST | None]]
    # ast.parse the file; for every ast.Call whose func is an ast.Attribute named "alert" return (lineno, first positional arg if it is a str constant else None, value of keyword "csf" or None)
def resolve_csf(node, module_tree) -> list[str] | None
    # ast.List of str constants -> list; ast.Name -> module-level assignment `NAME = [...]` ; ast.Subscript(Name, str constant) -> module-level dict literal `NAME = {"k": [...]}` -> value list; else None
```
Tests:
1. `test_contract_table_parses`: `contract_tags()` has the 8 D alerts (`alert.tailgate`, `alert.ghost`, `alert.after_hours`, `alert.badge_denied`, `alert.linger`, `alert.usb_intrusion`, `alert.deauth_flood`, `alert.rogue_ap`) plus the C/A ones (`alert.login_no_body`, `alert.unlock_no_body`, `alert.bruteforce`, `alert.exfiltration`, `alert.sensing_blinded`, `alert.node_offline`).
2. `test_every_alert_call_is_tagged` (parametrised over every `*.py` in `RULES_DIR` except `__init__.py`): for each `.alert(` call: the first argument is a string literal starting `alert.` and listed in `contract_tags()`; a `csf=` keyword exists; `resolve_csf` returns a list; that list **equals** `contract_tags()[type]` (same ids, same order); every id passes `bvl.csf.check`.
3. `test_d_alerts_all_present`: across the D files (`badge_vs_body.py`, `usb_vs_body.py`, `radio.py`) every one of the 8 D alert types appears in at least one `.alert(` call.
4. `test_csf_unknown_id_rejected`: `bvl.csf.check(["PR.AC-1"])` raises `ValueError` (sanity: 1.1-style ids are invalid).
5. `test_audit_catches_missing_csf` (self-test of the auditor): write a tmp python file with `ctx.alert("alert.ghost", severity="high")` (no csf) and assert the audit helper reports a problem (factor the per-file check into `audit_file(path) -> list[str]` returning problem strings; tests 2 and 5 both use it).

### Steps
1. Write the helpers and tests as above (stdlib `ast`, `re`, `pathlib`).
2. Run `pytest backend/tests/test_csf_tags.py -q`. For a failing foreign rule file, send its owner: file path, line number, expected list (from `contract_tags()`), and ask them to use a module-level constant dict (`CSF_TAGS`), as D's files do.
3. If a rule uses a different but valid construct (f-string alert type, dict unpack), prefer asking the owner to switch to a literal; only if impossible extend `audit_file` to skip that line with a printed warning.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_csf_tags.py -q` → all pass with the rules present at SUN10 (A, B, C, D).
- [ ] Removing `csf=...` from one D alert call makes the test fail (try it locally, then revert).
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
Pure static analysis.

### HUMAN steps (if any)
none

### Out of scope
Checking `response.*` events (B emits them with `data.csf` in B1.6; B6.6 covers id validity), editing others' rules.

### Gotchas
- `contract_tags()` depends on the contract table staying in the current Markdown format; if D6.1 changed the table, the test follows the table.
- Dynamic alert types (computed strings) cannot be checked statically: forbid them (test 2 fails on non-literal types).
- Test runs on Linux CI: no imports of Windows modules (the test only parses source files, and imports `bvl.csf`).

### If blocked
A rule file not merged yet: the parametrisation simply has fewer files; re-run the audit at SUN10 before the freeze.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D6.3`, branch `<issue#>-D6.3-csf-audit`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "static audit that every alert carries the contract's CSF ids", "check owners were told about failing foreign rules".

---

## D6.4 · `docs/csf-coverage.md` + slide content
**Role:** D (Cyber/physical/radio) · **Priority:** should · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** D6.3 · **Blocks:** D6.5
**Covers (old IDs):** D6.4
**Read first:** contract §4.1 (CSF decision), §20 (scenarios), §24; card D6.1 (`docs/csf-verification.md`)

### Goal
A coverage document that maps every CSF subcategory we touch to what implements it, how it is tested, and its limits, plus the slide text the pitcher needs.

### Files
- Create: `docs/csf-coverage.md`, `backend/tests/test_csf_doc.py`
- Modify: none
- Do NOT touch: contract §24 (if it is wrong, fix through a D6.1-style PR)

### Interface (exact)
Sections of `docs/csf-coverage.md` (level-2 headings, in this order): `## Coverage table`, `## Functions in one paragraph each`, `## Scenario to Function`, `## Slide content`, `## Limits`.

`## Coverage table`: Markdown table `| Subcategory | Official title | Implemented by | Tested by | Limits |`, one row per id (titles copied from `csf.SUBCATEGORIES` / `CATEGORIES`, never retyped). Required rows and the facts to put in **Implemented by** (from contract §24.2 and the rule cards):

| Id | Implemented by (alert/response types) |
|---|---|
| `PR.AA-06` | `alert.tailgate`, `alert.ghost`, `alert.after_hours`, `alert.badge_denied` (`badge_vs_body.py`, RC522 `bvl_badge`) |
| `PR.AA-03` | `alert.login_no_body`, `alert.unlock_no_body`, `alert.bruteforce` (role C: portal presence-gated login) |
| `PR.DS-02` | `alert.exfiltration` (role C: upload detection, suspend, isolate) |
| `DE.CM-01` | `alert.bruteforce`, `alert.exfiltration`, `alert.deauth_flood`, `alert.rogue_ap` |
| `DE.CM-02` | `alert.tailgate`, `alert.ghost`, `alert.after_hours`, `alert.badge_denied`, `alert.linger`, `alert.usb_intrusion`, `alert.sensing_blinded`, `alert.node_offline` |
| `DE.CM-03` | `alert.linger`, `alert.login_no_body`, `alert.unlock_no_body` |
| `DE.CM-09` | `alert.usb_intrusion`, `alert.exfiltration` |
| `DE.AE-02` | `alert.bruteforce`, `alert.deauth_flood`, `alert.rogue_ap` |
| `DE.AE-03` | `alert.tailgate`, `alert.ghost`, `alert.after_hours`, `alert.usb_intrusion`, `alert.login_no_body`, `alert.unlock_no_body`, `alert.exfiltration` |
| `DE.AE-08` | `alert.exfiltration` |
| `PR.IR` | `alert.sensing_blinded`, `alert.node_offline` (resilience of the monitoring itself) |
| `RS.MI-01` | `response.deny_login`, `response.lock`, `response.suspend`, `response.isolate` |
| `RC.RP` | `response.release`, `sensing.calibrated` (after tamper) |
| `RS.AN-03`, `RS.CO` | incident report export (B) |
| `PR.PS-04` | append-only JSONL event log (`data/events-*.jsonl`, B1.8) |
| `GV.OC` | guardrails (contract §18), `docs/privacy.md` |
| `ID.AM` | inventory in `config/*.yaml` (nodes, hosts, badges, protected SSIDs) |
| `ID.IM` | accuracy/latency numbers (contract §23) |

**Tested by**: the real test file names (`backend/tests/test_rules_badge.py`, `test_rules_badge_time.py`, `test_rules_usb.py`, `test_rules_radio.py`, `test_radio_hooks.py`, `test_csf_tags.py`, plus the owners' files for A/C/B alerts: look them up with `ls backend/tests`; write `TBD (owner)` only if the file does not exist). **Limits** examples (adapt to reality): door crossings come from CSI and can miscount; radio watcher sees only the sensing channel; MIFARE Classic cards can be cloned, the body check is the second factor; USB check covers storage only.

`## Functions in one paragraph each`: six paragraphs (Govern, Identify, Protect, Detect, Respond, Recover), 2-3 sentences each, from contract §24.1 ("what we contribute"), Detect marked as the core.
`## Scenario to Function`: seven lines, one per scenario of contract §2, naming the Function(s) it demonstrates (1 Protect, 2 Detect, 3 Protect+Detect+Respond, 4 Detect+Respond, 5 Detect (monitoring resilience, PR.IR), 6 Detect+Respond+Recover, 7 Detect).
`## Slide content`: a ready slide: title line, six bullets (one per Function with its coverage in <= 12 words), and one sentence for the speaker.
`## Limits`: three honest bullets.

`backend/tests/test_csf_doc.py`: file exists; has the 5 headings in order; every id key of `csf.SUBCATEGORIES` and `csf.CATEGORIES` that occurs in contract §24.2 appears in the table's first column; every official title from `csf.py` for those ids appears verbatim in the doc; no row has an empty cell.

### Steps
1. Generate the title column mechanically with a short throwaway script from `bvl.csf` (do not type titles).
2. Fill implemented-by and tested-by from the facts above and the repo.
3. Write the paragraphs, the scenario lines, the slide text.
4. Write and run the test.
5. HUMAN: C reviews the mapping (contract §3: C reviews §24); record "reviewed by C" in the PR.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_csf_doc.py -q` → pass.
- [ ] C's review comment is on the PR.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
The pytest above.

### HUMAN steps (if any)
C's review; the pitcher reads the slide content once.

### Out of scope
The dashboard tab (D6.5), changing tags in rules.

### Gotchas
- Official titles are verbatim (D6.1); "implemented by" must name real alert types of the contract catalogue.
- Do not claim coverage for scenarios that were not tested live; say "tested in sim/replay" where that is the case.

### If blocked
Another role's tests are not there yet: write `TBD (owner)` and re-check before SUN10.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D6.4`, branch `<issue#>-D6.4-csf-coverage-doc`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "CSF coverage table + slide content", "check titles verbatim and C's review".

---

## D6.5 · CSF coverage data for the dashboard tab
**Role:** D (Cyber/physical/radio) · **Priority:** stretch · **Size:** M · **Milestone:** SUN10 · **Hardware:** no
**Depends on:** D6.4, B2.8 · **Blocks:** none
**Covers (old IDs):** D6.5
**Read first:** contract §24.3 (coverage page); role B §B2.8; card D6.4

### Goal
The coverage table is available as JSON for a dashboard "Coverage" tab, backed by one data module that stays in sync with `docs/csf-coverage.md`.

### Files
- Create: `backend/bvl/csf_coverage.py`, `backend/tests/test_csf_coverage.py`
- Modify: none (the route and tab belong to B; see steps 3-4)
- Do NOT touch: `dashboard/*` unless B explicitly agrees (they own it)

### Interface (exact)
```python
# backend/bvl/csf_coverage.py
COVERAGE: list[dict]       # one dict per row of the D6.4 table:
    # {"id": "DE.CM-02", "function": "DE", "title": <csf.title_of(id)>, "implemented_by": ["alert.tailgate", ...],
    #  "tested_by": ["backend/tests/test_rules_badge.py", ...], "limits": "<one sentence>"}
def as_coverage_dict() -> dict      # {"rows": COVERAGE, "functions": csf.FUNCTIONS}
```
Route (contract §12.1, B mounts it): `GET /api/csf/coverage` returns `as_coverage_dict()` (read-only, no auth).

### Steps
1. Create `COVERAGE` from the docs table rows (same ids, same implemented-by/tested-by/limits). `title` is computed with `bvl.csf.title_of`, never typed.
2. Test `backend/tests/test_csf_coverage.py`: every `id` passes `csf.check`; `function` equals `csf.function_of(id)`; the id set equals the id set in the first column of `docs/csf-coverage.md`'s coverage table; every `tested_by` path exists in the repo (`Path.exists`) (`"TBD (owner)"` is not allowed at SUN10: the test fails on any `tested_by` entry containing `TBD` and on any empty list); `json.dumps(as_coverage_dict())` works.
3. Ask B to mount `GET /api/csf/coverage` (one line: `return bvl.csf_coverage.as_coverage_dict()`).
4. Tab: ask B if they will add it. If B agrees to have D do it, create `dashboard/coverage.html` and `dashboard/coverage.js` (new files; no edits to B's files; no external CDN links; plain JS `fetch("/api/csf/coverage")` building a table with the columns of D6.4; link it from the dashboard only via B). If B declines, stop after step 3: the Markdown doc is the deliverable.

### Acceptance criteria (all must pass)
- [ ] `pytest backend/tests/test_csf_coverage.py -q` → pass.
- [ ] `curl.exe -s http://localhost:8000/api/csf/coverage` returns JSON with `rows` (once B mounted it).
- [ ] If the page was built: `node --check dashboard/coverage.js` passes and `grep -n "http" dashboard/coverage.html` shows no external URLs (B6.3 rule).
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
The pytest above; the page can be opened from the running backend.

### HUMAN steps (if any)
Look at the tab on the projector resolution (readable from 4 m) if it was built.

### Out of scope
The CSF strip (B2.8), editing B's route files.

### Gotchas
- Keep the doc and the data module in sync: the test enforces it.
- Stretch: skip it if SUN10 is close and D6.4 is not finished.

### If blocked
B has no time: deliver the data module and doc only.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D6.5`, branch `<issue#>-D6.5-csf-coverage-data`, local checks green, PR with `Closes #<issue#>`, squash merge. 2 lines: "coverage data module (+ optional page)", "check the route request to B".

---

## D7.1 · Guardrail check script + team walkthrough (contract §18)
**Role:** D (Cyber/physical/radio) · **Priority:** must · **Size:** M · **Milestone:** SUN10 · **Hardware:** partly (HUMAN walkthrough)
**Depends on:** D4.4, D5.3, D5.4, D1.2, D4.1a (reads their files) · **Blocks:** none
**Covers (old IDs):** none (new card: role D mission "guardrail check with the whole team", Sun 10:00 checkpoint, contract §18 ownership; the sign and first reading of §18 are in D0.1)
**Read first:** contract §18 (all 11 items), §6.2, §17; role D checkpoint "Sun 10:00"

### Goal
Everything in §18 that a script can verify is verified automatically, and the rest is walked through by the whole team with a written checklist before the dress rehearsals.

### Files
- Create: `tools/guardrails_check.py`, `tools/tests/test_guardrails_check.py`
- Modify: none
- Do NOT touch: other roles' files (report findings to their owners)

### Interface (exact)
```
py tools\guardrails_check.py [--root PATH] [--strict]
```
Prints one line per check `PASS|WARN|FAIL  G<n>  <text>`, then `RESULT: <p> pass, <w> warn, <f> fail`. Exit code 1 if any FAIL (with `--strict`: or any WARN), else 0. Python module API: `run_checks(root: Path) -> list[tuple[str, str, str]]` (status, id, text); each check is a function `check_g<n>_<name>(root) -> tuple[str, str]`.

Checks (stdlib only; skip dirs `.git`, `.venv`, `build`, `managed_components`, `node_modules`; text files `.py .c .h .ps1 .yaml .yml .md` as relevant):

| Id | §18 | Check | FAIL when | WARN when |
|---|---|---|---|---|
| G1 | 1, 3, 4 | No transmit/attack code: grep (case-insensitive) in `firmware/`, `backend/`, `agent/`, `tools/`, `radio/`, `portal/` (excluding `tools/guardrails_check.py` and `tools/tests/test_guardrails_check.py`) for `esp_wifi_80211_tx`, `esp_wifi_deauth_sta`, `Dot11Deauth`, `aireplay`, `mdk4`, `esp_wifi_set_promiscuous_rx_cb` outside `bvl_radiowatch`, `flipper`, `ble_spam` | any hit | none |
| G2 | 5 | Radiowatch is headers-only: `firmware/components/bvl_radiowatch/src/bvl_radiowatch.c` contains `WIFI_PROMIS_FILTER_MASK_MGMT` and not `WIFI_PROMIS_FILTER_MASK_DATA` / `WIFI_PROMIS_FILTER_MASK_ALL` | wrong mask | component missing |
| G3 | 6 | No forbidden inference: grep `emotion`, `gait`, `stress_level`, `breathing`, `heart_rate`, `face_recog` (case-insensitive) in `backend/bvl`, `firmware/components`, `agent`, `tools` code files | none | any hit (print file:line; comments such as "no emotion inference" are acceptable: review) |
| G4 | 7 | Hashing at ingestion: `backend/bvl/privacy.py` exists with `hash_mac` and `hash_id`; `find_raw_macs` finds no raw MAC in `data/*.jsonl` | raw MAC in `data/` | privacy.py missing |
| G5 | 7, R4 | Recordings (contract §7): `.gitignore` has a line `recordings/`; `git ls-files recordings/` prints nothing; the committed CI fixture `backend/tests/fixtures/replay/*.jsonl` has no raw MAC; local `recordings/*.jsonl` have no raw MACs other than own devices (from `config/radio.yaml` `own_devices` + `known_bssids`), broadcast, and synthetic `02:00:00:00:00:*` | `recordings/` not ignored, any recording tracked by git, or a raw MAC in the fixture | a foreign MAC in a local recording (count only, never print the MAC) |
| G6 | 7 | Retention tool: `tools/purge.py` exists and `py tools/purge.py --days 30 --dry-run --root <root>` exits 0 | missing or non-zero | none |
| G7 | 7, 8 | `docs/privacy.md` exists and contains `30 days` and `Wi-Fi sensing` | missing file | missing phrase |
| G8 | 9 | Attack scripts safe: if `tools/attack/` exists: `_safety.py` exists and every other `*.py` there mentions `_safety` | a script without it | `tools/attack/` missing |
| G9 | 10 | No real data in exfil test: `tools/attack/exfil.py` mentions `os.urandom` or `secrets` or `random` | missing | file missing |
| G10 | R4 | `.env` is ignored and untracked: `.gitignore` has a line `.env`; `git ls-files .env` (run via `subprocess`, if git is available) prints nothing | tracked or not ignored | git unavailable |
| G11 | 3 | `tools/radio_replay.py` exists, mentions `origin` and `replay` and has the `--synthetic` flag | missing | none |
| G12 | placeholders | `config/radio.yaml` has no `aa:bb:cc:dd:ee:ff` and `config/badges.yaml` has no `TODO(D1.5` | none | any placeholder left |

Tests (`tools/tests/test_guardrails_check.py`, `tmp_path` fake repos): a minimal passing tree gives no FAIL; adding `tools/x.py` containing `Dot11Deauth` makes G1 FAIL; a `data/e.jsonl` with `"de:ad:be:ef:00:01"` makes G4 FAIL; `.gitignore` without `.env` makes G10 FAIL; a missing `tools/attack/` gives G8 WARN; `--strict` exit code 1 on a WARN (call `main([...])`); output lines start with `PASS`/`WARN`/`FAIL`.

### Steps
1. Implement the checks and `main`.
2. Write the tests; run `pytest tools/tests/test_guardrails_check.py -q`.
3. Run it on the real repo: `py tools\guardrails_check.py`. For each FAIL or WARN: fix it if it is D's file, otherwise tell the owner (A: recordings, C: attack scripts, B: `.gitignore`).
4. HUMAN walkthrough (whole team, 20 minutes, **before the first dress rehearsal at Sun 10:00**). One person reads each item aloud; each owner answers "how do we comply?" and the answer is written as one line in the PR description:
   1. No jamming, no deauth transmission at the venue (who holds any radio hardware? none brought).
   2. Blinding demo = foil only, nothing transmitted.
   3. Deauth demo = replay or synthetic; say the word "replay" on stage; D4.4 banner visible.
   4. No Flipper, BLE spam or beacon floods in the bags.
   5. CSI only from our own ESP-NOW probes; watcher reads headers only (G2 result).
   6. Presence and count only; nobody mentions emotion/gait/breathing detection in the pitch.
   7. Hashing and retention (G4-G7 results); recordings stay local.
   8. The sign from D0.1 is printed and on the table in the demo room (photo in chat).
   9. Attack scripts refuse non-private IPs: run one with a public IP and see the refusal (C).
   10. Exfil data is random bytes.
   11. USB tests only on our own laptop with our own stick.
   Also confirm: the demo hotspot is named `BVL-Corp` (our own made-up SSID) and nobody scans/attacks venue networks.
5. Paste the final `py tools\guardrails_check.py` output into the PR description.

### Acceptance criteria (all must pass)
- [ ] `pytest tools/tests/test_guardrails_check.py -q` → all pass.
- [ ] `py tools\guardrails_check.py` on the real repo at SUN10: `0 fail` and every WARN explained in the PR description.
- [ ] HUMAN: the 11-item walkthrough answers are in the PR description and the sign photo is in the group chat.
- [ ] `pytest` (whole repo) passes.

### How to test without hardware
The pytest above uses fake trees.

### HUMAN steps (if any)
The walkthrough (step 4), run with the whole team.

### Out of scope
Legal review, fixing other roles' code.

### Gotchas
- The script must never print raw MACs or salts (only counts and file names).
- `git` may be missing on a laptop: G10 degrades to WARN.
- G1 would flag its own pattern list: that is why the script and its test are excluded.

### If blocked
A file that a check needs does not exist yet (e.g. `tools/attack/`): the check WARNs by design; re-run when the owner has merged.

### Definition of done
Follow docs/WORKFLOW.md: worktree `../wt/D7.1`, branch `<issue#>-D7.1-guardrails-check`, local checks green, PR with `Closes #<issue#>`, squash merge. PR body also has the walkthrough lines and the script output. 2 lines: "automated guardrail check + team walkthrough record", "check every WARN has an owner and an answer".
