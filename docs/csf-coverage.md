# NIST CSF 2.0 coverage

This is what Body-vs-Logs covers in NIST CSF 2.0 (CSWP 29, February 2024), what implements it, how it is tested, and where it stops. The ids and titles come from `backend/bvl/csf.py` (checked against NIST CSWP 29 on 2026-12-05). The alert-to-id mapping is the tag table in contract section 24.2. `backend/tests/test_csf_tags.py` checks it against the rule code, and `backend/tests/test_csf_doc.py` checks this file against both.

## Coverage table

Rows with no `-NN` suffix are category-level ids (the contract uses them that way), so the title is the category title. Alert types are listed by what the code emits today.

| Subcategory | Official title | Implemented by | Tested by | Limits |
|---|---|---|---|---|
| `GV.OC` | Organizational Context | Guardrails (contract section 18) and `docs/privacy.md`. No alert carries this tag. | `backend/tests/test_privacy.py`, `test_privacy_doc.py` | Policy and documentation only. It is not legal advice, and we do not claim GDPR or EU AI Act compliance. |
| `ID.AM` | Asset Management | Inventory in `config/room.yaml` and `badges.yaml` (nodes, zones, badges). No alert carries this tag. | `backend/tests/test_room_yaml.py` | Small fixed demo inventory. Nothing is discovered automatically. |
| `ID.IM` | Improvement | Accuracy and latency numbers (contract section 23), computed by `tools/eval/evaluate.py`. | `tools/tests/test_evaluate.py` | Only as good as the sessions we label by hand. Numbers without a measurement are marked "estimate" on slides. |
| `PR.AA-06` | Physical access to assets is managed, monitored, and enforced commensurate with risk | `alert.tailgate`, `alert.ghost`, `alert.after_hours`, `alert.badge_denied` (`badge_vs_body.py`, badge swipes from a software-emulated reader, #356: tap page `badge.html`, `POST /api/badge/tap`, events labelled `data.emulated: true`) | `backend/tests/test_rules_badge.py`, `test_rules_badge_time.py`, `test_badge_hook.py`, `test_badge_emu.py`, `test_scenarios_d.py`, `test_csf_tags.py` | Door crossings come from CSI and can miscount. The badge reader is software-emulated and swipes come from a tap page, so a swipe proves nothing by itself. The body check is the second factor. Tested in sim and replay, not live. |
| `PR.IR` | Technology Infrastructure Resilience | `alert.sensing_blinded`, `alert.node_offline` (resilience of the monitoring itself; `tamper.py`) | `backend/tests/test_tamper_shield.py`, `test_tamper_silent.py`, `test_engine.py` | Covers our own sensors only. The backend is a single process; if it goes down, detection stops. |
| `PR.PS-04` | Log records are generated and made available for continuous monitoring | Append-only JSONL event log, `data/events-*.jsonl` (`backend/bvl/core/recorder.py`) | `backend/tests/test_recorder.py` | Plain local files. No signing, no remote copy. Kept 30 days, then purged. |
| `DE.AE-03` | Information is correlated from multiple sources | `alert.tailgate`, `alert.ghost`, `alert.after_hours` | `backend/tests/test_rules_badge.py`, `test_scenarios_d.py`, `test_csf_tags.py` | This is the core idea (body versus logs). It correlates two sources, the badge reader and the room, not many. If the body sensor is wrong, the correlation is wrong. |
| `DE.CM-02` | The physical environment is monitored to find potentially adverse events | `alert.tailgate`, `alert.ghost`, `alert.after_hours`, `alert.badge_denied`, `alert.linger`, `alert.sensing_blinded`, `alert.node_offline` | `backend/tests/test_rules_badge.py`, `test_rules_badge_time.py`, `test_tamper_silent.py`, `test_scenarios_d.py`, `test_csf_tags.py` | Presence and counts per zone only: four zones and the door, no positions, no identity. The room has 2 ESP32s, and 4 of the 5 sensing links use our own phone and laptop as transmitters (about 1 to 7 lines/s, not the 30 to 40 of the ESP-NOW link). Detection quality depends on calibration. |
| `DE.CM-03` | Personnel activity and technology usage are monitored to find potentially adverse events | `alert.linger` | `backend/tests/test_rules_badge_time.py`, `test_csf_tags.py` | We watch presence and badge swipes. We do not look at what a person does in the room. |
| `RS.AN-03` | Analysis is performed to establish what has taken place during an incident and the root cause of the incident | Incident report export (`backend/bvl/core/report.py`, role B) | `backend/tests/test_report.py` | The report is a timeline of recorded events. It does not find a root cause by itself. |
| `RS.CO` | Incident Response Reporting and Communication | Incident report export (`backend/bvl/core/report.py`, role B) | `backend/tests/test_report.py` | Export only. No notification to anyone outside the dashboard. |
| `RC.RP` | Incident Recovery Plan Execution | `sensing.calibrated` (after tamper) | `backend/tests/test_report.py`, `test_zone_calibration.py` | Recalibration is run by a person. |

Test paths without a folder are in `backend/tests/`. "Tested in sim and replay" is the honest state for anything that needs the room: the alert logic runs in pytest on recorded or synthetic input, not on live hardware. The badge swipes are emulated in software.

## Functions in one paragraph each

**Govern (GV).** Rules and thresholds live in `config/rules.yaml`, and the privacy guardrails (contract section 18, `docs/privacy.md`) are written down and checked in CI. We only touch the Organizational Context category. We do not offer a full governance program.

**Identify (ID).** The nodes, zones and badges are listed in `config/*.yaml`. Every alert says why it fired. The accuracy and latency numbers we measure feed Improvement. The inventory is small and typed in by hand.

**Protect (PR).** Door badge swipes (from a software-emulated reader) are checked against who actually walked in. Events are written to an append-only log. Protect is a smaller part of the product than Detect.

**Detect (DE), the core.** We watch the physical room and compare it with the badge reader. An entry with no badge swipe, or two people on one swipe, is found because the two sources disagree. This function has the most tags and the most tests.

**Respond (RS).** Alerts are shown on the dashboard and acknowledged by the operator. The incident report lists what happened in order. There is no automatic containment.

**Recover (RC).** Sensing can be recalibrated after tamper. This is a manual step.

## Scenario to Function

Scenario numbers are from contract section 2. The checks here run in sim and replay (pytest).

1. Normal: Protect (an emulated badge swipe that matches a body at the door).
2. Tailgate: Detect (`alert.tailgate`; physical access, PR.AA-06, is the Protect side).
3. Entry without badge: Detect (`alert.ghost`).
4. Blinding: Detect (monitoring resilience, PR.IR).

## Slide content

**Title:** We tag every alert with NIST CSF 2.0, and most of the work is in Detect

- **Govern:** privacy guardrails and rules kept as config, checked in CI.
- **Identify:** inventory of nodes, zones, badges; measured accuracy.
- **Protect:** badge swipes are checked against a real body.
- **Detect:** the room compared with the badge reader.
- **Respond:** explained alerts, operator acknowledgement, incident report.
- **Recover:** recalibrate sensing after tamper.

**Speaker line:** Every alert on the dashboard carries its CSF ids, so you can click one and see the official NIST title, and we say plainly which Functions we only touch lightly.

## Limits

- The mapping is ours. It has not been audited by NIST or anyone outside the team, and we cover 12 ids (6 subcategories and 6 categories), not the whole framework. Govern, Identify and Recover are thin: documents, config and manual steps, so the six Function tiles are not equal coverage.
- Sensing is modest. Door crossings come from CSI and can miscount. The room has 2 ESP32s, and 4 of the 5 sensing links use our own phone and laptop as transmitters, at about 1 to 7 lines/s instead of the 30 to 40 of the ESP-NOW link. Most tests run on synthetic or replayed input, and no scenario has been run live yet.
- Some inputs are stand-ins. The badge reader is software-emulated (swipes come from a tap page), so a swipe proves nothing by itself and the body check is the second factor.
