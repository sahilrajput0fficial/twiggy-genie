"""REST endpoints for inspecting and managing user preference memories."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.tables import User
from app.services import memory
from app.services.auth import current_user

router = APIRouter(prefix="/me/memories", tags=["memory"])


class PreferenceIn(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=160)
    polarity: Literal["like", "dislike", "neutral"] = "like"


@router.get("")
async def get_memories(user: User = Depends(current_user)):
    prefs = await memory.list_preferences(
        user.id,
        limit=memory.MAX_PREFERENCES_PER_USER,
    )
    summary = memory.get_order_taste_summary(user.id)
    return {
        "preferences": prefs,
        "order_history_summary": summary,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def upsert_memory(
    body: PreferenceIn,
    user: User = Depends(current_user),
):
    try:
        return await memory.save_preference(
            user_id=user.id,
            key=body.key,
            text=body.text,
            polarity=body.polarity,
            source="explicit",
            confirmed=True,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.delete("/{key}")
async def remove_memory(
    key: str,
    user: User = Depends(current_user),
):
    deleted = await memory.delete_preference(user.id, key)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Preference '{key}' not found",
        )
    return {"ok": True, "key": memory.normalize_key(key)}
