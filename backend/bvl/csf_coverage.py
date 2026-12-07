"""CSF coverage data for the dashboard Coverage tab (card D6.5).

One row per row of the table in docs/csf-coverage.md; test_csf_coverage.py keeps them in sync.
The route GET /api/csf/coverage is mounted by role B and returns as_coverage_dict().
"""
from bvl import csf

_ROWS = [
    ('GV.OC', ['docs/privacy.md'], ['backend/tests/test_privacy.py', 'backend/tests/test_privacy_doc.py'], 'Policy and documentation only. It is not legal advice, and we do not claim GDPR or EU AI Act compliance.'),
    ('ID.AM', ['config/room.yaml', 'config/badges.yaml'], ['backend/tests/test_room_yaml.py'], 'Small fixed demo inventory. Nothing is discovered automatically.'),
    ('ID.IM', ['tools/eval/evaluate.py'], ['tools/tests/test_evaluate.py'], 'Only as good as the sessions we label by hand. Numbers without a measurement are marked "estimate" on slides.'),
    ('PR.AA-06', ['alert.tailgate', 'alert.ghost', 'alert.after_hours', 'alert.badge_denied'], ['backend/tests/test_rules_badge.py', 'backend/tests/test_rules_badge_time.py', 'backend/tests/test_badge_hook.py', 'backend/tests/test_badge_emu.py', 'backend/tests/test_scenarios_d.py', 'backend/tests/test_csf_tags.py'], 'Door crossings come from CSI and can miscount. The badge reader is software-emulated and swipes come from a tap page, so a swipe proves nothing by itself. The body check is the second factor. Tested in sim and replay, not live.'),
    ('PR.IR', ['alert.sensing_blinded', 'alert.node_offline'], ['backend/tests/test_tamper_shield.py', 'backend/tests/test_tamper_silent.py', 'backend/tests/test_engine.py'], 'Covers our own sensors only. The backend is a single process; if it goes down, detection stops.'),
    ('PR.PS-04', ['backend/bvl/core/recorder.py'], ['backend/tests/test_recorder.py'], 'Plain local files. No signing, no remote copy. Kept 30 days, then purged.'),
    ('DE.AE-03', ['alert.tailgate', 'alert.ghost', 'alert.after_hours'], ['backend/tests/test_rules_badge.py', 'backend/tests/test_scenarios_d.py', 'backend/tests/test_csf_tags.py'], 'This is the core idea (body versus logs). It correlates two sources, the badge reader and the room, not many. If the body sensor is wrong, the correlation is wrong.'),
    ('DE.CM-02', ['alert.tailgate', 'alert.ghost', 'alert.after_hours', 'alert.badge_denied', 'alert.linger', 'alert.sensing_blinded', 'alert.node_offline'], ['backend/tests/test_rules_badge.py', 'backend/tests/test_rules_badge_time.py', 'backend/tests/test_tamper_silent.py', 'backend/tests/test_scenarios_d.py', 'backend/tests/test_csf_tags.py'], 'Presence and counts per zone only: four zones and the door, no positions, no identity. The room has 2 ESP32s, and 4 of the 5 sensing links use our own phone and laptop as transmitters (about 1 to 7 lines/s, not the 30 to 40 of the ESP-NOW link). Detection quality depends on calibration.'),
    ('DE.CM-03', ['alert.linger'], ['backend/tests/test_rules_badge_time.py', 'backend/tests/test_csf_tags.py'], 'We watch presence and badge swipes. We do not look at what a person does in the room.'),
    ('RS.AN-03', ['backend/bvl/core/report.py'], ['backend/tests/test_report.py'], 'The report is a timeline of recorded events. It does not find a root cause by itself.'),
    ('RS.CO', ['backend/bvl/core/report.py'], ['backend/tests/test_report.py'], 'Export only. No notification to anyone outside the dashboard.'),
    ('RC.RP', ['sensing.calibrated'], ['backend/tests/test_report.py', 'backend/tests/test_zone_calibration.py'], 'Recalibration is run by a person.'),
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
