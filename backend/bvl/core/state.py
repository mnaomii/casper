"""Room state (contract §14). Rules read it; the 5 Hz broadcast serialises snapshot()."""
import time

DEFAULT_ZONES = ["door", "desk", "workbench", "rack"]


def _empty_zone() -> dict:
    return {"occupied": False, "presumed": False, "last_motion": None, "score": 0.0}


def _new_agent() -> dict:
    return {"connected": False, "locked": False, "isolated": False, "suspended_pids": []}


class RoomState:
    def __init__(self, room_cfg: dict, hosts_cfg: dict, clock=time.time):
        self.clock = clock
        self.hosts_cfg = hosts_cfg or {}
        self.zone_ids = list((room_cfg or {}).get("zones") or DEFAULT_ZONES)
        self.mode = "live"
        self.armed = False
        self.extras: dict = {}  # R5: other roles stash objects here; never serialised
        self.agents: dict = {}
        self.radio = {"aps": []}
        self.last_badge = None
        self.ml_intruder: dict | None = None  # ML9 advisory score; only set (and serialised) in shadow mode
        self._frag: dict = {}
        self._sim_zones = {z: _empty_zone() for z in self.zone_ids}
        self._sim_occupancy = 0
        self._sim_sensing = "ok"

    def set_sensing_fragment(self, frag: dict) -> None:
        self._frag = frag

    def set_mode(self, mode: str) -> None:
        self.mode = mode

    def set_agent(self, host: str, **fields) -> None:
        self.agents.setdefault(host, _new_agent()).update(fields)

    def reset_sim(self) -> None:
        self._sim_zones = {z: _empty_zone() for z in self.zone_ids}
        self._sim_occupancy = 0
        self._sim_sensing = "ok"

    def apply_event(self, ev: dict) -> None:
        t, data, zone, host = ev["type"], ev.get("data") or {}, ev.get("zone"), ev.get("host")
        if t == "system.armed":
            self.armed = bool(data.get("armed"))
        elif t == "system.mode":
            self.mode = data["mode"]
        elif t == "badge.swipe":
            self.last_badge = {"ts": ev["ts"], "holder": data.get("holder"), "authorized": data.get("authorized")}
        elif t == "auth.lock" and host:
            self.set_agent(host, locked=True)
        elif t == "auth.unlock" and host:
            self.set_agent(host, locked=False)
        elif t == "system.agent" and host:
            self.set_agent(host, connected=bool(data.get("connected")))
        if self.mode != "sim":
            return
        if t == "zone.enter" and zone in self._sim_zones:
            self._sim_zones[zone] = {"occupied": True, "presumed": False, "last_motion": ev["ts"],
                                     "score": data.get("confidence") or 1.0}
        elif t == "zone.exit" and zone in self._sim_zones:
            self._sim_zones[zone].update(occupied=False, presumed=False, score=0.0)
        elif t == "door.cross":
            if data.get("occupancy_after") is not None:
                self._sim_occupancy = data["occupancy_after"]
            elif data.get("direction") in ("in", "out"):
                self._sim_occupancy = max(0, self._sim_occupancy + (1 if data["direction"] == "in" else -1))
        elif t == "alert.sensing_blinded":
            self._sim_sensing = "blinded"
        elif t == "sensing.calibrated":
            self._sim_sensing = "ok"

    def _zones(self) -> dict:
        if self.mode == "sim":
            return self._sim_zones
        frag = self._frag.get("zones") or {}
        return {z: {**_empty_zone(), **frag.get(z, {})} for z in self.zone_ids}

    def body_in(self, zone: str | None) -> bool:
        z = self._zones().get(zone)
        return bool(z and (z["occupied"] or z["presumed"]))

    def zone_empty(self, zone: str | None) -> bool:
        return not self.body_in(zone)

    @property
    def occupancy(self) -> int:
        """People in the room (rules read ``st.occupancy``, e.g. badge_vs_body): the sim counter in sim mode,
        else the sensing fragment's count. Same value as ``snapshot()["occupancy"]``."""
        if self.mode == "sim":
            return self._sim_occupancy
        return self._frag.get("occupancy", 0)

    def zone_for(self, host: str | None = None, user: str | None = None) -> str | None:
        hosts = self.hosts_cfg.get("hosts") or {}
        if host and (hosts.get(host) or {}).get("zone"):
            return hosts[host]["zone"]
        for cfg in hosts.values():
            if user and user in (cfg.get("users") or []) and cfg.get("zone"):
                return cfg["zone"]
        return None

    def snapshot(self) -> dict:
        sim = self.mode == "sim"
        if sim:
            sensing = self._sim_sensing
            links, nodes, calibration = {}, {}, {"empty_at": None, "zones": []}
        else:
            f = self._frag
            sensing = f.get("sensing", "uncalibrated")
            links, nodes = f.get("links", {}), f.get("nodes", {})
            calibration = f.get("calibration", {"empty_at": None, "zones": []})
        if self.extras.get("blinded"):
            sensing = "blinded"
        snap = {"ts": self.clock(), "mode": self.mode, "armed": self.armed, "sensing": sensing,
                "occupancy": self.occupancy, "zones": self._zones(), "links": links, "nodes": nodes,
                "agents": self.agents, "calibration": calibration, "radio": self.radio,
                "last_badge": self.last_badge}
        if not sim and isinstance(self._frag.get("ml"), dict):
            snap["ml"] = self._frag["ml"]       # ML5: present only when sensing.ml is shadow / auto
        if not sim and isinstance(self._frag.get("scan"), dict):
            snap["scan"] = self._frag["scan"]   # A1.16a: present only when room.yaml has a scan block
        if self.ml_intruder is not None:
            snap["ml_intruder"] = self.ml_intruder
        if not sim and "track" in self._frag:
            snap["track"] = self._frag["track"]   # A1.16: smoothed dot {"pos", "spread"} or None (no motion)
        return snap
