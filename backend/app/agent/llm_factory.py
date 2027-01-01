"""LLM provider factory with per-provider circuit breakers and fallback routing."""

from __future__ import annotations

import logging
from typing import Any

from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from app.core.config import settings
from app.core.llm_resilience import CircuitBreaker
from app.core.metrics import LLM_FALLBACKS_TOTAL

logger = logging.getLogger("twiggy.llm_factory")

# One circuit breaker per provider: after 3 consecutive failures, skip that
# provider immediately for 30s so users fail over without doomed timeouts.
BREAKERS: dict[str, CircuitBreaker] = {
    "groq": CircuitBreaker("groq", failure_threshold=3, cooldown_seconds=30.0),
    "openrouter": CircuitBreaker("openrouter", failure_threshold=3, cooldown_seconds=30.0),
}


def other_provider(provider: str) -> str:
    return "groq" if provider == "openrouter" else "openrouter"


def provider_configured(provider: str) -> bool:
    if provider == "openrouter":
        return bool(settings.openrouter_api_key)
    if provider == "groq":
        return bool(settings.groq_api_key)
    return False


def build_provider_llm(provider: str) -> Any:
    """Instantiate a plain BaseChatModel for the given provider."""
    if provider == "openrouter":
        if not settings.openrouter_api_key:
            raise RuntimeError("Missing OPENROUTER_API_KEY for LLM_PROVIDER=openrouter")
        try:
            from langchain_openai import ChatOpenAI
        except ImportError as exc:
            raise RuntimeError(
                "langchain-openai is not installed. Run: uv pip install langchain-openai"
            ) from exc
        return ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
            temperature=0,
        )

    if not settings.groq_api_key:
        raise RuntimeError("Missing GROQ_API_KEY for LLM_PROVIDER=groq")
    return ChatGroq(
        model=settings.llm_model,
        api_key=settings.groq_api_key,
        temperature=0,
    )


def select_llm_with_circuit_breaker(
    *,
    exclude: set[str] | None = None,
) -> tuple[Any, str]:
    """Return (model, provider), failing over immediately if primary circuit is OPEN."""
    skip = exclude or set()
    primary = settings.llm_provider.strip().lower()
    secondary = other_provider(primary)
    candidates = [p for p in (primary, secondary) if p not in skip]

    for idx, provider in enumerate(candidates):
        if not provider_configured(provider):
            continue
        if not BREAKERS[provider].allow_request():
            logger.warning("Circuit OPEN for LLM provider=%s; trying fallback.", provider)
            continue
        if idx > 0 or provider != primary:
            logger.warning("Falling back from LLM provider=%s to=%s.", primary, provider)
            LLM_FALLBACKS_TOTAL.labels(primary, provider).inc()
        return build_provider_llm(provider), provider

    # Last resort: if every breaker is OPEN, still try the configured primary.
    if primary not in skip and provider_configured(primary):
        return build_provider_llm(primary), primary
    raise RuntimeError(
        "No configured LLM provider available (primary and fallback unavailable)."
    )


def record_llm_success(provider: str) -> None:
    if provider in BREAKERS:
        BREAKERS[provider].record_success()


def record_llm_failure(provider: str) -> None:
    if provider in BREAKERS:
        BREAKERS[provider].record_failure()


def get_summary_model(provider : str , fallback_model: Any) -> Any:
    """Return the dedicated cheap summarization model when configured, else fallback."""
    if provider == "openrouter" and settings.summary_model and settings.openrouter_api_key:
        return ChatOpenAI(
            model=settings.summary_model,
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
            temperature=0,
        )
    elif provider == "groq" and settings.groq_api_key and settings.summary_model:
        return ChatGroq(
            model=settings.groq_summary_model,
            api_key=settings.groq_api_key,
            temperature=0,
        )
    return fallback_model