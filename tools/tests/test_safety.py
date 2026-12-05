import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "attack"))

import _safety  # noqa: E402
from _safety import RefusedTarget, announce, check_url, resolve_private  # noqa: E402


def fake_dns(monkeypatch, table):
    def getaddrinfo(host, port, *a, **k):
        if host not in table:
            raise socket.gaierror(-2, "Name or service not known")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0)) for ip in table[host]]

    monkeypatch.setattr(_safety.socket, "getaddrinfo", getaddrinfo)


@pytest.mark.parametrize("ip", ["10.1.2.3", "172.16.0.5", "172.31.255.1", "192.168.43.10", "127.0.0.1"])
def test_private_accepted(ip):
    assert resolve_private(ip) == ip


@pytest.mark.parametrize("ip", ["8.8.8.8", "1.1.1.1", "172.32.0.1"])
def test_public_refused(ip, capsys):
    with pytest.raises(RefusedTarget) as exc:
        resolve_private(ip)
    assert exc.value.code == 2
    err = capsys.readouterr().err.strip()
    assert err == (f"REFUSED: {ip} resolves to {ip}, which is not a private address. "
                   "Attack scripts only run on the demo LAN.")


def test_refused_is_systemexit():
    assert issubclass(RefusedTarget, SystemExit)


def test_hostname_private(monkeypatch):
    fake_dns(monkeypatch, {"soc.lan": ["192.168.43.10"]})
    assert resolve_private("soc.lan") == "192.168.43.10"


def test_mixed_dns_refused(monkeypatch, capsys):
    fake_dns(monkeypatch, {"evil.lan": ["192.168.0.5", "8.8.8.8"]})
    with pytest.raises(RefusedTarget) as exc:
        resolve_private("evil.lan")
    assert exc.value.code == 2
    assert "REFUSED: evil.lan resolves to 8.8.8.8" in capsys.readouterr().err


def test_unresolvable(monkeypatch, capsys):
    fake_dns(monkeypatch, {})
    with pytest.raises(RefusedTarget):
        resolve_private("nothing.invalid")
    assert capsys.readouterr().err.strip() == "REFUSED: cannot resolve nothing.invalid."


def test_check_url():
    assert check_url("http://192.168.43.23:9000/upload") == "192.168.43.23"


def test_check_url_public_refused():
    with pytest.raises(RefusedTarget) as exc:
        check_url("http://8.8.8.8/x")
    assert exc.value.code == 2


def test_check_url_no_host(capsys):
    with pytest.raises(RefusedTarget) as exc:
        check_url("nohost")
    assert exc.value.code == 2
    assert "REFUSED: no host in URL nohost" in capsys.readouterr().err


def test_announce(capsys):
    announce("POST /login", "192.168.43.10")
    assert capsys.readouterr().out == "[attack-sim] about to: POST /login -> 192.168.43.10 (private LAN only)\n"


def test_no_bypass_switch():
    src = Path(_safety.__file__).read_text(encoding="utf-8")
    for needle in ("os.environ", "getenv", "sys.argv", "argparse"):
        assert needle not in src
