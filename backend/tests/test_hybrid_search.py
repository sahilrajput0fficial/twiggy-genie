"""Unit tests for Reciprocal Rank Fusion (RRF) in app.services.search."""

import pytest

from app.services.search import reciprocal_rank_fusion


def test_rrf_boosts_items_appearing_in_multiple_lists() -> None:
    exact = ["D1", "D2", "D3"]
    fuzzy = ["D4", "D1", "D2"]
    vector = ["D5", "D1", "D6"]

    fused = reciprocal_rank_fusion([exact, fuzzy, vector], weights=[1.5, 1.0, 1.0], k=60)
    ranked_ids = [item_id for item_id, _ in fused]

    # D1 appears near the top of ALL 3 lists -> must win #1!
    assert ranked_ids[0] == "D1"
    # D2 appears in 2 lists -> must beat single-list items D4/D5/D6
    assert ranked_ids[1] == "D2"


def test_rrf_exact_weight_breaks_single_list_tie() -> None:
    exact = ["EXACT_TOP"]
    fuzzy = ["FUZZY_TOP"]
    vector = ["VECTOR_TOP"]

    fused = reciprocal_rank_fusion(
        [exact, fuzzy, vector],
        weights=[1.5, 1.0, 1.0],
        k=60,
    )

    assert fused[0][0] == "EXACT_TOP"
    assert fused[0][1] == pytest.approx(1.5 / 61)
    assert fused[1][1] == pytest.approx(1.0 / 61)


def test_rrf_handles_empty_legs_and_duplicates() -> None:
    # Duplicate D1 inside a single leg should only count once (at its best rank)
    fused = reciprocal_rank_fusion([["D1", "D1", "D2"], [], []], weights=[1.0, 1.0, 1.0], k=60)
    assert fused == [
        ("D1", pytest.approx(1.0 / 61)),
        ("D2", pytest.approx(1.0 / 62)),
    ]


def test_rrf_rejects_mismatched_weights_length() -> None:
    with pytest.raises(ValueError, match="weights length"):
        reciprocal_rank_fusion([["D1"], ["D2"]], weights=[1.0])
