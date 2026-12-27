"""LangChain Genie agent connected to the Twiggy MCP server via MCPAdapter."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator
from typing import Any

from fastmcp.client.transports import StreamableHttpTransport
from langchain.agents import create_agent
from langchain.agents.middleware import (
    HumanInTheLoopMiddleware,
    ModelCallLimitMiddleware,
    PIIMiddleware,
    SummarizationMiddleware,
    ToolCallLimitMiddleware,
)
from langchain.agents.middleware.human_in_the_loop import InterruptOnConfig
from langchain.agents.structured_output import ToolStrategy
from langchain.mcp import MCPAdapter
from langchain.messages import AIMessageChunk, ToolMessage
from langchain_groq import ChatGroq
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent.prompts import build_system_prompt
from app.agent.schemas import (
    AgentOutput,
    ChatMessage,
    GenieResponse,
    PendingAction,
    RecommendedDish,
    ToolCallTrace,
)
from app.core.config import settings
from app.core.db import engine, to_psycopg_url
from app.core.tables import Dish, Restaurant, User
from app.core.utils import uid
from app.services import memory
from app.services.guardrails import check_dish_allowed
from sqlmodel import Session, select
from contextlib import asynccontextmanager
logger = logging.getLogger("twiggy.genie")

MAX_MODEL_CALLS_PER_RUN = 10
MAX_TOOL_CALLS_PER_RUN = 12
_checkpointer: Any = InMemorySaver()

_HITL_CONFIG: dict[str, bool | InterruptOnConfig] = {
    "place_order": InterruptOnConfig(allowed_decisions=["approve", "reject"]),
}


@asynccontextmanager
async def checkpointer_lifespan():
    """InMemorySaver in dev, AsyncPostgresSaver in prod."""
    global _checkpointer
    if settings.environment != "prod":
        _checkpointer = InMemorySaver()
        yield _checkpointer
        return

    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    async with AsyncPostgresSaver.from_conn_string(to_psycopg_url(settings.database_url)) as saver:
        await saver.setup()
        _checkpointer = saver
        yield _checkpointer

def _build_llm():
    provider = settings.llm_provider.strip().lower()
    if provider == "openrouter":
        if not settings.openrouter_api_key:
            raise RuntimeError("Missing OPENROUTER_API_KEY for LLM_PROVIDER=openrouter")
        try:
            from langchain_openai import ChatOpenAI
        except ImportError as exc:
            raise RuntimeError(
                "langchain-openai is not installed. Run: uv pip install langchain-openai"
            ) from exc
        return ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
            temperature=0,
        )

    if not settings.groq_api_key:
        raise RuntimeError("Missing GROQ_API_KEY for LLM_PROVIDER=groq")
    return ChatGroq(
        model=settings.llm_model,
        api_key=settings.groq_api_key,
        temperature=0,
    )


@asynccontextmanager
async def _open_agent(user, token, pending_cid=None, *, structured: bool = True):
    model = _build_llm()
    transport = StreamableHttpTransport(
        url=settings.mcp_server_url, 
        headers={"Authorization": f"Bearer {token}"}, 
    )
    async with MCPAdapter(transport) as adapter:
        memory_context = await memory.build_memory_context(user.id)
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
            ],
            "checkpointer": _checkpointer,
            "store": memory.get_store(),
        }
        if structured:
            agent_kwargs["response_format"] = ToolStrategy(AgentOutput)
        agent = create_agent(**agent_kwargs)
        yield agent


def _config(user: User, thread_id: str) -> dict[str, Any]:
    return {
        "configurable": {"thread_id": f"{user.id}:{thread_id}"},
    }

def _payload(msg: ToolMessage) -> Any:
    data = (msg.artifact or {}).get("structured_content")
    if data is not None:
        return data
    try:
        return json.loads(msg.text)
    except ValueError:
        return msg.text



def _confirmation_id(data: Any) -> str | None:
    if isinstance(data, dict) and isinstance(data.get("result"), dict):
        data = data["result"]
    cid = data.get("confirmation_id") if isinstance(data, dict) else None
    return cid if isinstance(cid, str) else None

from langchain.messages import AIMessage
def _collect_trace(
    messages: list[Any], pending_cid: str | None
) -> tuple[list[ToolCallTrace], str | None, bool]:
    start = max((i for i, m in enumerate(messages) if m.type == "human"), default=0)
    turn = messages[start:]
    args = {tc["id"]: tc["args"] for m in turn if isinstance(m, AIMessage) for tc in m.tool_calls}

    trace: list[ToolCallTrace] = []
    previewed = False
    for msg in turn:
        if not isinstance(msg, ToolMessage) or msg.name == "AgentOutput":
            continue
        data = _payload(msg)
        failed = msg.status == "error"
        cid = _confirmation_id(data)
        if not failed and msg.name == "preview_order" and cid:
            pending_cid, previewed = cid, True
        elif not failed and msg.name == "place_order":
            pending_cid = None
        preview = data if isinstance(data, str) else json.dumps(data, default=str)
        trace.append(
            ToolCallTrace(
                name=msg.name or "unknown",
                args=args.get(msg.tool_call_id, {}),
                result_preview=preview[:400],
                blocked=failed,
            )
        )
    return trace, pending_cid, previewed


def _pending_action(result: dict[str, Any]) -> PendingAction | None:
    interrupts = result.get("__interrupt__")
    if not interrupts:
        return None
    request = (interrupts[0].value.get("action_requests") or [{}])[0]
    return PendingAction(
        tool_name=request.get("name", "place_order"),
        args=request.get("args") or {},
        description=request.get("description") or "Please approve or reject this action.",
    )








def _extract_confirmation_id(msg: ToolMessage) -> str | None:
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


def _collect_trace(
    messages: list[Any],
    incoming_cid: str | None,
) -> tuple[list[ToolCallTrace], str | None, bool]:
    args_by_id: dict[str, dict[str, Any]] = {}
    for msg in messages:
        for tc in getattr(msg, "tool_calls", None) or []:
            if isinstance(tc, dict) and tc.get("id"):
                args_by_id[tc["id"]] = tc.get("args") or {}

    trace: list[ToolCallTrace] = []
    pending_cid = incoming_cid
    previewed_this_turn = False

    for msg in messages:
        if not isinstance(msg, ToolMessage):
            continue
        name = msg.name or "unknown"
        if msg.artifact is not None and "structured_content" in msg.artifact:
            preview = json.dumps(msg.artifact["structured_content"], default=str)
        else:
            preview = msg.text

        if msg.status != "error":
            if name == "preview_order":
                if cid := _extract_confirmation_id(msg):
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


def _extract_pending_action(result: dict[str, Any]) -> PendingAction | None:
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


def _resolve_recommended_dishes(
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


def _last_ai_text(messages: list[Any]) -> str:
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


def _to_response(
    thread_id: str,
    result: dict[str, Any],
    incoming_cid: str | None,
    user: User | None = None,
) -> GenieResponse:
    trace, next_cid, previewed = _collect_trace(result.get("messages", []), incoming_cid)
    pending_action = _extract_pending_action(result)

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
        fallback_reply = _last_ai_text(result.get("messages", []))
        return GenieResponse(
            thread_id=thread_id,
            reply=fallback_reply,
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
        recommended_dishes=_resolve_recommended_dishes(
            structured.recommended_dish_ids, user
        ),
        tool_calls=trace,
    )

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
    async with _open_agent(user, user_token, pending_confirmation_id) as agent:
        state = await agent.aget_state(config)
        past = [] if state.values.get("messages") else (history or [])
        messages = [{"role": m.role, "content": m.content} for m in past]
        messages.append({"role": "user", "content": message})
        result = await agent.ainvoke({"messages": messages}, config=config)
    return _to_response(tid, result, pending_confirmation_id, user=user)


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
    async with _open_agent(user, user_token) as agent:
        result = await agent.ainvoke(
            Command(resume={"decisions": [choice]}), config=_config(user, thread_id)
        )
    return _to_response(thread_id, result, None, user=user)


_DISH_ID_RE = re.compile(r"\bD\d{3,}\b")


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


async def _stream_agent(
    agent: Any,
    payload: Any,
    *,
    thread_id: str,
    user: User,
    incoming_cid: str | None,
) -> AsyncIterator[dict[str, Any]]:
    config = _config(user, thread_id)
    yield {"event": "meta", "data": {"thread_id": thread_id}}

    full_reply_parts: list[str] = []
    last_ai_text = ""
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
                    full_reply_parts.append(delta)
                    yield {"event": "token", "data": {"delta": delta}}
        elif mode == "updates" and isinstance(chunk, dict):
            if "__interrupt__" in chunk:
                interrupted_action = _extract_pending_action(chunk)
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
                        text = _chunk_text(msg.content).strip()
                        if text:
                            last_ai_text = text
                    if not isinstance(msg, ToolMessage):
                        continue
                    name = msg.name or "unknown"
                    if msg.artifact is not None and "structured_content" in msg.artifact:
                        preview = json.dumps(msg.artifact["structured_content"], default=str)
                    else:
                        preview = msg.text
                    if msg.status != "error":
                        if name == "preview_order":
                            if cid := _extract_confirmation_id(msg):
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

    full_reply = "".join(full_reply_parts).strip() or last_ai_text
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
        recommended_dishes=_resolve_recommended_dishes(dish_ids, user),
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
    async with _open_agent(user, user_token, pending_confirmation_id, structured=False) as agent:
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
        ):
            yield evt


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
    async with _open_agent(user, user_token, structured=False) as agent:
        async for evt in _stream_agent(
            agent,
            Command(resume={"decisions": [choice]}),
            thread_id=thread_id,
            user=user,
            incoming_cid=None,
        ):
            yield evt