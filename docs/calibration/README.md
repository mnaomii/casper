# Saved calibrations

`data/calibration.json` (written by the `sensing.html` wizard) is git-ignored, like the rest of `data/`. A copy
is kept here when a layout's zone measurement is worth keeping. These files hold only per-link statistics and
z-scores: no raw serial lines, no MAC addresses (contract §7). Raw recordings stay out of git.

## 2026-12-06: laptop at the door (card A1.15, PR #404)

**Layout:** the diamond with the laptop in front of the door, the iPhone hotspot on the opposite wall, the C6 in
the middle of the left wall and the ESP32-CAM in the middle of the right wall. This is the `config/room.yaml` of
PR #404, not the phone-at-door diamond of #401. The zone templates are only valid in that layout.

**Radio:** channel 6, relay firmware at its default 20 Hz probe rate (the CAM on a power bank relays over
ESP-NOW to the C6), `ext_tx.py --hz 50` on the laptop. Link rates: `0-3` about 20/s, the ext links 7-9/s.

### `2026-12-06-laptop-at-door.json`: the calibration

- **Empty room:** 60 s at 00:32:55, nobody inside, the iPhone untouched with its screen off. With the screen on
  the phone links' spread was 0.04-0.10 instead of 0.005-0.007.
- **Zones:** 20 s each, with the walker moving inside the zone. Each started 3 s after the walker reached it. The
  file keeps the last run of each zone: rack 00:53:40, desk 00:54:57, workbench 00:56:51, door 00:57:56. The
  earlier tries (00:34-00:45) were replaced.

| Field | Meaning |
|---|---|
| `links.<link>.b`, `.s` | median and spread of the link's motion score in the empty room |
| `links.<link>.rate_hz`, `.rssi` | packets per second and mean RSSI (dBm) during the empty calibration |
| `zones.<zone>.template` | mean clipped z per link with someone in the zone, in the order of `room.yaml` `links`: `0-1`, `2-3`, `0-3`, `0-2`, `1-3` |
| `zones.<zone>.at`, `.seconds` | when the zone run ended (Unix time) and how long it was |

What the templates say: someone at the door (Entrance) moves the laptop links most (`1-3` 0.72, `0-1` 0.41),
plus `0-2` (0.54). Someone at the Server rack moves the phone links (`0-2` 0.82, `2-3` 0.53). Desk leans on the C6's links,
Workbench on `1-3` and `2-3`.

### `2026-12-06-zone-walk.jsonl`: the guided walk

The check for the templates, recorded at 00:49 before the zone recalibration. One walker spent 15 s in each zone
in turn: door, desk, rack, workbench. Four samples per second from `/api/state`:

| Field | Meaning |
|---|---|
| `t` | seconds since the start of that zone's 15 s (restarts at 0 for each zone) |
| `label` | the zone the walker was in |
| `zones` | the zones the backend showed as occupied at that moment |
| `z` | z-score per link |
| `occ` | the backend's people count |

Replayed against the new templates, the zone was right 84 % of the time (Entrance 77 %, Desk 70 %, Server rack
89 %, Workbench 98 %). The earlier templates gave 64 % (Server rack 21 %). Entrance and Desk are the closest pair
(template similarity 0.87).

### Using it again

In the same layout, copy the calibration to `data/calibration.json` before starting the backend. The backend loads
it at start. Then run the empty-room calibration again: it replaces the baselines and keeps the zone templates.
After anything moves, calibrate the zones again.
