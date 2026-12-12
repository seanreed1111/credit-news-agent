"""The overall label for a news item (docs/intent.md section 5.3).

Arithmetic, not judgement, so the ground truth and every analyst share it:
``net = sum(sign(direction) x EAD)`` over the impacted borrowers. The label is neutral when ``|net|`` is
under the neutral band of their total exposure (or nobody is impacted), otherwise the sign of ``net``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import Decimal

from credsim.domain.exposure import RiskParams, ead_by_obligor, exposure_table
from credsim.domain.models import Direction, Facility

_SIGN = {"positive": 1, "negative": -1, "neutral": 0}


def overall_label(
    directions: Mapping[str, str],
    exposure: Mapping[str, Decimal],
    *,
    neutral_band: Decimal,
) -> Direction:
    """Label from per-borrower directions and exposures.

    Neutral borrowers count toward the total, so they can dilute a small net into the band. "Under the
    band" is strict: a net exactly at the band is not neutral, except a net of exactly zero, which has no
    sign and is neutral even with a band of zero. A borrower with no entry in ``exposure`` is an error
    (``KeyError`` naming it), not an exposure of zero.
    """
    net = Decimal(0)
    total = Decimal(0)
    for obligor_id, direction in directions.items():
        if direction not in _SIGN:
            raise ValueError(f"{obligor_id}: unknown direction {direction!r}")
        if obligor_id not in exposure:
            raise KeyError(f"{obligor_id}: no exposure on record")
        amount = exposure[obligor_id]
        total += amount
        net += _SIGN[direction] * amount
    if total == 0 or net == 0 or abs(net) < neutral_band * total:
        return "neutral"
    return "positive" if net > 0 else "negative"


def overall_from_facilities(
    directions: Mapping[str, str], facilities: Iterable[Facility], params: RiskParams
) -> Direction:
    """``overall_label`` with the exposure worked out from the borrowers' facilities.

    What both analysts call. A borrower with no facility counts as zero exposure (``exposure_table``).
    """
    totals = ead_by_obligor(facilities, params)
    return overall_label(
        directions,
        exposure_table(directions, totals),
        neutral_band=params.neutral_band,
    )
