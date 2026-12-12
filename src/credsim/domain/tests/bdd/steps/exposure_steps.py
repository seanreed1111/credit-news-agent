"""Steps for ../features/exposure.feature."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError
from pytest_bdd import given, parsers, then, when

from credsim.domain.exposure import RiskParams, ead, ead_by_obligor
from credsim.domain.models import Facility
from credsim.tests.builders import make_facility


@given(
    parsers.parse(
        "the conversion factors are {committed:d}% for commitments and {cancellable:d}% for cancellable lines"
    ),
    target_fixture="params",
)
def conversion_factors(committed: int, cancellable: int) -> RiskParams:
    return RiskParams(
        ccf_committed=Decimal(committed) / 100,
        ccf_cancellable=Decimal(cancellable) / 100,
        neutral_band=Decimal("0.10"),
    )


@given(
    parsers.parse(
        'a "{product}" facility with {committed:d} committed and {drawn:d} drawn'
    ),
    target_fixture="facility",
)
def a_facility(product: str, committed: int, drawn: int) -> Facility:
    return make_facility("f1", "acme", product, committed, drawn)


@when("I compute its exposure", target_fixture="exposure")
def compute_exposure(facility: Facility, params: RiskParams) -> Decimal:
    return ead(facility, params)


@then(parsers.parse("the exposure is {expected:d}"))
def exposure_is(exposure: Decimal, expected: int) -> None:
    assert exposure == Decimal(expected)


@given(
    parsers.parse('the borrower "{borrower}" has these facilities:'),
    target_fixture="borrower_facilities",
)
def borrower_facilities(borrower: str, datatable: list[list[str]]) -> list[Facility]:
    header, *rows = datatable
    return [
        make_facility(
            f"{borrower}-{i}", borrower, **dict(zip(header, row, strict=True))
        )
        for i, row in enumerate(rows)
    ]


@when("I total the exposure by borrower", target_fixture="totals")
def total_exposure(
    borrower_facilities: list[Facility], params: RiskParams
) -> dict[str, Decimal]:
    return dict(ead_by_obligor(borrower_facilities, params))


@then(parsers.parse('the exposure of "{borrower}" is {expected:d}'))
def borrower_exposure(totals: dict[str, Decimal], borrower: str, expected: int) -> None:
    assert totals[borrower] == Decimal(expected)


@then(parsers.parse('"{borrower}" has no exposure entry'))
def no_entry(totals: dict[str, Decimal], borrower: str) -> None:
    assert borrower not in totals


@when(
    parsers.parse(
        'I try to create a "{product}" facility with {committed:d} committed and {drawn:d} drawn'
    ),
    target_fixture="error",
)
def try_facility(product: str, committed: int, drawn: int) -> Exception:
    with pytest.raises(ValidationError) as caught:
        make_facility("f1", "acme", product, committed, drawn)
    return caught.value


@then("the facility is rejected as an unknown product")
def rejected_product(error: Exception) -> None:
    assert isinstance(error, ValidationError)
    assert "product" in str(error)
