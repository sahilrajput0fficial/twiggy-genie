"""Chat endpoints exposing the Twiggy Genie agent with human-in-the-loop resume."""

from __future__ import annotations
from app.core.rate_limit import rate_limiter
import json
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import desc, func
from sqlmodel import Session, select

from app.agent.genie import (
    resume_genie,
    run_genie,
    stream_genie,
    stream_resume_genie,
)
from app.agent.schemas import (
    ChatHistoryMessage,
    ChatMessage,
    ChatRequest,
    ChatThreadDetailResponse,
    ChatThreadListResponse,
    ChatThreadSummary,
    GenieResponse,
    RecommendedDish,
    ResumeRequest,
    ToolCallTrace,
)
from app.core.db import engine
from app.core.security import decode_token
from app.core.tables import ChatMessageRecord, ChatThread, User
from app.core.utils import now, uid
from app.services.memory_extractor import extract_and_save_preferences

logger = logging.getLogger("twiggy.chat")
router = APIRouter(prefix="/chat", tags=["chat"])
bearer_scheme = HTTPBearer(auto_error=False)


def _require_token(
    credentials: HTTPAuthorizationCredentials | None,
) -> str:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
        )
    return credentials.credentials


def _load_user_and_thread(
    token: str,
    thread_id: str | None,
    *,
    create_if_missing: bool,
) -> tuple[User, str]:
    """Authenticate and resolve the chat thread in a short-lived DB session.

    Closes the DB connection immediately before any LLM or MCP await so long
    agent turns never pin connections or trigger QueuePool starvation.
    """
    try:
        user_id = decode_token(token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        ) from exc

    with Session(engine, expire_on_commit=False) as session:
        user = session.get(User, user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
            )

        if thread_id is None:
            if not create_if_missing:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Chat thread not found",
                )
            thread = ChatThread(id=uid(), user_id=user.id)
            session.add(thread)
            session.commit()
            resolved_thread_id = thread.id
        else:
            thread = session.get(ChatThread, thread_id)
            if thread is None or thread.user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Chat thread '{thread_id}' not found",
                )
            resolved_thread_id = thread.id

        # Detach a snapshot of the user so prompt building works after close.
        session.expunge(user)
        return user, resolved_thread_id


def _make_title(text: str, max_len: int = 58) -> str:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return "New conversation"
    if len(cleaned) <= max_len:
        return cleaned
    trimmed = cleaned[:max_len].rsplit(" ", 1)[0]
    return f"{trimmed or cleaned[:max_len]}…"


def _load_thread_history(thread_id: str, limit: int = 24) -> list[ChatMessage]:
    """Load persisted messages as fallback history when the checkpointer is empty."""
    with Session(engine) as session:
        rows = session.exec(
            select(ChatMessageRecord)
            .where(ChatMessageRecord.thread_id == thread_id)
            .order_by(desc(ChatMessageRecord.created_at))
            .limit(limit)
        ).all()
    rows.reverse()
    out: list[ChatMessage] = []
    for row in rows:
        if row.role in ("user", "assistant") and row.content:
            out.append(ChatMessage(role=row.role, content=row.content))  # type: ignore[arg-type]
    return out


def _record_user_message(thread_id: str, content: str) -> None:
    cleaned = content.strip()
    if not cleaned:
        return
    ts = now()
    with Session(engine) as session:
        thread = session.get(ChatThread, thread_id)
        if thread is None:
            return
        if not thread.title:
            thread.title = _make_title(cleaned)
        thread.updated_at = ts
        session.add(thread)
        session.add(
            ChatMessageRecord(
                id=uid(),
                thread_id=thread_id,
                role="user",
                content=cleaned,
                created_at=ts,
            )
        )
        session.commit()


def _record_assistant_message(
    thread_id: str,
    content: str,
    *,
    tool_calls: list[dict] | None = None,
    recommended_dish_ids: list[str] | None = None,
    recommended_dishes: list[dict] | None = None,
) -> None:
    cleaned = content.strip()
    if not cleaned:
        return
    ts = now()
    with Session(engine) as session:
        thread = session.get(ChatThread, thread_id)
        if thread is None:
            return
        thread.updated_at = ts
        session.add(thread)
        session.add(
            ChatMessageRecord(
                id=uid(),
                thread_id=thread_id,
                role="assistant",
                content=cleaned,
                tool_calls=tool_calls or [],
                recommended_dish_ids=recommended_dish_ids or [],
                recommended_dishes=recommended_dishes or [],
                created_at=ts,
            )
        )
        session.commit()


def _require_user(token: str) -> User:
    try:
        user_id = decode_token(token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        ) from exc

    with Session(engine, expire_on_commit=False) as session:
        user = session.get(User, user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
            )
        session.expunge(user)
        return user


def _build_thread_summary(session: Session, thread: ChatThread) -> ChatThreadSummary:
    count = session.exec(
        select(func.count(ChatMessageRecord.id)).where(
            ChatMessageRecord.thread_id == thread.id
        )
    ).one()
    last_msg = session.exec(
        select(ChatMessageRecord)
        .where(ChatMessageRecord.thread_id == thread.id)
        .order_by(desc(ChatMessageRecord.created_at))
        .limit(1)
    ).first()
    preview = ""
    if last_msg and last_msg.content:
        preview = " ".join(last_msg.content.strip().split())
        if len(preview) > 96:
            preview = preview[:95].rstrip() + "…"
    return ChatThreadSummary(
        id=thread.id,
        title=thread.title or (preview[:52] if preview else "New conversation"),
        last_message_preview=preview,
        message_count=int(count or 0),
        created_at=thread.created_at,
        updated_at=thread.updated_at or thread.created_at,
    )


@router.get("/threads", response_model=ChatThreadListResponse)
def list_threads(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> ChatThreadListResponse:
    token = _require_token(credentials)
    user = _require_user(token)

    with Session(engine) as session:
        threads = session.exec(
            select(ChatThread)
            .where(ChatThread.user_id == user.id)
            .order_by(desc(ChatThread.updated_at), desc(ChatThread.created_at))
            .limit(50)
        ).all()
        summaries = [_build_thread_summary(session, t) for t in threads]
        # Hide completely empty abandoned threads unless they were just created with messages
        summaries = [s for s in summaries if s.message_count > 0]
    return ChatThreadListResponse(threads=summaries)


@router.get("/threads/{thread_id}", response_model=ChatThreadDetailResponse)
def get_thread(
    thread_id: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> ChatThreadDetailResponse:
    token = _require_token(credentials)
    user = _require_user(token)

    with Session(engine) as session:
        thread = session.get(ChatThread, thread_id)
        if thread is None or thread.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Chat thread '{thread_id}' not found",
            )
        rows = session.exec(
            select(ChatMessageRecord)
            .where(ChatMessageRecord.thread_id == thread.id)
            .order_by(ChatMessageRecord.created_at)
        ).all()
        summary = _build_thread_summary(session, thread)
        messages = [
            ChatHistoryMessage(
                id=row.id,
                role="assistant" if row.role == "assistant" else "user",
                content=row.content,
                tool_calls=[
                    ToolCallTrace.model_validate(tc) for tc in (row.tool_calls or [])
                ],
                recommended_dish_ids=list(row.recommended_dish_ids or []),
                recommended_dishes=[
                    RecommendedDish.model_validate(d)
                    for d in (row.recommended_dishes or [])
                ],
                created_at=row.created_at,
            )
            for row in rows
        ]
    return ChatThreadDetailResponse(thread=summary, messages=messages)


@router.delete("/threads/{thread_id}")
def delete_thread(
    thread_id: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    token = _require_token(credentials)
    user = _require_user(token)

    with Session(engine) as session:
        thread = session.get(ChatThread, thread_id)
        if thread is None or thread.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Chat thread '{thread_id}' not found",
            )
        session.delete(thread)
        session.commit()
    return {"ok": True, "id": thread_id}


@router.post("", response_model=GenieResponse , dependencies=[Depends(rate_limiter(bucket="chat", max_req=20, window_sec=60))])
async def chat(
    body: ChatRequest,
    background_tasks: BackgroundTasks,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> GenieResponse:
    token = _require_token(credentials)
    is_new_thread = body.thread_id is None
    user, thread_id = _load_user_and_thread(
        token,
        body.thread_id,
        create_if_missing=True,
    )
    fallback_history = [] if is_new_thread else _load_thread_history(thread_id)
    _record_user_message(thread_id, body.message)
    background_tasks.add_task(extract_and_save_preferences, user.id, body.message)

    try:
        res = await run_genie(
            user=user,
            user_token=token,
            message=body.message,
            history=body.history if is_new_thread else fallback_history,
            thread_id=thread_id,
            pending_confirmation_id=body.pending_confirmation_id,
        )
        _record_assistant_message(
            thread_id,
            res.reply,
            tool_calls=[tc.model_dump() for tc in res.tool_calls],
            recommended_dish_ids=res.recommended_dish_ids,
            recommended_dishes=[d.model_dump() for d in res.recommended_dishes],
        )
        return res
    except RuntimeError as exc:
        logger.exception("Genie runtime error in /chat: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error in /chat: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal error running Genie.",
        ) from exc


@router.post("/resume", response_model=GenieResponse , dependencies=[Depends(rate_limiter(bucket="chat", max_req=20, window_sec=60))])
async def resume(
    body: ResumeRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> GenieResponse:
    token = _require_token(credentials)
    user, thread_id = _load_user_and_thread(
        token,
        body.thread_id,
        create_if_missing=False,
    )

    try:
        res = await resume_genie(
            user=user,
            user_token=token,
            thread_id=thread_id,
            decision=body.decision,
            message=body.message,
        )
        _record_assistant_message(
            thread_id,
            res.reply,
            tool_calls=[tc.model_dump() for tc in res.tool_calls],
            recommended_dish_ids=res.recommended_dish_ids,
            recommended_dishes=[d.model_dump() for d in res.recommended_dishes],
        )
        return res
    except RuntimeError as exc:
        logger.exception("Genie runtime error in /chat: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error in /chat: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal error running Genie.",
        ) from exc


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _sse_response(events, *, thread_id: str | None = None) -> StreamingResponse:
    async def event_gen():
        try:
            async for evt in events:
                if thread_id:
                    ev_name = evt.get("event")
                    ev_data = evt.get("data") or {}
                    if ev_name == "done" and isinstance(ev_data, dict):
                        _record_assistant_message(
                            thread_id,
                            str(ev_data.get("reply") or ""),
                            tool_calls=ev_data.get("tool_calls") or [],
                            recommended_dish_ids=ev_data.get("recommended_dish_ids") or [],
                            recommended_dishes=ev_data.get("recommended_dishes") or [],
                        )
                    elif ev_name == "interrupt" and isinstance(ev_data, dict):
                        pending_action = ev_data.get("pending_action") or {}
                        tool_name = (
                            pending_action.get("tool_name")
                            if isinstance(pending_action, dict)
                            else None
                        )
                        fallback_text = (
                            "Your order is ready for review. Please confirm below to place it."
                            if tool_name == "place_order"
                            else "Please review and confirm to continue."
                        )
                        _record_assistant_message(thread_id, fallback_text)
                yield _sse(evt["event"], evt["data"])
        except RuntimeError as exc:
            logger.exception("Genie runtime error in SSE stream: %s", exc)
            yield _sse("error", {"message": str(exc)})
        except Exception as exc:
            logger.exception("Unexpected error in SSE stream: %s", exc)
            yield _sse("error", {"message": "Internal error running Genie."})

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/stream" , dependencies=[Depends(rate_limiter(bucket="chat", max_req=20, window_sec=60))])
async def chat_stream(
    body: ChatRequest,
    background_tasks: BackgroundTasks,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> StreamingResponse:
    token = _require_token(credentials)
    is_new_thread = body.thread_id is None
    user, thread_id = _load_user_and_thread(
        token,
        body.thread_id,
        create_if_missing=True,
    )
    fallback_history = [] if is_new_thread else _load_thread_history(thread_id)
    _record_user_message(thread_id, body.message)
    background_tasks.add_task(extract_and_save_preferences, user.id, body.message)

    events = stream_genie(
        user=user,
        user_token=token,
        message=body.message,
        history=body.history if is_new_thread else fallback_history,
        thread_id=thread_id,
        pending_confirmation_id=body.pending_confirmation_id,
    )
    return _sse_response(events, thread_id=thread_id)


@router.post("/resume/stream", dependencies=[Depends(rate_limiter(bucket="chat", max_req=20, window_sec=60))])
async def resume_stream(
    body: ResumeRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> StreamingResponse:
    token = _require_token(credentials)
    user, thread_id = _load_user_and_thread(
        token,
        body.thread_id,
        create_if_missing=False,
    )
    events = stream_resume_genie(
        user=user,
        user_token=token,
        thread_id=thread_id,
        decision=body.decision,
        message=body.message,
    )
    return _sse_response(events, thread_id=thread_id)
