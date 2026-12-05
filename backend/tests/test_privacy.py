import hashlib

import pytest

from bvl import privacy


@pytest.fixture(autouse=True)
def salt(monkeypatch):
    monkeypatch.setenv("BVL_SALT", "testsalt")


def test_vectors_match_sha256():
    assert hashlib.sha256(b"testsaltaa:bb:cc:dd:ee:ff").hexdigest()[:8] == "2d15081b"
    assert hashlib.sha256(b"testsalt04A1B2C3").hexdigest()[:8] == "29d6b821"
    assert hashlib.sha256(b"testsalt0A1B2C3D").hexdigest()[:8] == "e0c9e1f8"


@pytest.mark.parametrize("mac", ["AA:BB:CC:DD:EE:FF", "aa-bb-cc-dd-ee-ff", "aabbccddeeff"])
def test_hash_mac(mac):
    assert privacy.hash_mac(mac) == "2d15081b"


@pytest.mark.parametrize(
    "value,expected",
    [("04A1B2C3", "29d6b821"), ("04:a1:b2:c3", "29d6b821"), ("0A1B2C3D", "e0c9e1f8")],
)
def test_hash_id(value, expected):
    assert privacy.hash_id(value) == expected


def test_display_name():
    assert privacy.display_name("ff:ff:ff:ff:ff:ff") == "broadcast"
    assert privacy.display_name("AA:BB:CC:DD:EE:FF", own={"aa:bb:cc:dd:ee:ff": "N0"}) == "N0"
    out = privacy.display_name("11:22:33:44:55:66", own={})
    assert out == privacy.hash_mac("11:22:33:44:55:66")
    assert len(out) == 8 and int(out, 16) >= 0


def test_invalid_inputs():
    with pytest.raises(ValueError):
        privacy.hash_mac("xyz")
    with pytest.raises(ValueError):
        privacy.normalise_uid("")
    with pytest.raises(ValueError):
        privacy.normalise_uid("zz")


def test_salt_missing(monkeypatch, tmp_path):
    monkeypatch.delenv("BVL_SALT")
    monkeypatch.setattr(privacy, "REPO_ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="BVL_SALT not set"):
        privacy.get_salt()


def test_salt_from_env_file(monkeypatch, tmp_path):
    monkeypatch.delenv("BVL_SALT")
    monkeypatch.setattr(privacy, "REPO_ROOT", tmp_path)
    (tmp_path / ".env").write_text('# c\n\nOTHER=1\nBVL_SALT="filesalt"\n')
    assert privacy.get_salt() == "filesalt"


def test_load_own_devices(tmp_path):
    f = tmp_path / "radio.yaml"
    f.write_text('own_devices:\n  - {name: "N0", mac: "AA:BB:CC:00:00:00"}\n')
    assert privacy.load_own_devices(str(f)) == {"aa:bb:cc:00:00:00": "N0"}
    assert privacy.load_own_devices(str(tmp_path / "missing.yaml")) == {}


def test_find_raw_macs():
    text = "x de:ad:be:ef:00:01 y ff:ff:ff:ff:ff:ff FF:FF:FF:FF:FF:FF"
    assert privacy.find_raw_macs(text) == ["de:ad:be:ef:00:01"]


def test_no_raw_macs_in_data_files():
    for f in (privacy.REPO_ROOT / "data").glob("*.jsonl"):
        assert privacy.find_raw_macs(f.read_text(encoding="utf-8")) == [], f.name
