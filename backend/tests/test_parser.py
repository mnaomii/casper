import pytest

from bvl.ingest import parser
from bvl.ingest.parser import (
    BadgeRecord,
    CsiRecord,
    HbRecord,
    LogRecord,
    MgmtRecord,
    MgmtSumRecord,
    MmwRecord,
    parse_line,
)


@pytest.fixture(autouse=True)
def _clean_stats():
    parser.reset_stats()
    yield
    parser.reset_stats()


def test_csi_full():
    rec = parse_line("CSI,1,0,1234,-45,-92,11,1,0,0,11,5000123,0,8,0102030405060708")
    assert rec == CsiRecord(node=1, src=0, seq=1234, rssi=-45, noise_floor=-92, rate=11,
                            sig_mode=1, mcs=0, cwb=0, channel=11, ts_us=5000123,
                            first_word_invalid=0, len=8, hex="0102030405060708")
    assert parser.STATS == {"ok": 1, "ignored": 0, "malformed": 0}


def test_csi_unknown_src_and_first_word_invalid():
    rec = parse_line("CSI,2,-1,-1,-60,-92,11,1,0,0,11,1,1,2,ff7f")
    assert isinstance(rec, CsiRecord)
    assert rec.src == -1
    assert rec.seq == -1
    assert rec.first_word_invalid == 1
    assert rec.hex == "ff7f"


def test_hb():
    rec = parse_line("HB,2,5000000,17,180000,900,3,2700,11,esp32,0.1.0")
    assert rec == HbRecord(node=2, ts_us=5000000, uptime_s=17, free_heap=180000, tx_ok=900,
                           tx_fail=3, rx_probe=2700, channel=11, chip="esp32", fw="0.1.0")


def test_badge():
    assert parse_line("BADGE,0,123456,04A1B2C3") == BadgeRecord(node=0, ts_us=123456, uid_hex="04A1B2C3")


def test_mgmt():
    rec = parse_line("MGMT,1,123456,DEAUTH,-60,aa:bb:cc:dd:ee:ff,11:22:33:44:55:66,11:22:33:44:55:66,7")
    assert rec == MgmtRecord(node=1, ts_us=123456, subtype="DEAUTH", rssi=-60,
                             addr1="aa:bb:cc:dd:ee:ff", addr2="11:22:33:44:55:66",
                             addr3="11:22:33:44:55:66", reason=7)


def test_mgmtsum():
    assert parse_line("MGMTSUM,1,123456,12,0,3") == MgmtSumRecord(node=1, ts_us=123456, deauth=12,
                                                                  disassoc=0, dropped=3)


def test_mmw():
    assert parse_line("MMW,0,123456,2,0,0,85,40") == MmwRecord(node=0, ts_us=123456, state=2, move_cm=0,
                                                               move_energy=0, still_cm=85, still_energy=40)


def test_log():
    assert parse_line("LOG,2,I,ACK CH 11") == LogRecord(node=2, level="I", text="ACK CH 11")


def test_log_text_with_commas():
    rec = parse_line("LOG,1,W,a,b")
    assert isinstance(rec, LogRecord)
    assert rec.text == "a,b"


@pytest.mark.parametrize("line", ["I (123) wifi: boot", ""])
def test_ignored(line):
    assert parse_line(line) is None
    assert parser.STATS["ignored"] == 1
    assert parser.STATS["malformed"] == 0


@pytest.mark.parametrize("line", [
    "CSI,1,0",                                          # too few fields
    "CSI,9,0,1,-45,-92,11,1,0,0,11,1,0,2,0102",         # node 9
    "CSI,1,0,1,-45,-92,11,1,0,0,11,1,0,4,0102",         # len mismatch
    "MGMT,1,1,FOO,-60,a,b,c,7",                         # bad subtype
    "HB,1,2,3",                                         # too few fields
    "CSI,1,7,1,-45,-92,11,1,0,0,11,1,0,2,0102",         # src out of range
    "CSI,1,0,1,-45,-92,11,1,0,0,11,1,0,2,zz02",         # non-hex payload
    "BADGE,0,1,04a1b2c3",                               # lowercase uid
    "LOG,1,X,hello",                                    # bad level
    "MMW,0,abc,2,0,0,85,40",                            # not an int
])
def test_malformed(line):
    assert parse_line(line) is None
    assert parser.STATS["malformed"] == 1
    assert parser.STATS["ok"] == 0


def test_crlf_is_stripped():
    plain = parse_line("HB,2,5000000,17,180000,900,3,2700,11,esp32,0.1.0")
    crlf = parse_line("HB,2,5000000,17,180000,900,3,2700,11,esp32,0.1.0\r\n")
    assert plain == crlf


def test_uppercase_hex_payload_accepted():
    rec = parse_line("CSI,1,0,1,-45,-92,11,1,0,0,11,1,0,2,FF7F")
    assert isinstance(rec, CsiRecord)


def test_unknown_command_echo_is_ignored():
    assert parse_line("PING") is None
    assert parser.STATS["ignored"] == 1


def test_reset_stats():
    parse_line("PING")
    parse_line("CSI,1,0")
    parse_line("LOG,0,I,x")
    assert parser.STATS == {"ok": 1, "ignored": 1, "malformed": 1}
    parser.reset_stats()
    assert parser.STATS == {"ok": 0, "ignored": 0, "malformed": 0}
