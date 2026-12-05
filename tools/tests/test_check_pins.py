import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "ci" / "check_pins.py"
_s = importlib.util.spec_from_file_location("check_pins", _p)
cp = importlib.util.module_from_spec(_s)
_s.loader.exec_module(cp)


def _bad(tmp_path, text):
    f = tmp_path / "r.txt"
    f.write_text(text, encoding="utf-8")
    return list(cp.bad_lines(f))


def test_pinned_passes(tmp_path):
    assert _bad(tmp_path, "fastapi==0.1.2\nuvicorn[standard]==0.3\n\n") == []


def test_range_fails(tmp_path):
    assert _bad(tmp_path, "fastapi>=0.100\n") == [(1, "fastapi>=0.100")]


def test_unpinned_fails(tmp_path):
    assert len(_bad(tmp_path, "numpy\n")) == 1


def test_comment_ignored(tmp_path):
    assert _bad(tmp_path, "# --- added by C ---\n") == []


def test_repo_requirements_pinned():
    assert list(cp.bad_lines(Path(__file__).resolve().parents[2] / "backend" / "requirements.txt")) == []
