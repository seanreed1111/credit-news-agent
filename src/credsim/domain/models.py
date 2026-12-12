"""Shared domain models: the book, the news and the answers (docs/intent.md sections 4 to 6).

Pure data, no I/O, and nothing imported from the rest of ``credsim``. The companies and countries are
real; everything about the bank's relationship with them (facilities, ratings, currency mixes) is
simulated.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Direction = Literal["positive", "negative", "neutral"]

SIMULATED_SOURCE = "SimWire"
SIMULATED_TAG = "[SIMULATED]"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Product(StrEnum):
    """The core corporate lending products v0 supports (docs/intent.md section 4.1)."""

    TERM_LOAN = "term_loan"
    REVOLVER = "revolver"
    SYNDICATED_PARTICIPATION = "syndicated_participation"
    DELAYED_DRAW_TERM_LOAN = "delayed_draw_term_loan"
    BRIDGE_LOAN = "bridge_loan"
    OVERDRAFT = "overdraft"


class Country(_Model):
    iso3: str = Field(min_length=3, max_length=3)
    name: str = Field(min_length=1)
    currency: str = Field(min_length=3, max_length=3)
    aliases: list[str] = Field(default_factory=list)


class Operation(_Model):
    """Where a company earns revenue: a country and its share of the group's revenue."""

    country: str = Field(min_length=3, max_length=3)
    revenue_share: float = Field(ge=0, le=1)


class Counterparty(_Model):
    """A borrower. The currency mixes map a currency code to a share of revenue, costs or debt.

    The mixes are not required to add up to one here (a test book may describe only one currency);
    the seed book's own test checks that they do.
    """

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    aliases: list[str] = Field(default_factory=list)
    domicile: str = Field(min_length=3, max_length=3)
    operations: list[Operation] = Field(default_factory=list)
    revenue_currency_mix: dict[str, float] = Field(default_factory=dict)
    cost_currency_mix: dict[str, float] = Field(default_factory=dict)
    debt_currency_mix: dict[str, float] = Field(default_factory=dict)
    internal_rating: int = Field(ge=1, le=10)


class Facility(_Model):
    """One credit line. Amounts are the bank's own share (assumed USD millions in v0)."""

    id: str = Field(min_length=1)
    obligor_id: str = Field(min_length=1)
    product: Product
    currency: str = Field(min_length=3, max_length=3)
    committed: Decimal = Field(ge=0)
    drawn: Decimal = Field(ge=0)

    @model_validator(mode="after")
    def _drawn_within_commitment(self) -> Self:
        if self.drawn > self.committed:
            raise ValueError(
                f"drawn ({self.drawn}) exceeds committed ({self.committed}) on facility {self.id}"
            )
        return self


class NewsItem(_Model):
    item_id: str = Field(min_length=1)
    published_at: AwareDatetime
    headline: str = Field(min_length=1)
    body: str
    source: str = SIMULATED_SOURCE
    is_simulated: bool = True


class TruthImpact(_Model):
    """What the ground-truth rules say about one borrower, and which rule said it."""

    obligor_id: str
    direction: Direction
    rule_code: str


class GroundTruth(_Model):
    """The hidden answer for a news item. Analysts never see it (CLAUDE.md rule 6)."""

    overall: Direction
    impacts: list[TruthImpact] = Field(default_factory=list)


class ObligorImpact(_Model):
    """An analyst's call on one borrower, from the lender's side, with the reason."""

    obligor_id: str
    direction: Direction
    reason: str


class Assessment(_Model):
    item_id: str
    analyst: str
    impacts: list[ObligorImpact] = Field(default_factory=list)
    overall: Direction
