import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from tools.serial_stats import DIRECTED, summarise, verdict  # noqa: E402

from bvl.sensing.synth import synth_lines  # noqa: E402


def items_for(lines):
    out = []
    for t, line in lines:
        node = int(line.split(",")[1])
        out.append((t, f"COM{node + 5}", line))
    return out


def test_all_links_at_50hz():
    s = summarise(items_for(synth_lines([], 10)), 10)
    assert set(s["per_link_directed"]) == set(DIRECTED)
    assert len(DIRECTED) == 12
    for key, rate in s["per_link_directed"].items():
        assert 47 <= rate <= 53, (key, rate)
    assert s["malformed"] == 0
    assert set(s["per_node"]) == {0, 1, 2, 3}
    assert s["per_node"][0]["hb"] == 10
    assert 140 <= s["per_node"][0]["csi_per_s"] <= 160
    ok, reasons = verdict(s)
    assert ok is True, reasons


def test_muted_node_fails():
    s = summarise(items_for(synth_lines([], 10, mute={2: (0, 10)})), 10)
    ok, reasons = verdict(s)
    assert ok is False
    assert any("2" in r for r in reasons)
    assert all("2" in r.split(" at ")[0] for r in reasons)


def test_junk_counts_as_malformed():
    junk = [(1000.5, "COM5", "CSI,0,1,garbage")] * 5
    big = summarise(items_for(synth_lines([], 10)) + junk, 10)
    assert big["malformed"] == 5
    assert verdict(big)[0] is True                       # 5 of ~6000 lines < 1 %
    small = summarise(items_for(synth_lines([], 0.2)) + junk, 10)
    assert small["malformed"] == 5
    ok, reasons = verdict(small, min_rate=0)
    assert ok is False and any("malformed" in r for r in reasons)


def test_fw_drop_logs_fail():
    lines = items_for(synth_lines([], 10)) + [(1001.0, "COM5", "LOG,0,W,dropped 12 lines")]
    s = summarise(lines, 10)
    assert s["fw_dropped_logs"] == 1
    ok, reasons = verdict(s)
    assert ok is False and any("drops" in r for r in reasons)


def test_help_exits_zero():
    script = pathlib.Path(__file__).resolve().parents[1] / "serial_stats.py"
    res = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    assert res.returncode == 0


# ---- A1.14: 2-board layout, --links / --min-ext-rate
from tools.serial_stats import link_checks, parse_links  # noqa: E402

TWO_BOARD = "0-3,0-1,0-2,1-3,2-3"


def two_board_items(lines, ext_keep=None):
    """Only nodes 0 and 3 print (ESP32s); ext_keep thins the ext streams: {src: keep_every_nth}."""
    out = []
    counters = {}
    for t, line in lines:
        f = line.split(",")
        node = int(f[1])
        if node not in (0, 3):
            continue
        if f[0] == "CSI" and ext_keep and int(f[2]) in ext_keep:
            key = (int(f[2]), node)
            counters[key] = counters.get(key, 0) + 1
            if counters[key] % ext_keep[int(f[2])]:
                continue
        out.append((t, f"COM{node + 5}", line))
    return out


def test_parse_links():
    assert parse_links(TWO_BOARD) == [(0, 3), (0, 1), (0, 2), (1, 3), (2, 3)]
    assert parse_links("") is None and parse_links(None) is None
    for bad in ("0-0", "a-b", "03"):
        try:
            parse_links(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_link_checks_directions():
    s = summarise(two_board_items(synth_lines([], 5)), 5)
    checks = dict(link_checks(s, parse_links(TWO_BOARD)))
    assert checks == {"0->3": "esp", "3->0": "esp", "1->0": "ext", "2->0": "ext", "1->3": "ext", "2->3": "ext"}


def test_two_board_pass_with_slow_ext_links():
    # ext links at about 2 lines/s (50 Hz / 25), the ESP-NOW link at 50: passes with the ext floor of 1
    s = summarise(two_board_items(synth_lines([], 10), ext_keep={1: 25, 2: 25}), 10)
    ok, reasons = verdict(s, min_rate=15, links=parse_links(TWO_BOARD), min_ext_rate=1.0)
    assert ok is True, reasons
    # without --links the 12-link check fails (1->2, 0->1 etc. are missing or slow)
    assert verdict(s, min_rate=15)[0] is False


def test_two_board_missing_ext_source_fails():
    lines = [(t, line) for t, line in synth_lines([], 10) if not line.startswith("CSI,3,2,")]
    s = summarise(two_board_items(lines), 10)
    ok, reasons = verdict(s, min_rate=15, links=parse_links(TWO_BOARD), min_ext_rate=1.0)
    assert ok is False
    assert reasons == ["ext link 2->3 at 0.0 Hz < 1"]


def test_two_board_slow_espnow_fails():
    s = summarise(two_board_items(synth_lines([], 10, rate_hz=10)), 10)
    ok, reasons = verdict(s, min_rate=15, links=parse_links(TWO_BOARD), min_ext_rate=1.0)
    assert ok is False
    assert {r.split(" at ")[0] for r in reasons} == {"link 0->3", "link 3->0"}
