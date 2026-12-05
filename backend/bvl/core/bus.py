"""In-process event bus (contract §11, §12.2): enrich, remember, record, show, hand to rules. Never blocks."""
import asyncio
import collections
import logging
import threading
import time
from typing import Callable

log = logging.getLogger("bvl")


class EventBus:
    def __init__(self, maxlen: int = 5000, clock=time.time):
        self.clock = clock
        self.loop: asyncio.AbstractEventLoop | None = None  # set by B1.1; queues are touched only on it
        self.dropped_ui = 0
        self.dropped_engine = 0
        self._ring: collections.deque = collections.deque(maxlen=maxlen)
        self._by_id: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._enrichers: list[Callable[[dict], None]] = []
        self._listeners: list[Callable[[dict], None]] = []
        self._recorder = None
        self._engine_q: asyncio.Queue | None = None
        self._ui_queues: list[asyncio.Queue] = []

    def add_enricher(self, fn: Callable[[dict], None]) -> None:
        self._enrichers.append(fn)

    def add_listener(self, fn: Callable[[dict], None]) -> None:
        self._listeners.append(fn)

    def attach_recorder(self, rec) -> None:
        self._recorder = rec

    def attach_engine_queue(self, q: asyncio.Queue) -> None:
        self._engine_q = q

    def subscribe_ui(self) -> asyncio.Queue:
        q = asyncio.Queue(maxsize=200)
        self._ui_queues.append(q)
        return q

    def unsubscribe_ui(self, q: asyncio.Queue) -> None:
        if q in self._ui_queues:
            self._ui_queues.remove(q)

    def publish(self, ev: dict) -> dict:
        for fn in self._enrichers:
            self._safe(fn, ev)
        with self._lock:
            if len(self._ring) == self._ring.maxlen:
                self._by_id.pop(self._ring[0]["id"], None)
            self._ring.append(ev)
            self._by_id[ev["id"]] = ev
        for fn in self._listeners:
            self._safe(fn, ev)
        if self._recorder is not None:
            self._safe(self._recorder.write, ev)
        if self._engine_q is not None:
            self._put(self._engine_q, ev, "dropped_engine")
        self.publish_ui({"kind": "event", "event": ev})
        return ev

    def publish_ui(self, msg: dict) -> None:
        for q in list(self._ui_queues):
            self._put(q, msg, "dropped_ui")

    def get(self, event_id: str) -> dict | None:
        with self._lock:
            return self._by_id.get(event_id)

    def since(self, ts: float, limit: int = 200) -> list[dict]:
        with self._lock:
            found = [e for e in self._ring if e["ts"] > ts]
        return found[-limit:] if limit > 0 else []

    def recent(self, type_prefix: str, within_s: float, now: float | None = None, **match) -> list[dict]:
        cutoff = (self.clock() if now is None else now) - within_s
        with self._lock:
            events = list(self._ring)
        out = []
        for e in events:
            if not e["type"].startswith(type_prefix) or e["ts"] < cutoff:
                continue
            if all(e["data"].get(k[6:]) == v if k.startswith("data__") else e.get(k) == v
                   for k, v in match.items()):
                out.append(e)
        return out

    @staticmethod
    def _safe(fn, ev: dict) -> None:
        try:
            fn(ev)
        except Exception:
            log.exception("bus: %r failed on event %s", fn, ev.get("id"))

    def _put(self, q: asyncio.Queue, item, counter: str) -> None:
        def put() -> None:
            try:
                q.put_nowait(item)
            except asyncio.QueueFull:
                setattr(self, counter, getattr(self, counter) + 1)

        if self.loop is not None and not self._on_loop():
            self.loop.call_soon_threadsafe(put)
        else:
            put()

    def _on_loop(self) -> bool:
        try:
            return asyncio.get_running_loop() is self.loop
        except RuntimeError:
            return False
