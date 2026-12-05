import importlib.util
import sys
import types
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "ci" / "check_contract.py"
_s = importlib.util.spec_from_file_location("check_contract", _p)
cc = importlib.util.module_from_spec(_s)
_s.loader.exec_module(cc)

DOC = "## 11\n### 11.1 x\n`alert.nope`\n### 11.2 Catalogue\n- `alert.ok_one`\n## 12\n`alert.later`\n"


def _tree(tmp_path, rule="X = 'alert.ok_one'\n", yaml_text="a: 1\n"):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "00-SHARED-CONTRACT.md").write_text(DOC, encoding="utf-8")
    (tmp_path / "backend" / "bvl" / "rules").mkdir(parents=True)
    (tmp_path / "backend" / "bvl" / "rules" / "r.py").write_text(rule, encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "c.yaml").write_text(yaml_text, encoding="utf-8")
    return tmp_path


def test_clean_tree(tmp_path):
    _tree(tmp_path)
    assert cc.check_alert_types(tmp_path) == []
    assert cc.check_configs(tmp_path) == []


def test_unknown_alert_type(tmp_path):
    for bad in ("alert.typo", "alert.nope", "alert.later"):  # outside 11.2 is unknown too
        _tree_dir = tmp_path / bad
        _tree_dir.mkdir()
        _tree(_tree_dir, rule=f'X = "{bad}"\n')
        out = cc.check_alert_types(_tree_dir)
        assert len(out) == 1 and bad in out[0] and "r.py:1" in out[0]


def test_bad_yaml_and_non_mapping(tmp_path):
    _tree(tmp_path, yaml_text="a: [\n")
    assert len(cc.check_configs(tmp_path)) == 1
    (tmp_path / "config" / "c.yaml").write_text("- 1\n", encoding="utf-8")
    assert "not a mapping" in cc.check_configs(tmp_path)[0]


def test_csf_ids(tmp_path, monkeypatch):
    _tree(tmp_path)
    (tmp_path / "backend" / "bvl" / "m.py").write_text("T = ['DE.CM-02', 'DE.XX-99']\n", encoding="utf-8")

    def check(ids):
        if ids[0] != "DE.CM-02":
            raise ValueError("unknown")

    fake = types.ModuleType("bvl.csf")
    fake.check = check
    monkeypatch.setitem(sys.modules, "bvl.csf", fake)
    monkeypatch.setattr(sys.modules.setdefault("bvl", types.ModuleType("bvl")), "csf", fake, raising=False)
    out = cc.check_csf_ids(tmp_path)
    assert len(out) == 1 and "DE.XX-99" in out[0]
