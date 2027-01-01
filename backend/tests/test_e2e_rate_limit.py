"""End-to-end HTTP test for the Rate Limiter through FastAPI middleware & error handlers.

Proves the full request pipeline:
  POST /api/auth/login -> rate_limiter dependency -> X-RateLimit-* headers
  -> 11th request hits HTTP 429 -> pure error envelope + Retry-After header preserved
  -> Prometheus twiggy_rate_limit_blocked_total counter incremented.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core import rate_limit as rl
from app.core.db import get_db
from app.main import app


class FakeEvalRedis:
    """In-memory double mimicking Redis eval() for our atomic INCR+EXPIRE Lua script."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def eval(self, script: str, numkeys: int, key: str, ttl: int):
        self.counts[key] = self.counts.get(key, 0) + 1
        return [self.counts[key], ttl]


class FakeQueryResult:
    def first(self):
        return None


class FakeSession:
    def exec(self, *args, **kwargs):
        return FakeQueryResult()


def test_auth_login_rate_limiter_e2e(monkeypatch) -> None:
    fake_redis = FakeEvalRedis()
    monkeypatch.setattr(rl, "get_redis_client", lambda: fake_redis)

    def _override_get_db():
        yield FakeSession()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app, raise_server_exceptions=False)
        headers = {"X-Forwarded-For": "203.0.113.42"}
        # Valid JSON shape so FastAPI passes body validation and reaches rate_limiter
        payload = {"email": "test@example.com", "password": "wrong-password"}

        # Requests 1..10: allowed by auth rate limiter (returns 401 wrong credentials, NOT 429)
        for i in range(10):
            res = client.post("/api/auth/login", json=payload, headers=headers)
            assert res.status_code == 401, f"Expected 401 on request {i + 1}, got {res.status_code}"
            assert res.headers.get("X-RateLimit-Limit") == "10"
            assert res.headers.get("X-RateLimit-Remaining") == str(9 - i)

        # Request 11: MUST be rejected with HTTP 429, Retry-After, and pure error envelope
        blocked = client.post("/api/auth/login", json=payload, headers=headers)
        assert blocked.status_code == 429
        assert int(blocked.headers.get("Retry-After", "0")) > 0

        body = blocked.json()
        assert "detail" not in body
        assert body["error"]["code"] == "http_429"
        assert "request_id" in body["error"]
        assert "Rate limit exceeded" in body["error"]["message"]

        # Confirm a different client IP is NOT affected
        other_ip = client.post(
            "/api/auth/login",
            json=payload,
            headers={"X-Forwarded-For": "198.51.100.7"},
        )
        assert other_ip.status_code == 401

        # Confirm Prometheus counter was incremented
        after_metrics = client.get("/metrics").text
        assert 'twiggy_rate_limit_blocked_total{bucket="auth"}' in after_metrics
    finally:
        app.dependency_overrides.pop(get_db, None)
