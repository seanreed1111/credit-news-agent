"""Every Protocol in credsim lives here and nowhere else (CLAUDE.md rule 1).

v0 has five seams (docs/intent.md section 7, plus the ``LlmClient`` of CLAUDE.md rule 7). Adapters in
``credsim/adapters/`` implement them; ``credsim/app.py`` is the only module that picks adapters. Each
Protocol has an in-memory fake in ``credsim/tests/fakes.py``.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol, runtime_checkable

from credsim.contracts import LlmRequest, LlmResponse
from credsim.domain.models import (
    Assessment,
    Counterparty,
    Country,
    Facility,
    GroundTruth,
    NewsItem,
)


class NewsSource(Protocol):
    name: str

    def fetch(self, limit: int) -> Iterable[NewsItem]: ...


@runtime_checkable
class LabeledNewsSource(NewsSource, Protocol):
    """A news source that knows the right answer. Only scoring code may call ``ground_truth``."""

    def ground_truth(self, item_id: str) -> GroundTruth | None: ...


class PortfolioRepository(Protocol):
    def counterparties(self) -> list[Counterparty]: ...

    def countries(self) -> list[Country]: ...

    def facilities(self, obligor_id: str) -> list[Facility]: ...


class CreditAnalyst(Protocol):
    name: str

    def assess(self, item: NewsItem) -> Assessment: ...


class AssessmentStore(Protocol):
    def save(self, a: Assessment, truth: GroundTruth | None) -> None: ...


class LlmClient(Protocol):
    """The one way analysts reach a model. Requests and responses are the dataclasses in ``credsim.contracts``."""

    def complete(self, request: LlmRequest) -> LlmResponse: ...
