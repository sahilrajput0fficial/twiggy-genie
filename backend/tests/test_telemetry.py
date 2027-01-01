"""Tests for the telemetry summary endpoint and histogram quantile math."""

from __future__ import annotations

from fastapi.testclient import TestClient
from prometheus_client import CollectorRegistry, Counter, Histogram

from app.main import app
from app.routes.telemetry import _collect_metrics_snapshot, compute_histogram_quantile


def test_compute_histogram_quantile_empty_returns_zero() -> None:
    assert compute_histogram_quantile([], 0.95) == 0.0
    assert compute_histogram_quantile([(0.05, 0.0), (0.1, 0.0), (float("inf"), 0.0)], 0.5) == 0.0


def test_compute_histogram_quantile_interpolates_linearly() -> None:
    buckets = [(0.1, 5.0), (0.5, 10.0), (float("inf"), 10.0)]
    assert compute_histogram_quantile(buckets, 0.5) == 0.1
    # Target 7.5 lies halfway between 5 (0.1) and 10 (0.5) -> 0.3
    assert abs(compute_histogram_quantile(buckets, 0.75) - 0.3) < 1e-9


def test_collect_metrics_snapshot_aggregates_isolated_registry() -> None:
    reg = CollectorRegistry()
    reqs = Counter(
        "twiggy_http_requests_total",
        "reqs",
        ("method", "path", "status_code"),
        registry=reg,
    )
    dur = Histogram(
        "twiggy_http_request_duration_seconds",
        "dur",
        ("method", "path"),
        buckets=(0.01, 0.05, 0.1, 0.5),
        registry=reg,
    )
    cache = Counter(
        "twiggy_cache_operations_total",
        "cache",
        ("namespace", "outcome"),
        registry=reg,
    )
    rl = Counter(
        "twiggy_rate_limit_blocked_total",
        "rl",
        ("bucket",),
        registry=reg,
    )
    tok = Counter(
        "twiggy_llm_tokens_total",
        "tok",
        ("provider", "type"),
        registry=reg,
    )
    cost = Counter(
        "twiggy_llm_cost_usd_total",
        "cost",
        ("provider",),
        registry=reg,
    )
    fb = Counter(
        "twiggy_llm_fallbacks_total",
        "fb",
        ("from_provider", "to_provider"),
        registry=reg,
    )

    reqs.labels("GET", "/api/restaurants", "200").inc(9)
    reqs.labels("GET", "/api/restaurants", "500").inc(1)
    for _ in range(5):
        dur.labels("GET", "/api/restaurants").observe(0.02)
    for _ in range(5):
        dur.labels("GET", "/api/restaurants").observe(0.08)

    cache.labels("restaurants", "hit").inc(8)
    cache.labels("restaurants", "miss").inc(2)
    rl.labels("auth").inc(3)
    tok.labels("groq", "prompt").inc(120)
    tok.labels("groq", "completion").inc(80)
    cost.labels("groq").inc(0.00125)
    fb.labels("groq", "openrouter").inc(1)

    snap = _collect_metrics_snapshot(reg)
    assert snap["http"]["total_requests"] == 10
    assert snap["http"]["error_requests"] == 1
    assert snap["http"]["error_rate_pct"] == 10.0
    assert snap["http"]["p95_ms"] > 0
    assert snap["cache"]["hits"] == 8
    assert snap["cache"]["misses"] == 2
    assert snap["cache"]["hit_rate_pct"] == 80.0
    assert snap["rate_limit"]["blocked_total"] == 3
    assert snap["llm"]["total_tokens"] == 200
    assert snap["llm"]["cost_usd"] == 0.00125
    assert snap["llm"]["fallbacks_total"] == 1
    assert snap["benchmarks"]["eval_runs"][-1]["final_pass_pct"] == 100.0


def test_telemetry_summary_endpoint_returns_expected_shape() -> None:
    client = TestClient(app)
    res = client.get("/api/telemetry/summary")
    assert res.status_code == 200
    body = res.json()
    for section in ("http", "cache", "rate_limit", "llm", "benchmarks"):
        assert section in body
    assert len(body["benchmarks"]["eval_runs"]) == 4
