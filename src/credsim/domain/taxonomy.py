"""The v0 event taxonomy: a structured ``CreditEvent`` and its five attribute schemas (docs/intent.md 5.1, 5.2).

The generator builds a ``CreditEvent`` first, computes the ground truth from it and the book, then
renders text. All v0 events are announced facts: no rumours, no status field. The schema is a strict
subset of the full spec's, so later versions extend it rather than replace it.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Family = Literal["capital_structure", "m_and_a", "macro_markets", "other"]
EventType = Literal[
    "share_buyback", "acquisition", "divestiture", "fx_move", "irrelevant"
]

# Each type belongs to exactly one family.
FAMILY_OF_TYPE: dict[EventType, Family] = {
    "share_buyback": "capital_structure",
    "acquisition": "m_and_a",
    "divestiture": "m_and_a",
    "fx_move": "macro_markets",
    "irrelevant": "other",
}


class _Attributes(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ShareBuyback(_Attributes):
    type: Literal["share_buyback"]
    funding: Literal["cash", "debt"]
    size_usd_bn: float = Field(gt=0)


class Acquisition(_Attributes):
    type: Literal["acquisition"]
    funding: Literal["cash", "debt", "stock"]
    deal_to_ebitda: float = Field(gt=0)


class Divestiture(_Attributes):
    type: Literal["divestiture"]
    proceeds_use: Literal["debt_paydown"]
    size_usd_bn: float = Field(gt=0)


class FxMove(_Attributes):
    """A currency fall against the dollar: ``pct_vs_usd`` is negative (-20 is a 20% fall)."""

    type: Literal["fx_move"]
    currency: str = Field(min_length=3, max_length=3)
    pct_vs_usd: float = Field(lt=0, ge=-100)


class Irrelevant(_Attributes):
    type: Literal["irrelevant"]


EventAttributes = Annotated[
    ShareBuyback | Acquisition | Divestiture | FxMove | Irrelevant,
    Field(discriminator="type"),
]


class CreditEvent(BaseModel):
    """What happened, in structured form. ``subject_id`` is a company id, or a currency code for ``fx_move``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_id: str = Field(min_length=1)
    family: Family
    type: EventType
    subject_id: str = Field(min_length=1)
    attributes: EventAttributes

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.attributes.type != self.type:
            raise ValueError(
                f"attributes are for {self.attributes.type!r} but the event type is {self.type!r}"
            )
        if FAMILY_OF_TYPE[self.type] != self.family:
            raise ValueError(
                f"type {self.type!r} belongs to family {FAMILY_OF_TYPE[self.type]!r}, not {self.family!r}"
            )
        return self
