"""End-to-end test for Circuit Breaker + Fallback routing inside genie._invoke_with_fallback.

Drives the real agent invocation wrapper with stubbed providers to prove:
  1. Primary failures retry seamlessly on the fallback provider.
  2. After 3 consecutive failures, primary trips OPEN and is skipped completely (0 calls).
  3. After cooldown expires, breaker probes primary (HALF_OPEN) and closes on success.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

from app.agent import genie, llm_factory
from app.core.config import settings
from app.core.llm_resilience import CircuitBreaker


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeAgent:
    def __init__(self, provider: str, should_fail: bool) -> None:
        self.provider = provider
        self.should_fail = should_fail

    async def ainvoke(self, payload, config):
        if self.should_fail:
            raise RuntimeError(f"{self.provider} 429 rate limited")
        return {"messages": [], "handled_by": self.provider}


def test_circuit_breaker_and_fallback_e2e(monkeypatch) -> None:
    clock = FakeClock()
    primary_calls = 0
    fallback_calls = 0
    primary_should_fail = True

    fresh_breakers = {
        "groq": CircuitBreaker("groq", failure_threshold=3, cooldown_seconds=30.0, clock=clock),
        "openrouter": CircuitBreaker(
            "openrouter", failure_threshold=3, cooldown_seconds=30.0, clock=clock
        ),
    }

    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "fake-groq")
    monkeypatch.setattr(settings, "openrouter_api_key", "fake-openrouter")
    monkeypatch.setattr(llm_factory, "BREAKERS", fresh_breakers)
    monkeypatch.setattr(llm_factory, "build_provider_llm", lambda provider: object())

    @asynccontextmanager
    async def fake_open_agent(
        user,
        token,
        pending_cid=None,
        *,
        structured=True,
        provider_override=None,
        memory_query=None,
    ):
        nonlocal primary_calls, fallback_calls
        if provider_override is not None:
            provider = provider_override
        else:
            _, provider = llm_factory.select_llm_with_circuit_breaker()

        if provider == "groq":
            primary_calls += 1
            yield FakeAgent("groq", should_fail=primary_should_fail), "groq"
        else:
            fallback_calls += 1
            yield FakeAgent("openrouter", should_fail=False), "openrouter"

    monkeypatch.setattr(genie, "_open_agent", fake_open_agent)
    dummy_user = SimpleNamespace(id="u_test")

    async def build_payload(_agent):
        return {"messages": [{"role": "user", "content": "hi"}]}

    async def run_once():
        return await genie._invoke_with_fallback(
            dummy_user, "tok", None, build_payload, {}
        )

    # Calls 1..3: groq fails each time -> retries seamlessly on openrouter
    for _ in range(3):
        result, used_provider = asyncio.run(run_once())
        assert used_provider == "openrouter"
        assert result["handled_by"] == "openrouter"

    assert primary_calls == 3
    assert fallback_calls == 3
    assert fresh_breakers["groq"].state == "open"

    # Call 4: circuit is OPEN -> MUST skip groq completely (primary_calls stays 3!)
    result, used_provider = asyncio.run(run_once())
    assert used_provider == "openrouter"
    assert primary_calls == 3
    assert fallback_calls == 4

    # Advance clock past 30s cooldown -> HALF_OPEN probe -> groq recovers & closes circuit!
    clock.advance(31.0)
    primary_should_fail = False
    assert fresh_breakers["groq"].state == "half_open"

    result, used_provider = asyncio.run(run_once())
    assert used_provider == "groq"
    assert primary_calls == 4
    assert fresh_breakers["groq"].state == "closed"
