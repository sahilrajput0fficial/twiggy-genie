"""Prometheus metrics for HTTP traffic, caching, and rate limiting.

Low-cardinality labels only! Never put raw IDs (order_id, user_id, request_id)
as Prometheus labels — always use route templates like '/api/orders/{order_id}'.
"""

from __future__ import annotations

from fastapi import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

HTTP_REQUESTS_TOTAL = Counter(
    "twiggy_http_requests_total",
    "Total HTTP requests handled by the API",
    labelnames=("method", "path", "status_code"),
)

HTTP_REQUEST_DURATION = Histogram(
    "twiggy_http_request_duration_seconds",
    "HTTP request latency in seconds",
    labelnames=("method", "path"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

CACHE_OPERATIONS_TOTAL = Counter(
    "twiggy_cache_operations_total",
    "Redis cache lookup outcomes",
    labelnames=("namespace", "outcome"),  # outcome: "hit" | "miss"
)

RATE_LIMIT_BLOCKED_TOTAL = Counter(
    "twiggy_rate_limit_blocked_total",
    "Requests rejected with HTTP 429 by the rate limiter",
    labelnames=("bucket",),
)

# --- Applied AI / LLM Telemetry (low-cardinality labels only!) ----------------

LLM_TTFT_SECONDS = Histogram(
    "twiggy_llm_ttft_seconds",
    "Time To First Token (TTFT) for streaming Genie responses in seconds",
    labelnames=("provider",),
    buckets=(0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.5, 5.0, 10.0),
)

LLM_TOKENS_TOTAL = Counter(
    "twiggy_llm_tokens_total",
    "Total LLM tokens consumed by Twiggy Genie",
    labelnames=("provider", "type"),  # type: "prompt" | "completion"
)

LLM_COST_USD_TOTAL = Counter(
    "twiggy_llm_cost_usd_total",
    "Estimated cumulative LLM cost in USD",
    labelnames=("provider",),
)

LLM_FALLBACKS_TOTAL = Counter(
    "twiggy_llm_fallbacks_total",
    "Number of times Genie fell back from one LLM provider to another",
    labelnames=("from_provider", "to_provider"),
)


def metrics_response() -> Response:
    """Render all registered Prometheus metrics in text exposition format."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
