"""4-ESP32 layout for engine tests that use the synthetic 4-node stream (``bvl.sensing.synth``).

The generic engine behaviour (6 links, zones from geometry, door FSM) is still tested on the full square,
so these tests take the square 2-board fixture (``fixtures/room_square.yaml``; ``config/room.yaml`` is the
diamond layout since A1.15) and put the original 4 nodes and 6 links back.
"""

from __future__ import annotations

import copy

FOUR_NODES = {
    0: {"name": "NW", "pos": [0.0, 0.0], "door_node": True},
    1: {"name": "NE", "pos": [3.0, 0.0]},
    2: {"name": "SE", "pos": [3.0, 3.0]},
    3: {"name": "SW", "pos": [0.0, 3.0]},
}
SIX_LINKS = ["0-1", "1-2", "2-3", "0-3", "0-2", "1-3"]


def four_boards(cfg: dict) -> dict:
    out = copy.deepcopy(cfg)
    out["nodes"] = copy.deepcopy(FOUR_NODES)
    out["links"] = list(SIX_LINKS)
    return out
