from pathlib import Path

import yaml

ROOM = Path(__file__).resolve().parents[2] / "config" / "room.yaml"


def _load():
    with ROOM.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def test_top_level_keys():
    cfg = _load()
    for key in ("room", "nodes", "links", "door", "zones", "sensing"):
        assert key in cfg


def test_links_and_door():
    cfg = _load()
    assert cfg["links"] == ["0-1", "2-3", "0-3", "0-2", "1-3"]     # 2 boards + 2 ext transmitters: no 1-2
    assert cfg["door"]["link"] == ["0-1", "1-3"]                   # diamond (A1.15): the laptop's two links
    assert cfg["door"]["side"] == "top"
    for z, c in cfg["zones"].items():
        assert set(c["links"]) <= set(cfg["links"]), z


def test_zones():
    cfg = _load()
    assert set(cfg["zones"]) == {"door", "desk", "workbench", "rack"}
    assert cfg["zones"]["rack"].get("restricted") is True


def test_nodes():
    cfg = _load()
    assert set(cfg["nodes"]) == {0, 1, 2, 3}
    kinds = {n: c.get("kind", "esp32") for n, c in cfg["nodes"].items()}
    assert kinds == {0: "esp32", 1: "ext", 2: "ext", 3: "esp32"}
    # every link has at least one ESP32 end (a receiver)
    for link in cfg["links"]:
        a, b = (int(x) for x in link.split("-"))
        assert "esp32" in (kinds[a], kinds[b])


def test_sensing():
    s = _load()["sensing"]
    assert s["channel"] in (1, 6, 11)
    assert s["z_on"] > s["z_off"]
    for key in ("probe_rate_hz", "window_s", "z_on_s", "z_off_s", "eps", "hampel", "presume_hold_s",
                "zone_gate_sum", "zone_min_similarity", "zone_hold_s", "node_online_s"):
        assert key in s
