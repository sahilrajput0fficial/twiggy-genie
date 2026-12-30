"""Unit tests for _collect_trace in app.agent.genie (zero DB or LLM needed)."""

import json

from langchain.messages import AIMessage, HumanMessage, ToolMessage

from app.agent.genie import _collect_trace


def test_collect_trace_only_includes_latest_user_turn() -> None:
    # Arrange: an older turn with a search_dishes tool call, followed by a new turn
    messages = [
        HumanMessage(content="Find me paneer"),
        AIMessage(
            content="",
            tool_calls=[
                {"id": "tc_old", "name": "search_dishes", "args": {"query": "paneer"}}
            ],
        ),
        ToolMessage(
            content=json.dumps({"dishes": [{"id": "D001"}]}),
            name="search_dishes",
            tool_call_id="tc_old",
        ),
        AIMessage(content="Here is Paneer Butter Masala."),
        # --- New turn starts here ---
        HumanMessage(content="Preview my order"),
        AIMessage(
            content="",
            tool_calls=[{"id": "tc_new", "name": "preview_order", "args": {}}],
        ),
        ToolMessage(
            content=json.dumps({"confirmation_id": "conf_123", "total": 250}),
            name="preview_order",
            tool_call_id="tc_new",
        ),
    ]

    # Act
    trace, pending_cid, previewed = _collect_trace(messages, incoming_cid=None)

    # Assert: old search_dishes call MUST NOT leak into the new turn's trace
    assert [t.name for t in trace] == ["preview_order"]
    assert pending_cid == "conf_123"
    assert previewed is True


def test_collect_trace_skips_internal_agent_output_and_marks_errors() -> None:
    messages = [
        HumanMessage(content="Add peanut dish"),
        AIMessage(
            content="",
            tool_calls=[
                {"id": "tc_1", "name": "add_to_cart", "args": {"dish_id": "D999"}},
                {"id": "tc_2", "name": "AgentOutput", "args": {"reply": "Blocked"}},
            ],
        ),
        ToolMessage(
            content="Dish contains blocked allergen: peanuts",
            name="add_to_cart",
            tool_call_id="tc_1",
            status="error",
        ),
        ToolMessage(
            content="ok",
            name="AgentOutput",
            tool_call_id="tc_2",
        ),
    ]

    trace, pending_cid, previewed = _collect_trace(messages, incoming_cid="old_cid")

    assert len(trace) == 1
    assert trace[0].name == "add_to_cart"
    assert trace[0].blocked is True
    assert pending_cid == "old_cid"
    assert previewed is False


def test_collect_trace_clears_pending_cid_on_successful_place_order() -> None:
    messages = [
        HumanMessage(content="Confirm and place"),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "tc_place",
                    "name": "place_order",
                    "args": {"confirmation_id": "conf_123"},
                }
            ],
        ),
        ToolMessage(
            content=json.dumps({"id": "ord_1", "status": "PLACED"}),
            name="place_order",
            tool_call_id="tc_place",
        ),
    ]

    trace, pending_cid, previewed = _collect_trace(messages, incoming_cid="conf_123")

    assert [t.name for t in trace] == ["place_order"]
    assert pending_cid is None
    assert previewed is False
