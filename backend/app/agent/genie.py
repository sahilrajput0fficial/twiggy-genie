"""LangChain Genie agent orchestration (checkpointer, HITL, sync & SSE streaming).

Provider selection/circuit breakers live in `llm_factory.py`.
Tool-call tracing, output parsing, and token/cost telemetry live in `tracing.py`.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastmcp.client.transports import StreamableHttpTransport
from langchain.agents import create_agent
from langchain.agents.middleware import (
    HumanInTheLoopMiddleware,
    ModelCallLimitMiddleware,
    PIIMiddleware,
    ToolCallLimitMiddleware,
    SummarizationMiddleware
)
from langchain.agents.middleware.human_in_the_loop import InterruptOnConfig
from langchain.agents.structured_output import ToolStrategy
from langchain.mcp import MCPAdapter
from langchain.messages import AIMessage, AIMessageChunk, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent.llm_factory import (
    build_provider_llm,
    get_summary_model,
    other_provider,
    provider_configured,
    record_llm_failure,
    record_llm_success,
    select_llm_with_circuit_breaker,
)
from app.agent.prompts import build_system_prompt , TWIGGY_SUMMARY_PROMPT
from app.agent.schemas import (
    AgentOutput,
    ChatMessage,
    GenieResponse,
    PendingAction,
    ToolCallTrace,
)
from app.agent.tracing import (
    collect_trace,
    extract_confirmation_id,
    extract_pending_action,
    record_token_metrics,
    resolve_recommended_dishes,
    to_response,
)
from app.core.config import settings
from app.core.db import to_psycopg_url
from app.core.metrics import LLM_TTFT_SECONDS
from app.core.tables import User
from app.core.utils import uid
from app.services import memory

logger = logging.getLogger("twiggy.genie")

# Backward-compatible alias for unit tests importing _collect_trace from genie.
_collect_trace = collect_trace

MAX_MODEL_CALLS_PER_RUN = 10
MAX_TOOL_CALLS_PER_RUN = 12
_DISH_ID_RE = re.compile(r"\bD\d{3,}\b")
_checkpointer: Any = InMemorySaver()


@asynccontextmanager
async def checkpointer_lifespan():
    """InMemorySaver in dev, AsyncPostgresSaver in prod."""
    global _checkpointer
    if settings.environment != "prod":
        _checkpointer = InMemorySaver()
        yield _checkpointer
        return

    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    async with AsyncPostgresSaver.from_conn_string(
        to_psycopg_url(settings.database_url)
    ) as saver:
        await saver.setup()
        _checkpointer = saver
        yield _checkpointer


@asynccontextmanager
async def _open_agent(
    user: User,
    token: str,
    pending_cid: str | None = None,
    *,
    structured: bool = True,
    provider_override: str | None = None,
    memory_query: str | None = None,
):
    if provider_override is not None:
        model, active_provider = build_provider_llm(provider_override), provider_override
    else:
        model, active_provider = select_llm_with_circuit_breaker()

    transport = StreamableHttpTransport(
        url=settings.mcp_server_url,
        headers={"Authorization": f"Bearer {token}"},
    )
    async with MCPAdapter(transport) as adapter:
        memory_context = await memory.build_memory_context(user.id, query=memory_query)
        agent_kwargs: dict[str, Any] = {
            "model": model,
            "tools": await adapter.list_tools(),
            "system_prompt": build_system_prompt(
                user=user,
                pending_confirmation_id=pending_cid,
                memory_context=memory_context,
            ),
            "middleware": [
                PIIMiddleware("email", strategy="redact", apply_to_input=True),
                PIIMiddleware("credit_card", strategy="redact", apply_to_input=True),
                PIIMiddleware(
                    "phone_number",
                    detector=r"(?:\+91[\s-]?)?[6-9]\d{9}\b",
                    strategy="redact",
                    apply_to_input=True,
                ),
                ModelCallLimitMiddleware(
                    run_limit=MAX_MODEL_CALLS_PER_RUN,
                    exit_behavior="end",
                ),
                ToolCallLimitMiddleware(
                    run_limit=MAX_TOOL_CALLS_PER_RUN,
                    exit_behavior="continue",
                ),
                HumanInTheLoopMiddleware(
                    interrupt_on={
                        "place_order": InterruptOnConfig(
                            allowed_decisions=["approve", "reject"]
                        )
                    }
                ),
                SummarizationMiddleware(
                    model=get_summary_model(provider="groq" , fallback_model=model),
                    trigger=[("tokens", 4000), ("messages", 20)],
                    keep=("messages", 8),
                    trim_tokens_to_summarize=4000,
                    summary_prompt=TWIGGY_SUMMARY_PROMPT,
                ),
            ],
            "checkpointer": _checkpointer,
            "store": memory.get_store(),
        }
        if structured:
            agent_kwargs["response_format"] = ToolStrategy(AgentOutput)
        yield create_agent(**agent_kwargs), active_provider


def _config(user: User, thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": f"{user.id}:{thread_id}"}}


def _chunk_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            elif isinstance(item, str):
                parts.append(item)
        return "".join(parts)
    return ""


async def _invoke_with_fallback(
    user: User,
    user_token: str,
    pending_cid: str | None,
    build_payload,
    config: dict[str, Any],
    *,
    memory_query: str | None = None,
) -> tuple[dict[str, Any], str]:
    """Run agent.ainvoke with circuit-breaker tracking and one fallback attempt."""
    tried: set[str] = set()
    last_exc: Exception | None = None

    for attempt in range(2):
        provider_override = None
        if attempt > 0:
            _, provider_override = select_llm_with_circuit_breaker(exclude=tried)

        async with _open_agent(
            user,
            user_token,
            pending_cid,
            provider_override=provider_override,
            memory_query=memory_query,
        ) as (agent, active_provider):
            tried.add(active_provider)
            try:
                payload = await build_payload(agent)
                result = await agent.ainvoke(payload, config=config)
                record_llm_success(active_provider)
                return result, active_provider
            except Exception as exc:
                record_llm_failure(active_provider)
                last_exc = exc
                fallback = other_provider(active_provider)
                if attempt == 0 and fallback not in tried and provider_configured(fallback):
                    logger.warning(
                        "LLM call failed on provider=%s; retrying on fallback=%s.",
                        active_provider,
                        fallback,
                        exc_info=True,
                    )
                    continue
                raise

    raise last_exc  # pragma: no cover


async def run_genie(
    user: User,
    user_token: str,
    message: str,
    history: list[ChatMessage] | None = None,
    thread_id: str | None = None,
    pending_confirmation_id: str | None = None,
) -> GenieResponse:
    tid = thread_id or uid()
    config = _config(user, tid)

    async def _build_payload(agent: Any) -> dict[str, Any]:
        state = await agent.aget_state(config)
        past = [] if state.values.get("messages") else (history or [])
        messages = [{"role": m.role, "content": m.content} for m in past]
        messages.append({"role": "user", "content": message})
        return {"messages": messages}

    result, provider = await _invoke_with_fallback(
        user,
        user_token,
        pending_confirmation_id,
        _build_payload,
        config,
        memory_query=message,
    )
    return to_response(tid, result, pending_confirmation_id, user=user, provider=provider)


async def resume_genie(
    user: User,
    user_token: str,
    thread_id: str,
    decision: str,
    message: str | None = None,
) -> GenieResponse:
    """Resume a thread paused for human approval."""
    choice: dict[str, Any] = {"type": decision}
    if decision == "reject" and message:
        choice["message"] = message
    config = _config(user, thread_id)

    async def _build_payload(_agent: Any) -> Command:
        return Command(resume={"decisions": [choice]})

    result, provider = await _invoke_with_fallback(
        user, user_token, None, _build_payload, config
    )
    return to_response(thread_id, result, None, user=user, provider=provider)


async def _stream_agent(
    agent: Any,
    payload: Any,
    *,
    thread_id: str,
    user: User,
    incoming_cid: str | None,
    provider: str,
) -> AsyncIterator[dict[str, Any]]:
    config = _config(user, thread_id)
    yield {"event": "meta", "data": {"thread_id": thread_id}}

    stream_start = time.perf_counter()
    ttft_recorded = False
    full_reply_parts: list[str] = []
    last_ai_text_val = ""
    args_by_id: dict[str, dict[str, Any]] = {}
    trace: list[ToolCallTrace] = []
    pending_cid = incoming_cid
    previewed = False
    interrupted_action: PendingAction | None = None

    async for mode, chunk in agent.astream(
        payload,
        config=config,
        stream_mode=["messages", "updates"],
    ):
        if mode == "messages":
            msg = chunk[0] if isinstance(chunk, tuple) else chunk
            if isinstance(msg, AIMessageChunk):
                for tc in getattr(msg, "tool_calls", None) or []:
                    if isinstance(tc, dict) and tc.get("id"):
                        args_by_id[tc["id"]] = tc.get("args") or {}
                delta = _chunk_text(msg.content)
                if delta:
                    if not ttft_recorded:
                        ttft_recorded = True
                        LLM_TTFT_SECONDS.labels(provider).observe(
                            time.perf_counter() - stream_start
                        )
                    full_reply_parts.append(delta)
                    yield {"event": "token", "data": {"delta": delta}}
        elif mode == "updates" and isinstance(chunk, dict):
            if "__interrupt__" in chunk:
                interrupted_action = extract_pending_action(chunk)
                if interrupted_action is not None:
                    cid = interrupted_action.args.get("confirmation_id") or pending_cid
                    if isinstance(cid, str):
                        pending_cid = cid
                    yield {
                        "event": "interrupt",
                        "data": {
                            "thread_id": thread_id,
                            "pending_action": interrupted_action.model_dump(),
                            "pending_confirmation_id": pending_cid,
                            "needs_confirmation": True,
                        },
                    }
                continue

            for update in chunk.values():
                if not isinstance(update, dict):
                    continue
                for msg in update.get("messages") or []:
                    for tc in getattr(msg, "tool_calls", None) or []:
                        if isinstance(tc, dict) and tc.get("id"):
                            args_by_id[tc["id"]] = tc.get("args") or {}
                    if isinstance(msg, AIMessage):
                        record_token_metrics(provider, msg)
                        text = _chunk_text(msg.content).strip()
                        if text:
                            last_ai_text_val = text
                    if not isinstance(msg, ToolMessage):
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
                                previewed = True
                        elif name == "place_order":
                            pending_cid = None
                    tc_args = args_by_id.get(msg.tool_call_id, {})
                    is_blocked = msg.status == "error"
                    logger.info(
                        "genie tool_call thread=%s name=%s blocked=%s args=%s",
                        thread_id,
                        name,
                        is_blocked,
                        json.dumps(tc_args, default=str)[:200],
                    )
                    tc_trace = ToolCallTrace(
                        name=name,
                        args=tc_args,
                        result_preview=preview[:400],
                        blocked=is_blocked,
                    )
                    trace.append(tc_trace)
                    yield {"event": "tool_call", "data": tc_trace.model_dump()}

    if interrupted_action is not None:
        return

    full_reply = "".join(full_reply_parts).strip() or last_ai_text_val
    if not full_reply:
        order_call = next((tc for tc in reversed(trace) if tc.name == "place_order"), None)
        if order_call is not None:
            full_reply = (
                "Order could not be placed. Please check the details and try again."
                if order_call.blocked
                else "Your order has been placed! You can track it in your Orders page."
            )
    dish_ids = list(dict.fromkeys(_DISH_ID_RE.findall(full_reply)))
    response = GenieResponse(
        thread_id=thread_id,
        reply=full_reply,
        needs_confirmation=previewed,
        pending_confirmation_id=pending_cid,
        recommended_dish_ids=dish_ids,
        recommended_dishes=resolve_recommended_dishes(dish_ids, user),
        tool_calls=trace,
    )
    yield {"event": "done", "data": response.model_dump()}


async def stream_genie(
    user: User,
    user_token: str,
    message: str,
    history: list[ChatMessage] | None = None,
    thread_id: str | None = None,
    pending_confirmation_id: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    tid = thread_id or uid()
    config = _config(user, tid)
    async with _open_agent(
        user,
        user_token,
        pending_confirmation_id,
        structured=False,
        memory_query=message,
    ) as (agent, active_provider):
        try:
            state = await agent.aget_state(config)
            past = [] if state.values.get("messages") else (history or [])
            messages = [{"role": m.role, "content": m.content} for m in past]
            messages.append({"role": "user", "content": message})
            async for evt in _stream_agent(
                agent,
                {"messages": messages},
                thread_id=tid,
                user=user,
                incoming_cid=pending_confirmation_id,
                provider=active_provider,
            ):
                yield evt
            record_llm_success(active_provider)
        except Exception:
            record_llm_failure(active_provider)
            raise


async def stream_resume_genie(
    user: User,
    user_token: str,
    thread_id: str,
    decision: str,
    message: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    choice: dict[str, Any] = {"type": decision}
    if decision == "reject" and message:
        choice["message"] = message
    async with _open_agent(user, user_token, structured=False) as (agent, active_provider):
        try:
            async for evt in _stream_agent(
                agent,
                Command(resume={"decisions": [choice]}),
                thread_id=thread_id,
                user=user,
                incoming_cid=None,
                provider=active_provider,
            ):
                yield evt
            record_llm_success(active_provider)
        except Exception:
            record_llm_failure(active_provider)
            raise
