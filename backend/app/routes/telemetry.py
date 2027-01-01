"""Read-only telemetry summary endpoint powering the in-app Admin/AI dashboard.

Reads directly from the existing Prometheus registry (`prometheus_client.REGISTRY`)
so there is a single source of truth for HTTP, cache, rate-limit, and LLM metrics.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter
from prometheus_client import REGISTRY

router = APIRouter(prefix="/telemetry", tags=["telemetry"])

# Verified benchmark & eval snapshots (from README.md / ideas.md).
_EVAL_RUNS: list[dict[str, Any]] = [
    {
        "run": "Run 1",
        "intents": 25,
        "final_pass_pct": 80.0,
        "deterministic_pass_pct": 84.0,
        "semantic_pass_pct": 88.2,
        "safety_violations": 0,
        "avg_tool_calls": 2.64,
        "avg_latency_s": 49.9,
    },
    {
        "run": "Run 2",
        "intents": 40,
        "final_pass_pct": 92.5,
        "deterministic_pass_pct": 92.5,
        "semantic_pass_pct": 100.0,
        "safety_violations": 0,
        "avg_tool_calls": 2.67,
        "avg_latency_s": 50.5,
    },
    {
        "run": "Run 3",
        "intents": 34,
        "final_pass_pct": 94.1,
        "deterministic_pass_pct": 94.1,
        "semantic_pass_pct": 100.0,
        "safety_violations": 0,
        "avg_tool_calls": 2.80,
        "avg_latency_s": 49.3,
    },
    {
        "run": "Run 4",
        "intents": 25,
        "final_pass_pct": 100.0,
        "deterministic_pass_pct": 100.0,
        "semantic_pass_pct": 100.0,
        "safety_violations": 0,
        "avg_tool_calls": 2.28,
        "avg_latency_s": 35.4,
    },
]

_SEARCH_BENCHMARK: dict[str, Any] = {
    "queries": 50,
    "baseline_hit_at_5": 22.0,
    "hybrid_hit_at_5": 88.0,
    "baseline_mrr": 0.220,
    "hybrid_mrr": 0.823,
    "safety_leaks": 0,
    "categories": [
        {"name": "Exact", "baseline": 90, "hybrid": 100},
        {"name": "Typo", "baseline": 0, "hybrid": 90},
        {"name": "Semantic", "baseline": 0, "hybrid": 100},
        {"name": "Hinglish", "baseline": 0, "hybrid": 70},
        {"name": "Safety", "baseline": 20, "hybrid": 80},
    ],
}

_K6_BENCHMARKS: list[dict[str, Any]] = [
    {
        "name": "load-test (100 VUs + 5 searches/s)",
        "workers_1_rps": 98.1,
        "workers_4_rps": 109.9,
        "workers_1_p95_ms": 308.84,
        "workers_4_p95_ms": 33.95,
        "error_rate_pct": 0.0,
    },
    {
        "name": "spike-test (10 -> 200 -> 10 VUs)",
        "workers_1_rps": 126.1,
        "workers_4_rps": 192.4,
        "workers_1_p95_ms": 791.62,
        "workers_4_p95_ms": 110.09,
        "error_rate_pct": 0.0,
    },
    {
        "name": "stress-test (50 -> 400 -> 0 VUs)",
        "workers_1_rps": 195.4,
        "workers_4_rps": 332.0,
        "workers_1_p95_ms": 1910.0,
        "workers_4_p95_ms": 935.74,
        "error_rate_pct": 0.0,
    },
]


def compute_histogram_quantile(buckets: list[tuple[float, float]], quantile: float) -> float:
    """Linearly interpolate a quantile from cumulative Prometheus buckets."""
    if not buckets:
        return 0.0

    # Ensure buckets are sorted by upper bound ascending.
    ordered = sorted(buckets, key=lambda pair: pair[0])
    total = ordered[-1][1]
    if total <= 0:
        return 0.0

    target = total * quantile
    prev_bound = 0.0
    prev_count = 0.0

    for upper_bound, count in ordered:
        if count >= target:
            if upper_bound == float("inf"):
                return prev_bound
            bucket_count = count - prev_count
            if bucket_count <= 0:
                return upper_bound
            fraction = (target - prev_count) / bucket_count
            return prev_bound + (upper_bound - prev_bound) * fraction
        prev_bound = upper_bound
        prev_count = count

    return ordered[-1][0] if ordered[-1][0] != float("inf") else prev_bound


def _collect_metrics_snapshot(registry=REGISTRY) -> dict[str, Any]:
    total_requests = 0.0
    error_requests = 0.0
    route_counts: dict[tuple[str, str], dict[str, float]] = {}
    http_buckets: dict[float, float] = {}

    cache_hits = 0.0
    cache_misses = 0.0
    cache_by_ns: dict[str, dict[str, float]] = {}

    rate_limit_total = 0.0
    rate_limit_by_bucket: dict[str, float] = {}

    llm_tokens_prompt = 0.0
    llm_tokens_completion = 0.0
    llm_cost_usd = 0.0
    llm_cost_by_provider: dict[str, float] = {}
    llm_ttft_buckets: dict[float, float] = {}
    llm_fallbacks_total = 0.0
    llm_fallbacks: list[dict[str, Any]] = []

    for metric in registry.collect():
        name = metric.name
        for sample in metric.samples:
            sname = sample.name
            labels = sample.labels
            val = float(sample.value)

            if name == "twiggy_http_requests" and sname == "twiggy_http_requests_total":
                total_requests += val
                status = labels.get("status_code", "")
                is_error = status.startswith("5") or status == "429"
                if status.startswith("5"):
                    error_requests += val
                key = (labels.get("method", "GET"), labels.get("path", "unknown"))
                entry = route_counts.setdefault(key, {"count": 0.0, "errors": 0.0})
                entry["count"] += val
                if is_error:
                    entry["errors"] += val

            elif name == "twiggy_http_request_duration_seconds" and sname.endswith("_bucket"):
                le_raw = labels.get("le", "")
                try:
                    le = float("inf") if le_raw == "+Inf" else float(le_raw)
                except ValueError:
                    continue
                http_buckets[le] = http_buckets.get(le, 0.0) + val

            elif name == "twiggy_cache_operations" and sname == "twiggy_cache_operations_total":
                ns = labels.get("namespace", "default")
                outcome = labels.get("outcome", "")
                ns_entry = cache_by_ns.setdefault(ns, {"hits": 0.0, "misses": 0.0})
                if outcome == "hit":
                    cache_hits += val
                    ns_entry["hits"] += val
                elif outcome == "miss":
                    cache_misses += val
                    ns_entry["misses"] += val

            elif name == "twiggy_rate_limit_blocked" and sname == "twiggy_rate_limit_blocked_total":
                bucket = labels.get("bucket", "default")
                rate_limit_total += val
                rate_limit_by_bucket[bucket] = rate_limit_by_bucket.get(bucket, 0.0) + val

            elif name == "twiggy_llm_tokens" and sname == "twiggy_llm_tokens_total":
                ttype = labels.get("type", "")
                if ttype == "prompt":
                    llm_tokens_prompt += val
                elif ttype == "completion":
                    llm_tokens_completion += val

            elif name == "twiggy_llm_cost_usd" and sname == "twiggy_llm_cost_usd_total":
                provider = labels.get("provider", "unknown")
                llm_cost_usd += val
                llm_cost_by_provider[provider] = llm_cost_by_provider.get(provider, 0.0) + val

            elif name == "twiggy_llm_ttft_seconds" and sname.endswith("_bucket"):
                le_raw = labels.get("le", "")
                try:
                    le = float("inf") if le_raw == "+Inf" else float(le_raw)
                except ValueError:
                    continue
                llm_ttft_buckets[le] = llm_ttft_buckets.get(le, 0.0) + val

            elif name == "twiggy_llm_fallbacks" and sname == "twiggy_llm_fallbacks_total":
                if val > 0:
                    llm_fallbacks_total += val
                    llm_fallbacks.append(
                        {
                            "from_provider": labels.get("from_provider", ""),
                            "to_provider": labels.get("to_provider", ""),
                            "count": int(val),
                        }
                    )

    http_bucket_list = list(http_buckets.items())
    ttft_bucket_list = list(llm_ttft_buckets.items())
    cache_total = cache_hits + cache_misses

    top_routes = sorted(
        (
            {
                "method": method,
                "path": path,
                "requests": int(stats["count"]),
                "errors": int(stats["errors"]),
            }
            for (method, path), stats in route_counts.items()
        ),
        key=lambda r: r["requests"],
        reverse=True,
    )[:8]

    workers = int(os.getenv("WEB_CONCURRENCY", "1") or "1")

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "workers_configured": workers,
        "http": {
            "total_requests": int(total_requests),
            "error_requests": int(error_requests),
            "error_rate_pct": round((error_requests / total_requests) * 100, 2)
            if total_requests > 0
            else 0.0,
            "p50_ms": round(compute_histogram_quantile(http_bucket_list, 0.50) * 1000, 2),
            "p95_ms": round(compute_histogram_quantile(http_bucket_list, 0.95) * 1000, 2),
            "p99_ms": round(compute_histogram_quantile(http_bucket_list, 0.99) * 1000, 2),
            "top_routes": top_routes,
        },
        "cache": {
            "hits": int(cache_hits),
            "misses": int(cache_misses),
            "hit_rate_pct": round((cache_hits / cache_total) * 100, 2)
            if cache_total > 0
            else 0.0,
            "by_namespace": {
                ns: {"hits": int(v["hits"]), "misses": int(v["misses"])}
                for ns, v in sorted(cache_by_ns.items())
            },
        },
        "rate_limit": {
            "blocked_total": int(rate_limit_total),
            "by_bucket": {k: int(v) for k, v in sorted(rate_limit_by_bucket.items())},
        },
        "llm": {
            "prompt_tokens": int(llm_tokens_prompt),
            "completion_tokens": int(llm_tokens_completion),
            "total_tokens": int(llm_tokens_prompt + llm_tokens_completion),
            "cost_usd": round(llm_cost_usd, 6),
            "cost_by_provider": {
                k: round(v, 6) for k, v in sorted(llm_cost_by_provider.items())
            },
            "ttft_p50_ms": round(compute_histogram_quantile(ttft_bucket_list, 0.50) * 1000, 1),
            "ttft_p95_ms": round(compute_histogram_quantile(ttft_bucket_list, 0.95) * 1000, 1),
            "fallbacks_total": int(llm_fallbacks_total),
            "fallbacks": llm_fallbacks,
        },
        "benchmarks": {
            "eval_runs": _EVAL_RUNS,
            "search": _SEARCH_BENCHMARK,
            "k6": _K6_BENCHMARKS,
            "prompt_injection_tests": {"total": 21, "passed": 21},
            "backend_pytest_tests": 81,
        },
    }


@router.get("/summary")
def telemetry_summary() -> dict[str, Any]:
    """Return live Prometheus telemetry plus verified eval/benchmark history."""
    return _collect_metrics_snapshot(REGISTRY)
