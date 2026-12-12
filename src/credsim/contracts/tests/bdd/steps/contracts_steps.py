"""Steps for ../features/llm_contract.feature."""

from __future__ import annotations

import copy
import inspect
import json
from dataclasses import FrozenInstanceError, fields, is_dataclass
from typing import Any, cast, get_args, get_type_hints

import pytest
from anthropic.types import Message, ToolParam
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from pydantic import TypeAdapter
from pytest_bdd import given, parsers, then, when

from credsim.contracts import (
    RECORD_ASSESSMENT_TOOL,
    LlmMessage,
    LlmRequest,
    LlmResponse,
    LlmToolSpec,
    StopReason,
    TextBlock,
    ToolUseBlock,
    Usage,
)
from credsim.contracts import llm as llm_module
from credsim.tests.paths import CONTRACT_FIXTURES

MESSAGE_PARAMS = TypeAdapter(MessageCreateParamsNonStreaming)


def load_fixture(name: str) -> dict[str, Any]:
    return cast(
        dict[str, Any], json.loads((CONTRACT_FIXTURES / name).read_text("utf-8"))
    )


ASSESSMENT_TOOL = (
    RECORD_ASSESSMENT_TOOL  # the one tool credsim forces; defined in the contract
)


# --- raw bodies ----------------------------------------------------------------------------------


@given(parsers.re(r'the fixture "(?P<name>[^"]+)"'), target_fixture="raw")
def a_fixture(name: str) -> dict[str, Any]:
    return load_fixture(name)


def _walk(root: dict[str, Any], parts: list[str]) -> Any:
    node: Any = root
    for part in parts:
        node = node[int(part) if part.isdigit() else part]
    return node


@given(
    parsers.parse('the fixture "{name}" with "{path}" removed'), target_fixture="raw"
)
def fixture_without(name: str, path: str) -> dict[str, Any]:
    raw = load_fixture(name)
    *parents, last = path.split(".")
    parent = _walk(raw, parents)
    if isinstance(parent, list):
        del parent[int(last)]
    else:
        del parent[last]
    return raw


@given(
    parsers.parse('the fixture "{name}" with "{path}" set to {value}'),
    target_fixture="raw",
)
def fixture_with(name: str, path: str, value: str) -> dict[str, Any]:
    raw = load_fixture(name)
    *parents, last = path.split(".")
    _walk(raw, parents)[last] = json.loads(value)
    return raw


@given(
    parsers.parse('a response body whose only content block has the type "{kind}"'),
    target_fixture="raw",
)
def body_with_block(kind: str) -> dict[str, Any]:
    return {
        "id": "msg_01FixtureOther",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-5-5",
        "content": [{"type": kind}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


@given(
    parsers.parse("a raw response body {value}"),
    target_fixture="raw",
)
def raw_body(value: str) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(value))


@when(
    parsers.parse(
        "I try to build a usage with {input_tokens} input tokens and {output_tokens} output tokens"
    ),
    target_fixture="error",
)
def try_build_usage(input_tokens: str, output_tokens: str) -> Exception:
    with pytest.raises(ValueError) as caught:
        Usage(
            input_tokens=json.loads(input_tokens.lower()),
            output_tokens=json.loads(output_tokens.lower()),
        )
    return caught.value


@when(
    parsers.parse(
        "I try to build a request with {max_tokens} max tokens and {messages:d} messages"
    ),
    target_fixture="error",
)
def try_build_request(max_tokens: str, messages: int) -> Exception:
    with pytest.raises(ValueError) as caught:
        LlmRequest(
            model="claude-sonnet-5-5",
            system="s",
            messages=tuple(
                LlmMessage(role="user", content="hi") for _ in range(messages)
            ),
            max_tokens=json.loads(max_tokens.lower()),
        )
    return caught.value


@when(
    parsers.parse(
        "I build a request with {max_tokens:d} max tokens and {messages:d} messages"
    ),
    target_fixture="llm_request",
)
def build_request(max_tokens: int, messages: int) -> LlmRequest:
    return LlmRequest(
        model="claude-sonnet-5-5",
        system="s",
        messages=tuple(LlmMessage(role="user", content="hi") for _ in range(messages)),
        max_tokens=max_tokens,
    )


@then(parsers.parse("the request asks for {count:d} max tokens"))
def request_max_tokens(llm_request: LlmRequest, count: int) -> None:
    assert llm_request.max_tokens == count


@when(
    parsers.re(
        r"I try to build (?P<thing>a response whose content is a number|"
        r"a message whose content is a number|a request whose messages are a list)"
    ),
    target_fixture="error",
)
def try_build_wrong_shape(thing: str) -> Exception:
    usage = Usage(input_tokens=1, output_tokens=1)
    hello = LlmMessage(role="user", content="hi")
    with pytest.raises(ValueError) as caught:
        if thing.startswith("a response"):
            LlmResponse(
                id="m",
                model="x",
                stop_reason=None,
                content=cast(Any, (5,)),
                usage=usage,
            )
        elif thing.startswith("a message"):
            LlmMessage(role="user", content=cast(Any, 5))
        else:
            LlmRequest(model="x", system="s", messages=cast(Any, [hello]))
    return caught.value


@when("I change the schema of a request's tool")
def change_request_tool() -> None:
    request = LlmRequest(
        model="x",
        system="s",
        messages=(LlmMessage(role="user", content="hi"),),
        tool=RECORD_ASSESSMENT_TOOL,
    )
    assert request.tool is not None
    request.tool.input_schema["required"].append("tampered")
    request.tool.input_schema["properties"]["extra"] = {}


@then("the shared assessment tool is unchanged")
def shared_tool_unchanged() -> None:
    schema = RECORD_ASSESSMENT_TOOL.input_schema
    assert schema["required"] == ["impacts"]
    assert "extra" not in schema["properties"]


@then("the contract's stop reasons equal the Anthropic SDK's")
def stop_reasons_match_sdk() -> None:
    from anthropic.types import StopReason as SdkStopReason

    assert set(get_args(StopReason)) == set(get_args(SdkStopReason))


@then(parsers.parse("the response has {count:d} input tokens"))
def input_tokens(response: LlmResponse, count: int) -> None:
    assert response.usage.input_tokens == count


@when("it is read as an LLM response", target_fixture="response")
def read_response(raw: dict[str, Any]) -> LlmResponse:
    return LlmResponse.from_api(raw)


@when("I try to read it as an LLM response", target_fixture="error")
def try_read_response(raw: dict[str, Any]) -> Exception:
    with pytest.raises(ValueError) as caught:
        LlmResponse.from_api(raw)
    return caught.value


@then(parsers.parse('reading fails mentioning "{text}"'))
def reading_failed(error: Exception, text: str) -> None:
    assert isinstance(error, ValueError)
    assert text in str(error)


@then(parsers.parse('the stop reason is "{reason}"'))
def stop_reason(response: LlmResponse, reason: str) -> None:
    assert response.stop_reason == reason


@then("the response has no stop reason")
def no_stop_reason(response: LlmResponse) -> None:
    assert response.stop_reason is None


@then(parsers.parse('the response has {count:d} tool call named "{name}"'))
@then(parsers.parse("the response has {count:d} tool calls"))
def tool_calls(response: LlmResponse, count: int, name: str | None = None) -> None:
    assert len(response.tool_uses) == count
    if name is not None:
        assert response.tool_uses[0].name == name


@then(parsers.parse('the tool call argument "{key}" lists the borrower "{obligor}"'))
def tool_argument(response: LlmResponse, key: str, obligor: str) -> None:
    items = cast(list[dict[str, Any]], response.tool_uses[0].input[key])
    assert obligor in [i["obligor_id"] for i in items]


@then(parsers.parse("the usage is {inp:d} input tokens and {out:d} output tokens"))
def usage(response: LlmResponse, inp: int, out: int) -> None:
    assert (response.usage.input_tokens, response.usage.output_tokens) == (inp, out)


@then(parsers.re(r'the response text is "(?P<text>.*)"'))
def response_text(response: LlmResponse, text: str) -> None:
    assert response.text == text


@then(parsers.parse("the content blocks are in the order: {order}"))
def block_order(response: LlmResponse, order: str) -> None:
    assert [b.type for b in response.content] == [o.strip() for o in order.split(",")]
    assert [b.type for b in LlmResponse.from_api(response.to_api()).content] == [
        o.strip() for o in order.split(",")
    ]


@then("the Anthropic SDK accepts it as a Message")
def sdk_accepts_fixture(raw: dict[str, Any]) -> None:
    Message.model_validate(raw)


@then(
    "writing it back to the raw API form gives a body the Anthropic SDK accepts as a Message"
)
def sdk_accepts_round_trip(response: LlmResponse) -> None:
    Message.model_validate(response.to_api())


@then("reading that body again gives an equal response")
def round_trip_equal(response: LlmResponse) -> None:
    assert LlmResponse.from_api(response.to_api()) == response


# --- requests ------------------------------------------------------------------------------------


@given(
    parsers.parse('an LLM request to "{model}" with the system prompt "{system}"'),
    target_fixture="request_parts",
)
def request_parts(model: str, system: str) -> dict[str, Any]:
    return {"model": model, "system": system, "messages": [], "tool": None}


@given(parsers.parse('the user message "{text}"'))
def user_message(request_parts: dict[str, Any], text: str) -> None:
    request_parts["messages"].append(LlmMessage(role="user", content=text))


@given(parsers.parse('the assistant message "{text}"'))
def assistant_message(request_parts: dict[str, Any], text: str) -> None:
    request_parts["messages"].append(LlmMessage(role="assistant", content=text))


@given(parsers.parse("the token limit {limit:d}"))
def token_limit(request_parts: dict[str, Any], limit: int) -> None:
    request_parts["max_tokens"] = limit


@given(parsers.parse('the request forces the tool "{name}"'))
def forced_tool(request_parts: dict[str, Any], name: str) -> None:
    assert name == ASSESSMENT_TOOL.name
    request_parts["tool"] = ASSESSMENT_TOOL


@pytest.fixture
def llm_request(request_parts: dict[str, Any]) -> LlmRequest:
    extra = (
        {"max_tokens": request_parts["max_tokens"]}
        if "max_tokens" in request_parts
        else {}
    )
    return LlmRequest(
        model=request_parts["model"],
        system=request_parts["system"],
        messages=tuple(request_parts["messages"]),
        tool=request_parts["tool"],
        **extra,
    )


@when("the request is written to the raw API form", target_fixture="raw_request")
def write_request(llm_request: LlmRequest) -> dict[str, Any]:
    return llm_request.to_api()


@then(parsers.parse('the raw request equals the fixture "{name}"'))
def raw_request_equals(raw_request: dict[str, Any], name: str) -> None:
    assert raw_request == load_fixture(name)


@then(parsers.parse('the raw request has no "{a}" and no "{b}"'))
def raw_request_lacks(raw_request: dict[str, Any], a: str, b: str) -> None:
    assert a not in raw_request
    assert b not in raw_request


@then("the Anthropic SDK accepts the raw request as message parameters")
def sdk_accepts_request(raw_request: dict[str, Any]) -> None:
    # Pydantic ignores unknown keys in a TypedDict, so a typo such as "systm" would pass the type
    # check. Check the key names against the SDK's own parameter types first.
    allowed = set(get_type_hints(MessageCreateParamsNonStreaming))
    assert set(raw_request) <= allowed, sorted(set(raw_request) - allowed)
    tool_keys = set(get_type_hints(ToolParam))
    for tool in cast(list[dict[str, Any]], raw_request.get("tools", [])):
        assert set(tool) <= tool_keys, sorted(set(tool) - tool_keys)
    MESSAGE_PARAMS.validate_python(raw_request)


@then(
    parsers.re(
        r'the contract\'s assessment tool equals the tool in the fixture "(?P<name>[^"]+)"'
    )
)
def tool_matches_fixture(name: str) -> None:
    fixture_tool = load_fixture(name)["tools"][0]
    assert RECORD_ASSESSMENT_TOOL == LlmToolSpec(**fixture_tool)


# --- values: frozen and not shared ---------------------------------------------------------------


@then(
    "every field of the response, its blocks, its usage, the request, its messages and its tool refuses reassignment"
)
def fields_are_frozen(response: LlmResponse, llm_request: LlmRequest) -> None:
    assert llm_request.tool is not None
    objects: list[object] = [
        response,
        *response.content,
        response.usage,
        llm_request,
        *llm_request.messages,
        llm_request.tool,
    ]
    # Every dataclass the module defines must be frozen, including ones added later.
    defined = [
        c for _, c in inspect.getmembers(llm_module, inspect.isclass) if is_dataclass(c)
    ]
    assert defined
    for cls in defined:
        assert cast(Any, cls).__dataclass_params__.frozen, cls.__name__
    kinds = {type(o) for o in objects}
    assert kinds >= {
        LlmResponse,
        TextBlock,
        ToolUseBlock,
        Usage,
        LlmRequest,
        LlmMessage,
        LlmToolSpec,
    }
    for obj in objects:
        assert is_dataclass(obj)
        for field in fields(obj):
            with pytest.raises(FrozenInstanceError):
                setattr(obj, field.name, "changed")


# --- building by hand ----------------------------------------------------------------------------


@when(
    parsers.parse('I try to build an LLM response with the stop reason "{reason}"'),
    target_fixture="error",
)
def try_build_response(reason: str) -> Exception:
    with pytest.raises(ValueError) as caught:
        LlmResponse(
            id="msg_x",
            model="claude-sonnet-5-5",
            stop_reason=cast(Any, reason),
            content=(),
            usage=Usage(input_tokens=1, output_tokens=1),
        )
    return caught.value


@when(
    parsers.parse('I try to build a message with the role "{role}"'),
    target_fixture="error",
)
def try_build_message(role: str) -> Exception:
    with pytest.raises(ValueError) as caught:
        LlmMessage(role=cast(Any, role), content="hello")
    return caught.value


@when("I build an LLM response with no stop reason", target_fixture="response")
def build_response_without_stop() -> LlmResponse:
    return LlmResponse(
        id="msg_x",
        model="claude-sonnet-5-5",
        stop_reason=None,
        content=(TextBlock(text="hi"),),
        usage=Usage(input_tokens=1, output_tokens=1),
    )


@then(parsers.parse('building fails mentioning "{text}"'))
def building_failed(error: Exception, text: str) -> None:
    assert isinstance(error, ValueError)
    assert text in str(error)


@then("changing the raw body after reading leaves the response unchanged")
def raw_body_not_shared(raw: dict[str, Any], response: LlmResponse) -> None:
    before = copy.deepcopy(response)
    raw["content"][0]["input"]["impacts"].append({"obligor_id": "intruder"})
    raw["content"][0]["input"]["impacts"][0]["direction"] = "changed"
    assert response == before


@then("changing the raw form written from the response leaves the response unchanged")
def response_raw_not_shared(response: LlmResponse) -> None:
    before = copy.deepcopy(response)
    written = response.to_api()
    written["content"][0]["input"]["impacts"][0]["direction"] = "changed"
    written["content"][0]["input"]["impacts"].append({"obligor_id": "intruder"})
    assert response == before


@then("changing the raw form written from the request leaves the request unchanged")
def request_raw_not_shared(llm_request: LlmRequest) -> None:
    assert llm_request.tool is not None
    before = copy.deepcopy(llm_request.tool.input_schema)
    written = llm_request.to_api()
    written["tools"][0]["input_schema"]["properties"]["impacts"]["type"] = "changed"
    written["tools"][0]["input_schema"]["required"].append("intruder")
    assert llm_request.tool.input_schema == before
