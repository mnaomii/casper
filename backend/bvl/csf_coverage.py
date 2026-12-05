"""CSF coverage data for the dashboard Coverage tab (card D6.5).

One row per row of the table in docs/csf-coverage.md; test_csf_coverage.py keeps them in sync.
The route GET /api/csf/coverage is mounted by role B and returns as_coverage_dict().
"""
from bvl import csf

_ROWS = [
    ('GV.OC', ['docs/privacy.md'], ['backend/tests/test_privacy.py', 'backend/tests/test_privacy_doc.py'], 'Policy and documentation only. It is not legal advice, and we do not claim GDPR or EU AI Act compliance.'),
    ('ID.AM', ['config/room.yaml', 'config/hosts.yaml', 'config/badges.yaml', 'config/radio.yaml'], ['backend/tests/test_room_yaml.py'], 'Small fixed demo inventory. Nothing is discovered automatically.'),
    ('ID.IM', ['tools/eval/evaluate.py'], ['tools/tests/test_evaluate.py'], 'Only as good as the sessions we label by hand. Numbers without a measurement are marked "estimate" on slides.'),
    ('PR.AA-03', ['alert.login_no_body', 'alert.unlock_no_body', 'alert.bruteforce'], ['backend/tests/test_rules_c.py', 'backend/tests/test_engine.py', 'backend/tests/test_csf_tags.py'], 'The portal is a demo portal, not a real identity provider. Presence says someone is in the room, not who it is.'),
    ('PR.AA-06', ['alert.tailgate', 'alert.ghost', 'alert.after_hours', 'alert.badge_denied'], ['backend/tests/test_rules_badge.py', 'backend/tests/test_rules_badge_time.py', 'backend/tests/test_badge_hook.py', 'backend/tests/test_badge_emu.py', 'backend/tests/test_scenarios_d.py', 'backend/tests/test_csf_tags.py'], 'Door crossings come from CSI and can miscount. The badge reader is software-emulated and swipes come from a tap page, so a swipe proves nothing by itself. The body check is the second factor. Tested in sim and replay, not live.'),
    ('PR.DS-02', ['alert.exfiltration'], ['backend/tests/test_rules_c.py', 'agent/tests/test_exfil_monitor.py', 'agent/tests/test_isolation.py'], 'We watch upload volume on one desk host. Data in transit is not encrypted by us; we only cut the host off.'),
    ('PR.IR', ['alert.sensing_blinded', 'alert.node_offline'], ['backend/tests/test_tamper_shield.py', 'backend/tests/test_tamper_silent.py', 'backend/tests/test_body_check.py', 'backend/tests/test_engine.py'], 'Covers our own sensors only. The backend is a single process; if it goes down, detection stops.'),
    ('PR.PS-04', ['backend/bvl/core/recorder.py'], ['backend/tests/test_recorder.py'], 'Plain local files. No signing, no remote copy. Kept 30 days, then purged.'),
    ('DE.AE-02', ['alert.bruteforce', 'alert.deauth_flood', 'alert.rogue_ap'], ['backend/tests/test_rules_c.py', 'backend/tests/test_rules_radio.py', 'backend/tests/test_csf_tags.py'], 'Fixed thresholds from `config/rules.yaml`. No learning, no baseline. The deauth flood is tested in replay only.'),
    ('DE.AE-03', ['alert.tailgate', 'alert.ghost', 'alert.after_hours', 'alert.usb_intrusion', 'alert.login_no_body', 'alert.unlock_no_body', 'alert.exfiltration'], ['backend/tests/test_rules_badge.py', 'backend/tests/test_rules_usb.py', 'backend/tests/test_rules_c.py', 'backend/tests/test_scenarios_d.py', 'backend/tests/test_csf_tags.py'], 'This is the core idea (body versus logs). It correlates two or three sources, not many. If the body sensor is wrong, the correlation is wrong.'),
    ('DE.AE-08', ['alert.exfiltration'], ['backend/tests/test_rules_c.py', 'backend/tests/test_csf_tags.py'], 'Only exfiltration is declared as an incident by a rule. Other alerts stay alerts until an operator acts.'),
    ('DE.CM-01', ['alert.bruteforce', 'alert.exfiltration', 'alert.deauth_flood', 'alert.rogue_ap'], ['backend/tests/test_rules_c.py', 'backend/tests/test_rules_radio.py', 'backend/tests/test_radio_hooks.py', 'backend/tests/test_csf_tags.py'], 'The radio watcher is not live in the 2-board build (ext mode owns the promiscuous callback), so deauth is shown from a replay. It sees only the sensing channel. Network monitoring is limited to the demo hotspot and the desk host.'),
    ('DE.CM-02', ['alert.tailgate', 'alert.ghost', 'alert.after_hours', 'alert.badge_denied', 'alert.linger', 'alert.usb_intrusion', 'alert.sensing_blinded', 'alert.node_offline'], ['backend/tests/test_rules_badge.py', 'backend/tests/test_rules_badge_time.py', 'backend/tests/test_rules_usb.py', 'backend/tests/test_tamper_silent.py', 'backend/tests/test_scenarios_d.py', 'backend/tests/test_csf_tags.py'], 'Presence and counts per zone only: four zones and the door, no positions, no identity. The room has 2 ESP32s, and 4 of the 5 sensing links use our own phone and laptop as transmitters (about 1 to 7 lines/s, not the 30 to 40 of the ESP-NOW link). Detection quality depends on calibration.'),
    ('DE.CM-03', ['alert.linger', 'alert.login_no_body', 'alert.unlock_no_body'], ['backend/tests/test_rules_badge_time.py', 'backend/tests/test_rules_c.py', 'backend/tests/test_csf_tags.py'], 'We watch login and unlock events and presence. We do not look at what a person does at the desk.'),
    ('DE.CM-09', ['alert.usb_intrusion', 'alert.exfiltration'], ['backend/tests/test_rules_usb.py', 'backend/tests/test_rules_c.py', 'agent/tests/test_usb_monitor.py', 'agent/tests/test_exfil_monitor.py'], 'The USB check covers storage devices only. Only desk hosts that run our agent are watched.'),
    ('RS.AN-03', ['backend/bvl/core/report.py'], ['backend/tests/test_report.py'], 'The report is a timeline of recorded events. It does not find a root cause by itself.'),
    ('RS.CO', ['backend/bvl/core/report.py'], ['backend/tests/test_report.py'], 'Export only. No notification to anyone outside the dashboard.'),
    ('RS.MI-01', ['response.deny_login', 'response.lock', 'response.suspend', 'response.isolate'], ['backend/tests/test_engine.py', 'backend/tests/test_agents.py', 'agent/tests/test_isolation.py', 'agent/tests/test_procctl.py'], 'Isolation is a local Windows Firewall rule, so a local admin could undo it (see `docs/pitch-limits.md`). Containment is for the desk host only.'),
    ('RC.RP', ['response.release', 'sensing.calibrated'], ['backend/tests/test_agents.py', 'backend/tests/test_report.py', 'backend/tests/test_zone_calibration.py'], 'Release is a manual or timed action (auto release after 10 minutes). Recalibration is run by a person.'),
]

COVERAGE: list[dict] = [
    {
        "id": i,
        "function": csf.function_of(i),
        "title": csf.title_of(i),
        "implemented_by": list(impl),
        "tested_by": list(tested),
        "limits": limits,
    }
    for i, impl, tested, limits in _ROWS
]


def as_coverage_dict() -> dict:
    return {"rows": COVERAGE, "functions": csf.FUNCTIONS}
