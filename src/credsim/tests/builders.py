"""Small constructors for domain objects, so steps stay one-liners. Test code only."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from credsim.domain.exposure import RiskParams
from credsim.domain.models import (
    Assessment,
    Counterparty,
    Country,
    Facility,
    GroundTruth,
    NewsItem,
)
from credsim.domain.taxonomy import CreditEvent

FAMILY_OF_TYPE = {
    "share_buyback": "capital_structure",
    "acquisition": "m_and_a",
    "divestiture": "m_and_a",
    "fx_move": "macro_markets",
    "irrelevant": "other",
}

DEFAULT_PARAMS = RiskParams(
    ccf_committed=Decimal("0.40"),
    ccf_cancellable=Decimal("0.10"),
    neutral_band=Decimal("0.10"),
)

FIXED_TIME = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)


def make_country(
    iso3: str, currency: str, *, name: str | None = None, aliases: Iterable[str] = ()
) -> Country:
    return Country.model_validate(
        {
            "iso3": iso3,
            "name": name or iso3,
            "currency": currency,
            "aliases": list(aliases),
        }
    )


def make_counterparty(
    cid: str,
    *,
    domicile: str = "USA",
    name: str | None = None,
    aliases: Iterable[str] = (),
    operations: Iterable[tuple[str, float]] = (),
    revenue: Mapping[str, float] | None = None,
    cost: Mapping[str, float] | None = None,
    debt: Mapping[str, float] | None = None,
    rating: int = 5,
) -> Counterparty:
    return Counterparty.model_validate(
        {
            "id": cid,
            "name": name or cid,
            "aliases": list(aliases),
            "domicile": domicile,
            "operations": [
                {"country": c, "revenue_share": share} for c, share in operations
            ],
            "revenue_currency_mix": dict(revenue or {}),
            "cost_currency_mix": dict(cost or {}),
            "debt_currency_mix": dict(debt or {}),
            "internal_rating": rating,
        }
    )


def make_facility(
    fid: str,
    obligor_id: str,
    product: str,
    committed: int | str | Decimal,
    drawn: int | str | Decimal,
    currency: str = "USD",
) -> Facility:
    return Facility.model_validate(
        {
            "id": fid,
            "obligor_id": obligor_id,
            "product": product,
            "currency": currency,
            "committed": Decimal(str(committed)),
            "drawn": Decimal(str(drawn)),
        }
    )


def make_event(type_: str, subject_id: str, **attributes: Any) -> CreditEvent:
    return CreditEvent.model_validate(
        {
            "event_id": "evt-1",
            "family": FAMILY_OF_TYPE[type_],
            "type": type_,
            "subject_id": subject_id,
            "attributes": {"type": type_, **attributes},
        }
    )


def make_news_item(
    headline: str, body: str = "Details were not disclosed.", item_id: str = "item-1"
) -> NewsItem:
    return NewsItem.model_validate(
        {
            "item_id": item_id,
            "published_at": FIXED_TIME,
            "headline": headline,
            "body": body,
        }
    )


def item_text(item: NewsItem) -> str:
    """The text both analysts match against the book (contract: headline, newline, body)."""
    return f"{item.headline}\n{item.body}"


def make_assessment(
    item_id: str, analyst: str = "keyword", overall: str = "negative"
) -> Assessment:
    return Assessment.model_validate(
        {
            "item_id": item_id,
            "analyst": analyst,
            "overall": overall,
            "impacts": [
                {"obligor_id": "apple", "direction": overall, "reason": "scripted"}
            ],
        }
    )


def make_truth(overall: str) -> GroundTruth:
    return GroundTruth.model_validate(
        {
            "overall": overall,
            "impacts": [
                {
                    "obligor_id": "apple",
                    "direction": overall,
                    "rule_code": "BUYBACK_DEBT_FUNDED",
                }
            ],
        }
    )


def ids(csv: str) -> list[str]:
    """``"a, b"`` to ``["a", "b"]``; ``"none"`` or empty to ``[]``."""
    parts = [p.strip() for p in csv.split(",") if p.strip()]
    return [] if parts == ["none"] else sorted(parts)
