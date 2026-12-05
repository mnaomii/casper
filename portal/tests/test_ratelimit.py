import pytest

from conftest import ANA_PW
from ratelimit import BLOCK_S, MAX_FAILURES, WINDOW_S, LoginLimiter


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock()


def test_constants_match_rules_yaml():
    from pathlib import Path

    import yaml

    cfg = yaml.safe_load((Path(__file__).resolve().parents[2] / "config" / "rules.yaml").read_text(encoding="utf-8"))
    bf = cfg["bruteforce"]
    assert (MAX_FAILURES, WINDOW_S, BLOCK_S) == (bf["max_failures"], bf["window_s"], bf["block_s"])


def test_four_failures_not_blocked_fifth_blocks(clock):
    lim = LoginLimiter(clock=clock)
    for _ in range(4):
        assert lim.record_failure("1.2.3.4") is False
    assert not lim.is_blocked("1.2.3.4")
    assert lim.record_failure("1.2.3.4") is True
    assert lim.is_blocked("1.2.3.4")
    assert lim.record_failure("1.2.3.4") is True  # continues the block


def test_block_duration(clock):
    lim = LoginLimiter(clock=clock)
    for _ in range(5):
        lim.record_failure("ip")
    assert lim.retry_after("ip") == 300
    clock.t += 299
    assert lim.is_blocked("ip") and lim.retry_after("ip") == 1
    clock.t += 2
    assert not lim.is_blocked("ip") and lim.retry_after("ip") == 0


def test_spread_failures_never_block(clock):
    lim = LoginLimiter(clock=clock)
    start = clock.t
    for dt in (0, 20, 40, 70, 90):
        clock.t = start + dt
        assert lim.record_failure("ip") is False
    assert not lim.is_blocked("ip")


def test_per_ip_isolation(clock):
    lim = LoginLimiter(clock=clock)
    for _ in range(5):
        lim.record_failure("a")
    assert lim.is_blocked("a") and not lim.is_blocked("b")
    assert lim.retry_after("b") == 0


def test_reset_clears(clock):
    lim = LoginLimiter(clock=clock)
    for _ in range(4):
        lim.record_failure("ip")
    lim.reset("ip")
    for _ in range(4):
        assert lim.record_failure("ip") is False
    lim.record_failure("ip")
    lim.reset("ip")
    assert not lim.is_blocked("ip")


def test_failures_after_block_expiry_start_fresh(clock):
    lim = LoginLimiter(clock=clock)
    for _ in range(5):
        lim.record_failure("ip")
    clock.t += 301
    assert lim.record_failure("ip") is False


# ------------------------------------------------------------------ portal
def _login(c, pw):
    return c.post("/login", data={"username": "ana", "password": pw})


def test_portal_lockout_after_five(make_client, fake_client, clock):
    c = make_client(clock=clock)
    for _ in range(5):
        r = _login(c, "wrong")
        assert r.status_code == 401
    r = _login(c, "wrong")
    assert r.status_code == 429
    assert r.headers["X-CorpAI-Decision"] == "locked_out"
    assert r.headers["Retry-After"] == "300"
    assert "Too many failed attempts. Try again in 5 minutes." in r.text
    assert fake_client.checks == []
    assert len([e for e in fake_client.events if e["type"] == "auth.attempt"]) == 5


def test_correct_password_blocked_then_works(make_client, fake_client, clock):
    c = make_client(clock=clock)
    for _ in range(5):
        _login(c, "wrong")
    r = _login(c, ANA_PW)
    assert r.status_code == 429
    assert fake_client.checks == []
    assert len(fake_client.events) == 5
    clock.t += 301
    r = _login(c, ANA_PW)
    assert r.status_code == 303
    assert r.headers["X-CorpAI-Decision"] == "allow"


def test_deny_does_not_count(make_client, fake_client, clock):
    fake_client.decision = "deny"
    c = make_client(clock=clock)
    for _ in range(6):
        assert _login(c, ANA_PW).status_code == 403
    assert not c.app.state.limiter.is_blocked("testclient")


def test_allow_resets_failures(make_client, fake_client, clock):
    c = make_client(clock=clock)
    for _ in range(4):
        _login(c, "wrong")
    assert _login(c, ANA_PW).status_code == 303
    for _ in range(4):
        assert _login(c, "wrong").status_code == 401
    assert _login(c, "wrong").status_code == 401  # 5th since the reset still answers 401
    assert _login(c, "wrong").status_code == 429


def test_injected_limiter_used(make_client):
    lim = LoginLimiter(max_failures=1)
    c = make_client(limiter=lim)
    assert c.app.state.limiter is lim
    assert _login(c, "wrong").status_code == 401
    assert _login(c, "wrong").status_code == 429
