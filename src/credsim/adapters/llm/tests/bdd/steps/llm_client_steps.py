"""Steps for ../features/llm_client_adapter.feature."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pytest_bdd import given, parsers, then, when

from credsim.adapters.llm.langchain_client import LangChainLlmClient
from credsim.contracts import LlmMessage, LlmRequest, LlmResponse, LlmToolSpec
from credsim.contracts.tests.bdd.steps.contracts_steps import (
    ASSESSMENT_TOOL,
    load_fixture,
)
from credsim.ports import LlmClient
from credsim.tests.fakes import (
    FakeLlmClient,
    FakeToolChatModel,
    UnexpectedLlmCall,
    chat_model_replying,
)

SYSTEM = "You are a credit analyst."


def _plain_request(system: str, user: str) -> LlmRequest:
    return LlmRequest(
        model="claude-sonnet-5-5",
        system=system,
        messages=(LlmMessage(role="user", content=user),),
    )


def _tool_request(name: str) -> LlmRequest:
    tool = LlmToolSpec(
        name=name,
        description=ASSESSMENT_TOOL.description,
        input_schema=ASSESSMENT_TOOL.input_schema,
    )
    return LlmRequest(
        model="claude-sonnet-5-5",
        system=SYSTEM,
        messages=(LlmMessage(role="user", content="Hello"),),
        tool=tool,
    )


# --- the fake ------------------------------------------------------------------------------------


@given(
    parsers.parse('a fake LLM client scripted with the fixture "{name}"'),
    target_fixture="client",
)
def fake_with_fixture(name: str) -> FakeLlmClient:
    return FakeLlmClient([LlmResponse.from_api(load_fixture(name))])


@given("a fake LLM client with no scripted responses", target_fixture="client")
def fake_empty() -> FakeLlmClient:
    return FakeLlmClient()


@given("a fake LLM client scripted to raise a timeout", target_fixture="client")
def fake_timeout() -> FakeLlmClient:
    return FakeLlmClient([TimeoutError("timed out")])


@when(
    parsers.parse(
        'I send it an LLM request with the system prompt "{system}" and the user message "{user}"'
    ),
    target_fixture="response",
)
def send_plain(client: LlmClient, system: str, user: str) -> LlmResponse:
    return client.complete(_plain_request(system, user))


@when(
    parsers.parse(
        'I try to send it an LLM request with the system prompt "{system}" and the user message "{user}"'
    ),
    target_fixture="error",
)
def try_send_plain(client: LlmClient, system: str, user: str) -> Exception:
    with pytest.raises(Exception) as caught:
        client.complete(_plain_request(system, user))
    return caught.value


@then("the response is the scripted one")
def response_is_scripted(response: LlmResponse) -> None:
    assert response == LlmResponse.from_api(
        load_fixture("anthropic_messages_response_tool_use.json")
    )


@then(parsers.parse("the fake recorded {n:d} request"))
def fake_recorded(client: FakeLlmClient, n: int) -> None:
    assert len(client.requests) == n


@then("the fake refuses the unexpected call")
def fake_refuses(error: Exception) -> None:
    assert isinstance(error, UnexpectedLlmCall)


@then("the call raises a timeout")
def raises_timeout(error: Exception) -> None:
    assert isinstance(error, TimeoutError)


# --- the LangChain adapter -----------------------------------------------------------------------


@given(
    parsers.parse(
        'a chat model that answers with the tool call "{name}" and the arguments:'
    ),
    target_fixture="chat_model",
)
def chat_model_tool_call(name: str, datatable: list[list[str]]) -> FakeToolChatModel:
    header, *rows = datatable
    impacts = [
        {
            "obligor_id": r[header.index("obligor")],
            "direction": r[header.index("direction")],
            "reason": r[header.index("reason")],
        }
        for r in rows
    ]
    return chat_model_replying(
        AIMessage(
            content="",
            tool_calls=[
                {"name": name, "args": {"impacts": impacts}, "id": "toolu_chat_1"}
            ],
        )
    )


@given(
    parsers.parse('a chat model that answers with the text "{text}"'),
    target_fixture="chat_model",
)
def chat_model_text(text: str) -> FakeToolChatModel:
    return chat_model_replying(AIMessage(content=text))


@given(
    parsers.parse(
        'a chat model that answers with the text "{text}" and reports {inp:d} input and {out:d} output tokens'
    ),
    target_fixture="chat_model",
)
def chat_model_usage(text: str, inp: int, out: int) -> FakeToolChatModel:
    return chat_model_replying(
        AIMessage(
            content=text,
            usage_metadata={
                "input_tokens": inp,
                "output_tokens": out,
                "total_tokens": inp + out,
            },
        )
    )


@given("a chat model that raises an error", target_fixture="chat_model")
def chat_model_error() -> FakeToolChatModel:
    return FakeToolChatModel(
        messages=iter([]), error=RuntimeError("chat model unavailable")
    )


@given("the LangChain adapter over that chat model", target_fixture="client")
def langchain_adapter(chat_model: FakeToolChatModel) -> LlmClient:
    return LangChainLlmClient(chat_model)


@when(
    parsers.parse('I send it an LLM request that forces the tool "{name}"'),
    target_fixture="response",
)
def send_tool_request(client: LlmClient, name: str) -> LlmResponse:
    return client.complete(_tool_request(name))


@when(
    parsers.parse('I try to send it an LLM request that forces the tool "{name}"'),
    target_fixture="error",
)
def try_send_tool_request(client: LlmClient, name: str) -> Exception:
    with pytest.raises(Exception) as caught:
        client.complete(_tool_request(name))
    return caught.value


@then("the chat model received the system prompt and the user message")
def chat_model_received(chat_model: FakeToolChatModel) -> None:
    sent: list[Any] = chat_model.calls[-1]
    assert any(isinstance(m, SystemMessage) and m.content == SYSTEM for m in sent)
    assert any(isinstance(m, HumanMessage) and m.content == "Hello" for m in sent)


@then(parsers.parse('the chat model was given the tool "{name}"'))
def chat_model_tool(chat_model: FakeToolChatModel, name: str) -> None:
    names = [
        t["name"] if isinstance(t, dict) else getattr(t, "name", "")
        for t in chat_model.bound_tools
    ]
    assert name in names


@then("the response model is the requested model")
def response_model(response: LlmResponse) -> None:
    assert response.model == "claude-sonnet-5-5"


@then("the call raises the chat model's error")
def raises_chat_error(error: Exception) -> None:
    assert isinstance(error, RuntimeError)
    assert "chat model unavailable" in str(error)
