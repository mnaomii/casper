"""Diamond layout (A1.15): laptop in front of the door, phone facing it, C6 / CAM in the middle of the side walls."""
from pathlib import Path

import yaml

from bvl.sensing import SensingEngine

ROOM = Path(__file__).resolve().parents[2] / "config" / "room.yaml"
SQUARE = Path(__file__).resolve().parent / "fixtures" / "room_square.yaml"
DIAMOND = {
    "nodes": {0: {"name": "C6", "pos": [0.0, 1.5]}, 1: {"name": "Laptop", "pos": [1.5, 0.0], "kind": "ext"},
              2: {"name": "Phone", "pos": [1.5, 3.0], "kind": "ext"}, 3: {"name": "CAM", "pos": [3.0, 1.5]}},
    "links": ["0-1", "2-3", "0-3", "0-2", "1-3"],
    "door": {"link": ["0-1", "1-3"], "side": "top"},
    "zones": {
        "door": {"label": "Entrance", "polygon": [[0, 0], [3, 0], [1.5, 1.5]], "links": ["0-1", "1-3"]},
        "desk": {"label": "Desk (DESK-01)", "polygon": [[0, 0], [0, 3], [1.5, 1.5]], "links": ["0-1", "0-2", "0-3"]},
        "workbench": {"label": "Workbench", "polygon": [[3, 0], [3, 3], [1.5, 1.5]], "links": ["1-3", "2-3", "0-3"]},
        "rack": {"label": "Server rack", "polygon": [[0, 3], [3, 3], [1.5, 1.5]], "links": ["0-2", "2-3"],
                 "restricted": True},
    },
}


def diamond_cfg():
    cfg = yaml.safe_load(ROOM.read_text(encoding="utf-8"))
    cfg.update(DIAMOND)
    return cfg


def test_engine_reads_door_links_and_zone_links(tmp_path):
    eng = SensingEngine(diamond_cfg(), lambda e: None, calibration_path=tmp_path / "cal.json")
    assert eng.door.door_links == ["0-1", "1-3"]
    assert eng.classifier.templates["rack"].tolist() == [0.1, 1.0, 0.1, 1.0, 0.1]


def test_door_links_stay_required_at_calibration(tmp_path):
    # ext links may be silent at the empty calibration, the door links may not (as the single 0-3 before)
    eng = SensingEngine(diamond_cfg(), lambda e: None, calibration_path=tmp_path / "cal.json")
    assert eng._optional_links() == ["2-3", "0-2"]


def test_square_layout_unchanged(tmp_path):
    cfg = yaml.safe_load(SQUARE.read_text(encoding="utf-8"))
    eng = SensingEngine(cfg, lambda e: None, calibration_path=tmp_path / "cal.json")
    assert eng.door.door_links == ["0-3"]
    assert eng.classifier.templates["desk"].tolist() == [1.0, 0.1, 0.1, 0.6, 0.6]   # square side + diagonals


def test_live_room_yaml_is_the_diamond(tmp_path):
    cfg = yaml.safe_load(ROOM.read_text(encoding="utf-8"))
    assert cfg["door"]["link"] == DIAMOND["door"]["link"] and cfg["door"]["side"] == "top"
    assert {n: c["pos"] for n, c in cfg["nodes"].items()} == {n: c["pos"] for n, c in DIAMOND["nodes"].items()}
    assert {z: c["links"] for z, c in cfg["zones"].items()} == {z: c["links"] for z, c in DIAMOND["zones"].items()}
