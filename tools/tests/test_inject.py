import argparse

import httpx
import inject
import pytest


def ns(type_, **kw):
    d = dict(type=type_, zone=None, host=None, data="{}", severity="info", title=None,
             source=None, layer=None, related=None)
    return argparse.Namespace(**{**d, **kw})


@pytest.mark.parametrize("type_,host,source", [
    ("zone.enter", None, "sensing"), ("door.cross", None, "sensing"), ("sensing.blind", None, "sensing"),
    ("badge.swipe", None, "badge"), ("auth.login", "H", "portal"), ("auth.api_call", None, "portal"),
    ("auth.fail", "H", "agent:H"), ("net.scan", None, "portal"), ("usb.inserted", "D1", "agent:D1"),
    ("radio.jam", None, "radio"), ("foo.bar", None, "operator"),
])
def test_default_source(type_, host, source):
    assert inject.build_event(ns(type_, host=host))["source"] == source


def test_fields():
    e = inject.build_event(ns("zone.enter", zone="desk", host="H", data="{'a': 1}", related="e_1, e_2,,"))
    assert e["data"] == {"a": 1} and e["related"] == ["e_1", "e_2"]
    assert e["title"] == "zone.enter desk H" and "layer" not in e


def test_dry_run(capsys):
    assert inject.main(["zone.enter", "--zone", "desk", "--dry-run"]) == 0
    assert '"zone": "desk"' in capsys.readouterr().out
    assert inject.main(["door.cross", "--data", '{"direction":"in"}', "--dry-run"]) == 0
    assert '"source": "sensing"' in capsys.readouterr().out


def test_bad_data():
    assert inject.main(["x.y", "--data", "[1]", "--dry-run"]) == 2


def test_no_token(monkeypatch, tmp_path):
    monkeypatch.delenv("BVL_TOKEN", raising=False)
    monkeypatch.setattr(inject, "ENV_PATH", tmp_path / ".env")
    assert inject.main(["zone.enter"]) == 2


def _post(monkeypatch, status, body):
    monkeypatch.setenv("BVL_TOKEN", "t")

    def fake(url, json, headers, timeout):
        assert headers["Authorization"] == "Bearer t" and url.endswith("/api/events")
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(inject.httpx, "post", fake)


def test_post_ok(monkeypatch, capsys):
    _post(monkeypatch, 200, {"id": "e_abc"})
    assert inject.main(["zone.enter"]) == 0
    assert "e_abc" in capsys.readouterr().out


def test_post_401(monkeypatch, capsys):
    _post(monkeypatch, 401, {"detail": "no"})
    assert inject.main(["zone.enter"]) == 1
    assert "401" in capsys.readouterr().out


def test_list_scenarios(capsys):
    from bvl.core.sim import SCENARIOS
    assert inject.main(["--list-scenarios"]) == 0
    assert capsys.readouterr().out.split() == list(SCENARIOS)
