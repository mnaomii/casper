from typing import Callable

from bvl.core.state import RoomState


def make_body_check_enricher(state: RoomState) -> Callable[[dict], None]:
    def enrich(ev: dict) -> None:
        if ev.get("layer") != "digital":
            return
        data = ev.setdefault("data", {})
        zone = state.zone_for(host=ev.get("host"), user=data.get("user"))
        data["body_check"] = {"zone": zone, "body": state.body_in(zone) if zone is not None else None,
                              "sensing": state.snapshot()["sensing"]}
    return enrich
