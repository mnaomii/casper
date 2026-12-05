import pytest

from app import create_app
from bvl.core import ingest_glue
from bvl.core.config import load_yaml


def test_boot_reads_env_and_yaml(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN")
    (tmp_path / ".env").write_text("BVL_TOKEN=t\n")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "hosts.yaml").write_text("hosts: {}\n")
    rt = create_app(root=tmp_path, start_background=False).state.rt
    assert rt.token == "t"
    assert rt.hosts_cfg == {"hosts": {}}
    assert rt.room_cfg == {}


def test_missing_token(tmp_path, monkeypatch):
    monkeypatch.delenv("BVL_TOKEN")
    with pytest.raises(RuntimeError):
        create_app(root=tmp_path, start_background=False)


def test_load_yaml_missing(tmp_path):
    assert load_yaml("room", tmp_path) == {}


def test_emit_publishes(tmp_path):
    rt = create_app(root=tmp_path, start_background=False).state.rt
    ev = rt.emit({"type": "system.test", "source": "t", "title": "x"})
    assert rt.bus.get(ev["id"]) is ev


def test_ingest_degrades(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest_glue, "_pipeline", None)  # simulate A's module missing
    rt = create_app(root=tmp_path, start_background=False).state.rt
    assert rt.ingest.feed_line("x") is False
    with pytest.raises(NotImplementedError):
        rt.ingest.record("start")


def test_ingest_feed_line_returns_bool(tmp_path):
    rt = create_app(root=tmp_path, start_background=False).state.rt
    if rt.ingest.pipeline is None:
        pytest.skip("A's ingest pipeline not installed")
    assert rt.ingest.feed_line("junk") is False
