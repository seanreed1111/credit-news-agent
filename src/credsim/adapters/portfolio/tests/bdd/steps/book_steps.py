"""Steps for ../features/book.feature."""

from __future__ import annotations

from pytest_bdd import parsers, then

from credsim.domain.exposure import RiskParams
from credsim.ports import PortfolioRepository
from credsim.tests.bdd.steps.common_steps import seed_exposure
from credsim.tests.builders import ids


def _all_facilities(portfolio: PortfolioRepository):
    return [f for c in portfolio.counterparties() for f in portfolio.facilities(c.id)]


def _company(portfolio: PortfolioRepository, cid: str):
    return next(c for c in portfolio.counterparties() if c.id == cid)


@then(parsers.parse("the book has these companies: {csv}"))
def book_companies(portfolio: PortfolioRepository, csv: str) -> None:
    assert sorted(c.id for c in portfolio.counterparties()) == ids(csv)


@then(parsers.parse("the book has these countries: {csv}"))
def book_countries(portfolio: PortfolioRepository, csv: str) -> None:
    assert sorted(c.iso3 for c in portfolio.countries()) == ids(csv)


@then(parsers.parse("the book has between {lo:d} and {hi:d} facilities"))
def facility_count(portfolio: PortfolioRepository, lo: int, hi: int) -> None:
    assert lo <= len(_all_facilities(portfolio)) <= hi


@then("every company has at least one facility")
def every_company_has_facility(portfolio: PortfolioRepository) -> None:
    assert all(portfolio.facilities(c.id) for c in portfolio.counterparties())


@then(parsers.parse('some facility in the book is a "{product}"'))
def some_facility_is(portfolio: PortfolioRepository, product: str) -> None:
    assert product in {f.product for f in _all_facilities(portfolio)}


@then(parsers.parse('"{cid}" has a "{product}" facility'))
def company_has_product(portfolio: PortfolioRepository, cid: str, product: str) -> None:
    assert product in {f.product for f in portfolio.facilities(cid)}


@then(parsers.parse('"{alias}" is an alias of "{cid}"'))
def is_alias(portfolio: PortfolioRepository, alias: str, cid: str) -> None:
    assert alias in _company(portfolio, cid).aliases


@then(parsers.parse('"{alias}" is an alias of the country "{iso3}"'))
def is_country_alias(portfolio: PortfolioRepository, alias: str, iso3: str) -> None:
    country = next(c for c in portfolio.countries() if c.iso3 == iso3)
    assert alias in country.aliases


@then("every currency mix of every company sums to 1")
def mixes_sum_to_one(portfolio: PortfolioRepository) -> None:
    for c in portfolio.counterparties():
        for mix in (c.revenue_currency_mix, c.cost_currency_mix, c.debt_currency_mix):
            assert abs(sum(mix.values()) - 1.0) < 0.001, (c.id, mix)


@then("every internal rating is between 1 and 10")
def ratings_in_range(portfolio: PortfolioRepository) -> None:
    assert all(1 <= c.internal_rating <= 10 for c in portfolio.counterparties())


@then(
    parsers.parse(
        '"{cid}" has at least {rev:g} of revenue in "{rev_ccy}" and at least {cost:g} of costs in "{cost_ccy}"'
    )
)
def exporter_mix(
    portfolio: PortfolioRepository,
    cid: str,
    rev: float,
    rev_ccy: str,
    cost: float,
    cost_ccy: str,
) -> None:
    c = _company(portfolio, cid)
    assert c.revenue_currency_mix.get(rev_ccy, 0) >= rev
    assert c.cost_currency_mix.get(cost_ccy, 0) >= cost


@then(
    parsers.parse(
        '"{cid}" has at least {rev:g} of revenue in "{ccy}" and no debt in "{debt_ccy}"'
    )
)
def hurt_mix(
    portfolio: PortfolioRepository, cid: str, rev: float, ccy: str, debt_ccy: str
) -> None:
    c = _company(portfolio, cid)
    assert c.revenue_currency_mix.get(ccy, 0) >= rev
    assert c.debt_currency_mix.get(debt_ccy, 0) == 0


@then(
    parsers.parse(
        '"{cid}" has at least {cost:g} of costs in "{ccy}" and less than {rev:g} of revenue in "{rev_ccy}"'
    )
)
def helped_mix(
    portfolio: PortfolioRepository,
    cid: str,
    cost: float,
    ccy: str,
    rev: float,
    rev_ccy: str,
) -> None:
    c = _company(portfolio, cid)
    assert c.cost_currency_mix.get(ccy, 0) >= cost
    assert c.revenue_currency_mix.get(rev_ccy, 0) < rev


@then(parsers.parse('the exposure to "{a}" is larger than the exposure to "{b}"'))
def exposure_larger(
    portfolio: PortfolioRepository, params: RiskParams, a: str, b: str
) -> None:
    exposure = seed_exposure(portfolio, params)
    assert exposure[a] > exposure[b]


@then(parsers.parse('the facilities of "{cid}" are empty'))
def no_facilities(portfolio: PortfolioRepository, cid: str) -> None:
    assert portfolio.facilities(cid) == []
