"""Ground-truth rules (docs/intent.md section 5.3): plain functions, one per event type.

They read book data only and return the impact on each borrower with a rule code. They never import an
analyst, and no analyst imports them (CLAUDE.md rule 6): the rules exist to produce the hidden answer.
The thresholds are part of the definition of the answer, so they are constants here, not settings.
"""

from __future__ import annotations

from collections.abc import Sequence

from credsim.domain.models import Counterparty, Country, Direction, TruthImpact
from credsim.domain.taxonomy import (
    Acquisition,
    CreditEvent,
    Divestiture,
    FxMove,
    Irrelevant,
    ShareBuyback,
)

BUYBACK_DEBT_FUNDED = "BUYBACK_DEBT_FUNDED"
BUYBACK_CASH_FUNDED = "BUYBACK_CASH_FUNDED"
ACQ_DEBT_FUNDED_LEVERAGE_UP = "ACQ_DEBT_FUNDED_LEVERAGE_UP"
ACQ_NO_NEW_DEBT = "ACQ_NO_NEW_DEBT"
DIVEST_DEBT_PAYDOWN = "DIVEST_DEBT_PAYDOWN"
FX_DEVAL_HARD_CCY_DEBT = "FX_DEVAL_HARD_CCY_DEBT"
FX_DEVAL_EXPORTER_MARGIN_UP = "FX_DEVAL_EXPORTER_MARGIN_UP"
FX_NO_MISMATCH = "FX_NO_MISMATCH"

# A deal at least this many times a year's EBITDA is "large": debt funding it raises leverage.
LARGE_DEAL_TO_EBITDA = 1.0
# Currency-mix thresholds of the FX rules.
HARD_DEBT_REVENUE_SHARE = 0.2
EXPORTER_COST_SHARE = 0.3
EXPORTER_REVENUE_SHARE = 0.2


def evaluate(
    event: CreditEvent,
    counterparties: Sequence[Counterparty],
    countries: Sequence[Country],
) -> list[TruthImpact]:
    """The ground-truth impact of ``event`` on the book, in book order.

    News about a company that is not in the book impacts nobody. A combination no rule covers (a debt
    funded acquisition under one year's EBITDA, a cash funded one at or over it) raises ``ValueError``
    rather than guessing; the generator never produces them.
    """
    attributes = event.attributes
    if isinstance(attributes, Irrelevant):
        return []
    if isinstance(attributes, FxMove):
        return _fx_move(attributes, counterparties, countries)
    if not any(c.id == event.subject_id for c in counterparties):
        return []
    if isinstance(attributes, ShareBuyback):
        return [_buyback(event.subject_id, attributes)]
    if isinstance(attributes, Acquisition):
        return [_acquisition(event.subject_id, attributes)]
    if isinstance(attributes, Divestiture):
        return [
            TruthImpact(
                obligor_id=event.subject_id,
                direction="positive",
                rule_code=DIVEST_DEBT_PAYDOWN,
            )
        ]
    raise AssertionError(f"unhandled event attributes: {attributes!r}")


def _buyback(subject_id: str, attributes: ShareBuyback) -> TruthImpact:
    if attributes.funding == "debt":
        return TruthImpact(
            obligor_id=subject_id, direction="negative", rule_code=BUYBACK_DEBT_FUNDED
        )
    return TruthImpact(
        obligor_id=subject_id, direction="neutral", rule_code=BUYBACK_CASH_FUNDED
    )


def _acquisition(subject_id: str, attributes: Acquisition) -> TruthImpact:
    large = attributes.deal_to_ebitda >= LARGE_DEAL_TO_EBITDA
    if attributes.funding == "debt":
        if not large:
            raise ValueError(
                f"no rule for a debt-funded acquisition under {LARGE_DEAL_TO_EBITDA}x EBITDA "
                f"(deal_to_ebitda={attributes.deal_to_ebitda})"
            )
        return TruthImpact(
            obligor_id=subject_id,
            direction="negative",
            rule_code=ACQ_DEBT_FUNDED_LEVERAGE_UP,
        )
    if attributes.funding == "cash" and large:
        raise ValueError(
            f"no rule for a cash-funded acquisition at or over {LARGE_DEAL_TO_EBITDA}x EBITDA "
            f"(deal_to_ebitda={attributes.deal_to_ebitda})"
        )
    return TruthImpact(
        obligor_id=subject_id, direction="neutral", rule_code=ACQ_NO_NEW_DEBT
    )


def _fx_move(
    attributes: FxMove,
    counterparties: Sequence[Counterparty],
    countries: Sequence[Country],
) -> list[TruthImpact]:
    """A currency fall: judge every company in the book that has operations, revenue or costs in it."""
    currency = attributes.currency
    countries_using = {c.iso3 for c in countries if c.currency == currency}
    impacts: list[TruthImpact] = []
    for company in counterparties:
        revenue = company.revenue_currency_mix.get(currency, 0.0)
        cost = company.cost_currency_mix.get(currency, 0.0)
        debt = company.debt_currency_mix.get(currency, 0.0)
        operates_there = any(op.country in countries_using for op in company.operations)
        if not (operates_there or revenue > 0 or cost > 0):
            continue
        direction: Direction
        if revenue >= HARD_DEBT_REVENUE_SHARE and debt < revenue:
            direction, rule = "negative", FX_DEVAL_HARD_CCY_DEBT
        elif cost >= EXPORTER_COST_SHARE and revenue < EXPORTER_REVENUE_SHARE:
            direction, rule = "positive", FX_DEVAL_EXPORTER_MARGIN_UP
        else:
            direction, rule = "neutral", FX_NO_MISMATCH
        impacts.append(
            TruthImpact(obligor_id=company.id, direction=direction, rule_code=rule)
        )
    return impacts
