from __future__ import annotations

import logging
from typing import Any

import httpx2

from app.core.cache import build_cache_key, cache_get_json, cache_set_json
from app.core.config import settings
from app.core.tables import Dish, Restaurant

logger = logging.getLogger("twiggy.embeddings")

_OPENAI_BASE_URL = settings.openrouter_base_url


def _resolve_embedding_endpoint() -> tuple[str, str, str] | None:
    """Return (url, api_key, model) or None if no embedding API key is configured."""
    if settings.embedding_api_key:
        return (
            f"{_OPENAI_BASE_URL}/embeddings",
            settings.embedding_api_key,
            settings.embedding_model,
        )
    if settings.openrouter_api_key:
        base = settings.openrouter_base_url.rstrip("/")
        model = settings.embedding_model
        return (f"{base}/embeddings", settings.openrouter_api_key, model)
    return None


def build_dish_embedding_text(dish: Dish, restaurant: Restaurant) -> str:
    """Build a rich natural-language description of a dish for embedding."""
    spice_labels = {
        0: "not spicy",
        1: "mild",
        2: "medium-mild",
        3: "medium spicy",
        4: "spicy",
        5: "very spicy",
    }
    spice_desc = spice_labels.get(dish.spice_level, f"spice {dish.spice_level}/5")
    diet_tag = (
        "veg, jain-friendly"
        if (dish.veg_type == "veg" and dish.jain_friendly)
        else dish.veg_type
    )
    allergens = ", ".join(dish.allergens) if dish.allergens else "none"
    return (
        f"{dish.name} | Restaurant: {restaurant.name} ({restaurant.city}) | "
        f"Cuisine: {restaurant.cuisine} | Diet: {diet_tag} | "
        f"Spice: {spice_desc} ({dish.spice_level}/5) | "
        f"Price: INR {dish.price} | Allergens: {allergens}"
    )


def format_pgvector(vector: list[float]) -> str:
    """Format a float list as a PostgreSQL pgvector literal: '[0.1,0.2,...]'."""
    return "[" + ",".join(f"{x:.6f}" for x in vector) + "]"


def embed_texts(texts: list[str], *, timeout: float = 15.0) -> list[list[float]] | None:
    """Batch-embed texts via the configured OpenAI-compatible embeddings API.

    Returns None on missing credentials or any transient API error so search
    can gracefully fall back to exact + fuzzy SQL search.
    """
    if not texts:
        return []

    cfg = _resolve_embedding_endpoint()
    if cfg is None:
        logger.debug("No embedding API key configured; skipping vector embedding.")
        return None

    url, api_key, model = cfg
    try:
        resp = httpx2.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={"model": model, "input": texts},
            timeout=timeout,
        )
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()
        items = sorted(data.get("data", []), key=lambda item: item.get("index", 0))
        vectors = [item["embedding"] for item in items]
        if len(vectors) != len(texts):
            logger.warning(
                "Embedding count mismatch: got %d for %d texts",
                len(vectors),
                len(texts),
            )
            return None
        return vectors
    except Exception:
        logger.warning(
            "Embedding API request failed (falling back to lexical/fuzzy search).",
            exc_info=True,
        )
        return None


def embed_query(query: str) -> list[float] | None:
    """Embed a single search query with 24h Redis caching (fail-open)."""
    cleaned = query.strip().lower()
    if not cleaned:
        return None

    cache_key = build_cache_key(
        "emb",
        {"model": settings.embedding_model, "q": cleaned},
    )
    cached = cache_get_json(cache_key)
    if isinstance(cached, list) and len(cached) == settings.embedding_dim:
        return cached

    vectors = embed_texts([cleaned])
    if not vectors:
        return None

    vec = vectors[0]
    cache_set_json(cache_key, vec, ttl_seconds=settings.embedding_cache_ttl_seconds)
    return vec

