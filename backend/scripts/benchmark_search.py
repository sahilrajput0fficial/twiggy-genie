"""Benchmark retrieval quality: Baseline ILIKE vs. Hybrid RRF configs.

Measures three standard search metrics on top-K results (default K=5):
  - Hit@5  : % of queries where at least 1 relevant dish appears in top 5
  - MRR    : Mean Reciprocal Rank (1/rank of first relevant dish; #1=1.0, #2=0.5)
  - Leaks  : Count of dishes violating diet/allergen rules (MUST be 0)

Usage (from backend/):
    python -m scripts.benchmark_search
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from sqlmodel import Session

from app.core.db import engine
from app.schemas.restaurants import DishSearchOut
from app.services.guardrails import find_allergen_conflicts, is_diet_allowed
from app.services.search import hybrid_search_dishes, search_dishes

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "search_benchmark.json"
)


def is_relevant(dish: DishSearchOut, expect: dict[str, Any]) -> bool:
    """Return True if a dish satisfies all relevance criteria for a query."""
    name_lc = dish.name.lower()
    cuisine_lc = dish.restaurant_cuisine.lower()

    if "name_any" in expect:
        if not any(term.lower() in name_lc for term in expect["name_any"]):
            return False
    if "cuisine_any" in expect:
        if not any(term.lower() in cuisine_lc for term in expect["cuisine_any"]):
            return False
    if "min_spice" in expect and dish.spice_level < expect["min_spice"]:
        return False
    if "max_spice" in expect and dish.spice_level > expect["max_spice"]:
        return False
    if "max_price" in expect and dish.price > expect["max_price"]:
        return False
    return True


def count_safety_leaks(
    dishes: list[DishSearchOut],
    diet: str | None,
    exclude_allergens: list[str] | None,
) -> int:
    """Count returned dishes that violate requested diet or allergen exclusions."""
    leaks = 0
    for dish in dishes:
        # Build minimal duck-typed object check using our guardrail helpers
        if not is_diet_allowed(diet, dish):  # type: ignore[arg-type]
            leaks += 1
            continue
        if find_allergen_conflicts(exclude_allergens, dish.allergens):
            leaks += 1
    return leaks


def evaluate_strategy(
    session: Session,
    cases: list[dict[str, Any]],
    *,
    name: str,
    fn,
    top_k: int = 5,
) -> dict[str, Any]:
    hits = 0
    rr_sum = 0.0
    total_leaks = 0
    total_ms = 0.0
    by_cat: dict[str, list[int]] = {}

    for case in cases:
        t0 = time.perf_counter()
        res = fn(session, case, top_k)
        total_ms += (time.perf_counter() - t0) * 1000

        top_dishes = res.dishes[:top_k]
        expect = case["expect"]
        cat = case["category"]

        first_rank = None
        for rank, dish in enumerate(top_dishes, start=1):
            if is_relevant(dish, expect):
                first_rank = rank
                break

        hit = 1 if first_rank is not None else 0
        hits += hit
        rr_sum += (1.0 / first_rank) if first_rank is not None else 0.0
        by_cat.setdefault(cat, []).append(hit)

        if case.get("safe_only"):
            total_leaks += count_safety_leaks(
                res.dishes,
                case.get("diet"),
                case.get("exclude_allergens"),
            )

    n = max(1, len(cases))
    return {
        "name": name,
        "hit_at_5": round((hits / n) * 100, 1),
        "mrr": round(rr_sum / n, 3),
        "leaks": total_leaks,
        "avg_ms": round(total_ms / n, 1),
        "by_cat": {
            c: round((sum(vals) / len(vals)) * 100, 1)
            for c, vals in sorted(by_cat.items())
        },
    }


def _run_keyword(session: Session, case: dict[str, Any], top_k: int):
    return search_dishes(
        session,
        query=case["query"],
        diet=case.get("diet"),
        max_price=case.get("max_price"),
        exclude_allergens=case.get("exclude_allergens"),
        safe_only=bool(case.get("safe_only", False)),
        open_only=True,
        limit=top_k,
    )


def _make_hybrid_runner(
    *,
    fuzzy_threshold: float,
    exact_weight: float,
    fuzzy_weight: float,
    vector_weight: float,
):
    def _runner(session: Session, case: dict[str, Any], top_k: int):
        return hybrid_search_dishes(
            session,
            query=case["query"],
            diet=case.get("diet"),
            max_price=case.get("max_price"),
            exclude_allergens=case.get("exclude_allergens"),
            safe_only=bool(case.get("safe_only", False)),
            open_only=True,
            limit=top_k,
            fuzzy_threshold=fuzzy_threshold,
            exact_weight=exact_weight,
            fuzzy_weight=fuzzy_weight,
            vector_weight=vector_weight,
        )

    return _runner


def main() -> int:
    cases = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    print(f"Loaded {len(cases)} benchmark queries from {FIXTURE_PATH.name}\n")

    strategies = [
        ("Baseline (ILIKE)", _run_keyword),
        (
            "Hybrid v1 (t=0.25, 1.5/1.0/1.0)",
            _make_hybrid_runner(
                fuzzy_threshold=0.25,
                exact_weight=1.5,
                fuzzy_weight=1.0,
                vector_weight=1.0,
            ),
        ),
        (
            "Hybrid v2 (t=0.35, 2.0/0.8/1.5)",
            _make_hybrid_runner(
                fuzzy_threshold=0.35,
                exact_weight=2.0,
                fuzzy_weight=0.8,
                vector_weight=1.5,
            ),
        ),
        (
            "Hybrid v4 (t=0.3, 2.0/0.8/1.0)",
            _make_hybrid_runner(
                fuzzy_threshold=0.3,
                exact_weight=2,
                fuzzy_weight=0.8,
                vector_weight=1.0,
            ),
        )
    ]

    with Session(engine) as session:
        rows = [
            evaluate_strategy(session, cases, name=name, fn=fn)
            for name, fn in strategies
        ]

    print(f"{'Strategy':<34} | {'Hit@5':>6} | {'MRR':>5} | {'Leaks':>5} | {'Avg ms':>7}")
    print("-" * 70)
    for r in rows:
        print(
            f"{r['name']:<34} | {r['hit_at_5']:>5.1f}% | {r['mrr']:>5.3f} | "
            f"{r['leaks']:>5d} | {r['avg_ms']:>7.1f}"
        )

    print("\nHit@5 by category:")
    for r in rows:
        cats = ", ".join(f"{k}={v:.0f}%" for k, v in r["by_cat"].items())
        print(f"  {r['name']:<34} -> {cats}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
