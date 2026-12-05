from bvl.core.bus import EventBus
from bvl.core.enrich import make_body_check_enricher
from bvl.core.events import make_event
from bvl.core.state import RoomState

HOSTS = {"soc_ip": "10.0.0.1", "hosts": {"DESK-01": {"ip": "10.0.0.2", "zone": "desk", "users": ["ana"]}}}
AUTH = {"source_ip": "192.168.43.23", "kind": "web", "password_ok": True}


def setup():
    st = RoomState({}, HOSTS)
    st.set_mode("sim")
    bus = EventBus()
    bus.add_enricher(make_body_check_enricher(st))
    bus.add_listener(st.apply_event)
    return st, bus


def pub(bus, type_, user="ana", **kw):
    data = {"user": user, **AUTH} if type_ == "auth.attempt" else {}
    return bus.publish(make_event(type_, source="portal", title="t", data=data, **kw))


def test_body_check():
    st, bus = setup()
    assert pub(bus, "auth.attempt")["data"]["body_check"] == {"zone": "desk", "body": False, "sensing": "ok"}
    z = pub(bus, "zone.enter", zone="desk")
    assert "body_check" not in z["data"]
    assert pub(bus, "auth.attempt")["data"]["body_check"]["body"] is True
    assert pub(bus, "auth.attempt", user="mallory")["data"]["body_check"] == {"zone": None, "body": None, "sensing": "ok"}
    assert pub(bus, "usb.inserted", host="DESK-01")["data"]["body_check"]["zone"] == "desk"
    pub(bus, "alert.sensing_blinded")
    assert pub(bus, "auth.attempt")["data"]["body_check"]["sensing"] == "blinded"
