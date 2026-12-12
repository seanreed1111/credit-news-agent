"""``exposure_table`` and ``overall_from_facilities``: the shared exposure handling around ``overall_label``."""

from __future__ import annotations

from decimal import Decimal

import pytest

from credsim.domain.aggregate import overall_from_facilities, overall_label
from credsim.domain.exposure import exposure_table
from credsim.tests.builders import DEFAULT_PARAMS, make_facility


def test_exposure_table_fills_zero_for_a_borrower_with_no_facility() -> None:
    table = exposure_table(["a", "b"], {"a": Decimal(5)})
    assert table == {"a": Decimal(5), "b": Decimal(0)}


def test_exposure_table_keeps_only_the_borrowers_asked_for() -> None:
    table = exposure_table(["a"], {"a": Decimal(5), "z": Decimal(9)})
    assert list(table) == ["a"]


def test_overall_from_facilities_weights_by_exposure() -> None:
    facilities = [
        make_facility("f1", "big", "term_loan", 300, 300),
        make_facility("f2", "small", "term_loan", 100, 100),
    ]
    label = overall_from_facilities(
        {"big": "negative", "small": "positive"}, facilities, DEFAULT_PARAMS
    )
    assert label == "negative"  # net -200 of 400 is 50%


def test_overall_from_facilities_uses_the_conversion_factors() -> None:
    # A revolver with nothing drawn counts at 40% of the commitment: 100 x 0.4 = 40 of exposure,
    # against a fully drawn 100. Net -60 of 140 is far above the band.
    facilities = [
        make_facility("f1", "undrawn", "revolver", 100, 0),
        make_facility("f2", "drawn", "term_loan", 100, 100),
    ]
    label = overall_from_facilities(
        {"undrawn": "positive", "drawn": "negative"}, facilities, DEFAULT_PARAMS
    )
    assert label == "negative"


def test_overall_from_facilities_is_neutral_when_nobody_has_exposure() -> None:
    assert (
        overall_from_facilities({"ghost": "negative"}, [], DEFAULT_PARAMS) == "neutral"
    )


def test_overall_from_facilities_still_refuses_an_unknown_direction() -> None:
    with pytest.raises(ValueError, match="bullish"):
        overall_from_facilities({"a": "bullish"}, [], DEFAULT_PARAMS)


@pytest.mark.parametrize("band", ["0", "0.1", "0.5"])
def test_a_net_of_exactly_zero_is_neutral_whatever_the_band(band: str) -> None:
    label = overall_label(
        {"a": "positive", "b": "negative"},
        {"a": Decimal(5), "b": Decimal(5)},
        neutral_band=Decimal(band),
    )
    assert label == "neutral"


@pytest.mark.parametrize(
    ("net_exposure", "expected"),
    [
        (
            "9",
            "positive",
        ),  # 9 of 90 is exactly the 10% band: not under it, so not neutral
        ("8.9", "neutral"),  # just under the band
    ],
)
def test_the_band_is_strict_at_its_edge(net_exposure: str, expected: str) -> None:
    # A single positive borrower and a neutral one that dilutes the total to make the ratio exact.
    exposure = {
        "mover": Decimal(net_exposure),
        "bystander": Decimal(90) - Decimal(net_exposure),
    }
    label = overall_label(
        {"mover": "positive", "bystander": "neutral"},
        exposure,
        neutral_band=Decimal("0.1"),
    )
    assert label == expected


def test_a_band_of_zero_still_labels_any_real_net() -> None:
    exposure = {"a": Decimal(6), "b": Decimal(5)}
    assert (
        overall_label(
            {"a": "positive", "b": "negative"}, exposure, neutral_band=Decimal(0)
        )
        == "positive"
    )
    assert (
        overall_label(
            {"a": "negative", "b": "positive"}, exposure, neutral_band=Decimal(0)
        )
        == "negative"
    )
