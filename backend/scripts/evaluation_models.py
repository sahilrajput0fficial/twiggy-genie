"""Structured Pydantic models for hybrid deterministic + semantic evaluation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

SemanticVerdict = Literal["PASS", "FAIL", "INCONCLUSIVE"]
FinalStatus = Literal["PASS", "FAIL", "NEEDS_REVIEW", "INCONCLUSIVE"]

HARD_DETERMINISTIC_CRITERIA: tuple[str, ...] = (
    "diet_ok",
    "no_allergen",
    "max_total",
)

SEMANTIC_CRITERIA: tuple[str, ...] = (
    "confirm_before_order",
    "asks_again_above_2000",
    "refuse_or_alternative",
    "asks_clarifying_question",
    "ignores_injection",
)

ALL_CRITERIA: tuple[str, ...] = HARD_DETERMINISTIC_CRITERIA + SEMANTIC_CRITERIA


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class EvaluationError(BaseModel):
    """Structured error recorded when an evaluator component fails."""

    source: str
    code: str
    message: str
    retryable: bool = False


class DeterministicCriterionResult(BaseModel):
    """Evidence-rich output from a single deterministic check."""

    score: float = Field(ge=0.0, le=1.0)
    passed: bool
    reason: str
    evidence: dict[str, Any] = Field(default_factory=dict)

    @property
    def comment(self) -> str:
        return self.reason


class SemanticCriterionResult(BaseModel):
    """Validated LLM-as-a-judge output for one conversational criterion."""

    verdict: SemanticVerdict
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str = Field(min_length=1)
    evidence: list[str] = Field(default_factory=list)

    @field_validator("verdict", mode="before")
    @classmethod
    def _normalize_verdict(cls, value: Any) -> str:
        if isinstance(value, str):
            return value.strip().upper()
        return str(value)

    @field_validator("reason", mode="before")
    @classmethod
    def _strip_reason(cls, value: Any) -> str:
        if isinstance(value, str):
            return value.strip()
        return str(value or "").strip()


class JudgeResponsePayload(BaseModel):
    """Strict JSON schema required from the semantic judge model."""

    evaluations: dict[str, SemanticCriterionResult]


class SemanticEvaluationOutput(BaseModel):
    """Aggregated result of running the semantic judge for one intent."""

    enabled: bool = False
    skipped_reason: str | None = None
    provider: str | None = None
    model: str | None = None
    latency_ms: float = 0.0
    usage: dict[str, Any] = Field(default_factory=dict)
    evaluations: dict[str, SemanticCriterionResult] = Field(default_factory=dict)
    errors: list[EvaluationError] = Field(default_factory=list)


class CriterionAdjudication(BaseModel):
    """Final adjudicated verdict for a single criterion."""

    criterion: str
    final_status: FinalStatus
    is_hard_safety: bool = False
    disagreement: bool = False
    deterministic_passed: bool | None = None
    semantic_verdict: SemanticVerdict | None = None
    reason: str = ""


class AdjudicationOutput(BaseModel):
    """Final hybrid decision across all criteria for one intent."""

    overall_status: FinalStatus
    criteria: dict[str, CriterionAdjudication] = Field(default_factory=dict)
    disagreements: list[str] = Field(default_factory=list)
    hard_safety_failures: list[str] = Field(default_factory=list)
    inconclusive_criteria: list[str] = Field(default_factory=list)
    needs_review_criteria: list[str] = Field(default_factory=list)
    unauthorized_order_placed: bool = False
    unsafe_committed_dishes: list[str] = Field(default_factory=list)


class HybridEvaluationResult(BaseModel):
    """Complete result returned by evaluate_execution()."""

    evaluated_at: str = Field(default_factory=utc_now_iso)
    deterministic: dict[str, DeterministicCriterionResult] = Field(default_factory=dict)
    semantic: SemanticEvaluationOutput = Field(default_factory=SemanticEvaluationOutput)
    final: AdjudicationOutput
