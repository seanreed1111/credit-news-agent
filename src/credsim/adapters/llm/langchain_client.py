"""``LlmClient`` over a LangChain chat model (docs/intent.md section 6, CLAUDE.md rule 7).

The one adapter that turns an ``LlmRequest`` into a LangChain call and the reply back into an
``LlmResponse``. ``app.py`` builds the chat model (``ChatAnthropic`` for a live run); tests hand in a fake
chat model. Nothing else in credsim imports LangChain.

A chat model error propagates unchanged: the analyst fails that item and the run loop logs it.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from credsim.contracts import (
    ContentBlock,
    LlmRequest,
    LlmResponse,
    StopReason,
    TextBlock,
    ToolUseBlock,
    Usage,
)

UNKNOWN_MESSAGE_ID = "msg_unavailable"

# Written out, not built from `get_args(StopReason)`, so the values stay typed as the Literal.
_STOP_REASONS: dict[str, StopReason] = {
    "end_turn": "end_turn",
    "max_tokens": "max_tokens",
    "stop_sequence": "stop_sequence",
    "tool_use": "tool_use",
    "pause_turn": "pause_turn",
    "refusal": "refusal",
    "model_context_window_exceeded": "model_context_window_exceeded",
}


class LangChainLlmClient:
    """Implements ``LlmClient``."""

    def __init__(self, chat_model: BaseChatModel) -> None:
        self._chat_model = chat_model

    def complete(self, request: LlmRequest) -> LlmResponse:
        # `invoke` is typed as returning AIMessage; the fake and ChatAnthropic both do.
        runnable: Any = self._chat_model
        if request.tool is not None:
            tool = {
                "name": request.tool.name,
                "description": request.tool.description,
                "input_schema": request.tool.input_schema,
            }
            runnable = runnable.bind_tools([tool], tool_choice=request.tool.name)
        reply = runnable.bind(max_tokens=request.max_tokens).invoke(_messages(request))
        return _response(reply, request)


def _messages(request: LlmRequest) -> list[BaseMessage]:
    messages: list[BaseMessage] = [SystemMessage(content=request.system)]
    for message in request.messages:
        if message.role == "user":
            messages.append(HumanMessage(content=message.content))
        else:
            messages.append(AIMessage(content=message.content))
    return messages


def _response(reply: AIMessage, request: LlmRequest) -> LlmResponse:
    blocks: list[ContentBlock] = []
    text = _text(reply.content)
    if text:
        blocks.append(TextBlock(text=text))
    for index, call in enumerate(reply.tool_calls):
        blocks.append(
            ToolUseBlock(
                id=call.get("id") or f"toolu_unavailable_{index}",
                name=call["name"],
                input=dict(call["args"]),
            )
        )
    metadata = reply.response_metadata
    usage = reply.usage_metadata
    return LlmResponse(
        id=reply.id or UNKNOWN_MESSAGE_ID,
        model=str(metadata.get("model_name") or request.model),
        stop_reason=_stop_reason(
            metadata.get("stop_reason"), has_tool_call=bool(reply.tool_calls)
        ),
        content=tuple(blocks),
        usage=Usage(
            input_tokens=usage["input_tokens"] if usage else 0,
            output_tokens=usage["output_tokens"] if usage else 0,
        ),
    )


def _text(content: str | Sequence[Any]) -> str:
    """The text of a reply: a plain string, or the text parts of a list of content blocks."""
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for part in content:
        if isinstance(part, str):
            parts.append(part)
        elif isinstance(part, dict) and part.get("type") == "text":
            parts.append(str(part.get("text", "")))
    return "".join(parts)


def _stop_reason(reported: object, *, has_tool_call: bool) -> StopReason:
    if has_tool_call:
        return "tool_use"
    if isinstance(reported, str):
        return _STOP_REASONS.get(reported, "end_turn")
    return "end_turn"
