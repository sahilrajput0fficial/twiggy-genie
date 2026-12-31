"""Unit tests for semantic memory ranking and background candidate extraction."""

from __future__ import annotations

import asyncio

import pytest

from app.services import memory, memory_extractor


def test_cosine_similarity_basic_and_edge_cases() -> None:
    assert memory.cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert memory.cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert memory.cosine_similarity([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)
    # Safe handling of empty, zero-norm, or mismatched lengths
    assert memory.cosine_similarity([], [1.0]) == 0.0
    assert memory.cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0
    assert memory.cosine_similarity([1.0, 0.0], [1.0]) == 0.0


def test_rank_preferences_by_query_returns_top_k_most_relevant() -> None:
    prefs = [
        {"key": "butter_naan", "text": "Dislikes heavy butter naan", "embedding": [0.0, 1.0]},
        {"key": "masala_dosa", "text": "Loves crispy masala dosa", "embedding": [0.95, 0.05]},
        {"key": "mild_chutney", "text": "Prefers mild coconut chutney", "embedding": [0.85, 0.15]},
    ]
    query_vec = [1.0, 0.0]  # South Indian breakfast intent

    top_2 = memory.rank_preferences_by_query(prefs, query_vec, top_k=2)

    assert [p["key"] for p in top_2] == ["masala_dosa", "mild_chutney"]


def test_rank_preferences_falls_back_to_recency_without_embeddings() -> None:
    prefs = [
        {"key": "newest", "text": "Most recent pref"},
        {"key": "middle", "text": "Middle pref"},
        {"key": "oldest", "text": "Oldest pref"},
    ]

    top_2 = memory.rank_preferences_by_query(prefs, None, top_k=2)
    assert [p["key"] for p in top_2] == ["newest", "middle"]


def test_extract_and_save_preferences_saves_as_candidate(monkeypatch) -> None:
    saved_calls: list[dict] = []

    class FakeExtractor:
        async def ainvoke(self, messages):
            return memory_extractor.ExtractionResult(
                preferences=[
                    memory_extractor.ExtractedPreference(
                        key="no_coriander",
                        text="Dislikes coriander garnish",
                        polarity="dislike",
                    )
                ]
            )

    async def fake_save_preference(**kwargs):
        saved_calls.append(kwargs)
        return kwargs

    monkeypatch.setattr(memory_extractor, "_get_extractor_llm", lambda: FakeExtractor())
    monkeypatch.setattr(memory, "save_preference", fake_save_preference)

    count = asyncio.run(
        memory_extractor.extract_and_save_preferences("u1", "Please never add coriander")
    )

    assert count == 1
    assert saved_calls[0]["key"] == "no_coriander"
    assert saved_calls[0]["source"] == "inferred"
    assert saved_calls[0]["confirmed"] is False  # MUST start as candidate!
