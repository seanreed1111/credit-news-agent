"""Steps for ../features/aggregation.feature."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, then, when

from credsim.domain.aggregate import overall_label


@dataclass
class Impacted:
    directions: dict[str, str] = field(default_factory=dict)
    exposure: dict[str, Decimal] = field(default_factory=dict)


@pytest.fixture
def impacted() -> Impacted:
    return Impacted()


@given(parsers.parse("the neutral band is {pct:d}%"), target_fixture="band")
def neutral_band(pct: int) -> Decimal:
    return Decimal(pct) / 100


@given(parsers.parse('"{obligor}" is impacted "{direction}" with exposure {amount:d}'))
def impacted_with_exposure(
    impacted: Impacted, obligor: str, direction: str, amount: int
) -> None:
    impacted.directions[obligor] = direction
    impacted.exposure[obligor] = Decimal(amount)


@given(
    parsers.parse('"{obligor}" is impacted "{direction}" with no exposure on record')
)
def impacted_without_exposure(impacted: Impacted, obligor: str, direction: str) -> None:
    impacted.directions[obligor] = direction


@when("the overall label is computed", target_fixture="overall")
def compute_overall(impacted: Impacted, band: Decimal) -> str:
    return overall_label(impacted.directions, impacted.exposure, neutral_band=band)


@when("I try to compute the overall label", target_fixture="error")
def try_compute_overall(impacted: Impacted, band: Decimal) -> Exception:
    with pytest.raises((KeyError, ValueError)) as caught:
        overall_label(impacted.directions, impacted.exposure, neutral_band=band)
    return caught.value


@then(parsers.parse('the overall label is "{expected}"'))
def overall_is(overall: str, expected: str) -> None:
    assert overall == expected


@then(parsers.parse('the computation is refused naming "{obligor}"'))
def refused_naming(error: Exception, obligor: str) -> None:
    assert obligor in str(error)
