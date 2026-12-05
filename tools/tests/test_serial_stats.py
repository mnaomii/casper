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
