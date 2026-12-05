# Integration log (B keeps this up to date)
| When | Checkpoint | Scenario / check | Result (OK / BROKEN) | Details | Owner |
|---|---|---|---|---|---|

## 2026-12-05 run (C2; includes C1 items, no earlier log). Sim mode, scriptable checks only.
| 2026-12-05 | C1 | 1. `tools/check.sh` | OK | ALL CHECKS PASSED (node tests green) | B |
| 2026-12-05 | C1 | 2. backend starts, `GET /api/health` | OK | `ok:true`, `mode:sim`, `rules_loaded:["tamper","usb_vs_body"]` | B |
| 2026-12-05 | C1 | 3. injected event visible | OK | `door.cross` injected with `tools/inject.py`, returned by `GET /api/events?since=0&limit=100`. API side only; timeline not checked in a browser | B |
| 2026-12-05 | C1 | 4. `lock` button reaches DESK-01 | not run | needs DESK-01 + C's agent; HUMAN step | B |
| 2026-12-05 | C2 | 5. scenario `normal` | OK | `run_scenarios.py`: OK | B |
| 2026-12-05 | C2 | 5. scenario `blind` | OK | `run_scenarios.py`: OK | B |
| 2026-12-05 | C2 | 5. scenario `tailgate` | BROKEN | SKIP: `badge_vs_body` not in `_RULE_TABLE`; its `door.cross` branch is `pass`, so `alert.tailgate`/`alert.ghost` not implemented. Next: register the rule and implement the door.cross logic | D |
| 2026-12-05 | C2 | 5. scenario `ghost_usb` | BROKEN | SKIP: `badge_vs_body` not loaded; `usb_vs_body` needs a prior ghost/tailgate alert. Next: fix together with tailgate | D |
| 2026-12-05 | C2 | 5. scenario `empty_room` | BROKEN | SKIP: `login_vs_body` rule not merged. Next: merge the rule and add it to `_RULE_TABLE` | C |
| 2026-12-05 | C3 | 6. live scenarios 1, 3, 5 | not run | needs laptops + hardware; HUMAN step | B |
| 2026-12-05 | C3 | 7. preflight green | not run | needs the laptops; HUMAN step | B |
| 2026-12-05 | C3 | 8. no laptop isolated | not run | needs the laptops; HUMAN step | B |

## 2026-12-05 run D (re-check of the C2 BROKEN rows for tailgate and ghost_usb). Sim mode, `run_scenarios.py` + alert query. Older BROKEN rows above kept as history.
| When | Checkpoint | Scenario / check | Result (OK / BROKEN) | Details | Owner |
|---|---|---|---|---|---|
| 2026-12-05 | C2 | 5. scenario `tailgate` | OK | sim: `run_scenarios.py` prints `OK tailgate`; alerts fired: `alert.tailgate`. `badge_vs_body` rule registered and implemented (#302, #305). Verified on 6d65caf | D |
| 2026-12-05 | C2 | 5. scenario `ghost_usb` | OK | sim: `run_scenarios.py` prints `OK ghost_usb`; alerts fired: `alert.ghost`, `alert.usb_intrusion`. `badge_vs_body` and `usb_vs_body` rules implemented (#302, #305). Verified on 6d65caf | D |
