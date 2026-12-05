import re

import pytest

from bvl.core.events import complete_incoming, infer_layer, make_event, validate_event

CLOCK = lambda: 1000.0

ALERT_DATA = {"explanation": "Two people entered on one badge.", "response": "alert only",
              "csf": ["PR.AA-06", "DE.CM-02", "DE.AE-03"]}


def test_make_event_shape():
    ev = make_event("zone.enter", source="sensing", title="Movement in Desk zone", zone="desk", clock=CLOCK)
    assert re.fullmatch(r"e_[0-9a-f]{12}", ev["id"])
    assert ev["ts"] == 1000.0
    assert list(ev) == ["id", "ts", "source_ts", "type", "layer", "severity", "source", "title",
                        "zone", "host", "data", "related"]
    assert ev["layer"] == "physical" and ev["data"] == {} and ev["related"] == []
    validate_event(ev)


@pytest.mark.parametrize("type_, layer", [
    ("zone.enter", "physical"), ("door.cross", "physical"), ("badge.swipe", "physical"),
    ("sensing.calibrated", "physical"), ("mmw.presence", "physical"),
    ("auth.login", "digital"), ("net.upload_spike", "digital"), ("usb.inserted", "digital"),
    ("radio.rogue_ap", "radio"), ("response.lock", "response"), ("system.mode", "system"),
    ("weird.thing", "system"), ("alert.tailgate", "system"),
])
def test_infer_layer(type_, layer):
    assert infer_layer(type_) == layer


def test_alert_layer_follows_related():
    assert infer_layer("alert.login_no_body", "digital") == "digital"
    ev = make_event("alert.tailgate", severity="high", source="rule:badge_vs_body", title="Tailgate",
                    data=ALERT_DATA, related=("e_1",), related_layer="physical", clock=CLOCK)
    assert ev["layer"] == "physical" and ev["related"] == ["e_1"]


def test_title_truncated_to_80():
    ev = make_event("zone.enter", source="sensing", title="x" * 100, clock=CLOCK)
    assert len(ev["title"]) == 80 and ev["title"].endswith("…")
    assert make_event("zone.enter", source="s", title="y" * 80)["title"] == "y" * 80


@pytest.mark.parametrize("bad", [
    {"severity": "urgent"},
    {"layer": "astral"},
    {"title": ""},
    {"type": "nodot"},
])
def test_validate_rejects_bad_fields(bad):
    ev = make_event("zone.enter", source="sensing", title="t", clock=CLOCK) | bad
    with pytest.raises(ValueError):
        validate_event(ev)


def test_validate_rejects_missing_key():
    ev = make_event("zone.enter", source="sensing", title="t", clock=CLOCK)
    del ev["source"]
    with pytest.raises(ValueError, match="source"):
        validate_event(ev)


def test_alert_needs_explanation_response_csf_and_severity():
    ok = make_event("alert.tailgate", severity="high", source="rule:x", title="Tailgate", data=ALERT_DATA)
    validate_event(ok)
    for key in ("explanation", "response", "csf"):
        data = {k: v for k, v in ALERT_DATA.items() if k != key}
        with pytest.raises(ValueError, match=key):
            validate_event(ok | {"data": data})
    with pytest.raises(ValueError):
        validate_event(ok | {"data": ALERT_DATA | {"csf": []}})
    with pytest.raises(ValueError, match="severity"):
        validate_event(ok | {"severity": "info"})


def test_unknown_csf_id_rejected():
    pytest.importorskip("bvl.csf")
    ev = make_event("alert.tailgate", severity="high", source="rule:x", title="T",
                    data=ALERT_DATA | {"csf": ["NOPE"]})
    with pytest.raises(ValueError):
        validate_event(ev)


def test_complete_incoming_overwrites_id_ts_and_strips_body_check():
    raw = {"id": "e_forged", "ts": 1.0, "type": "auth.attempt", "source": "portal", "title": "Login ana",
           "data": {"user": "ana", "body_check": {"body": True}}}
    ev = complete_incoming(raw, clock=CLOCK)
    assert ev["id"] != "e_forged" and re.fullmatch(r"e_[0-9a-f]{12}", ev["id"])
    assert ev["ts"] == 1000.0
    assert ev["data"] == {"user": "ana"}
    assert raw["data"]["body_check"] == {"body": True}  # caller's dict untouched
    assert ev["layer"] == "digital" and ev["severity"] == "info" and ev["related"] == []


@pytest.mark.parametrize("raw", [
    {"source": "portal", "title": "t"},
    {"type": "auth.login", "source": "portal", "title": 5},
    {"type": "auth.login", "source": "portal", "title": "t", "data": [1]},
    {"type": "auth.login", "source": "portal", "title": "t", "severity": "huge"},
])
def test_complete_incoming_rejects_bad_input(raw):
    with pytest.raises(ValueError):
        complete_incoming(raw)
