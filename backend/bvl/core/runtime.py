"""Shared process state handed to every route and task."""
import asyncio
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from bvl.core.bus import EventBus
from bvl.core.events import complete_incoming
from bvl.core.state import RoomState

if TYPE_CHECKING:  # later cards add these classes
    from bvl.core.ingest_glue import IngestGlue

    RuleEngine = AgentHub = Recorder = object


@dataclass
class Runtime:
    root: Path
    token: str
    salt: str
    room_cfg: dict
    hosts_cfg: dict
    rules_cfg: dict
    bus: EventBus
    state: RoomState
    clock: Callable[[], float] = time.time
    engine: "RuleEngine | None" = None  # B1.5
    hub: "AgentHub | None" = None  # B1.6
    recorder: "Recorder | None" = None  # B1.8
    sensing: object | None = None  # A's SensingEngine or None
    ingest: "IngestGlue | None" = None
    intruder: object | None = None  # ML9 IntruderAdvisor, only when ml_intruder.mode is shadow
    track: object | None = None  # A1.16 TrackFeed: smoothed dot + recorded path, None without sensing
    loop: asyncio.AbstractEventLoop | None = None

    def emit(self, ev: dict) -> dict:
        return self.bus.publish(complete_incoming(ev, self.clock))
