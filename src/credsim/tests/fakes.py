"""In-memory fakes for every Protocol in credsim.ports (CLAUDE.md rule 3).

Nothing here touches the network. ``FakeLlmClient`` stands in for the live model: it is scripted with
real ``LlmResponse`` objects (for example loaded from ``credsim/contracts/fixtures``), records every
request, and fails loudly if it is called more often than scripted.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Any, override

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from pydantic import ConfigDict, Field

from credsim.contracts import (
    LlmRequest,
    LlmResponse,
    TextBlock,
    ToolUseBlock,
    Usage,
)
from credsim.domain.models import (
    Assessment,
    Counterparty,
    Country,
    Facility,
    GroundTruth,
    NewsItem,
)

DEFAULT_TOOL_NAME = "record_assessment"


# --- LLM -----------------------------------------------------------------------------------------


class UnexpectedLlmCall(AssertionError):
    """The analyst called the model more often than the test scripted."""


def tool_response(
    request: LlmRequest, impacts: Sequence[Mapping[str, str]]
) -> LlmResponse:
    """A model answer that calls the request's forced tool with ``{"impacts": [...]}``."""
    name = request.tool.name if request.tool is not None else DEFAULT_TOOL_NAME
    return LlmResponse(
        id="msg_fake_0001",
        model=request.model,
        stop_reason="tool_use",
        content=(
            ToolUseBlock(
                id="toolu_fake_0001",
                name=name,
                input={"impacts": [dict(i) for i in impacts]},
            ),
        ),
        usage=Usage(input_tokens=0, output_tokens=0),
    )


def text_response(request: LlmRequest, text: str) -> LlmResponse:
    return LlmResponse(
        id="msg_fake_0002",
        model=request.model,
        stop_reason="end_turn",
        content=(TextBlock(text=text),),
        usage=Usage(input_tokens=0, output_tokens=0),
    )


Scripted = LlmResponse | BaseException | Sequence[Mapping[str, str]] | str


class FakeLlmClient:
    """Implements ``LlmClient``. Each call consumes one scripted step.

    A step is a ready-made ``LlmResponse``, an exception to raise, a plain string (a text-only reply),
    or a list of ``{"obligor_id", "direction", "reason"}`` dicts, which becomes a forced tool call.
    """

    def __init__(self, script: Iterable[Scripted] = ()) -> None:
        self._script: list[Scripted] = list(script)
        self.requests: list[LlmRequest] = []

    def complete(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        if not self._script:
            raise UnexpectedLlmCall(
                f"unscripted LLM call #{len(self.requests)} (model {request.model})"
            )
        step = self._script.pop(0)
        if isinstance(step, BaseException):
            raise step
        if isinstance(step, LlmResponse):
            return step
        if isinstance(step, str):
            return text_response(request, step)
        return tool_response(request, step)


class FakeToolChatModel(GenericFakeChatModel):
    """A LangChain chat model that works with tool binding, for testing the LangChain adapter only.

    ``GenericFakeChatModel`` has no ``bind_tools``; returning ``self`` is enough for a forced tool call
    that is already scripted as an ``AIMessage``. Records what it was sent and given.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    calls: list[list[BaseMessage]] = Field(default_factory=list)
    bound_tools: list[Any] = Field(default_factory=list)
    error: Exception | None = None

    @override
    def bind_tools(self, tools: Any, **kwargs: Any) -> FakeToolChatModel:
        self.bound_tools.extend(tools)
        return self

    @override
    def _generate(
        self, messages: list[BaseMessage], *args: Any, **kwargs: Any
    ) -> ChatResult:
        self.calls.append(list(messages))
        if self.error is not None:
            raise self.error
        return super()._generate(messages, *args, **kwargs)


def chat_model_replying(*messages: AIMessage) -> FakeToolChatModel:
    iterator: Iterator[AIMessage] = iter(messages)
    return FakeToolChatModel(messages=iterator)


# --- the other Protocols -------------------------------------------------------------------------


class InMemoryPortfolio:
    """Implements ``PortfolioRepository``."""

    def __init__(
        self,
        counterparties: Iterable[Counterparty] = (),
        countries: Iterable[Country] = (),
        facilities: Iterable[Facility] = (),
    ) -> None:
        self._counterparties = list(counterparties)
        self._countries = list(countries)
        self._facilities = list(facilities)

    def counterparties(self) -> list[Counterparty]:
        return list(self._counterparties)

    def countries(self) -> list[Country]:
        return list(self._countries)

    def facilities(self, obligor_id: str) -> list[Facility]:
        return [f for f in self._facilities if f.obligor_id == obligor_id]


class ListNewsSource:
    """Implements ``LabeledNewsSource`` over fixed items and answers."""

    name = "list"

    def __init__(
        self, items: Iterable[NewsItem], truths: Mapping[str, GroundTruth] | None = None
    ) -> None:
        self._items = list(items)
        self._truths: dict[str, GroundTruth] = dict(truths or {})

    def fetch(self, limit: int) -> Iterable[NewsItem]:
        return self._items[:limit]

    def ground_truth(self, item_id: str) -> GroundTruth | None:
        return self._truths.get(item_id)


class InMemoryAssessmentStore:
    """Implements ``AssessmentStore``."""

    def __init__(self) -> None:
        self.saved: list[tuple[Assessment, GroundTruth | None]] = []

    def save(self, a: Assessment, truth: GroundTruth | None) -> None:
        self.saved.append((a, truth))
