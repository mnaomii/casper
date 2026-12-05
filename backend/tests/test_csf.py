import json
import re
from pathlib import Path

import pytest

from bvl import csf

CONTRACT = Path(__file__).resolve().parents[2] / "docs" / "00-SHARED-CONTRACT.md"


def test_check_valid_subcategories():
    assert csf.check(["DE.CM-02", "PR.AA-06"]) is None


def test_check_category():
    assert csf.check(["PR.IR"]) is None


def test_check_lists_all_unknown():
    with pytest.raises(ValueError) as e:
        csf.check(["DE.CM-02", "XX.YY-99", "DE.CM-77"])
    assert "XX.YY-99" in str(e.value) and "DE.CM-77" in str(e.value)
    assert str(e.value) == "unknown CSF id(s): ['DE.CM-77', 'XX.YY-99']"


def test_check_empty():
    with pytest.raises(ValueError, match="csf list is empty"):
        csf.check([])


def test_check_bare_string():
    assert csf.check("DE.CM-02") is None
    with pytest.raises(ValueError):
        csf.check("NOPE")


def test_function_of():
    assert csf.function_of("DE.CM-02") == "DE"
    with pytest.raises(ValueError):
        csf.function_of("ZZ.AA-01")


def test_title_of():
    assert csf.title_of("DE.CM-02") == csf.SUBCATEGORIES["DE.CM-02"]
    assert csf.title_of("PR.IR") == csf.CATEGORIES["PR.IR"]
    with pytest.raises(KeyError):
        csf.title_of("NOPE")


def test_as_dict():
    d = csf.as_dict()
    json.dumps(d)
    assert set(d["functions"]) == {"GV", "ID", "PR", "DE", "RS", "RC"}
    assert d["subcategories"] == csf.SUBCATEGORIES
    assert d["subcategories"] is not csf.SUBCATEGORIES


def test_contract_section_24_ids_are_valid():
    text = CONTRACT.read_text(encoding="utf-8")
    start = re.search(r"^## 24\.", text, re.M)
    assert start, "contract has no section 24"
    rest = text[start.end():]
    nxt = re.search(r"^## ", rest, re.M)
    section = rest[: nxt.start()] if nxt else rest
    tokens = set(re.findall(r"`((?:GV|ID|PR|DE|RS|RC)\.[A-Z]{2}(?:-\d{2})?)`", section))
    assert tokens
    for tok in sorted(tokens):
        csf.check([tok])
