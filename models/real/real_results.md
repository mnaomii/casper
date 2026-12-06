# REAL model: held-out results on the ML11 recordings (#395)

`sensing_model.joblib` was pretrained on 40 simulated sessions (seed 0, same as `models/sim/`), then fine-tuned on
6 real sessions recorded in the laptop-at-door layout (channel 6, relay probes at 20 Hz). `anomaly_model.npz` is the
ML8 model fitted on the real normal sessions (`ml-empty-a`, `ml-zones-a`, `ml-two-a`). Raw recordings stay in the
team's private recordings repo; nothing here holds raw lines, addresses or recording times.

## Data

| Session | Rows | What | Empty room used |
|---|---|---|---|
| `ml-empty-a` | 1201 | empty, 2 min | `ml-empty-a` |
| `ml-zones-a` | 2827 | one walker: door, desk, workbench, rack (walking, then still) | `ml-empty-a` |
| `ml-two-a` | 1717 | two people: same zone, different zones, one still | `ml-empty-a` |
| `ml-intruder` | 1550 | badged entry, then an unbadged entry to the desk, twice | `ml-empty-a` |
| `ml-tailgate` | 1187 | two people on one badge, 3 times | `ml-empty-b` |
| `ml-empty-b` | 576 | empty, 1 min | `ml-empty-b` |

The phone hotspot restarted between `ml-intruder` and `ml-tailgate`, so the last two sessions get their own empty
room. After the restart the phone links (0-2, 2-3) were 3-6 dB stronger and the CAM links (0-3, 1-3) about 9 dB
weaker. Against the first empty room, the second one had a median |z| of up to 5 on link 1-3. One shared empty room
would have made the last two sessions look occupied.

Label fixes (in copies; the recordings repo is unchanged):
- `ml-zones-a`: `empty` added at the start (the first 16 s had no label); a stray `still_off` at 255 s removed.
- `ml-tailgate`: B's missing `in` added at the `tailgate` time in rounds 1 and 3.
- All sessions: the count follows each door crossing at once (`in` / `tailgate` +1, `out` -1). Before this, the
  operator's zone and count keys came 1-25 s late. After an `out` from 2+, the remaining person's zone is unknown.
  This fixes `ml-two-a` 122-147 s, which was labelled 2+ with one person inside.

## Held-out: leave one session out (`tools/ml/train.py`, the ML4 rule)

| Decision | Rows | Rules macro-F1 | ML macro-F1 | Real-only macro-F1 | Adopted |
|---|---|---|---|---|---|
| presence | 9058 | 78.9 % | 87.0 % | 87.7 % | **yes** |
| zone | 2609 | 28.3 % | 21.8 % | 14.9 % | no |
| count (0 / 1 / 2+) | 9058 | 37.4 % | 48.5 % | 54.9 % | yes (published only: the engine never uses the count) |

- **Zone:** only `ml-zones-a` holds door, workbench and rack rows. With it held out, the model has seen those zones
  only in simulation. `train.py` now still scores that fold through the simulated rehearsal rows; before, it skipped
  it, and the zone looked like 82 % on desk rows only.
- **Zone is unstable:** the per-session folds below, the same recipe with other seeds, pool to 42.9 %. That's not
  enough data for a stable zone verdict. The official one stays "not adopted".
- **Count 2+:** mostly missed (57 of 1327 rows).

## Per session: SIMULATED model vs REAL model (held out) vs rules (`tools/ml/eval_model.py`)

The real column is a model fine-tuned on the other five sessions only, with the same recipe as the shipped one.
Macro-F1:

| Session | Decision | Rows | Rules | Sim model | Real model (held out) |
|---|---|---|---|---|---|
| ml-empty-a | presence | 1201 | 100.0 | 96.9 | 100.0 |
| ml-empty-a | count | 1201 | 100.0 | 94.3 | 98.7 |
| ml-zones-a | presence | 2827 | 56.7 | 54.3 | 64.1 |
| ml-zones-a | zone | 1873 | 31.9 | 30.4 | 29.8 |
| ml-zones-a | count | 2827 | 45.3 | 40.6 | 45.8 |
| ml-two-a | presence | 1717 | 85.8 | 45.4 | 98.4 |
| ml-two-a | zone | 46 | 0.0 | 0.0 | 87.8 |
| ml-two-a | count | 1717 | 19.7 | 32.0 | 49.0 |
| ml-intruder | presence | 1550 | 61.0 | 46.7 | 92.4 |
| ml-intruder | zone | 690 | 9.4 | 0.3 | 83.0 |
| ml-intruder | count | 1550 | 45.1 | 45.6 | 86.3 |
| ml-tailgate | presence | 1187 | 81.3 | 56.1 | 68.4 |
| ml-tailgate | count | 1187 | 41.4 | 33.7 | 47.5 |
| ml-empty-b | presence | 576 | 100.0 | 94.0 | 99.3 |
| ml-empty-b | count | 576 | 100.0 | 90.0 | 95.0 |
| **all** | presence | 9058 | 78.9 | 70.9 | 86.6 |
| **all** | zone | 2609 | 28.3 | 24.3 | 42.9 |
| **all** | count | 9058 | 37.4 | 49.5 | 49.5 |

The simulated model is worse than the rules on real presence (70.9 vs 78.9) and zone (24.3 vs 28.3).

## ML8 / ML9 on the real sessions (`tools/ml/eval_intruder.py`)

| Run (empty room) | Positives | Detected | Latency | False alarms |
|---|---|---|---|---|
| `ml-intruder` + normal `ml-two-a`, `ml-empty-a` (empty-a) | 2 unbadged entries | 2 / 2 | median 6.0 s | 5 in 0.085 h normal = 59 / h, plus 3 stray rises in `ml-intruder` |
| `ml-tailgate` + normal `ml-empty-b` (empty-b) | 3 tailgates, 1 late unbadged `in` | tailgate 1 / 3, intruder 0 / 1 | | 1 in 0.017 h = 57 / h, plus 3 stray rises |

- Same numbers with and without `anomaly_model.npz`: the ML8 alarm never tipped a level.
- The anomaly model has no real foil or tailgate examples for training, so its recall is not measured.
- At about 58 false alarms per hour (one even in an empty room), ML9 stays off in `config/room.yaml`.
