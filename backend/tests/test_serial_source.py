import asyncio
import queue
import threading
import time
from types import SimpleNamespace

import pytest
import serial

from bvl.ingest.serial_source import SerialSource


class FakeSerial:
    def __init__(self, lines=(), timeout=0.05):
        self.q = queue.Queue()
        for line in lines:
            self.q.put(line)
        self.timeout = timeout
        self.fail = False
        self.written = []
        self.closed = False

    def readline(self):
        if self.fail:
            raise serial.SerialException("unplugged")
        try:
            return self.q.get(timeout=self.timeout)
        except queue.Empty:
            if self.fail:
                raise serial.SerialException("unplugged")
            return b""

    def write(self, b):
        self.written.append(b)
        return len(b)

    def close(self):
        self.closed = True


class Rig:
    """Fake port list + opener; `fakes` maps device -> FakeSerial returned on open."""

    def __init__(self):
        self.ports = []          # mutable list of port infos
        self.fakes = {}
        self.opened = []
        self.lock = threading.Lock()

    def add(self, device, fake, vid=0x10C4):
        with self.lock:
            self.fakes[device] = fake
            self.ports.append(SimpleNamespace(device=device, vid=vid))

    def remove(self, device):
        with self.lock:
            self.ports = [p for p in self.ports if p.device != device]

    def list_ports(self):
        with self.lock:
            return list(self.ports)

    def opener(self, device, baud, timeout=0.5):
        with self.lock:
            self.opened.append(device)
            return self.fakes[device]


def _run(loop, seconds):
    loop.run_until_complete(asyncio.sleep(seconds))


@pytest.fixture
def loop():
    lp = asyncio.new_event_loop()
    yield lp
    lp.close()


def _source(loop, rig, received, **kw):
    return SerialSource(loop, lambda ts, port, line: received.append((ts, port, line)),
                        list_ports=rig.list_ports, opener=rig.opener, poll_s=0.05, **kw)


def test_two_ports_deliver_lines(loop):
    rig, got = Rig(), []
    rig.add("COM5", FakeSerial([b"HB,1,1,1,1,1,1,1,11,esp32,0.1.0\r\n", b"LOG,1,I,a\n", b"LOG,1,I,b\n"]))
    rig.add("COM7", FakeSerial([b"HB,2,1,1,1,1,1,1,11,esp32,0.1.0\n", b"LOG,2,I,a\n", b"LOG,2,I,b\n"]))
    src = _source(loop, rig, got)
    src.start()
    _run(loop, 0.5)
    src.stop()
    assert len(got) == 6
    for port in ("COM5", "COM7"):
        ts = [t for t, p, _ in got if p == port]
        assert len(ts) == 3
        assert all(isinstance(t, float) for t in ts)
        assert ts == sorted(ts)
    assert not any(line.endswith("\r") for _, _, line in got)


def test_port_to_node(loop):
    rig, got = Rig(), []
    rig.add("COM7", FakeSerial([b"HB,2,5000000,17,180000,900,3,2700,11,esp32,0.1.0\n"]))
    src = _source(loop, rig, got)
    src.start()
    _run(loop, 0.3)
    assert src.node_for_port("COM7") == 2
    assert src.send_to_node(2, "PING") is True
    assert src.send_to_node(3, "PING") is False
    src.stop()
    assert rig.fakes["COM7"].written == [b"PING\n"]


def test_broadcast(loop):
    rig, got = Rig(), []
    rig.add("COM5", FakeSerial())
    rig.add("COM7", FakeSerial())
    src = _source(loop, rig, got)
    src.start()
    _run(loop, 0.3)
    assert src.broadcast_command("CH 11") == 2
    src.stop()
    assert rig.fakes["COM5"].written == [b"CH 11\n"]
    assert rig.fakes["COM7"].written == [b"CH 11\n"]


def test_unplug_and_replug(loop):
    rig, got = Rig(), []
    first = FakeSerial([b"HB,2,1,1,1,1,1,1,11,esp32,0.1.0\n"])
    rig.add("COM7", first)
    src = _source(loop, rig, got)
    src.start()
    _run(loop, 0.3)
    assert src.status()["COM7"]["open"] is True
    first.fail = True
    rig.remove("COM7")
    _run(loop, 0.3)
    assert src.status()["COM7"]["open"] is False
    assert first.closed
    second = FakeSerial([b"LOG,2,I,back\n"])
    rig.add("COM7", second)
    _run(loop, 0.4)
    src.stop()
    assert any(line == "LOG,2,I,back" for _, _, line in got)
    assert rig.opened.count("COM7") == 2


def test_unknown_vid_never_opened(loop):
    rig, got = Rig(), []
    rig.add("COM9", FakeSerial([b"LOG,0,I,x\n"]), vid=0x1234)
    src = _source(loop, rig, got)
    src.start()
    _run(loop, 0.3)
    src.stop()
    assert "COM9" not in rig.opened
    assert got == []


def test_only_ports_overrides_vid(loop):
    rig, got = Rig(), []
    rig.add("COM9", FakeSerial([b"LOG,0,I,x\n"]), vid=None)
    src = _source(loop, rig, got, only_ports=["COM9"])
    src.start()
    _run(loop, 0.3)
    src.stop()
    assert rig.opened == ["COM9"]
    assert len(got) == 1


def test_stop_is_fast(loop):
    rig, got = Rig(), []
    rig.add("COM5", FakeSerial(timeout=0.5))
    src = SerialSource(loop, lambda *a: got.append(a), list_ports=rig.list_ports, opener=rig.opener, poll_s=0.05)
    src.start()
    _run(loop, 0.2)
    t0 = time.monotonic()
    src.stop()
    assert time.monotonic() - t0 < 2.0


def test_relay_hub_port_is_node0_and_forwards(loop):
    # A1.11 relay mode: node 0's port also carries lines of nodes 1..3.
    rig, got = Rig(), []
    rig.add("COM5", FakeSerial([b"CSI,2,1,1,1,1,1,1,1,1,1,1,1,1,0,\n",
                                b"HB,0,1,1,1,1,1,1,11,esp32,0.1.0\n",
                                b"CSI,3,1,1,1,1,1,1,1,1,1,1,1,1,0,\n",
                                b"CSI,1,1,1,1,1,1,1,1,1,1,1,1,1,0,\n"]))
    src = _source(loop, rig, got)
    src.start()
    _run(loop, 0.3)
    assert src.node_for_port("COM5") == 0
    assert src.send_to_node(0, "PING") is True
    assert src.send_to_node(2, "RATE 20") is True
    assert src.send_to_node(3, "PING\n") is True
    assert src.send_to_node(4, "PING") is False      # never heard
    src.stop()
    assert rig.fakes["COM5"].written == [b"PING\n", b"TO 2 RATE 20\n", b"TO 3 PING\n"]


def test_direct_port_wins_over_relay(loop):
    # Node 2 on its own USB port gets commands directly, not via the hub.
    rig, got = Rig(), []
    rig.add("COM5", FakeSerial([b"HB,0,1,1,1,1,1,1,11,esp32,0.1.0\n", b"CSI,2,1,1,1,1,1,1,1,1,1,1,1,1,0,\n"]))
    rig.add("COM7", FakeSerial([b"HB,2,1,1,1,1,1,1,11,esp32,0.1.0\n"]))
    src = _source(loop, rig, got)
    src.start()
    _run(loop, 0.3)
    assert src.send_to_node(2, "PING") is True
    src.stop()
    assert rig.fakes["COM7"].written == [b"PING\n"]
    assert rig.fakes["COM5"].written == []


def test_node_id_change_after_window(loop, monkeypatch):
    # After `ID 2` on a board that was node 0, the old id expires after NODE_WINDOW_S.
    import bvl.ingest.serial_source as ss
    monkeypatch.setattr(ss, "NODE_WINDOW_S", 0.1)
    fake = FakeSerial([b"HB,0,1,1,1,1,1,1,11,esp32,0.1.0\n"])
    rig, got = Rig(), []
    rig.add("COM5", fake)
    src = _source(loop, rig, got)
    src.start()
    _run(loop, 0.2)
    assert src.node_for_port("COM5") == 0
    time.sleep(0.15)
    fake.q.put(b"HB,2,1,1,1,1,1,1,11,esp32,0.1.0\n")
    _run(loop, 0.2)
    src.stop()
    assert src.node_for_port("COM5") == 2
