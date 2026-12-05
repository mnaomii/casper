import numpy as np
import pytest

from bvl.sensing.zones import ZoneClassifier, features, geometry_templates

LINKS = ["0-1", "1-2", "2-3", "0-3", "0-2", "1-3"]


def t(k):
    return round(0.1 * k, 3)


def test_geometry_templates():
    tp = geometry_templates(LINKS)
    assert tp["desk"].tolist() == [1.0, 0.1, 0.1, 0.1, 0.6, 0.6]
    assert tp["door"].tolist() == [0.1, 0.1, 0.1, 1.0, 0.6, 0.6]
    assert tp["workbench"].tolist() == [0.1, 1.0, 0.1, 0.1, 0.6, 0.6]
    assert tp["rack"].tolist() == [0.1, 0.1, 1.0, 0.1, 0.6, 0.6]


def _classify(z, **kw):
    c = ZoneClassifier(LINKS, **kw)
    return c.classify(features(z, LINKS))


def test_desk():
    r = _classify({"0-1": 20, "0-2": 20, "1-3": 20})
    assert r.label == "desk"
    assert r.similarity == pytest.approx(0.960, abs=0.01)
    r = _classify({"0-1": 10, "0-2": 6, "1-3": 6})
    assert r.label == "desk"
    assert r.similarity == pytest.approx(0.992, abs=0.005)


@pytest.mark.parametrize("side,zone", [("0-3", "door"), ("1-2", "workbench"), ("2-3", "rack")])
def test_other_zones(side, zone):
    assert _classify({side: 20, "0-2": 20, "1-3": 20}).label == zone


def test_gate():
    r = _classify({"1-3": 3})
    assert r.label is None
    assert r.similarity == 0.0
    assert all(v == 0.0 for v in r.scores.values())


def test_uncertain():
    r = _classify({"1-2": 5, "0-3": 5})
    assert r.similarity == pytest.approx(0.588, abs=0.01)
    assert r.label == "uncertain"


def test_clipping():
    assert features({"0-1": 100}, LINKS)[0] == 20.0
    assert features({"0-1": -5}, LINKS)[0] == 0.0
    assert features({"0-1": None}, LINKS)[0] == 0.0
    a = _classify({"0-1": 100, "0-2": 100, "1-3": 100})
    b = _classify({"0-1": 20, "0-2": 20, "1-3": 20})
    assert a.similarity == pytest.approx(b.similarity)


DESK = {"0-1": 20, "0-2": 20, "1-3": 20}
DOOR = {"0-3": 20, "0-2": 20, "1-3": 20}


def test_smoothing():
    c = ZoneClassifier(LINKS)
    for k in range(5):
        assert c.update(DESK, t(k)).confirmed is None, k
    assert c.update(DESK, t(5)).confirmed == "desk"
    # 0.3 s blip of the door pattern
    for k in range(6, 9):
        assert c.update(DOOR, t(k)).confirmed == "desk"
    for k in range(9, 15):
        assert c.update(DESK, t(k)).confirmed == "desk"
    # pattern stops at 1.5 s: confirmed clears 0.5 s later
    for k in range(15, 20):
        assert c.update({}, t(k)).confirmed == "desk", k
    assert c.update({}, t(20)).confirmed is None


def test_set_template():
    c = ZoneClassifier(LINKS)
    diag = features({"0-2": 20, "1-3": 20}, LINKS)
    c.set_template("desk", [0, 0, 0, 0, 1, 1])
    r = c.classify(diag)
    assert r.label == "desk"
    assert r.similarity == pytest.approx(1.0)
    vec = np.array([0, 0, 0, 0, 1, 1], dtype=float)
    c.set_template("door", vec)
    vec[0] = 9
    assert c.templates["door"][0] == 0    # stored a copy


# ---------------------------------------------------------------- zone links from room.yaml (A1.15, diamond layout)
DIAMOND = ["0-1", "2-3", "0-3", "0-2", "1-3"]
ZL = {"door": ["0-2", "2-3"], "desk": ["0-2", "0-1", "0-3"], "workbench": ["2-3", "1-3", "0-3"], "rack": ["0-1", "1-3"]}


def test_zone_links_override_the_square_templates():
    tp = geometry_templates(DIAMOND, ZL)
    assert tp["door"].tolist() == [0.1, 1.0, 0.1, 1.0, 0.1]
    assert tp["rack"].tolist() == [1.0, 0.1, 0.1, 0.1, 1.0]
    assert geometry_templates(LINKS, {})["desk"].tolist() == [1.0, 0.1, 0.1, 0.1, 0.6, 0.6]   # unchanged without


@pytest.mark.parametrize("z,zone", [({"0-2": 20, "2-3": 20}, "door"),
                                    ({"0-2": 15, "0-1": 15, "0-3": 15}, "desk"),
                                    ({"2-3": 15, "1-3": 15, "0-3": 15}, "workbench"),
                                    ({"0-1": 20, "1-3": 20}, "rack")])
def test_diamond_zones(z, zone):
    c = ZoneClassifier(DIAMOND, zone_links=ZL)
    assert c.classify(features(z, DIAMOND)).label == zone


def test_zone_links_must_exist_in_the_room():
    with pytest.raises(ValueError):
        ZoneClassifier(DIAMOND, zone_links={"workbench": ["1-2"]})


def test_no_missing_side_warning_when_zones_list_links(caplog):
    with caplog.at_level("WARNING", logger="bvl.sensing"):
        ZoneClassifier(DIAMOND, zone_links=ZL)
    assert "has no side link" not in caplog.text
