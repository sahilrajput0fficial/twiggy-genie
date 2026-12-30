"""Unit tests for fail-open Cache-Aside helpers in app.core.cache."""

from __future__ import annotations

from typing import Any

from app.core import cache


class FakeRedis:
    """Minimal in-memory Redis double implementing get, setex, and delete."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    def get(self, key: str) -> str | None:
        return self.store.get(key)

    def setex(self, key: str, ttl: int, value: str) -> None:
        self.store[key] = value
        self.ttls[key] = ttl

    def delete(self, key: str) -> None:
        self.store.pop(key, None)
        self.ttls.pop(key, None)


class BrokenRedis:
    """Simulates a Redis outage to verify fail-open behavior."""

    def get(self, key: str) -> Any:
        raise ConnectionError("Redis unreachable")

    def setex(self, key: str, ttl: int, value: str) -> None:
        raise ConnectionError("Redis unreachable")

    def delete(self, key: str) -> None:
        raise ConnectionError("Redis unreachable")


def test_build_cache_key_is_deterministic_and_safety_scoped() -> None:
    # Dict key order does not change the resulting key
    key_a = cache.build_cache_key("menu:R001", {"diet": "jain", "allergens": ["nuts"]})
    key_b = cache.build_cache_key("menu:R001", {"allergens": ["nuts"], "diet": "jain"})
    assert key_a == key_b

    # Different diet or allergen profile MUST produce a different key
    key_nonveg = cache.build_cache_key("menu:R001", {"diet": "nonveg", "allergens": ["nuts"]})
    key_dairy = cache.build_cache_key("menu:R001", {"diet": "jain", "allergens": ["dairy"]})
    assert key_a != key_nonveg
    assert key_a != key_dairy


def test_cache_set_get_and_delete_roundtrip(monkeypatch) -> None:
    fake = FakeRedis()
    monkeypatch.setattr(cache, "get_redis_client", lambda: fake)

    key = cache.build_cache_key("restaurants", {"city": "mumbai"})
    assert cache.cache_get_json(key) is None  # MISS

    cache.cache_set_json(key, {"total": 5, "items": ["a"]}, ttl_seconds=60)
    assert fake.ttls[key] == 60
    assert cache.cache_get_json(key) == {"total": 5, "items": ["a"]}  # HIT

    cache.cache_delete(key)
    assert cache.cache_get_json(key) is None


def test_cache_fails_open_when_redis_is_down(monkeypatch) -> None:
    monkeypatch.setattr(cache, "get_redis_client", lambda: BrokenRedis())

    key = cache.build_cache_key("menu:R001", {"diet": "veg"})
    # None of these should raise — app smoothly falls back to PostgreSQL
    assert cache.cache_get_json(key) is None
    cache.cache_set_json(key, {"ok": True}, ttl_seconds=30)
    cache.cache_delete(key)
