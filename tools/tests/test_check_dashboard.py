import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "ci" / "check_dashboard.py"
_s = importlib.util.spec_from_file_location("check_dashboard", _p)
cd = importlib.util.module_from_spec(_s)
_s.loader.exec_module(cd)


def _scan(tmp_path, html):
    f = tmp_path / "x.html"
    f.write_text(html, encoding="utf-8")
    return cd.find_external_refs(f)


def test_https_script_hit(tmp_path):
    assert [n for n, _ in _scan(tmp_path, 'a\n<script src="https://cdn.x/y.js"></script>')] == [2]


def test_local_link_ok(tmp_path):
    assert _scan(tmp_path, '<a href="sensing.html">s</a>') == []


def test_protocol_relative_hit(tmp_path):
    assert len(_scan(tmp_path, "<link href='//cdn.x/a.css'>")) == 1


def test_main_passes_on_repo(capsys):
    assert cd.main() == 0
    assert "dashboard OK" in capsys.readouterr().out
