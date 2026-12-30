"""Fail-open Redis Cache-Aside helper for read-heavy endpoints.

Design goals:
- Shared distributed RAM cache across all backend replicas (Redis).
- Deterministic SHA-256 cache keys so every filter/safety/location field
  changes the key (never leaks non-veg/allergen dishes across user profiles).
- Fail-open: if REDIS_URL is unset or Redis is unreachable, log a warning and
  let requests fall through to PostgreSQL instead of failing with HTTP 500.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from app.core.config import settings

logger = logging.getLogger("twiggy.cache")

_redis_client: Any = None
_redis_init_attempted = False


def get_redis_client() -> Any | None:
    """Return a lazily initialized Redis client, or None if disabled/unavailable."""
    global _redis_client, _redis_init_attempted
    if _redis_client is not None:
        return _redis_client
    if _redis_init_attempted:
        return None
    if not settings.redis_url:
        return None

    _redis_init_attempted = True
    try:
        import redis 

        _redis_client = redis.Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
        )
        return _redis_client
    except Exception:
        logger.warning("Redis client unavailable; caching disabled (fail-open).", exc_info=True)
        return None


def build_cache_key(namespace: str, params: dict[str, Any]) -> str:
    """Build a deterministic, fixed-length cache key from query + safety params.

    Sorting keys and hashing canonical JSON guarantees:
      - {"a": 1, "b": 2} and {"b": 2, "a": 1} produce the exact same key
      - Arbitrary query strings never create giant or malformed Redis keys
    """
    canonical = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]
    return f"cache:{namespace}:{digest}"


def cache_get_json(key: str) -> Any | None:
    """Fetch a JSON value from Redis. Returns None on miss or any Redis error."""
    client = get_redis_client()
    if client is None:
        return None
    try:
        raw = client.get(key)
        if raw is None:
            return None
        return json.loads(raw)
    except Exception:
        logger.warning("Cache GET failed for key=%s (fail-open).", key, exc_info=True)
        return None


def cache_set_json(key: str, value: Any, ttl_seconds: int | None = None) -> None:
    """Store a JSON value in Redis with a TTL. Swallows errors (fail-open)."""
    client = get_redis_client()
    if client is None:
        return
    ttl = ttl_seconds if ttl_seconds is not None else settings.cache_ttl_seconds
    if ttl <= 0:
        return
    try:
        payload = json.dumps(value, default=str)
        client.setex(key, ttl, payload)
    except Exception:
        logger.warning("Cache SETEX failed for key=%s (fail-open).", key, exc_info=True)


def cache_delete(key: str) -> None:
    """Invalidate a single cache key (fail-open)."""
    client = get_redis_client()
    if client is None:
        return
    try:
        client.delete(key)
    except Exception:
        logger.warning("Cache DELETE failed for key=%s (fail-open).", key, exc_info=True)
