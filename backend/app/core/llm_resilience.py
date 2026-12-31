import threading
import time
from collections.abc import Callable
from typing import Any, Literal

CircuitState = Literal["closed", "open", "half_open"]

# Approximate per-1M-token USD pricing (input, output) for cost telemetry.
# Unknown models safely return 0.0 instead of crashing.
MODEL_PRICING_PER_1M_USD: dict[str, tuple[float, float]] = {
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "openai/gpt-4o-mini": (0.15, 0.60),
    "openai/gpt-4o": (2.50, 10.00),
}


class CircuitBreaker:
    """Thread-safe 3-state circuit breaker (CLOSED -> OPEN -> HALF_OPEN).

    - CLOSED    : normal operation; calls go to this provider.
    - OPEN      : tripped after `failure_threshold` consecutive failures;
                  skip this provider for `cooldown_seconds` so users fail over
                  immediately instead of waiting on doomed timeouts.
    - HALF_OPEN : after cooldown expires, allow a single probe request;
                  success closes the circuit, failure re-opens it.
    """

    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int = 3,
        cooldown_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if cooldown_seconds < 0:
            raise ValueError("cooldown_seconds must be >= 0")

        self.name = name
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._state: CircuitState = "closed"
        self._consecutive_failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> CircuitState:
        with self._lock:
            self._refresh_state_locked()
            return self._state

    def _refresh_state_locked(self) -> None:
        if (
            self._state == "open"
            and self._opened_at is not None
            and (self._clock() - self._opened_at) >= self.cooldown_seconds
        ):
            self._state = "half_open"

    def allow_request(self) -> bool:
        """Return True if a call should be attempted against this provider."""
        with self._lock:
            self._refresh_state_locked()
            return self._state in ("closed", "half_open")

    def record_success(self) -> None:
        """Reset failure count and close the circuit."""
        with self._lock:
            self._consecutive_failures = 0
            self._opened_at = None
            self._state = "closed"

    def record_failure(self) -> None:
        """Increment failures and trip OPEN when threshold is reached (or probe fails)."""
        with self._lock:
            self._consecutive_failures += 1
            if (
                self._state == "half_open"
                or self._consecutive_failures >= self.failure_threshold
            ):
                self._state = "open"
                self._opened_at = self._clock()


def extract_token_usage(message: Any) -> tuple[int, int]:
    """Safely extract (prompt_tokens, completion_tokens) from a LangChain message.

    Works across Groq, OpenAI, and OpenRouter responses where usage lives in
    `message.usage_metadata` (dict with input_tokens / output_tokens).
    """
    usage = getattr(message, "usage_metadata", None)
    if isinstance(usage, dict):
        prompt = int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
        completion = int(
            usage.get("output_tokens") or usage.get("completion_tokens") or 0
        )
        return max(0, prompt), max(0, completion)
    return 0, 0


def estimate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    """Estimate USD cost for one LLM call using the per-1M-token pricing table."""
    key = (model or "").strip().lower()
    pricing = MODEL_PRICING_PER_1M_USD.get(key)
    if pricing is None:
        return 0.0
    in_price, out_price = pricing
    cost = (max(0, prompt_tokens) / 1_000_000) * in_price + (
        max(0, completion_tokens) / 1_000_000
    ) * out_price
    return round(cost, 8)
