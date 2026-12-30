"""Unit tests for the atomic fail-open Redis rate limiter."""

from app.core import rate_limit as rl


class FakeEvalRedis:
    """Mimics Redis eval() for our INCR+EXPIRE Lua script."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def eval(self, script: str, numkeys: int, key: str, ttl: int):
        self.counts[key] = self.counts.get(key, 0) + 1
        return [self.counts[key], ttl]


class BrokenEvalRedis:
    def eval(self, *args, **kwargs):
        raise ConnectionError("Redis unreachable")


def test_allows_up_to_limit_then_blocks(monkeypatch) -> None:
    fake = FakeEvalRedis()
    monkeypatch.setattr(rl, "get_redis_client", lambda: fake)

    for i in range(3):
        allowed, remaining, retry_after = rl.check_rate_limit(
            bucket="auth",
            identifier="ip:1.2.3.4",
            max_req=3,
            window_sec=60,
        )
        assert allowed is True
        assert remaining == 2 - i
        assert retry_after == 0

    # 4th request must be blocked
    allowed, remaining, retry_after = rl.check_rate_limit(
        bucket="auth",
        identifier="ip:1.2.3.4",
        max_req=3,
        window_sec=60,
    )
    assert allowed is False
    assert remaining == 0
    assert retry_after > 0


def test_separate_buckets_do_not_interfere(monkeypatch) -> None:
    fake = FakeEvalRedis()
    monkeypatch.setattr(rl, "get_redis_client", lambda: fake)

    rl.check_rate_limit(bucket="auth", identifier="ip:1.2.3.4", max_req=1, window_sec=60)
    # Different bucket ("chat") is still allowed
    allowed, _, _ = rl.check_rate_limit(
        bucket="chat", identifier="ip:1.2.3.4", max_req=1, window_sec=60
    )
    assert allowed is True


def test_fails_open_when_redis_is_down(monkeypatch) -> None:
    monkeypatch.setattr(rl, "get_redis_client", lambda: BrokenEvalRedis())

    allowed, remaining, retry_after = rl.check_rate_limit(
        bucket="chat",
        identifier="u:user_1",
        max_req=1,
        window_sec=60,
    )
    assert allowed is True
    assert remaining == 1
    assert retry_after == 0