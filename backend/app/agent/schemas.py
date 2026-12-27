"""Pydantic schemas for the Genie chat API and structured agent output."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ToolCallTrace(BaseModel):
    name: str
    args: dict[str, Any] = Field(default_factory=dict)
    result_preview: str = ""
    blocked: bool = False


class PendingAction(BaseModel):
    """Tool call paused by HumanInTheLoopMiddleware awaiting user decision."""

    tool_name: str
    args: dict[str, Any] = Field(default_factory=dict)
    description: str = ""


class AgentOutput(BaseModel):
    """Structured response produced directly by the LLM via create_agent."""

    reply: str
    needs_confirmation: bool = False
    pending_confirmation_id: str | None = None
    recommended_dish_ids: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    history: list[ChatMessage] = Field(default_factory=list)
    thread_id: str | None = None
    pending_confirmation_id: str | None = None


class ResumeRequest(BaseModel):
    thread_id: str = Field(min_length=1)
    decision: Literal["approve", "reject"]
    message: str | None = None


class RecommendedDish(BaseModel):
    """Lightweight dish metadata hydrated for Genie quick-add buttons."""

    id: str
    name: str
    price: int
    restaurant_id: str
    restaurant_name: str
    veg_type: str
    safe: bool = True


class GenieResponse(AgentOutput):
    """API response combining structured LLM output with server-verified tool calls."""

    thread_id: str
    pending_action: PendingAction | None = None
    recommended_dishes: list[RecommendedDish] = Field(default_factory=list)
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)


class ChatThreadSummary(BaseModel):
    id: str
    title: str
    last_message_preview: str = ""
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ChatThreadListResponse(BaseModel):
    threads: list[ChatThreadSummary]


class ChatHistoryMessage(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)
    recommended_dish_ids: list[str] = Field(default_factory=list)
    recommended_dishes: list[RecommendedDish] = Field(default_factory=list)
    created_at: datetime


class ChatThreadDetailResponse(BaseModel):
    thread: ChatThreadSummary
    messages: list[ChatHistoryMessage]
