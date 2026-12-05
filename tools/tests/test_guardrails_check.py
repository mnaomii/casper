import shutil
from pathlib import Path

import pytest

import guardrails_check as gc

REAL = Path(__file__).resolve().parents[2]


def write(root: Path, rel: str, text: str = "") -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


@pytest.fixture
def repo(tmp_path):
    root = tmp_path
    write(root, ".gitignore", "recordings/\n.env\n")
    write(root, "backend/bvl/privacy.py", "def hash_mac(m): pass\ndef hash_id(v): pass\n")
    write(root, "docs/privacy.md", "kept 30 days. Wi-Fi sensing notice.\n")
    (root / "tools").mkdir(exist_ok=True)
    shutil.copy(REAL / "tools/purge.py", root / "tools/purge.py")
    write(root, "tools/attack/_safety.py", "")
    write(root, "tools/attack/exfil.py", "import _safety, os\nos.urandom(8)\n")
    write(root, "tools/radio_replay.py", "origin replay --synthetic\n")
    write(root, "config/radio.yaml", "own_devices: []\n")
    write(root, "config/badges.yaml", "badges: []\n")
    write(root, "firmware/components/bvl_radiowatch/src/bvl_radiowatch.c",
          "x = WIFI_PROMIS_FILTER_MASK_MGMT;\n")
    return root


def status(root, gid):
    return {g: s for s, g, _ in gc.run_checks(root)}[gid]


def test_minimal_tree_has_no_fail(repo):
    assert not [r for r in gc.run_checks(repo) if r[0] == "FAIL"]


def test_output_lines_and_result(repo, capsys):
    assert gc.main(["--root", str(repo)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert all(ln.split()[0] in ("PASS", "WARN", "FAIL") for ln in lines[:-1])
    assert lines[-1].startswith("RESULT: ")


def test_g1_tx_code_fails(repo):
    write(repo, "tools/x.py", "Dot11Deauth()\n")
    assert status(repo, "G1") == "FAIL"


def test_g1_allowed_in_radiowatch(repo):
    write(repo, "firmware/components/bvl_radiowatch/src/a.c", "esp_wifi_set_promiscuous_rx_cb(cb);\n")
    assert status(repo, "G1") == "PASS"


EXT = "firmware/components/bvl_csi/bvl_ext.c"


def test_g1_bvl_ext_rx_cb_passes(repo):
    write(repo, EXT, "esp_wifi_set_promiscuous_rx_cb(on_promisc);\n")
    assert status(repo, "G1") == "PASS"


def test_g1_bvl_ext_tx_fails(repo):
    write(repo, EXT, "esp_wifi_80211_tx(0, buf, 10, false);\n")
    assert status(repo, "G1") == "FAIL"


@pytest.mark.parametrize("rel", ["firmware/components/bvl_csi/bvl_csi.c", "firmware/main/x.c"])
def test_g1_rx_cb_elsewhere_fails(repo, rel):
    write(repo, rel, "esp_wifi_set_promiscuous_rx_cb(cb);\n")
    assert status(repo, "G1") == "FAIL"


def test_g1_radiowatch_tx_fails(repo):
    write(repo, "firmware/components/bvl_radiowatch/src/a.c", "esp_wifi_80211_tx(0, b, 1, 0);\n")
    assert status(repo, "G1") == "FAIL"


def test_g2_cases(repo):
    c = repo / "firmware/components/bvl_radiowatch/src/bvl_radiowatch.c"
    assert status(repo, "G2") == "PASS"
    c.write_text("WIFI_PROMIS_FILTER_MASK_MGMT WIFI_PROMIS_FILTER_MASK_DATA")
    assert status(repo, "G2") == "FAIL"
    c.unlink()
    assert status(repo, "G2") == "WARN"


def test_g3_inference_warns(repo):
    write(repo, "agent/a.py", "x = 1  # emotion\n")
    assert status(repo, "G3") == "WARN"


def test_g4_raw_mac_fails_and_missing_warns(repo):
    write(repo, "data/e.jsonl", '{"m": "de:ad:be:ef:00:01"}\n')
    assert status(repo, "G4") == "FAIL"
    (repo / "backend/bvl/privacy.py").unlink()
    assert status(repo, "G4") == "WARN"


def test_g5_cases(repo, capsys):
    assert status(repo, "G5") == "PASS"
    write(repo, "recordings/r.jsonl", '{"m": "de:ad:be:ef:00:01"}\n')
    assert status(repo, "G5") == "WARN"
    assert "de:ad:be:ef:00:01" not in "".join(t for _, _, t in gc.run_checks(repo))
    write(repo, "backend/tests/fixtures/replay/f.jsonl", '"de:ad:be:ef:00:01"')
    assert status(repo, "G5") == "FAIL"
    write(repo, ".gitignore", ".env\n")
    assert status(repo, "G5") == "FAIL"


def test_g6_missing_fails(repo):
    (repo / "tools/purge.py").unlink()
    assert status(repo, "G6") == "FAIL"


def test_g7_cases(repo):
    write(repo, "docs/privacy.md", "nothing\n")
    assert status(repo, "G7") == "WARN"
    (repo / "docs/privacy.md").unlink()
    assert status(repo, "G7") == "FAIL"


def test_g8_cases(repo):
    assert status(repo, "G8") == "PASS"
    write(repo, "tools/attack/bad.py", "print(1)\n")
    assert status(repo, "G8") == "FAIL"
    shutil.rmtree(repo / "tools/attack")
    assert status(repo, "G8") == "WARN"


def test_g9_cases(repo):
    write(repo, "tools/attack/exfil.py", "import _safety\n")
    assert status(repo, "G9") == "FAIL"
    (repo / "tools/attack/exfil.py").unlink()
    assert status(repo, "G9") == "WARN"


def test_g10_env_not_ignored_fails(repo):
    write(repo, ".gitignore", "recordings/\n")
    assert status(repo, "G10") == "FAIL"


def test_g11_cases(repo):
    write(repo, "tools/radio_replay.py", "origin replay\n")
    assert status(repo, "G11") == "FAIL"


def test_g12_placeholders_warn(repo):
    write(repo, "config/radio.yaml", 'known_bssids: ["aa:bb:cc:dd:ee:ff"]\n')
    assert status(repo, "G12") == "WARN"


def test_strict_exit_code_on_warn(repo):
    shutil.rmtree(repo / "tools/attack")  # G8 WARN
    assert gc.main(["--root", str(repo)]) == 0
    assert gc.main(["--root", str(repo), "--strict"]) == 1
