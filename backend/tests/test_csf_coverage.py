"""bvl.csf_coverage matches docs/csf-coverage.md and the repo (card D6.5)."""
import json
import re
from pathlib import Path

import pytest

from bvl import csf, csf_coverage
from bvl.csf_coverage import COVERAGE, as_coverage_dict

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "csf-coverage.md"
TOKEN = re.compile(r"`((?:alert|response|sensing)\.[a-z_]+)`")


def _doc_rows() -> dict[str, list[str]]:
    rows = {}
    for line in DOC.read_text(encoding="utf-8").splitlines():
        if line.startswith("| `"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            rows[cells[0].strip("`")] = cells
    return rows


def test_ids_match_doc_table():
    ids = [r["id"] for r in COVERAGE]
    assert len(ids) == len(set(ids))
    assert set(ids) == set(_doc_rows())


@pytest.mark.parametrize("row", COVERAGE, ids=lambda r: r["id"])
def test_row(row):
    csf.check([row["id"]])
    assert row["function"] == csf.function_of(row["id"])
    assert row["title"] == csf.title_of(row["id"])
    assert row["implemented_by"]
    assert row["limits"].strip()
    assert row["tested_by"], "empty tested_by"
    for path in row["tested_by"]:
        assert "TBD" not in path, path
        assert (ROOT / path).exists(), path


def test_rows_equal_doc_cells():
    doc = _doc_rows()
    for row in COVERAGE:
        cells = doc[row["id"]]
        assert cells[1] == row["title"]
        assert cells[4] == row["limits"], row["id"]
        assert [t for t in TOKEN.findall(cells[2])] == [
            i for i in row["implemented_by"] if TOKEN.fullmatch(f"`{i}`")
        ], row["id"]
        doc_tests = {Path(n).name for n in re.findall(r"`([^`]*test_[a-z0-9_]+\.py)`", cells[3])}
        assert doc_tests == {Path(p).name for p in row["tested_by"]}, row["id"]


def test_as_coverage_dict_is_json():
    d = as_coverage_dict()
    assert d["rows"] is csf_coverage.COVERAGE
    assert d["functions"] == csf.FUNCTIONS
    assert json.loads(json.dumps(d)) == d
