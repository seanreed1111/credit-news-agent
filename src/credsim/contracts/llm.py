"""Live LLM contract: the request we send and the response we get back.

This mirrors the Anthropic Messages API (``POST /v1/messages``), trimmed to the fields credsim uses.
It is the one place that says what crosses the wire, so a test can build a ``LlmResponse`` by hand (or
from a fixture in ``contracts/fixtures/``) and feed it to the analyst with no connection.

Rules for this module:

* Standard library only. It imports nothing from ``credsim`` (an architecture feature checks this).
* Frozen dataclasses: fields cannot be reassigned. The dict fields (``input_schema``, ``input``) are
  plain dicts, so the objects are shallowly immutable and unhashable; ``to_api`` and ``from_api`` deep
  copy, so a raw body and a contract object never share nested data.
* ``to_api`` / ``from_api`` convert to and from the raw JSON the API uses. Anything the API sends that
  we do not model is ignored on purpose (extra usage counters, ``stop_sequence``...). Anything we model
  but find malformed (missing field, wrong type, unknown ``stop_reason``, unsupported content block)
  raises ``ValueError`` naming the field, rather than being dropped or surfacing as a ``KeyError``.

See ``contracts/README.md`` for where each field comes from.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, get_args

# The model credsim asks for unless Settings says otherwise (docs/intent.md section 6). It lives here, with
# the rest of the wire contract, so Settings and the analyst agree without importing each other.
DEFAULT_MODEL = "claude-sonnet-5-5"

Role = Literal["user", "assistant"]
StopReason = Literal[
    "end_turn",
    "max_tokens",
    "stop_sequence",
    "tool_use",
    "pause_turn",
    "refusal",
    "model_context_window_exceeded",
]


@dataclass(frozen=True, slots=True)
class LlmMessage:
    """One turn of the conversation. The system prompt is not a message: it has its own field."""

    role: Role
    content: str

    def __post_init__(self) -> None:
        if self.role not in get_args(Role):
            raise ValueError(f"role: unknown value {self.role!r}")
        if not isinstance(self.content, str):
            raise ValueError("message.content: must be a string")  # noqa: TRY004


@dataclass(frozen=True, slots=True)
class LlmToolSpec:
    """A tool the model must call to answer. credsim uses one forced tool to get structured output."""

    name: str
    description: str
    input_schema: dict[str, Any]


# The one tool credsim forces the model to call, so its answer arrives as structured arguments. The
# analyst's AssessmentDraft model must produce a compatible schema; a feature checks this against the
# request fixture.
RECORD_ASSESSMENT_TOOL = LlmToolSpec(
    name="record_assessment",
    description="Record the assessment for each candidate borrower.",
    input_schema={
        "type": "object",
        "properties": {
            "impacts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "obligor_id": {"type": "string"},
                        "direction": {
                            "type": "string",
                            "enum": ["positive", "negative", "neutral"],
                        },
                        "reason": {"type": "string"},
                    },
                    "required": ["obligor_id", "direction", "reason"],
                },
            }
        },
        "required": ["impacts"],
    },
)


@dataclass(frozen=True, slots=True)
class LlmRequest:
    """What we send. ``tool`` set means ``tool_choice`` forces the model to call that tool."""

    model: str
    system: str
    messages: tuple[LlmMessage, ...]
    max_tokens: int = 2048
    tool: LlmToolSpec | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.messages, tuple):
            raise ValueError("request.messages: must be a tuple")  # noqa: TRY004
        if (
            isinstance(self.max_tokens, bool)
            or not isinstance(self.max_tokens, int)
            or self.max_tokens < 1
        ):
            raise ValueError("request.max_tokens: must be a positive integer")
        if not self.messages:
            raise ValueError("request.messages: at least one message is required")
        if self.tool is not None:
            # Own copy of the schema: a shared constant such as RECORD_ASSESSMENT_TOOL must not be
            # changeable through a request.
            object.__setattr__(
                self,
                "tool",
                LlmToolSpec(
                    name=self.tool.name,
                    description=self.tool.description,
                    input_schema=copy.deepcopy(self.tool.input_schema),
                ),
            )

    def to_api(self) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": self.system,
            "messages": [{"role": m.role, "content": m.content} for m in self.messages],
        }
        if self.tool is not None:
            params["tools"] = [
                {
                    "name": self.tool.name,
                    "description": self.tool.description,
                    "input_schema": copy.deepcopy(self.tool.input_schema),
                }
            ]
            params["tool_choice"] = {"type": "tool", "name": self.tool.name}
        return params


@dataclass(frozen=True, slots=True)
class TextBlock:
    text: str
    type: Literal["text"] = "text"


@dataclass(frozen=True, slots=True)
class ToolUseBlock:
    id: str
    name: str
    input: dict[str, Any]
    type: Literal["tool_use"] = "tool_use"


ContentBlock = TextBlock | ToolUseBlock


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int
    output_tokens: int

    def __post_init__(self) -> None:
        for name in ("input_tokens", "output_tokens"):
            value: object = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"usage.{name}: must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class LlmResponse:
    """What comes back. ``content`` holds text and tool-use blocks in the order the model sent them."""

    id: str
    model: str
    stop_reason: StopReason | None
    content: tuple[ContentBlock, ...]
    usage: Usage

    def __post_init__(self) -> None:
        if not isinstance(self.content, tuple) or not all(
            isinstance(block, TextBlock | ToolUseBlock) for block in self.content
        ):
            raise ValueError(
                "response.content: must be a tuple of text and tool_use blocks"
            )
        if self.stop_reason is not None and self.stop_reason not in get_args(
            StopReason
        ):
            raise ValueError(
                f"response.stop_reason: unknown value {self.stop_reason!r}"
            )

    @property
    def text(self) -> str:
        return "".join(b.text for b in self.content if isinstance(b, TextBlock))

    @property
    def tool_uses(self) -> tuple[ToolUseBlock, ...]:
        return tuple(b for b in self.content if isinstance(b, ToolUseBlock))

    def to_api(self) -> dict[str, Any]:
        """The raw Messages API body for this response (only the fields we model, plus the constants)."""
        blocks: list[dict[str, Any]] = []
        for block in self.content:
            if isinstance(block, TextBlock):
                blocks.append({"type": "text", "text": block.text})
            else:
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": copy.deepcopy(block.input),
                    }
                )
        return {
            "id": self.id,
            "type": "message",
            "role": "assistant",
            "model": self.model,
            "content": blocks,
            "stop_reason": self.stop_reason,
            "usage": {
                "input_tokens": self.usage.input_tokens,
                "output_tokens": self.usage.output_tokens,
            },
        }

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> LlmResponse:
        """Build from a raw Messages API body. A malformed or unsupported body raises ``ValueError``."""
        blocks: list[ContentBlock] = []
        raw_blocks = _need(data, "content", "response")
        if not isinstance(raw_blocks, list):
            raise ValueError("response.content: expected a list")  # noqa: TRY004 - one error type for any bad body
        for i, raw in enumerate(raw_blocks):
            where = f"response.content[{i}]"
            kind = _need(raw, "type", where)
            if kind == "text":
                blocks.append(TextBlock(text=_need_type(raw, "text", str, where)))
            elif kind == "tool_use":
                tool_input = _need(raw, "input", where)
                if not isinstance(tool_input, Mapping):
                    raise ValueError(f"{where}.input: expected an object")
                blocks.append(
                    ToolUseBlock(
                        id=_need_type(raw, "id", str, where),
                        name=_need_type(raw, "name", str, where),
                        input=copy.deepcopy(dict(tool_input)),
                    )
                )
            else:
                raise ValueError(f"{where}: unsupported content block type {kind!r}")
        usage = _need(data, "usage", "response")
        stop_reason = _need(data, "stop_reason", "response")
        return cls(
            id=_need_type(data, "id", str, "response"),
            model=_need_type(data, "model", str, "response"),
            stop_reason=stop_reason,
            content=tuple(blocks),
            usage=Usage(
                input_tokens=_token_count(usage, "input_tokens"),
                output_tokens=_token_count(usage, "output_tokens"),
            ),
        )


def _need(mapping: Any, key: str, where: str) -> Any:
    if not isinstance(mapping, Mapping) or key not in mapping:
        raise ValueError(f"{where}.{key}: missing required field")
    return mapping[key]


def _token_count(usage: Any, key: str) -> int:
    count = _need_type(usage, key, int, "response.usage")
    if count < 0:
        raise ValueError(f"response.usage.{key}: must not be negative")
    return count


def _need_type[T](mapping: Any, key: str, expected: type[T], where: str) -> T:
    value = _need(mapping, key, where)
    if not isinstance(value, expected) or isinstance(value, bool):
        raise ValueError(f"{where}.{key}: expected {expected.__name__}")  # noqa: TRY004
    return value
