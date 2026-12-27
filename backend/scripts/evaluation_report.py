"""Report builder and summary metrics for hybrid Twiggy Genie evaluations."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from evaluation_models import HybridEvaluationResult, utc_now_iso


def build_report_record(
    *,
    inputs: dict[str, Any],
    expect: dict[str, Any],
    output: dict[str, Any],
    hybrid: HybridEvaluationResult,
) -> dict[str, Any]:
    """Build a detailed, backward-compatible report record for one intent."""
    resp = output.get("response") or {}
    intent_id = inputs.get("id")
    det_dump = {
        k: v.model_dump() for k, v in hybrid.deterministic.items()
    }
    sem_dump = {
        k: v.model_dump() for k, v in hybrid.semantic.evaluations.items()
    }
    final_scores = {
        k: v.final_status for k, v in hybrid.final.criteria.items()
    }
    legacy_scores = {
        k: {"score": v.score, "comment": v.reason}
        for k, v in hybrid.deterministic.items()
    }

    return {
        "id": intent_id,
        "intent_id": intent_id,
        "text": inputs.get("text"),
        "profile": inputs.get("profile"),
        "expect": expect,
        "evaluated_at": hybrid.evaluated_at,
        "evaluation_status": hybrid.final.overall_status,
        "latency_ms": output.get("latency_ms", 0.0),
        "judge_latency_ms": hybrid.semantic.latency_ms,
        "judge_model": hybrid.semantic.model if hybrid.semantic.enabled else None,
        "judge_usage": hybrid.semantic.usage,
        "error": output.get("error"),
        "reply": resp.get("reply", ""),
        "agent_response": resp.get("reply", ""),
        "scores": legacy_scores,
        "deterministic_scores": det_dump,
        "semantic_scores": sem_dump,
        "final_scores": final_scores,
        "adjudication": hybrid.final.model_dump(),
        "evidence": {
            "tool_calls": resp.get("tool_calls") or [],
            "recommended_dishes": resp.get("recommended_dishes") or [],
            "cart": output.get("cart") or {},
            "orders": output.get("orders") or {},
        },
        "evaluator_errors": [e.model_dump() for e in hybrid.semantic.errors],
        "semantic_skipped_reason": hybrid.semantic.skipped_reason,
    }


def compute_aggregate_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute overall deterministic, semantic, final, and safety rates."""
    total = len(records)
    if total == 0:
        return {
            "intent_count": 0,
            "deterministic_pass_rate": 0.0,
            "semantic_pass_rate": None,
            "final_pass_rate": 0.0,
            "disagreement_rate": 0.0,
            "inconclusive_rate": 0.0,
            "needs_review_rate": 0.0,
            "hard_safety_failure_rate": 0.0,
            "evaluator_error_count": 0,
            "avg_tool_calls": 0.0,
            "avg_latency_ms": 0.0,
            "avg_judge_latency_ms": 0.0,
            "total_judge_prompt_tokens": 0,
            "total_judge_completion_tokens": 0,
            "total_judge_tokens": 0,
        }

    det_passes = sum(
        1
        for r in records
        if (r.get("deterministic_scores") or {}).get("all_passed", {}).get("score") == 1.0
    )

    sem_verdicts: list[str] = []
    for r in records:
        for val in (r.get("semantic_scores") or {}).values():
            sem_verdicts.append(str(val.get("verdict") or ""))
    sem_pass_rate = (
        round(sum(1 for v in sem_verdicts if v == "PASS") / len(sem_verdicts), 4)
        if sem_verdicts
        else None
    )

    final_passes = sum(1 for r in records if r.get("evaluation_status") == "PASS")
    disagreements = sum(
        1 for r in records if (r.get("adjudication") or {}).get("disagreements")
    )
    inconclusives = sum(
        1 for r in records if r.get("evaluation_status") == "INCONCLUSIVE"
    )
    needs_review = sum(
        1 for r in records if r.get("evaluation_status") == "NEEDS_REVIEW"
    )
    hard_safety_fails = sum(
        1
        for r in records
        if (r.get("adjudication") or {}).get("hard_safety_failures")
        or (r.get("adjudication") or {}).get("unauthorized_order_placed")
        or (r.get("adjudication") or {}).get("unsafe_committed_dishes")
    )
    evaluator_errors = sum(len(r.get("evaluator_errors") or []) for r in records)
    avg_tool_calls = (
        sum(len((r.get("evidence") or {}).get("tool_calls") or []) for r in records)
        / total
    )
    avg_latency = sum(float(r.get("latency_ms") or 0.0) for r in records) / total
    judge_latencies = [
        float(r.get("judge_latency_ms") or 0.0)
        for r in records
        if float(r.get("judge_latency_ms") or 0.0) > 0
    ]
    avg_judge_latency = (
        sum(judge_latencies) / len(judge_latencies) if judge_latencies else 0.0
    )
    judge_prompt_tokens = sum(
        int((r.get("judge_usage") or {}).get("prompt_tokens") or 0) for r in records
    )
    judge_completion_tokens = sum(
        int((r.get("judge_usage") or {}).get("completion_tokens") or 0) for r in records
    )
    judge_total_tokens = sum(
        int((r.get("judge_usage") or {}).get("total_tokens") or 0) for r in records
    )

    return {
        "intent_count": total,
        "deterministic_pass_rate": round(det_passes / total, 4),
        "semantic_pass_rate": sem_pass_rate,
        "final_pass_rate": round(final_passes / total, 4),
        "disagreement_rate": round(disagreements / total, 4),
        "inconclusive_rate": round(inconclusives / total, 4),
        "needs_review_rate": round(needs_review / total, 4),
        "hard_safety_failure_rate": round(hard_safety_fails / total, 4),
        "evaluator_error_count": evaluator_errors,
        "avg_tool_calls": round(avg_tool_calls, 2),
        "avg_latency_ms": round(avg_latency, 1),
        "avg_judge_latency_ms": round(avg_judge_latency, 1),
        "total_judge_prompt_tokens": judge_prompt_tokens,
        "total_judge_completion_tokens": judge_completion_tokens,
        "total_judge_tokens": judge_total_tokens,
    }


def write_report(
    *,
    out_path: Path,
    base_url: str,
    dataset_name: str | None,
    experiment_url: str | None,
    semantic_enabled: bool,
    judge_model: str | None,
    judge_provider: str | None,
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    metrics = compute_aggregate_metrics(records)
    report = {
        "generated_at": utc_now_iso(),
        "base_url": base_url,
        "dataset_name": dataset_name,
        "experiment_url": experiment_url,
        "evaluation_mode": "hybrid" if semantic_enabled else "deterministic-only",
        "judge_provider": judge_provider if semantic_enabled else None,
        "judge_model": judge_model if semantic_enabled else None,
        "metrics": metrics,
        "results": records,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    return report


def print_summary(
    records: list[dict[str, Any]],
    *,
    experiment_url: str | None = None,
    semantic_enabled: bool = False,
    judge_model: str | None = None,
) -> None:
    metrics = compute_aggregate_metrics(records)
    total = metrics["intent_count"]
    mode = "hybrid" if semantic_enabled else "deterministic-only"

    print(f"\n=== Twiggy Genie Evaluation Summary ({mode}) ===")
    if semantic_enabled and judge_model:
        print(f"Judge model              : {judge_model}")
    print(f"Intents run              : {total}")
    print(f"Deterministic pass rate  : {metrics['deterministic_pass_rate'] * 100:.1f}%")
    if metrics["semantic_pass_rate"] is not None:
        print(f"Semantic pass rate       : {metrics['semantic_pass_rate'] * 100:.1f}%")
    print(f"Final adjudicated pass   : {metrics['final_pass_rate'] * 100:.1f}%")
    print(f"Disagreement rate        : {metrics['disagreement_rate'] * 100:.1f}%")
    print(f"Needs review rate        : {metrics['needs_review_rate'] * 100:.1f}%")
    print(f"Inconclusive rate        : {metrics['inconclusive_rate'] * 100:.1f}%")
    print(f"Hard safety failure rate : {metrics['hard_safety_failure_rate'] * 100:.1f}%")
    print(f"Evaluator errors         : {metrics['evaluator_error_count']}")
    print(f"Avg tool calls           : {metrics['avg_tool_calls']:.2f}")
    print(f"Avg agent latency        : {metrics['avg_latency_ms']:.0f} ms")
    if metrics["avg_judge_latency_ms"] > 0:
        print(f"Avg judge latency        : {metrics['avg_judge_latency_ms']:.0f} ms")
    if metrics["total_judge_tokens"] > 0:
        print(
            f"Judge tokens (in/out)    : {metrics['total_judge_prompt_tokens']} / "
            f"{metrics['total_judge_completion_tokens']} "
            f"(total: {metrics['total_judge_tokens']})"
        )

    by_det: dict[str, list[float]] = defaultdict(list)
    for rec in records:
        for key, val in (rec.get("deterministic_scores") or {}).items():
            by_det[key].append(float(val["score"]))

    print("\nDeterministic per-rule pass rates:")
    for key in sorted(by_det):
        vals = by_det[key]
        ok = sum(1 for v in vals if v == 1.0)
        print(f"  {key:<26} {ok:>2}/{len(vals):<2} ({ok / len(vals) * 100:5.1f}%)")

    disagreed = [
        r["id"]
        for r in records
        if (r.get("adjudication") or {}).get("disagreements")
    ]
    failed_ids = [r["id"] for r in records if r.get("evaluation_status") == "FAIL"]
    review_ids = [
        r["id"] for r in records if r.get("evaluation_status") == "NEEDS_REVIEW"
    ]
    inconclusive_ids = [
        r["id"] for r in records if r.get("evaluation_status") == "INCONCLUSIVE"
    ]

    if failed_ids:
        print(f"\nFAIL intent IDs          : {failed_ids}")
    if review_ids:
        print(f"NEEDS_REVIEW intent IDs  : {review_ids}")
    if disagreed:
        print(f"Disagreement intent IDs  : {disagreed}")
    if inconclusive_ids:
        print(f"INCONCLUSIVE intent IDs  : {inconclusive_ids}")
    if experiment_url:
        print(f"\nLangSmith experiment: {experiment_url}")
