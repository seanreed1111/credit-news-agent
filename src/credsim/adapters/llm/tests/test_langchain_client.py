"""How ``LangChainLlmClient`` reads the chat model's reply, beyond the feature's four cases."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.messages import AIMessage

from credsim.adapters.llm.langchain_client import LangChainLlmClient
from credsim.contracts import (
    RECORD_ASSESSMENT_TOOL,
    LlmMessage,
    LlmRequest,
    TextBlock,
    ToolUseBlock,
)
from credsim.tests.fakes import chat_model_replying

REQUEST = LlmRequest(
    model="claude-requested",
    system="S",
    messages=(LlmMessage(role="user", content="U"),),
    tool=RECORD_ASSESSMENT_TOOL,
)


def _complete(message: AIMessage, request: LlmRequest = REQUEST):
    return LangChainLlmClient(chat_model_replying(message)).complete(request)


def test_text_blocks_in_a_list_reply_are_joined() -> None:
    reply = AIMessage(
        content=[
            {"type": "text", "text": "Hello, "},
            "world",
            {"type": "thinking", "thinking": "ignored"},
            {"type": "text", "text": "!"},
        ]
    )
    response = _complete(reply)
    assert response.text == "Hello, world!"
    assert response.content == (TextBlock(text="Hello, world!"),)


def test_an_empty_reply_has_no_blocks() -> None:
    response = _complete(AIMessage(content=""))
    assert response.content == ()
    assert response.stop_reason == "end_turn"


def test_a_tool_call_makes_the_stop_reason_tool_use_and_keeps_its_arguments() -> None:
    args = {"impacts": [{"obligor_id": "a", "direction": "neutral", "reason": "r"}]}
    reply = AIMessage(
        content="",
        tool_calls=[{"name": "record_assessment", "args": args, "id": "toolu_9"}],
        response_metadata={"stop_reason": "end_turn"},
    )
    response = _complete(reply)
    assert response.stop_reason == "tool_use"
    assert response.content == (
        ToolUseBlock(id="toolu_9", name="record_assessment", input=args),
    )


def test_a_tool_call_without_an_id_still_gets_one() -> None:
    reply = AIMessage(content="", tool_calls=[{"name": "t", "args": {}, "id": None}])
    (block,) = _complete(reply).tool_uses
    assert block.id


@pytest.mark.parametrize(
    ("reported", "expected"),
    [
        ("max_tokens", "max_tokens"),
        ("refusal", "refusal"),
        ("end_turn", "end_turn"),
        ("something_new", "end_turn"),
        (None, "end_turn"),
        (7, "end_turn"),
    ],
)
def test_the_reported_stop_reason_is_kept_when_known(
    reported: Any, expected: str
) -> None:
    reply = AIMessage(content="x", response_metadata={"stop_reason": reported})
    assert _complete(reply).stop_reason == expected


def test_the_served_model_is_reported_when_the_chat_model_says_which() -> None:
    reply = AIMessage(content="x", response_metadata={"model_name": "claude-served"})
    assert _complete(reply).model == "claude-served"


def test_without_metadata_the_response_model_is_the_requested_one() -> None:
    assert _complete(AIMessage(content="x")).model == "claude-requested"


def test_missing_usage_is_zero_not_an_error() -> None:
    usage = _complete(AIMessage(content="x")).usage
    assert (usage.input_tokens, usage.output_tokens) == (0, 0)


def test_a_request_without_a_tool_binds_no_tool() -> None:
    model = chat_model_replying(AIMessage(content="plain"))
    request = LlmRequest(
        model="m", system="S", messages=(LlmMessage(role="user", content="U"),)
    )
    response = LangChainLlmClient(model).complete(request)
    assert response.text == "plain"
    assert model.bound_tools == []


def test_assistant_turns_are_sent_as_assistant_messages() -> None:
    model = chat_model_replying(AIMessage(content="ok"))
    request = LlmRequest(
        model="m",
        system="S",
        messages=(
            LlmMessage(role="user", content="first"),
            LlmMessage(role="assistant", content="second"),
            LlmMessage(role="user", content="third"),
        ),
    )
    LangChainLlmClient(model).complete(request)
    kinds = [type(m).__name__ for m in model.calls[-1]]
    assert kinds == ["SystemMessage", "HumanMessage", "AIMessage", "HumanMessage"]
