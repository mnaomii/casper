from pathlib import Path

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
from bvl.sensing.synth import fixture_lines

FIXTURE = Path(__file__).parent / "fixtures" / "csi_lines.txt"


def test_fixture_parses():
    lines = FIXTURE.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 13
    recs = [parse_line(line) for line in lines]
    good = [r for r in recs if r is not None]
    assert len(good) == 10
    assert all(r is None for r in recs[-3:])
    kinds = [type(r) for r in good]
    assert kinds.count(CsiRecord) == 4
    for k in (HbRecord, BadgeRecord, MgmtRecord, MgmtSumRecord, MmwRecord, LogRecord):
        assert kinds.count(k) == 1
    assert sum(r.first_word_invalid for r in good if isinstance(r, CsiRecord)) == 1


def test_fixture_matches_generator():
    assert FIXTURE.read_text(encoding="utf-8").splitlines() == fixture_lines()
