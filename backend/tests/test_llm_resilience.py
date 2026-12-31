"""Unit tests for CircuitBreaker, token extraction, and USD cost estimation."""

from types import SimpleNamespace

import pytest

from app.core.llm_resilience import (
    CircuitBreaker,
    estimate_cost_usd,
    extract_token_usage,
)


class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_circuit_breaker_full_lifecycle() -> None:
    clock = FakeClock()
    cb = CircuitBreaker("groq", failure_threshold=3, cooldown_seconds=30.0, clock=clock)

    # Starts CLOSED
    assert cb.state == "closed"
    assert cb.allow_request() is True

    # 2 failures stay CLOSED
    cb.record_failure()
    cb.record_failure()
    assert cb.state == "closed"
    assert cb.allow_request() is True

    # 3rd failure trips OPEN
    cb.record_failure()
    assert cb.state == "open"
    assert cb.allow_request() is False

    # Still OPEN before cooldown expires
    clock.advance(29.0)
    assert cb.state == "open"
    assert cb.allow_request() is False

    # Transitions to HALF_OPEN after cooldown
    clock.advance(1.0)
    assert cb.state == "half_open"
    assert cb.allow_request() is True

    # Probe failure re-opens immediately
    cb.record_failure()
    assert cb.state == "open"

    # Wait cooldown again -> HALF_OPEN -> probe success -> CLOSED
    clock.advance(30.0)
    assert cb.state == "half_open"
    cb.record_success()
    assert cb.state == "closed"
    assert cb.allow_request() is True


def test_extract_token_usage_handles_present_and_missing_metadata() -> None:
    msg = SimpleNamespace(usage_metadata={"input_tokens": 1200, "output_tokens": 300})
    assert extract_token_usage(msg) == (1200, 300)

    empty_msg = SimpleNamespace()
    assert extract_token_usage(empty_msg) == (0, 0)


def test_estimate_cost_usd_known_and_unknown_models() -> None:
    # llama-3.3-70b-versatile: $0.59 / 1M input, $0.79 / 1M output
    cost = estimate_cost_usd("llama-3.3-70b-versatile", 1_000_000, 1_000_000)
    assert cost == pytest.approx(1.38)

    # Unknown models safely return 0.0 instead of raising
    assert estimate_cost_usd("custom-unknown-model", 5000, 2000) == 0.0
