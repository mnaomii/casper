# ML recording protocol (card ML2, #368)

Tonight's (Saturday 2026-12-05) labelled recordings train the presence, zone and head-count models (ML4, #370). Public CSI datasets don't carry over to our room and boards, so **these recordings are the training data**. Plan on about 45 minutes with 3 people: one operator at the keyboard and two people who walk.

## 1. Setup (as on stage)
- Layout as in [bringup.md](bringup.md):

  | Corner | Device |
  |---|---|
  | N0 | ESP32-C6 mini |
  | N1 | Laptop transmitter (`ext_tx.py` running) |
  | N2 | Phone hotspot |
  | N3 | ESP32-CAM |

- Both boards on the hotspot channel, the one in `config/room.yaml` (`CH 1` since the phone was changed on 2026-12-05). If the hotspot restarts, re-bind it: `SEEN`, then `TX 2 <new bssid>` on **both** boards.
- **Don't move any board, the laptop or the phone after you start.** If something moves, record a new empty session and refit (ML7, #373).
- `sensing.html` shows all 5 links with a rate above 0: link `0-3` at about 30-40/s, the ext links at about 1-7/s.
- Run the empty calibration (`sensing.html` wizard) with nobody inside.
- Tell everyone in the room that they are being sensed (contract §18.8).
- Never run `SEEN` while a session is recording: it prints nearby MAC addresses.

## 2. The operator console
Run one session per block below. Each block is its **own session**, because evaluation leaves whole sessions out:
```powershell
.venv\Scripts\python.exe tools\eval\label_session.py --scenario ml-zones-a
```
It records the raw serial lines and the key presses with the same clock. `q` ends the session.

| Key | Label | Holds until |
|---|---|---|
| `1` `2` `3` `4` | zone door / desk / workbench / rack (one person inside) | the next zone key |
| `0` | empty (also count 0) | the next zone or count key |
| `5` `6` `7` | count 0 / 1 / 2+ people inside | the next count key |
| `s` / `d` | someone starts / stops keeping still | the other key |
| `i` `o` `t` `f` `r` | in, out, tailgate, foil on, foil removed | point events |
| `b` | badge tap (see below) | point event |

Press the key **at the moment** the situation changes, e.g. when the walker crosses into the zone. A zone key with nobody counted sets the count to 1 by itself. With 2+ people, press `7`; the zone keys then don't matter, because the zone model trains on one-person rows only.

## Badge taps (key b)
- Press `b` when an authorised walker would swipe a badge at the reader.
- That is 0-5 s before they cross the door.
- It is a point event: it writes the label `badge` and changes no zone or count.
- The dataset builder ignores it, so it is safe to press in any session.

## Long empty room (unattended, up to 2 h)
Leave an empty room recording for up to 2 hours for extra empty data. No keyboard is needed:
```powershell
.venv\Scripts\python.exe tools\eval\label_session.py --scenario ml-night-empty --unattended --label 0 --hours 2
```
- Run it last, after the evening sessions, with the layout unchanged.
- **Nobody enters the room** while it runs.
- It writes `empty` (which also means count 0) at the start of every segment.
- A new raw file and labels file start every hour (`--segment-min 60`), so a crash loses at most one hour.
- Each hourly file is its own session for leave-one-session-out evaluation.
- It stops by itself after `--hours`. Ctrl+C also stops it.
- When it finishes: check that there are 2 `ml-night-empty-*.jsonl` files, each with a `.labels.jsonl`. Copy them to the team drive with the other recordings and add them with `--session` (or use one as `--empty`). Never commit them.

## 3. Sessions

| Session (`--scenario`) | Who | What | Keys | Time |
|---|---|---|---|---|
| `ml-empty-a`, `ml-empty-b`, `ml-empty-c` | nobody inside | Empty room, recorded at three different moments in the evening | `0` at the start | 2 min each |
| `ml-zones-a` | walker A | For each zone in turn (door, desk, workbench, rack): walk around inside it 45 s, then sit or stand still in it 45 s, then leave the room, then 10 s empty | zone key on entering, `s` / `d` around the still part, `0` when outside | about 8 min |
| `ml-zones-b` | walker A | Same as `ml-zones-a`, zones in reverse order | same | about 8 min |
| `ml-zones-c` | walker B | Same as `ml-zones-a`, with the other person | same | about 8 min |
| `ml-two-a` | A and B | Both in the same zone 60 s; different zones 60 s; one still and one walking 60 s; both leave | `7` when the second person enters, `6` when one leaves, `0` when both are out | about 4 min |
| `ml-two-b` | A and B | Same as `ml-two-a`, with other zones | same | about 4 min |
| `ml-mixed` | A and B | 5 min of free movement: 0 → 1 → 2 → 1 → 0 people; keep the zone and count keys up to date | all | 5 min |

Start and end every session with 10 s of empty room (`0`).

## 4. After recording
1. Copy `recordings/ml-*` (with their `.labels.jsonl` and `.calibration.json`) to the team drive. Recordings are never committed (contract §7).
2. Build the table, using one of the empty sessions as the baseline:
   ```powershell
   .venv\Scripts\python.exe tools\ml\build_dataset.py --empty recordings\ml-empty-a-<HHMMSS>.jsonl `
       --session recordings\ml-zones-a-<HHMMSS>.jsonl recordings\ml-zones-a-<HHMMSS>.labels.jsonl `
       --session ... (every other ml-* session, the other two empty ones included) `
       --out data\ml\dataset.npz
   ```
   It prints the rows per session and class. Post that summary on #368.
3. Check the summary:
   - every zone has rows;
   - count 2+ has rows from both `ml-two` sessions;
   - the still rows are there.

   If a class is missing, re-record that block tonight.

## 5. Training (Saturday night)
Run in this order (each step writes its own section of `docs/eval-results.md`; `tools/eval/evaluate.py` rewrites the whole file, so run it before these if at all):
```powershell
.venv\Scripts\python.exe tools\ml\simulate.py --out recordings\sim
.venv\Scripts\python.exe tools\ml\build_dataset.py --sim-dir recordings\sim --out data\ml\sim.npz
.venv\Scripts\python.exe tools\ml\baseline.py --empty recordings\ml-empty-a-<HHMMSS>.jsonl `
    --session <raw> <labels> --session ... (the same sessions as dataset.npz)
.venv\Scripts\python.exe tools\ml\train.py --real data\ml\dataset.npz --sim data\ml\sim.npz `
    --baseline data\ml\baseline.json
```
`train.py` writes `data\ml\sensing_model.joblib` and prints, per decision, whether the model beat the rules (`adopted`). Restart the backend: with `room.yaml` `sensing.ml.mode: auto` only adopted decisions change what the engine does, the rest is shown on the dashboard as advisory.

## Sunday morning refit
CSI shifts overnight and between rooms. At the stage spot, before 10:00, about 10 minutes of people time:
1. Boards, laptop and phone at their final stage positions. Don't move them afterwards.
2. Empty-room calibration in the `sensing.html` wizard (this also refits the live ML baseline).
3. Record, each as its own run (`tools\eval\label_session.py --scenario <name>`), keys as in §2:

   | Session | Who | What | Time |
   |---|---|---|---|
   | `ml-sun-empty` | nobody | empty room, `0` at the start | 2 min |
   | `ml-sun-zones` | walker A | each zone: walk 30 s, then still 30 s (`s` / `d`), leave, 10 s empty | about 5 min |
   | `ml-sun-two` | A and B | together in one zone, then in two zones; `7` / `6` / `0` | 1 min |

4. Refit (under 5 minutes; the old model is backed up as `data\ml\sensing_model.<timestamp>.joblib`):
   ```powershell
   .venv\Scripts\python.exe tools\ml\refit.py --empty recordings\ml-sun-empty-<HHMMSS>.jsonl `
       --session recordings\ml-sun-zones-<HHMMSS>.jsonl recordings\ml-sun-zones-<HHMMSS>.labels.jsonl `
       --session recordings\ml-sun-two-<HHMMSS>.jsonl recordings\ml-sun-two-<HHMMSS>.labels.jsonl
   ```
   It keeps Saturday's adoption flags. Add `--re-evaluate` to run the adoption rule again on the new sessions (each one left out in turn; it needs both sessions to contain the class). It mixes in 20 % of Saturday's rows (`data\ml\dataset.npz`) so a class missing this morning is not forgotten.
5. Restart the backend. Post the printed table and the run time on #373.
6. If the refit looks worse (accuracy "after" well below "before"), copy the backup back over `data\ml\sensing_model.joblib` and restart.

## Why it is done this way
- **Separate sessions:** windows from the same session look almost identical. Mixing them between training and testing inflated accuracy from about 57 % to about 100 % in the literature, so the evaluation leaves whole sessions out.
- **Keeping still:** a person who doesn't move barely changes the CSI. Without still examples, the models learn "empty" for them.
- **Fixed positions:** the CSI pattern depends on where each device stands. Moving one is like moving to a new room.

## Odd-behaviour score (ML8, #379)
The anomaly score is trained on the normal sessions above and only **evaluated** on odd ones. To measure it, record two short extra sessions (about 3 min each, 10 s empty at both ends):

| Session (`--scenario`) | What | Keys |
|---|---|---|
| `ml-foil` | Someone works normally; wrap one board in foil for 30 s, unwrap it; repeat with the other board | `f` when wrapped, `r` when removed |
| `ml-tailgate` | Walker A enters, B follows close behind (tailgate); both leave; repeat 3 times | `t` as B crosses the door |

Then train (every session, the odd ones included: their odd intervals are kept out of training):
```powershell
.venv\Scripts\python.exe tools\ml\train_anomaly.py --empty recordings\ml-empty-a-<HHMMSS>.jsonl `
    --session recordings\ml-zones-a-<HHMMSS>.jsonl recordings\ml-zones-a-<HHMMSS>.labels.jsonl `
    --session ... `
    --out data\ml\anomaly_model.npz --report data\ml\anomaly_report.json
```
It prints false alarms per hour on held-out normal sessions and recall / latency for foil and tailgate. With under an hour of normal data, "1 false alarm per hour" means none at all on what was recorded.


**Drift:** by default the windows are z-scores against the `--empty` recording, and the model stores that baseline. Live, the empty-room calibration (`sensing.html` wizard) refits it from today's room (`ml_intruder.anomaly_baseline`), so overnight RSSI / rate drift is not odd. On simulated sessions with an 8 dB RSSI drift, 37 % of normal windows looked odd with raw features and 2 % against the morning empty room. `--input raw` trains the first version.
## Intruder score (ML9, #383)
The intruder score fuses the sensing, the emulated badge and (optionally) the ML8 anomaly score. It is advisory only and off by default (`config/room.yaml` `ml_intruder.mode: "off"`; `"shadow"` publishes `state["ml_intruder"]` and `ml.intruder` events). To measure it, the sessions need `badge` labels (key `b`) for every authorised entry: an `in` with no `badge` in the 5 s before counts as an intruder entry. Record one extra session:

| Session (`--scenario`) | What | Keys |
|---|---|---|
| `ml-intruder` | Walker A badges in (`b`) and enters, works 30 s, leaves; then walker B enters **without** a badge, sits at the desk 30 s, leaves; repeat twice | `b` at the swipe, `i` / `o` at each crossing |

Then evaluate (every session with its labels; the ones without `badge` labels but with people show as "all unbadged" in the table):
```powershell
.venv\Scripts\python.exe tools\ml\eval_intruder.py --empty recordings\ml-empty-a-<HHMMSS>.jsonl `
    --session recordings\ml-intruder-<HHMMSS>.jsonl recordings\ml-intruder-<HHMMSS>.labels.jsonl `
    --session recordings\ml-tailgate-<HHMMSS>.jsonl recordings\ml-tailgate-<HHMMSS>.labels.jsonl `
    [--anomaly-model data\ml\anomaly_model.npz] --out data\ml\intruder_eval.json
```
It prints detection and latency for intruder entries and tailgates and false alarms per hour on normal sessions. `tools\ml\fit_intruder.py` (same arguments, `--out data\ml\intruder_weights.json`) fits the weights in-sample and prints a `weights:` line for `room.yaml`; check it with `eval_intruder.py` on other sessions before using it.
