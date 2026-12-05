import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ext_tx  # noqa: E402


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, dt):
        self.t += dt


class FakeSock:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def sendto(self, data, addr):
        if self.fail:
            raise OSError("unreachable network")
        self.sent.append((data, addr))


def test_defaults():
    a = ext_tx.build_parser().parse_args([])
    assert (a.to, a.port, a.hz, a.size, a.seconds) == (None, 9, 50.0, 64, 0.0)


def test_args_parsed():
    a = ext_tx.build_parser().parse_args(["--to", "172.20.10.1", "--port", "7", "--hz", "20",
                                          "--size", "30", "--seconds", "3"])
    assert (a.to, a.port, a.hz, a.size, a.seconds) == ("172.20.10.1", 7, 20.0, 30, 3.0)


@pytest.mark.parametrize("bad", [["--hz", "0"], ["--size", "0"], ["--size", "2000"], ["--port", "0"],
                                 ["--seconds", "-1"]])
def test_bad_args_rejected(bad):
    with pytest.raises(SystemExit):
        ext_tx.validate(ext_tx.build_parser().parse_args(bad))


def test_public_ip_refused(capsys):
    assert ext_tx.main(["--to", "8.8.8.8", "--seconds", "1"]) == 2
    assert "REFUSED" in capsys.readouterr().err


def test_send_loop_rate_and_size():
    clock, sock, lines = FakeClock(), FakeSock(), []
    n = ext_tx.run(sock, "172.20.10.1", 9, hz=50, size=64, seconds=2.0,
                   clock=clock, sleep=clock.sleep, out=lines.append)
    assert 98 <= n <= 101
    assert len(sock.sent) == n
    assert all(len(d) == 64 and addr == ("172.20.10.1", 9) for d, addr in sock.sent)
    assert lines[-1].startswith("done: sent=")


def test_progress_every_5_s():
    clock, sock, lines = FakeClock(), FakeSock(), []
    ext_tx.run(sock, "10.0.0.1", 9, hz=10, size=8, seconds=12.0, clock=clock, sleep=clock.sleep, out=lines.append)
    assert sum(1 for line in lines if line.startswith("sent=")) == 2


def test_send_errors_counted_not_fatal():
    clock, sock, lines = FakeClock(), FakeSock(fail=True), []
    n = ext_tx.run(sock, "10.0.0.1", 9, hz=10, size=8, seconds=1.0, clock=clock, sleep=clock.sleep, out=lines.append)
    assert n == 0
    assert any("send failed (1)" in line for line in lines)
    assert "errors=10" in lines[-1] or "errors=9" in lines[-1] or "errors=11" in lines[-1]


IPCONFIG = """
Wireless LAN adapter Wi-Fi:

   Connection-specific DNS Suffix  . :
   IPv6 Address. . . . . . . . . . . : 2a02::1
   IPv4 Address. . . . . . . . . . . : 172.20.10.4
   Subnet Mask . . . . . . . . . . . : 255.255.255.240
   Default Gateway . . . . . . . . . : fe80::1%12
                                       172.20.10.1
"""


def test_default_gateway_parsed():
    assert ext_tx.default_gateway(IPCONFIG) == "172.20.10.1"
    assert ext_tx.default_gateway("Default Gateway . . : 192.168.1.1\n") == "192.168.1.1"
    assert ext_tx.default_gateway("nothing here") is None
