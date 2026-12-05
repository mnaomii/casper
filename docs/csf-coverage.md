# NIST CSF 2.0 coverage

This is what Body-vs-Logs covers in NIST CSF 2.0 (CSWP 29, February 2024), what implements it, how it is tested, and where it stops. The ids and titles come from `backend/bvl/csf.py` (checked in `docs/csf-verification.md`). The alert-to-id mapping is the tag table in contract section 24.2. `backend/tests/test_csf_tags.py` checks it against the rule code, and `backend/tests/test_csf_doc.py` checks this file against both.

## Coverage table

Rows with no `-NN` suffix are category-level ids (the contract uses them that way), so the title is the category title. Alert types are listed by what the code emits today.

| Subcategory | Official title | Implemented by | Tested by | Limits |
|---|---|---|---|---|
| `GV.OC` | Organizational Context | Guardrails (contract section 18) and `docs/privacy.md`. No alert carries this tag. | `backend/tests/test_privacy.py`, `test_privacy_doc.py` | Policy and documentation only. It is not legal advice, and we do not claim GDPR or EU AI Act compliance. |
| `ID.AM` | Asset Management | Inventory in `config/room.yaml`, `hosts.yaml`, `badges.yaml`, `radio.yaml` (nodes, hosts, badges, protected SSIDs). No alert carries this tag. | `backend/tests/test_room_yaml.py` | Small fixed demo inventory. Nothing is discovered automatically. |
| `ID.IM` | Improvement | Accuracy and latency numbers (contract section 23), computed by `tools/eval/evaluate.py`. | `tools/tests/test_evaluate.py` | Only as good as the sessions we label by hand. Numbers without a measurement are marked "estimate" on slides. |
| `PR.AA-03` | Users, services, and hardware are authenticated | `alert.login_no_body`, `alert.unlock_no_body`, `alert.bruteforce` (role C: portal login gated on presence; `login_vs_body.py`, `bruteforce.py`) | `backend/tests/test_rules_c.py`, `test_engine.py`, `test_csf_tags.py` | The portal is a demo portal, not a real identity provider. Presence says someone is in the room, not who it is. |
| `PR.AA-06` | Physical access to assets is managed, monitored, and enforced commensurate with risk | `alert.tailgate`, `alert.ghost`, `alert.after_hours`, `alert.badge_denied` (`badge_vs_body.py`, badge swipes from a software-emulated reader, #356: tap page `badge.html`, `POST /api/badge/tap`, events labelled `data.emulated: true`) | `backend/tests/test_rules_badge.py`, `test_rules_badge_time.py`, `test_badge_hook.py`, `test_badge_emu.py`, `test_scenarios_d.py`, `test_csf_tags.py` | Door crossings come from CSI and can miscount. The badge reader is software-emulated and swipes come from a tap page, so a swipe proves nothing by itself. The body check is the second factor. Tested in sim and replay, not live. |
| `PR.DS-02` | The confidentiality, integrity, and availability of data-in-transit are protected | `alert.exfiltration` (role C: upload detection, process suspend, host isolation; `exfil.py`) | `backend/tests/test_rules_c.py`, `agent/tests/test_exfil_monitor.py`, `agent/tests/test_isolation.py` | We watch upload volume on one desk host. Data in transit is not encrypted by us; we only cut the host off. |
| `PR.IR` | Technology Infrastructure Resilience | `alert.sensing_blinded`, `alert.node_offline` (resilience of the monitoring itself; `tamper.py`) | `backend/tests/test_tamper_shield.py`, `test_tamper_silent.py`, `test_body_check.py`, `test_engine.py` | Covers our own sensors only. The backend is a single process; if it goes down, detection stops. |
| `PR.PS-04` | Log records are generated and made available for continuous monitoring | Append-only JSONL event log, `data/events-*.jsonl` (`backend/bvl/core/recorder.py`) | `backend/tests/test_recorder.py` | Plain local files. No signing, no remote copy. Kept 30 days, then purged. |
| `DE.AE-02` | Potentially adverse events are analyzed to better understand associated activities | `alert.bruteforce`, `alert.deauth_flood`, `alert.rogue_ap` | `backend/tests/test_rules_c.py`, `test_rules_radio.py`, `test_csf_tags.py` | Fixed thresholds from `config/rules.yaml`. No learning, no baseline. The deauth flood is tested in replay only. |
| `DE.AE-03` | Information is correlated from multiple sources | `alert.tailgate`, `alert.ghost`, `alert.after_hours`, `alert.usb_intrusion`, `alert.login_no_body`, `alert.unlock_no_body`, `alert.exfiltration` | `backend/tests/test_rules_badge.py`, `test_rules_usb.py`, `test_rules_c.py`, `test_scenarios_d.py`, `test_csf_tags.py` | This is the core idea (body versus logs). It correlates two or three sources, not many. If the body sensor is wrong, the correlation is wrong. |
| `DE.AE-08` | Incidents are declared when adverse events meet the defined incident criteria | `alert.exfiltration` | `backend/tests/test_rules_c.py`, `test_csf_tags.py` | Only exfiltration is declared as an incident by a rule. Other alerts stay alerts until an operator acts. |
| `DE.CM-01` | Networks and network services are monitored to find potentially adverse events | `alert.bruteforce`, `alert.exfiltration`, `alert.deauth_flood`, `alert.rogue_ap` | `backend/tests/test_rules_c.py`, `test_rules_radio.py`, `test_radio_hooks.py`, `test_csf_tags.py` | The radio watcher is not live in the 2-board build (ext mode owns the promiscuous callback), so deauth is shown from a replay. It sees only the sensing channel. Network monitoring is limited to the demo hotspot and the desk host. |
| `DE.CM-02` | The physical environment is monitored to find potentially adverse events | `alert.tailgate`, `alert.ghost`, `alert.after_hours`, `alert.badge_denied`, `alert.linger`, `alert.usb_intrusion`, `alert.sensing_blinded`, `alert.node_offline` | `backend/tests/test_rules_badge.py`, `test_rules_badge_time.py`, `test_rules_usb.py`, `test_tamper_silent.py`, `test_scenarios_d.py`, `test_csf_tags.py` | Presence and counts per zone only: four zones and the door, no positions, no identity. The room has 2 ESP32s, and 4 of the 5 sensing links use our own phone and laptop as transmitters (about 1 to 7 lines/s, not the 30 to 40 of the ESP-NOW link). Detection quality depends on calibration. |
| `DE.CM-03` | Personnel activity and technology usage are monitored to find potentially adverse events | `alert.linger`, `alert.login_no_body`, `alert.unlock_no_body` | `backend/tests/test_rules_badge_time.py`, `test_rules_c.py`, `test_csf_tags.py` | We watch login and unlock events and presence. We do not look at what a person does at the desk. |
| `DE.CM-09` | Computing hardware and software, runtime environments, and their data are monitored to find potentially adverse events | `alert.usb_intrusion`, `alert.exfiltration` | `backend/tests/test_rules_usb.py`, `test_rules_c.py`, `agent/tests/test_usb_monitor.py`, `agent/tests/test_exfil_monitor.py` | The USB check covers storage devices only. Only desk hosts that run our agent are watched. |
| `RS.AN-03` | Analysis is performed to establish what has taken place during an incident and the root cause of the incident | Incident report export (`backend/bvl/core/report.py`, role B) | `backend/tests/test_report.py` | The report is a timeline of recorded events. It does not find a root cause by itself. |
| `RS.CO` | Incident Response Reporting and Communication | Incident report export (`backend/bvl/core/report.py`, role B) | `backend/tests/test_report.py` | Export only. No notification to anyone outside the dashboard. |
| `RS.MI-01` | Incidents are contained | `response.deny_login`, `response.lock`, `response.suspend`, `response.isolate` (`backend/bvl/core/engine.py`, `agents.py`, desk agent) | `backend/tests/test_engine.py`, `test_agents.py`, `agent/tests/test_isolation.py`, `agent/tests/test_procctl.py` | Isolation is a local Windows Firewall rule, so a local admin could undo it (see `docs/pitch-limits.md`). Containment is for the desk host only. |
| `RC.RP` | Incident Recovery Plan Execution | `response.release`, `sensing.calibrated` (after tamper) | `backend/tests/test_agents.py`, `test_report.py`, `test_zone_calibration.py` | Release is a manual or timed action (auto release after 10 minutes). Recalibration is run by a person. |

Test paths without a folder are in `backend/tests/`. "Tested in sim and replay" is the honest state for anything that needs the room: the alert logic runs in pytest on recorded or synthetic input, not on live hardware. The badge swipes are emulated in software, and the deauth flood is shown from a replay.

## Functions in one paragraph each

**Govern (GV).** Rules and thresholds live in `config/rules.yaml`, and the privacy guardrails (contract section 18, `docs/privacy.md`) are written down and checked in CI. We only touch the Organizational Context category. We do not offer a full governance program.

**Identify (ID).** The nodes, hosts, badges and protected SSIDs are listed in `config/*.yaml`. Every alert says why it fired. The accuracy and latency numbers we measure feed Improvement. The inventory is small and typed in by hand.

**Protect (PR).** Login is allowed only when a body is present. Door badge swipes (from a software-emulated reader) are checked against who actually walked in. Events are written to an append-only log. The exfiltration response protects data in transit by cutting the host off. Protect is a smaller part of the product than Detect.

**Detect (DE), the core.** We watch the physical room, the network, login and USB activity, and compare them. A login with nobody at the desk, or a USB stick after an unbadged entry, is found because two sources disagree. The radio part (deauth flood) is shown from a replay. This function has the most tags and the most tests.

**Respond (RS).** We can deny a login, lock the session, suspend a process and isolate a host. The incident report lists what happened in order. Containment works on desk hosts that run our agent, and nowhere else.

**Recover (RC).** Isolation and locks can be released, and sensing can be recalibrated after tamper. Release is mostly manual, with a timed fail-safe for isolation.

## Scenario to Function

Scenario numbers are from contract section 2. The checks here run in sim and replay (pytest). No scenario has been run live yet, see `docs/integration-log.md`.

1. Normal: Protect (an emulated badge swipe and a login that match a body).
2. Tailgate: Detect (`alert.tailgate`; physical access, PR.AA-06, is the Protect side).
3. Login without a body: Protect, Detect and Respond (login denied, desk locked).
4. Ghost and USB: Detect and Respond (`alert.ghost`, `alert.usb_intrusion`, then `response.lock`).
5. Blinding: Detect (monitoring resilience, PR.IR).
6. Exfiltration: Detect, Respond and Recover (process suspended, host isolated, then released).
7. Radio attack: Detect (`alert.deauth_flood`, `alert.rogue_ap`). The deauth flood is shown from a replay, tested in sim and replay.

## Slide content

**Title:** We tag every alert with NIST CSF 2.0, and most of the work is in Detect

- **Govern:** privacy guardrails and rules kept as config, checked in CI.
- **Identify:** inventory of nodes, hosts, badges; measured accuracy.
- **Protect:** logins and badge swipes are checked against a real body.
- **Detect:** room, network, USB, login compared; radio from replay.
- **Respond:** deny login, lock, suspend a process, isolate a host.
- **Recover:** release the host, recalibrate sensing, timed fail-safe.

**Speaker line:** Every alert on the dashboard carries its CSF ids, so you can click one and see the official NIST title, and we say plainly which Functions we only touch lightly.

## Limits

- The mapping is ours. It has not been audited by NIST or anyone outside the team, and we cover 19 ids (13 subcategories and 6 categories), not the whole framework. Govern, Identify and Recover are thin: documents, config and manual steps, so the six Function tiles are not equal coverage.
- Sensing is modest. Door crossings come from CSI and can miscount. The room has 2 ESP32s, and 4 of the 5 sensing links use our own phone and laptop as transmitters, at about 1 to 7 lines/s instead of the 30 to 40 of the ESP-NOW link. Most tests run on synthetic or replayed input, and no scenario has been run live yet.
- Some inputs are stand-ins. The badge reader is software-emulated (swipes come from a tap page), so a swipe proves nothing by itself and the body check is the second factor. The radio watcher is not live in the 2-board build, so deauth is shown from a replay, and it sees only the sensing channel. The USB check covers storage only.
