"""Unit tests for the swappable embedding service (zero network or DB needed)."""

from __future__ import annotations

from app.core.tables import Dish, Restaurant
from app.services import embeddings


def _sample_dish_and_restaurant() -> tuple[Dish, Restaurant]:
    rest = Restaurant(
        id="R001",
        name="Saffron Kitchen",
        city="Mumbai",
        cuisine="North Indian",
        description="Homestyle meals",
        lat=19.076,
        lng=72.8777,
        rating=4.5,
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    dish = Dish(
        id="D001",
        restaurant_id="R001",
        name="Dal Khichdi",
        veg_type="veg",
        jain_friendly=True,
        spice_level=1,
        allergens=["dairy"],
        price=220,
        prep_minutes=15,
        rating=4.6,
    )
    return dish, rest


def test_build_dish_embedding_text_includes_rich_context() -> None:
    dish, rest = _sample_dish_and_restaurant()
    text = embeddings.build_dish_embedding_text(dish, rest)

    assert "Dal Khichdi" in text
    assert "Saffron Kitchen" in text
    assert "North Indian" in text
    assert "jain-friendly" in text
    assert "mild" in text
    assert "dairy" in text


def test_format_pgvector_produces_valid_literal() -> None:
    assert embeddings.format_pgvector([0.1, -0.25, 1.0]) == "[0.100000,-0.250000,1.000000]"


def test_embed_query_uses_redis_cache_on_repeat(monkeypatch) -> None:
    fake_vec = [0.5] * embeddings.settings.embedding_dim
    store: dict[str, list[float]] = {}
    api_calls = 0

    monkeypatch.setattr(embeddings, "cache_get_json", lambda k: store.get(k))
    monkeypatch.setattr(
        embeddings,
        "cache_set_json",
        lambda k, v, ttl_seconds=None: store.__setitem__(k, v),
    )

    def fake_embed_texts(texts: list[str], *, timeout: float = 15.0):
        nonlocal api_calls
        api_calls += 1
        return [fake_vec for _ in texts]

    monkeypatch.setattr(embeddings, "embed_texts", fake_embed_texts)

    # First call: MISS -> calls API once and caches
    v1 = embeddings.embed_query("Rainy Night Comfort Food")
    # Second call (different casing/whitespace): HIT -> zero API calls
    v2 = embeddings.embed_query("  rainy night comfort food  ")

    assert v1 == fake_vec
    assert v2 == fake_vec
    assert api_calls == 1


def test_embed_texts_returns_none_without_api_key(monkeypatch) -> None:
    monkeypatch.setattr(embeddings, "_resolve_embedding_endpoint", lambda: None)
    assert embeddings.embed_texts(["paneer tikka"]) is None
