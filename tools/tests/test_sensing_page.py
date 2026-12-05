import pathlib
import re
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

ROOT = pathlib.Path(__file__).resolve().parents[2]
HTML = (ROOT / "dashboard" / "sensing.html").read_text(encoding="utf-8")
JS = (ROOT / "dashboard" / "sensing.js").read_text(encoding="utf-8")
LINKS = ["0-1", "1-2", "2-3", "0-3", "0-2", "1-3"]

IDS = ["top-status"] + [f"chart-{lk}" for lk in LINKS] + [f"stats-{lk}" for lk in LINKS] + [f"node-{n}" for n in range(4)]


@pytest.mark.parametrize("dom_id", IDS)
def test_ids_present(dom_id):
    assert f'id="{dom_id}"' in HTML or dom_id in JS


def test_no_remote_urls_in_src_href():
    for attr in re.findall(r'(?:src|href)\s*=\s*["\']([^"\']*)["\']', HTML, flags=re.I):
        assert not attr.lower().startswith(("http://", "https://", "//")), attr


def test_script_tag_and_single_style():
    assert '<script src="sensing.js"></script>' in HTML
    assert HTML.count("<style") == 1


def test_js_contents():
    assert "/ws/ui" in JS
    assert "mock" in JS
    assert "window.BVL_TOKEN" in JS


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_node_check():
    res = subprocess.run(["node", "--check", str(ROOT / "dashboard" / "sensing.js")], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert res.stdout == ""


# A5.2: calibration wizard
ZONES = ["door", "desk", "workbench", "rack"]
WIZARD_IDS = ["wizard", "btn-empty", "wizard-msg", "wizard-progress"] + [f"btn-zone-{z}" for z in ZONES] + \
    [f"tpl-{z}" for z in ZONES]


@pytest.mark.parametrize("dom_id", WIZARD_IDS)
def test_wizard_ids_present(dom_id):
    assert f'id="{dom_id}"' in HTML or dom_id in JS


def test_wizard_js_contents():
    for needle in ("calibrate_empty", "calibrate_zone", "Authorization", "Bearer", "startWizardStep", "renderTemplate",
                   "Stay OUTSIDE the square and keep still", "Walk around inside the"):
        assert needle in JS, needle
    assert "AbortController" not in JS


# A5.3: subcarrier heatmap
@pytest.mark.parametrize("dom_id", ["hm-link", "heatmap"])
def test_heatmap_ids_present(dom_id):
    assert f'id="{dom_id}"' in HTML


def test_heatmap_js_contents():
    assert "/ws/sensing" in JS
    assert "<canvas" in HTML


# A5.4: live confusion view
CONF_IDS = ["confusion", "btn-confusion-reset"] + [f"btn-true-{z}" for z in ["door", "desk", "workbench", "rack", "empty"]]


@pytest.mark.parametrize("dom_id", CONF_IDS)
def test_confusion_ids_present(dom_id):
    assert f'id="{dom_id}"' in HTML


def test_confusion_js_contents():
    for needle in ("predictedZone", "countConfusion", "confReset", "keydown", '"empty"', '"none"'):
        assert needle in JS, needle
