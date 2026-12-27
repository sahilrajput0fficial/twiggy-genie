from __future__ import annotations
import logging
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

logger = logging.getLogger("twiggy.memory")

MAX_PREFERENCES_PER_USER = 30
MAX_CONTEXT_PREFERENCES = 20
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


def _serialize_item(item: Any) -> dict[str, Any]:
    value = item.value if isinstance(item.value, dict) else {}
    return {
        "key": item.key,
        "text": str(value.get("text", "")),
        "polarity": value.get("polarity", "like"),
        "source": value.get("source", "explicit"),
        "status": value.get("status", "active"),
        "hits": int(value.get("hits", 1) or 1),
        "updated_at": value.get("updated_at") or "",
    }


async def list_preferences(
    user_id: str,
    limit: int = MAX_CONTEXT_PREFERENCES,
    *,
    active_only: bool = False,
) -> list[dict[str, Any]]:
    store = get_store()
    items = await store.asearch(
        _namespace(user_id),
        limit=max(1, min(limit, MAX_PREFERENCES_PER_USER)),
    )
    prefs = [_serialize_item(item) for item in items]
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

    record = {
        "key": slug,
        "text": cleaned_text,
        "polarity": polarity,
        "source": source,
        "status": status,
        "hits": hits,
        "updated_at": now().isoformat(),
    }
    await store.aput(ns, slug, record)
    return record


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


async def build_memory_context(user_id: str) -> str:
    """Format active JSON preferences + order history summary for prompt injection."""
    lines: list[str] = []

    try:
        prefs = await list_preferences(
            user_id,
            limit=MAX_CONTEXT_PREFERENCES,
            active_only=True,
        )
    except Exception:
        logger.exception("Failed to load preferences for user=%s", user_id)
        prefs = []

    if prefs:
        lines.append("Saved preferences:")
        for p in prefs:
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

