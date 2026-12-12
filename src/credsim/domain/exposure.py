"""Exposure at default for core corporate lending (docs/intent.md section 4.1).

``EAD = drawn + CCF x (committed - drawn)``. The CCFs are the Basel III standardised values and come
from configuration, not from code: 40% on commitments, 10% on lines the bank can cancel at any time.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from credsim.domain.models import Facility, Product

# Products whose undrawn part the bank may cancel unconditionally. Every other v0 product is a commitment.
CANCELLABLE_PRODUCTS: frozenset[Product] = frozenset({Product.OVERDRAFT})


class RiskParams(BaseModel):
    """The numbers that turn a book into exposure and exposure into a label. No defaults: Settings owns them."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ccf_committed: Decimal = Field(ge=0, le=1)
    ccf_cancellable: Decimal = Field(ge=0, le=1)
    neutral_band: Decimal = Field(ge=0, le=1)


def ead(facility: Facility, params: RiskParams) -> Decimal:
    ccf = (
        params.ccf_cancellable
        if facility.product in CANCELLABLE_PRODUCTS
        else params.ccf_committed
    )
    return facility.drawn + ccf * (facility.committed - facility.drawn)


def ead_by_obligor(
    facilities: Iterable[Facility], params: RiskParams
) -> dict[str, Decimal]:
    """Total exposure per borrower. A borrower with no facility has no entry."""
    totals: dict[str, Decimal] = {}
    for facility in facilities:
        totals[facility.obligor_id] = totals.get(facility.obligor_id, Decimal(0)) + ead(
            facility, params
        )
    return totals


def exposure_table(
    obligor_ids: Iterable[str], totals: Mapping[str, Decimal]
) -> dict[str, Decimal]:
    """Exposure for the given borrowers, with zero for one that has no facility.

    ``overall_label`` refuses a borrower missing from its table. The callers that build the table (the
    answer key and both analysts) share this rule: a company in the book with no loan has no exposure.
    """
    return {
        obligor_id: totals.get(obligor_id, Decimal(0)) for obligor_id in obligor_ids
    }
