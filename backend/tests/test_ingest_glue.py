from types import SimpleNamespace

from bvl.core.ingest_glue import IngestGlue


class FakeSerial:
    def __init__(self, ports):
        self.ports, self.sent = ports, []

    def broadcast_command(self, cmd):
        self.sent.append(cmd)
        return self.ports


def glue():
    return IngestGlue(SimpleNamespace(sensing=None, emit=lambda ev: None))


def test_broadcast_goes_to_serial():
    g = glue()
    g.serial = FakeSerial(2)
    assert g.broadcast_command("CH 6") is True
    assert g.serial.sent == ["CH 6"]


def test_broadcast_false_without_open_ports_or_serial():
    g = glue()
    assert g.broadcast_command("CH 6") is False  # not in live mode
    g.serial = FakeSerial(0)
    assert g.broadcast_command("CH 6") is False
