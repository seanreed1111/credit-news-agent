"""Steps for ../features/rules/*.feature; the book tests reuse them for the rule scenarios."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest
from pydantic import ValidationError
from pytest_bdd import given, parsers, then, when

from credsim.domain.aggregate import overall_label
from credsim.domain.exposure import RiskParams
from credsim.domain.models import Counterparty, Country, TruthImpact
from credsim.domain.rules import evaluate
from credsim.domain.taxonomy import CreditEvent
from credsim.ports import PortfolioRepository
from credsim.tests.bdd.steps.common_steps import seed_exposure
from credsim.tests.builders import make_counterparty, make_country, make_event


@dataclass
class TestBook:
    __test__ = False  # not a pytest test class

    counterparties: list[Counterparty] = field(default_factory=list)
    countries: list[Country] = field(default_factory=list)

    def replace(self, cp: Counterparty) -> None:
        self.counterparties = [c for c in self.counterparties if c.id != cp.id] + [cp]

    def get(self, cid: str) -> Counterparty:
        return next(c for c in self.counterparties if c.id == cid)


@pytest.fixture
def book() -> TestBook:
    return TestBook()


@given(parsers.parse('the country "{iso3}" uses the currency "{currency}"'))
def a_country(book: TestBook, iso3: str, currency: str) -> None:
    book.countries.append(make_country(iso3, currency))


@given(parsers.parse('a book company "{cid}" domiciled in "{iso3}"'))
def a_company(book: TestBook, cid: str, iso3: str) -> None:
    book.replace(make_counterparty(cid, domicile=iso3))


@given(
    parsers.parse(
        'the company "{cid}" has {revenue:g} of revenue, {cost:g} of costs and {debt:g} of debt in "{currency}"'
    )
)
def company_mix(
    book: TestBook, cid: str, revenue: float, cost: float, debt: float, currency: str
) -> None:
    current = book.get(cid)
    book.replace(
        make_counterparty(
            cid,
            domicile=current.domicile,
            revenue={currency: revenue},
            cost={currency: cost},
            debt={currency: debt},
        )
    )


@given(parsers.parse('the company "{cid}" operates in "{iso3}"'))
def company_operates(book: TestBook, cid: str, iso3: str) -> None:
    current = book.get(cid)
    book.replace(
        make_counterparty(cid, domicile=current.domicile, operations=[(iso3, 0.5)])
    )


# --- events --------------------------------------------------------------------------------------


@given(
    parsers.parse(
        'a share buyback by "{cid}" funded by "{funding}" of {size:g} billion dollars'
    ),
    target_fixture="event",
)
def buyback_event(cid: str, funding: str, size: float) -> CreditEvent:
    return make_event("share_buyback", cid, funding=funding, size_usd_bn=size)


@when(
    parsers.parse(
        'I try to build a share buyback by "{cid}" funded by "{funding}" of {size:g} billion dollars'
    ),
    target_fixture="error",
)
def try_buyback_event(cid: str, funding: str, size: float) -> Exception:
    with pytest.raises(ValidationError) as caught:
        make_event("share_buyback", cid, funding=funding, size_usd_bn=size)
    return caught.value


@given(
    parsers.parse(
        'an acquisition by "{cid}" funded by "{funding}" at {multiple:g} times EBITDA'
    ),
    target_fixture="event",
)
def acquisition_event(cid: str, funding: str, multiple: float) -> CreditEvent:
    return make_event("acquisition", cid, funding=funding, deal_to_ebitda=multiple)


@given(
    parsers.parse(
        'an asset sale by "{cid}" of {size:g} billion dollars with the proceeds used to pay down debt'
    ),
    target_fixture="event",
)
def divestiture_event(cid: str, size: float) -> CreditEvent:
    return make_event("divestiture", cid, proceeds_use="debt_paydown", size_usd_bn=size)


@when(
    parsers.parse(
        'I try to build an asset sale by "{cid}" of {size:g} billion dollars with the proceeds used for "{use}"'
    ),
    target_fixture="error",
)
def try_divestiture_event(cid: str, size: float, use: str) -> Exception:
    with pytest.raises(ValidationError) as caught:
        make_event("divestiture", cid, proceeds_use=use, size_usd_bn=size)
    return caught.value


@given(
    parsers.parse('a fall of {pct:g}% in the currency "{currency}"'),
    target_fixture="event",
)
def fx_event(pct: float, currency: str) -> CreditEvent:
    return make_event("fx_move", currency, currency=currency, pct_vs_usd=-pct)


@then("the event is rejected")
def event_rejected(error: Exception) -> None:
    assert isinstance(error, ValidationError)


# --- applying the rules --------------------------------------------------------------------------


@when("the ground-truth rules are applied", target_fixture="impacts")
def apply_rules(event: CreditEvent, book: TestBook) -> list[TruthImpact]:
    return evaluate(event, book.counterparties, book.countries)


@when("the ground-truth rules are applied to the seed book", target_fixture="impacts")
def apply_rules_to_seed(
    event: CreditEvent, portfolio: PortfolioRepository
) -> list[TruthImpact]:
    return evaluate(event, portfolio.counterparties(), portfolio.countries())


@when("I try to apply the ground-truth rules", target_fixture="error")
def try_apply_rules(event: CreditEvent, book: TestBook) -> Exception:
    with pytest.raises(ValueError) as caught:
        evaluate(event, book.counterparties, book.countries)
    return caught.value


@then("the rules refuse the event")
def rules_refuse(error: Exception) -> None:
    assert isinstance(error, ValueError)


@then(parsers.parse('"{cid}" is "{direction}" under the rule "{rule}"'))
def impact_is(impacts: list[TruthImpact], cid: str, direction: str, rule: str) -> None:
    mine = [i for i in impacts if i.obligor_id == cid]
    assert len(mine) == 1, f"expected one impact for {cid}, got {mine}"
    assert (mine[0].direction, mine[0].rule_code) == (direction, rule)


@then(parsers.parse('only "{cid}" is impacted'))
def only_impacted(impacts: list[TruthImpact], cid: str) -> None:
    assert [i.obligor_id for i in impacts] == [cid]


@then(parsers.parse('"{cid}" is not impacted'))
def not_impacted(impacts: list[TruthImpact], cid: str) -> None:
    assert cid not in [i.obligor_id for i in impacts]


@then("nobody is impacted")
def nobody_impacted(impacts: list[TruthImpact]) -> None:
    assert list(impacts) == []


@then(parsers.parse('the overall label for those impacts is "{expected}"'))
def overall_for_impacts(
    impacts: list[TruthImpact],
    portfolio: PortfolioRepository,
    params: RiskParams,
    expected: str,
) -> None:
    exposure = seed_exposure(portfolio, params)
    directions = {i.obligor_id: i.direction for i in impacts}
    assert (
        overall_label(directions, exposure, neutral_band=params.neutral_band)
        == expected
    )
