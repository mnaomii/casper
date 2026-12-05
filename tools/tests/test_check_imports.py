import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "ci" / "check_imports.py"
_s = importlib.util.spec_from_file_location("check_imports", _p)
ci = importlib.util.module_from_spec(_s)
_s.loader.exec_module(ci)


def test_clean_module_ok(tmp_path):
    (tmp_path / "okmod_b69.py").write_text("X = 1\n")
    assert ci.check_module("okmod_b69", tmp_path) == ("OK", "")


def test_raising_module_fails(tmp_path):
    (tmp_path / "badmod_b69.py").write_text("raise RuntimeError('boom')\n")
    status, detail = ci.check_module("badmod_b69", tmp_path)
    assert status == "FAIL" and "boom" in detail


def test_missing_file_skips(tmp_path):
    assert ci.check_module("nope_b69", tmp_path)[0] == "SKIP"
