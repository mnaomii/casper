# SIMULATED model: results on simulated sessions only

`sensing_model.joblib` and `anomaly_model.npz` in this folder were trained **only** on synthetic sessions from
`tools/ml/simulate.py` (laptop-at-door layout of `config/room.yaml`, 2026-12-06). Every number below is on
**simulated** sessions. None of them says how the model does in the real room. The model is **never adopted**:
the rules keep every decision; the dashboard shows the model's output next to them.

Sessions (3 min each; no session in two sets):

| Set | Seed | Sessions | Used for |
|---|---|---|---|
| pretrain | 0 | 40 | pretraining (`train.py --sim`) |
| finetune | 2 | 8 | fine-tuning and leave-one-session-out scores (`train.py --real`) |
| test | 1 | 12 | held-out test (`tools/ml/eval_model.py`), never seen in training |

## Held-out test (12 sessions, seed 1)

Rules = today's engine replayed on the same sessions (`tools/ml/baseline.py`).

| Decision | Rows | Rules accuracy | Rules macro-F1 | ML accuracy | ML macro-F1 |
|---|---|---|---|---|---|
| presence | 20937 | 86.2 % | 83.5 % | 99.7 % | 99.6 % |
| zone | 10715 | 69.2 % | 78.7 % | 88.5 % | 88.3 % |
| count (0 / 1 / 2+) | 20937 | 35.6 % | 27.2 % | 85.6 % | 86.1 % |

- Zone rows: exactly one person in a known zone. The rules may answer "no zone" (counted wrong); the model always names one.
- Count: the rules count door crossings, and the simulated walkers' door crossings are not what the door detector
  was tuned on, so the rule count is poor here. Expect a very different gap in the real room.

## Leave-one-session-out on the fine-tune set (8 sessions, seed 2)

| Decision | Rows | Rules macro-F1 | ML macro-F1 | No-pretraining macro-F1 |
|---|---|---|---|---|
| presence | 13938 | 80.8 % | 99.4 % | 98.7 % |
| zone | 6976 | 72.9 % | 88.5 % | 62.4 % |
| count | 13938 | 23.8 % | 83.5 % | 70.3 % |

On these simulated numbers the ML4 adoption rule (beat the rules by 5 points) would adopt all three decisions.
The flags in the shipped file are forced to `False` anyway (`meta.would_adopt_on_sim` keeps what the rule said):
simulated data has none of the real room's multipath, so it can't justify letting the model decide.

## Anomaly model (ML8)

Fitted on the normal windows of the 8 fine-tune sessions plus one simulated empty room (`anomaly_report.json`).
The simulated sessions have no foil or tailgate labels, so its recall is not measured at all. Simulated intruder
evaluation also showed about 43 false alarms per hour, because the simulated walkers never badge in: a simulator
artifact, not a measured rate.
