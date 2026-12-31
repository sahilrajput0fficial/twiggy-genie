"""Background preference extraction using the cheap summarization model.

Extracts durable soft taste signals from a user message (e.g. "I hate coriander",
"love crispy masala dosa") and saves them with `confirmed=False` (status="candidate").
Candidates automatically promote to "active" on their 2nd mention or user confirmation,
so a single joke or typo never corrupts long-term memory.
"""

from __future__ import annotations

import logging
from typing import Literal

from pydantic import BaseModel, Field

from app.agent.llm_factory import get_summary_model, select_llm_with_circuit_breaker
from app.services import memory

logger = logging.getLogger("twiggy.memory_extractor")

_EXTRACT_SYSTEM_PROMPT = """Extract ONLY durable, reusable food taste preferences explicitly stated in the user's message.
Do NOT extract:
- One-time cravings for just this meal (e.g. "show me biryani right now")
- Hard dietary/allergy profile changes already stored in the database
- Questions, greetings, cart commands, or anything uncertain

If there are no durable preferences, return an empty list."""


class ExtractedPreference(BaseModel):
    key: str = Field(description="Short snake_case slug, e.g. 'no_coriander' or 'loves_dosa'")
    text: str = Field(description="Concise durable preference under 120 chars")
    polarity: Literal["like", "dislike", "neutral"]


class ExtractionResult(BaseModel):
    preferences: list[ExtractedPreference] = Field(default_factory=list)


def _get_extractor_llm():
    base_model, _ = select_llm_with_circuit_breaker()
    return get_summary_model(base_model).with_structured_output(ExtractionResult)


async def extract_and_save_preferences(user_id: str, user_message: str) -> int:
    """Extract and store candidate preferences from one user message. Fail-open."""
    cleaned = (user_message or "").strip()
    if len(cleaned) < 8:
        return 0

    try:
        llm = _get_extractor_llm()
        result: ExtractionResult = await llm.ainvoke(
            [
                {"role": "system", "content": _EXTRACT_SYSTEM_PROMPT},
                {"role": "user", "content": cleaned},
            ]
        )
    except Exception:
        logger.warning("Background preference extraction failed (non-fatal).", exc_info=True)
        return 0

    saved = 0
    for pref in result.preferences[:3]:
        try:
            await memory.save_preference(
                user_id=user_id,
                key=pref.key,
                text=pref.text,
                polarity=pref.polarity,
                source="inferred",
                confirmed=False,  # stays "candidate" until seen twice or confirmed by user
            )
            saved += 1
        except Exception:
            logger.warning("Failed to persist extracted preference key=%s", pref.key, exc_info=True)
    return saved
