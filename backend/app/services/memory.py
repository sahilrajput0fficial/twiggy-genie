from __future__ import annotations
import logging
import math
import re
from collections import Counter
from contextlib import asynccontextmanager
from typing import Any, Literal

from langgraph.store.base import BaseStore
from langgraph.store.postgres.aio import AsyncPostgresStore
from sqlmodel import Session, select

from app.core.config import settings
from app.core.db import engine, to_psycopg_url
from app.core.tables import Dish, Order, OrderItem, Restaurant
from app.core.utils import now
from app.services.embeddings import embed_query, embed_texts

logger = logging.getLogger("twiggy.memory")

MAX_PREFERENCES_PER_USER = 30
MAX_CONTEXT_PREFERENCES = 20
DEFAULT_MEMORY_TOP_K = 5
_store: BaseStore | None = None

Polarity = Literal["like", "dislike", "neutral"]
MemoryStatus = Literal["active", "candidate"]


@asynccontextmanager
async def store_lifespan():
    """Initialize LangGraph AsyncPostgresStore for cross-thread JSON preference memory."""
    global _store
    async with AsyncPostgresStore.from_conn_string(
        to_psycopg_url(settings.database_url)
    ) as store:
        await store.setup()
        _store = store
        try:
            yield store
        finally:
            _store = None


def get_store() -> BaseStore:
    if _store is None:
        raise RuntimeError("Preference store is not initialized.")
    return _store


def _namespace(user_id: str) -> tuple[str, str, str]:
    return ("users", user_id, "preferences")


def normalize_key(key: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", key.strip().lower()).strip("_")
    return slug[:64]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors in [-1, 1]."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def rank_preferences_by_query(
    prefs: list[dict[str, Any]],
    query_vec: list[float] | None,
    *,
    top_k: int = DEFAULT_MEMORY_TOP_K,
) -> list[dict[str, Any]]:
    """Return the top-K most relevant preferences using exact in-Python cosine similarity.

    With MAX_PREFERENCES_PER_USER=30, an exact scan takes <0.1ms and avoids any
    extra DB migration or vector index. Falls back to input (recency) order if
    query_vec is None or no preferences have embeddings yet.
    """
    if not prefs or top_k <= 0:
        return []
    if not query_vec or not any(isinstance(p.get("embedding"), list) for p in prefs):
        return prefs[:top_k]

    scored: list[tuple[float, int, dict[str, Any]]] = []
    for idx, pref in enumerate(prefs):
        emb = pref.get("embedding")
        score = cosine_similarity(query_vec, emb) if isinstance(emb, list) else -1.0
        scored.append((score, -idx, pref))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored[:top_k]]


def _serialize_item(item: Any, *, include_embedding: bool = False) -> dict[str, Any]:
    value = item.value if isinstance(item.value, dict) else {}
    out: dict[str, Any] = {
        "key": item.key,
        "text": str(value.get("text", "")),
        "polarity": value.get("polarity", "like"),
        "source": value.get("source", "explicit"),
        "status": value.get("status", "active"),
        "hits": int(value.get("hits", 1) or 1),
        "updated_at": value.get("updated_at") or "",
    }
    if include_embedding and isinstance(value.get("embedding"), list):
        out["embedding"] = value["embedding"]
    return out


async def list_preferences(
    user_id: str,
    limit: int = MAX_CONTEXT_PREFERENCES,
    *,
    active_only: bool = False,
    include_embedding: bool = False,
) -> list[dict[str, Any]]:
    store = get_store()
    items = await store.asearch(
        _namespace(user_id),
        limit=max(1, min(limit, MAX_PREFERENCES_PER_USER)),
    )
    prefs = [_serialize_item(item, include_embedding=include_embedding) for item in items]
    if active_only:
        prefs = [p for p in prefs if p.get("status", "active") == "active"]
    prefs.sort(key=lambda p: p.get("updated_at", ""), reverse=True)
    return prefs


async def save_preference(
    user_id: str,
    key: str,
    text: str,
    polarity: Polarity = "like",
    source: str = "explicit",
    confirmed: bool = True,
) -> dict[str, Any]:
    slug = normalize_key(key)
    cleaned_text = text.strip()
    if not slug:
        raise ValueError("Preference key is required.")
    if not cleaned_text:
        raise ValueError("Preference text is required.")
    if len(cleaned_text) > 160:
        raise ValueError("Preference text must be 160 characters or fewer.")
    if polarity not in ("like", "dislike", "neutral"):
        raise ValueError("polarity must be 'like', 'dislike', or 'neutral'.")

    store = get_store()
    ns = _namespace(user_id)
    existing = await store.aget(ns, slug)
    if existing is None:
        current = await store.asearch(ns, limit=MAX_PREFERENCES_PER_USER + 1)
        if len(current) >= MAX_PREFERENCES_PER_USER:
            raise ValueError(
                f"Maximum of {MAX_PREFERENCES_PER_USER} saved preferences reached. "
                "Please forget an older preference first."
            )
        hits = 1
        status: MemoryStatus = "active" if confirmed else "candidate"
    else:
        prev = existing.value if isinstance(existing.value, dict) else {}
        hits = int(prev.get("hits", 1) or 1) + 1
        prev_status = prev.get("status", "active")
        status = (
            "active"
            if (confirmed or prev_status == "active" or hits >= 2)
            else "candidate"
        )

    record: dict[str, Any] = {
        "key": slug,
        "text": cleaned_text,
        "polarity": polarity,
        "source": source,
        "status": status,
        "hits": hits,
        "updated_at": now().isoformat(),
    }

    # Compute embedding once on write (fail-open if embedding API is unavailable).
    vectors = embed_texts([cleaned_text])
    if vectors:
        record["embedding"] = vectors[0]

    await store.aput(ns, slug, record)
    # Never return the raw embedding vector to API callers / frontend.
    return {k: v for k, v in record.items() if k != "embedding"}


async def delete_preference(user_id: str, key: str) -> bool:
    slug = normalize_key(key)
    if not slug:
        return False
    store = get_store()
    ns = _namespace(user_id)
    existing = await store.aget(ns, slug)
    if existing is None:
        return False
    await store.adelete(ns, slug)
    return True


def get_order_taste_summary(user_id: str, recent_limit: int = 20) -> dict[str, Any]:
    """Summarize durable taste signals from the user's non-cancelled orders."""
    try:
        with Session(engine) as session:
            orders = list(
                session.exec(
                    select(Order)
                    .where(Order.user_id == user_id, Order.status != "CANCELLED")
                    .order_by(Order.created_at.desc())
                    .limit(recent_limit)
                ).all()
            )
            if not orders:
                return {
                    "order_count": 0,
                    "top_cuisines": [],
                    "top_dishes": [],
                    "avg_spice_level": None,
                }

            order_ids = [o.id for o in orders]
            rest_ids = list({o.restaurant_id for o in orders})

            restaurants = {
                r.id: r
                for r in session.exec(
                    select(Restaurant).where(Restaurant.id.in_(rest_ids))
                ).all()
            }
            items = list(
                session.exec(
                    select(OrderItem).where(OrderItem.order_id.in_(order_ids))
                ).all()
            )
            dish_ids = list({i.dish_id for i in items})
            dishes = (
                {
                    d.id: d
                    for d in session.exec(select(Dish).where(Dish.id.in_(dish_ids))).all()
                }
                if dish_ids
                else {}
            )

            cuisine_counts: Counter[str] = Counter()
            for o in orders:
                rest = restaurants.get(o.restaurant_id)
                if rest and rest.cuisine:
                    cuisine_counts[rest.cuisine] += 1

            dish_counts: Counter[str] = Counter()
            spice_values: list[int] = []
            for item in items:
                dish_counts[item.name] += item.quantity
                dish = dishes.get(item.dish_id)
                if dish is not None:
                    spice_values.extend([dish.spice_level] * item.quantity)

            avg_spice = (
                round(sum(spice_values) / len(spice_values), 1)
                if spice_values
                else None
            )

            return {
                "order_count": len(orders),
                "top_cuisines": [c for c, _ in cuisine_counts.most_common(3)],
                "top_dishes": [d for d, _ in dish_counts.most_common(3)],
                "avg_spice_level": avg_spice,
            }
    except Exception:
        logger.exception("Failed to build order taste summary for user=%s", user_id)
        return {
            "order_count": 0,
            "top_cuisines": [],
            "top_dishes": [],
            "avg_spice_level": None,
        }


async def build_memory_context(
    user_id: str,
    *,
    query: str | None = None,
    top_k: int = DEFAULT_MEMORY_TOP_K,
) -> str:
    """Format top-K relevant active preferences + order history summary for prompt injection."""
    lines: list[str] = []

    try:
        prefs = await list_preferences(
            user_id,
            limit=MAX_CONTEXT_PREFERENCES,
            active_only=True,
            include_embedding=bool(query and query.strip()),
        )
    except Exception:
        logger.exception("Failed to load preferences for user=%s", user_id)
        prefs = []

    if prefs:
        query_vec = embed_query(query) if (query and query.strip()) else None
        selected = rank_preferences_by_query(prefs, query_vec, top_k=top_k)
        lines.append("Saved preferences:")
        for p in selected:
            lines.append(f"- [{p['polarity']}] {p['text']} (key: `{p['key']}`)")

    summary = get_order_taste_summary(user_id)
    if summary["order_count"] > 0:
        parts = [f"{summary['order_count']} past orders"]
        if summary["top_cuisines"]:
            parts.append(f"top cuisines: {', '.join(summary['top_cuisines'])}")
        if summary["top_dishes"]:
            parts.append(f"favorite dishes: {', '.join(summary['top_dishes'])}")
        if summary["avg_spice_level"] is not None:
            parts.append(f"avg spice: {summary['avg_spice_level']}/5")
        lines.append("Order history signals: " + "; ".join(parts))

    return "\n".join(lines)

