"""State and dependencies of the analyst graph (docs/intent.md section 6).

The state is typed and small: the news item in, the borrowers it may touch, the model's call on each, and
the finished assessment. The analyst sees the news text and book data from its tools and nothing else.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field

from credsim.domain.exposure import RiskParams
from credsim.domain.linking import Candidate
from credsim.domain.models import Assessment, Direction, NewsItem, ObligorImpact
from credsim.ports import LlmClient, PortfolioRepository

ANALYST_NAME = "langgraph"


@dataclass(frozen=True, slots=True)
class AnalystDeps:
    """What the nodes need, handed in by the caller (constructor injection, no globals)."""

    portfolio: PortfolioRepository
    llm: LlmClient
    params: RiskParams
    model: str


class AnalystState(BaseModel):
    news: NewsItem
    candidates: list[Candidate] = Field(default_factory=list)
    impacts: list[ObligorImpact] = Field(default_factory=list)
    assessment: Assessment | None = None


class DraftImpact(BaseModel):
    """One entry of the model's answer."""

    obligor_id: str
    direction: Direction
    reason: str


class AssessmentDraft(BaseModel):
    """The arguments of the forced ``record_assessment`` tool call, as the model sent them.

    Its JSON schema must match ``credsim.contracts.RECORD_ASSESSMENT_TOOL`` (a test checks it).
    """

    model_config = ConfigDict(extra="ignore")

    impacts: list[DraftImpact]
