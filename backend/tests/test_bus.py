import asyncio
import time

from bvl.core.bus import EventBus
from bvl.core.events import make_event


def ev(type_="zone.enter", ts=1.0, **kw):
    return make_event(type_, source="t", title="x", clock=lambda: ts, **kw)


def test_ring_size_limit():
    bus = EventBus(maxlen=3)
    evs = [bus.publish(ev(ts=i)) for i in range(1, 6)]
    assert bus.since(0) == evs[2:]
    assert bus.get(evs[0]["id"]) is None and bus.get(evs[4]["id"]) is evs[4]


def test_since_order_and_limit():
    bus = EventBus()
    evs = [bus.publish(ev(ts=i)) for i in range(1, 6)]
    assert bus.since(2) == evs[2:]
    assert bus.since(0, limit=2) == evs[3:]


def test_recent_with_fake_clock():
    now = [100.0]
    bus = EventBus(clock=lambda: now[0])
    ok = bus.publish(ev("badge.swipe", ts=95, data={"authorized": True}))
    bus.publish(ev("badge.swipe", ts=96, data={"authorized": False}))
    bus.publish(ev("badge.swipe", ts=80, data={"authorized": True}))  # too old
    bus.publish(ev("door.cross", ts=97, data={"authorized": True}))  # other type
    assert bus.recent("badge.swipe", 10, data__authorized=True) == [ok]
    assert len(bus.recent("badge", 10)) == 2
    assert bus.recent("badge.swipe", 10, now=200) == []
    z = bus.publish(ev("zone.enter", ts=99, zone="desk"))
    assert bus.recent("zone", 10, zone="desk") == [z] and bus.recent("zone", 10, zone="lab") == []


def test_enricher_output_in_ring():
    bus = EventBus()
    bus.add_enricher(lambda e: e["data"].update(body_check=True))
    e = bus.publish(ev())
    assert bus.get(e["id"])["data"]["body_check"] is True


def test_raising_listener_does_not_stop_recorder():
    class Rec:
        written = []
        def write(self, e): self.written.append(e)

    def bad(e): raise RuntimeError("boom")

    bus = EventBus()
    rec = Rec()
    bus.add_enricher(bad)
    bus.add_listener(bad)
    bus.attach_recorder(rec)
    e = bus.publish(ev())
    assert rec.written == [e] and bus.since(0) == [e]


def test_ui_queue_full_drops_and_returns():
    async def run():
        bus = EventBus()
        q = bus.subscribe_ui()
        other = bus.subscribe_ui()
        for _ in range(200):
            q.put_nowait({"kind": "filler"})
        e = bus.publish(ev())
        assert bus.dropped_ui == 1 and q.qsize() == 200
        assert other.get_nowait() == {"kind": "event", "event": e}
        bus.unsubscribe_ui(q)
        bus.publish_ui({"kind": "state"})
        assert bus.dropped_ui == 1 and other.qsize() == 1

    asyncio.run(run())


def test_engine_queue_full_counts():
    async def run():
        bus = EventBus()
        q = asyncio.Queue(maxsize=1)
        bus.attach_engine_queue(q)
        a = bus.publish(ev())
        bus.publish(ev())
        assert q.get_nowait() is a and bus.dropped_engine == 1

    asyncio.run(run())


def test_publish_from_thread_uses_loop():
    async def run():
        import threading
        bus = EventBus()
        bus.loop = asyncio.get_running_loop()
        q = bus.subscribe_ui()
        t = threading.Thread(target=lambda: bus.publish(ev()))
        t.start()
        t.join()
        msg = await asyncio.wait_for(q.get(), 1)
        assert msg["kind"] == "event"

    asyncio.run(run())


def test_10000_events_under_one_second():
    bus = EventBus()
    bus.add_enricher(lambda e: None)
    evs = [ev(ts=i) for i in range(10_000)]
    t0 = time.perf_counter()
    for e in evs:
        bus.publish(e)
    assert time.perf_counter() - t0 < 1.0
