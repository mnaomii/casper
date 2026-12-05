"""docs/csf-coverage.md stays in sync with bvl.csf and contract 24.2 (card D6.4)."""
import re
from pathlib import Path

import pytest

from bvl import csf
from test_csf_tags import contract_tags

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "csf-coverage.md"
HEADINGS = [
    "## Coverage table",
    "## Functions in one paragraph each",
    "## Scenario to Function",
    "## Slide content",
    "## Limits",
]
# Rows from the card and from the response rows of contract 24.2 (the parser reads alert rows only).
EXTRA_IDS = {"PR.PS-04", "GV.OC", "ID.AM", "ID.IM", "RS.MI-01", "RC.RP"}


def _text() -> str:
    return DOC.read_text(encoding="utf-8")


def _rows() -> dict[str, list[str]]:
    rows = {}
    for line in _text().splitlines():
        if not line.startswith("| `"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows[cells[0].strip("`")] = cells
    return rows


def _contract_ids() -> set[str]:
    return {i for ids in contract_tags().values() for i in ids} | {"RS.AN-03", "RS.CO"}


def test_doc_exists():
    assert DOC.is_file()


def test_headings_in_order():
    heads = [ln for ln in _text().splitlines() if ln.startswith("## ")]
    assert heads == HEADINGS


def test_every_contract_id_has_a_row():
    missing = (_contract_ids() | EXTRA_IDS) - set(_rows())
    assert not missing, sorted(missing)


def test_every_row_id_is_known_and_used():
    used = _contract_ids() | EXTRA_IDS
    for i in _rows():
        assert i in csf.SUBCATEGORIES or i in csf.CATEGORIES, i
        assert i in used, f"{i} has a row but nothing in contract 24.2 uses it"


def test_titles_verbatim():
    for i, cells in _rows().items():
        assert cells[1] == csf.title_of(i), i


def test_no_empty_cells():
    for i, cells in _rows().items():
        assert len(cells) == 5, i
        assert all(cells), i


def test_alerts_listed_match_code_tags():
    # An alert type appears in a row exactly when its contract tags include that id.
    rows = _rows()
    for etype, ids in contract_tags().items():
        for i, cells in rows.items():
            mentioned = re.search(rf"`{re.escape(etype)}`", cells[2]) is not None
            if i in ids:
                assert mentioned, f"{etype} missing from row {i}"
            elif etype.startswith("alert."):
                assert not mentioned, f"{etype} listed under {i} but not tagged with it"


@pytest.mark.parametrize("i", sorted({i for i in _rows() if i in csf.SUBCATEGORIES or i in csf.CATEGORIES}))
def test_tested_by_files_exist(i):
    cells = _rows()[i]
    tests_dir = ROOT / "backend" / "tests"
    for name in re.findall(r"`([^`]*test_[a-z0-9_]+\.py)`", cells[3]):
        candidates = [ROOT / name, tests_dir / name, tests_dir / Path(name).name]
        assert any(c.is_file() for c in candidates), f"{i}: {name} not found"


def test_scenario_section_has_seven_lines():
    body = _text().split("## Scenario to Function")[1].split("## Slide content")[0]
    assert len(re.findall(r"^\d\. ", body, re.M)) == 7


def test_slide_has_six_function_bullets():
    body = _text().split("## Slide content")[1].split("## Limits")[0]
    for name in csf.FUNCTIONS.values():
        assert f"**{name}:**" in body, name


def test_badge_reader_is_described_as_emulated():
    text = _text()
    assert "RC522" not in text and "MIFARE" not in text
    assert "test_badge_emu.py" in _rows()["PR.AA-06"][3]
    assert "software-emulated" in _rows()["PR.AA-06"][2]


def test_limits_has_three_bullets():
    body = _text().split("## Limits")[1]
    assert len(re.findall(r"^- ", body, re.M)) == 3


def test_slide_bullets_are_short():
    body = _text().split("## Slide content")[1].split("## Limits")[0]
    for line in re.findall(r"^- (.+)$", body, re.M):
        assert len(line.split()) <= 12, line
