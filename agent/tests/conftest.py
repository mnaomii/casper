import sys
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
for _p in (_HERE, _HERE.parent):  # agent/tests (fake_backend) and agent/ (flat agent modules)
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from fake_backend import FakeBackend  # noqa: E402


@pytest.fixture
def fake_backend():
    fb = FakeBackend(token="test-token")
    fb.start()
    try:
        yield fb
    finally:
        fb.stop()
