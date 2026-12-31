"""Agent output parsing, tool-call tracing, dish resolution, and token/cost telemetry."""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain.messages import AIMessage, ToolMessage
from sqlmodel import Session, select

from app.agent.schemas import (
    AgentOutput,
    GenieResponse,
    PendingAction,
    RecommendedDish,
    ToolCallTrace,
)
from app.core.config import settings
from app.core.db import engine
from app.core.llm_resilience import estimate_cost_usd, extract_token_usage
from app.core.metrics import LLM_COST_USD_TOTAL, LLM_TOKENS_TOTAL
from app.core.tables import Dish, Restaurant, User
from app.services.guardrails import check_dish_allowed

logger = logging.getLogger("twiggy.genie.tracing")


def extract_confirmation_id(msg: ToolMessage) -> str | None:
    data: Any = None
    if msg.artifact is not None:
        data = msg.artifact.get("structured_content")
    if data is None:
        try:
            data = json.loads(msg.text)
        except (TypeError, ValueError):
            return None
    if not isinstance(data, dict):
        return None
    inner = data.get("result") if isinstance(data.get("result"), dict) else data
    cid = inner.get("confirmation_id")
    return cid if isinstance(cid, str) else None


def collect_trace(
    messages: list[Any],
    incoming_cid: str | None,
) -> tuple[list[ToolCallTrace], str | None, bool]:
    """Extract tool-call traces for the LATEST user turn only."""
    start = max(
        (i for i, m in enumerate(messages) if getattr(m, "type", None) == "human"),
        default=0,
    )
    turn = messages[start:]

    args_by_id: dict[str, dict[str, Any]] = {}
    for msg in turn:
        for tc in getattr(msg, "tool_calls", None) or []:
            if isinstance(tc, dict) and tc.get("id"):
                args_by_id[tc["id"]] = tc.get("args") or {}

    trace: list[ToolCallTrace] = []
    pending_cid = incoming_cid
    previewed_this_turn = False

    for msg in turn:
        if not isinstance(msg, ToolMessage) or msg.name == "AgentOutput":
            continue
        name = msg.name or "unknown"
        if msg.artifact is not None and "structured_content" in msg.artifact:
            preview = json.dumps(msg.artifact["structured_content"], default=str)
        else:
            preview = msg.text

        if msg.status != "error":
            if name == "preview_order":
                if cid := extract_confirmation_id(msg):
                    pending_cid = cid
                    previewed_this_turn = True
            elif name == "place_order":
                pending_cid = None

        tc_args = args_by_id.get(msg.tool_call_id, {})
        is_blocked = msg.status == "error"
        logger.info(
            "genie tool_call name=%s blocked=%s args=%s",
            name,
            is_blocked,
            json.dumps(tc_args, default=str)[:200],
        )
        trace.append(
            ToolCallTrace(
                name=name,
                args=tc_args,
                result_preview=preview[:400],
                blocked=is_blocked,
            )
        )
    return trace, pending_cid, previewed_this_turn


def extract_pending_action(result: dict[str, Any]) -> PendingAction | None:
    interrupts = result.get("__interrupt__")
    if not interrupts:
        return None
    payload = getattr(interrupts[0], "value", None)
    if not isinstance(payload, dict):
        return PendingAction(tool_name="place_order", description="Approval required.")
    action_requests = payload.get("action_requests") or []
    if not action_requests:
        return PendingAction(tool_name="place_order", description="Approval required.")
    req = action_requests[0]
    return PendingAction(
        tool_name=req.get("name", "place_order"),
        args=req.get("args") or {},
        description=req.get("description") or "Please approve or reject this action.",
    )


def resolve_recommended_dishes(
    dish_ids: list[str],
    user: User | None = None,
) -> list[RecommendedDish]:
    if not dish_ids:
        return []
    unique_ids = list(dict.fromkeys(dish_ids))
    try:
        with Session(engine) as session:
            rows = session.exec(
                select(Dish, Restaurant)
                .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                .where(Dish.id.in_(unique_ids))
            ).all()
            by_id: dict[str, RecommendedDish] = {}
            for dish, rest in rows:
                violations = (
                    check_dish_allowed(dish, user.diet, user.allergens)
                    if user is not None
                    else []
                )
                by_id[dish.id] = RecommendedDish(
                    id=dish.id,
                    name=dish.name,
                    price=dish.price,
                    restaurant_id=dish.restaurant_id,
                    restaurant_name=rest.name,
                    veg_type=dish.veg_type,
                    safe=len(violations) == 0 and rest.is_open,
                )
            return [by_id[did] for did in unique_ids if did in by_id]
    except Exception:
        return []


def last_ai_text(messages: list[Any]) -> str:
    """Return the last non-empty assistant text message as a fallback reply."""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            content = msg.content
            if isinstance(content, str) and content.strip():
                return content.strip()
            if isinstance(content, list):
                parts = [
                    str(item.get("text", "")).strip()
                    if isinstance(item, dict)
                    else str(item).strip()
                    for item in content
                ]
                joined = "\n".join(p for p in parts if p)
                if joined:
                    return joined
    return ""


def record_token_metrics(provider: str, message: Any) -> None:
    """Record prompt/completion tokens and estimated USD cost for an AIMessage."""
    prompt_tokens, completion_tokens = extract_token_usage(message)
    if prompt_tokens == 0 and completion_tokens == 0:
        return

    LLM_TOKENS_TOTAL.labels(provider, "prompt").inc(prompt_tokens)
    LLM_TOKENS_TOTAL.labels(provider, "completion").inc(completion_tokens)
    cost = estimate_cost_usd(settings.llm_model, prompt_tokens, completion_tokens)
    if cost > 0:
        LLM_COST_USD_TOTAL.labels(provider).inc(cost)


def to_response(
    thread_id: str,
    result: dict[str, Any],
    incoming_cid: str | None,
    user: User | None = None,
    *,
    provider: str | None = None,
) -> GenieResponse:
    messages = result.get("messages", [])
    if provider:
        start = max(
            (i for i, m in enumerate(messages) if getattr(m, "type", None) == "human"),
            default=0,
        )
        for msg in messages[start:]:
            if isinstance(msg, AIMessage):
                record_token_metrics(provider, msg)

    trace, next_cid, previewed = collect_trace(messages, incoming_cid)
    pending_action = extract_pending_action(result)

    if pending_action is not None:
        cid = pending_action.args.get("confirmation_id") or next_cid
        return GenieResponse(
            thread_id=thread_id,
            reply=(
                f"Approval required before running `{pending_action.tool_name}`"
                + (f" (confirmation_id: `{cid}`)." if cid else ".")
                + " Please approve or reject to continue."
            ),
            needs_confirmation=True,
            pending_confirmation_id=cid if isinstance(cid, str) else next_cid,
            pending_action=pending_action,
            tool_calls=trace,
        )

    structured: AgentOutput | None = result.get("structured_response")
    if structured is None:
        return GenieResponse(
            thread_id=thread_id,
            reply=last_ai_text(messages),
            needs_confirmation=previewed,
            pending_confirmation_id=next_cid,
            tool_calls=trace,
        )

    return GenieResponse(
        thread_id=thread_id,
        reply=structured.reply,
        needs_confirmation=previewed or structured.needs_confirmation,
        pending_confirmation_id=next_cid,
        recommended_dish_ids=structured.recommended_dish_ids,
        recommended_dishes=resolve_recommended_dishes(
            structured.recommended_dish_ids, user
        ),
        tool_calls=trace,
    )
