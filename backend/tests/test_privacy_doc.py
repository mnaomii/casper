"""Checks that docs/privacy.md keeps its required structure and facts (card D5.4)."""
from __future__ import annotations

from pathlib import Path

from bvl.privacy import find_raw_macs

DOC = Path(__file__).resolve().parents[2] / "docs" / "privacy.md"

HEADINGS = [
    "## What we collect",
    "## What we do not collect",
    "## How identifiers are protected",
    "## Retention",
    "## Where the data lives",
    "## Legal basis and proportionality (GDPR)",
    "## Employee information sign",
    "## Honest limits",
]


def _text() -> str:
    return DOC.read_text(encoding="utf-8")


def test_doc_exists():
    assert DOC.is_file()


def test_at_most_70_lines():
    assert len(_text().splitlines()) <= 70


def test_headings_in_order():
    lines = _text().splitlines()
    found = [ln.rstrip() for ln in lines if ln.startswith("## ")]
    assert found == HEADINGS


def test_required_strings():
    text = _text()
    for needle in ("30 days", "sha256", "Art. 5", "tools\\purge.py", "Wi-Fi sensing"):
        assert needle in text, needle


def test_no_raw_macs():
    assert find_raw_macs(_text()) == []


def test_no_email_address():
    assert "@" not in _text()
