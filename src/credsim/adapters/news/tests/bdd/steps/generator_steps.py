"""Steps for ../features/generator.feature."""

from __future__ import annotations

import re

from pytest_bdd import given, parsers, then, when

from credsim.adapters.news.simulated import SimulatedNewsSource
from credsim.domain.aggregate import overall_label
from credsim.domain.exposure import RiskParams
from credsim.domain.linking import find_candidates
from credsim.domain.models import GroundTruth, NewsItem
from credsim.ports import LabeledNewsSource, PortfolioRepository
from credsim.tests.bdd.steps.common_steps import seed_exposure
from credsim.tests.builders import item_text

FX_CODES = {
    "FX_DEVAL_HARD_CCY_DEBT",
    "FX_DEVAL_EXPORTER_MARGIN_UP",
    "FX_NO_MISMATCH",
}


def truth_of(source: LabeledNewsSource, item: NewsItem) -> GroundTruth:
    truth = source.ground_truth(item.item_id)
    assert truth is not None, f"no ground truth for {item.item_id}"
    return truth


def codes(truth: GroundTruth) -> set[str]:
    return {i.rule_code for i in truth.impacts}


def _items_with_rule(
    source: LabeledNewsSource, items: list[NewsItem], rule: str
) -> list[NewsItem]:
    return [i for i in items if rule in codes(truth_of(source, i))]


def _words(text: str, term: str) -> bool:
    return re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE) is not None


@given(
    parsers.parse("a simulated news source with seed {seed:d}"), target_fixture="source"
)
def simulated_source(
    portfolio: PortfolioRepository, params: RiskParams, seed: int
) -> LabeledNewsSource:
    return SimulatedNewsSource(portfolio, seed=seed, params=params)


@given(
    parsers.parse("a second simulated news source with seed {seed:d}"),
    target_fixture="source2",
)
def second_source(
    portfolio: PortfolioRepository, params: RiskParams, seed: int
) -> LabeledNewsSource:
    return SimulatedNewsSource(portfolio, seed=seed, params=params)


@when(parsers.parse("I fetch {n:d} items"), target_fixture="items")
def fetch_items(source: LabeledNewsSource, n: int) -> list[NewsItem]:
    return list(source.fetch(n))


@when(parsers.parse("I fetch {n:d} items from each"), target_fixture="pair")
def fetch_from_each(
    source: LabeledNewsSource, source2: LabeledNewsSource, n: int
) -> tuple[list[NewsItem], list[NewsItem]]:
    return list(source.fetch(n)), list(source2.fetch(n))


@then(parsers.parse("I get {n:d} items"))
def got_items(items: list[NewsItem], n: int) -> None:
    assert len(items) == n


@then("the two sets of items are identical, including ids and publication times")
def identical(pair: tuple[list[NewsItem], list[NewsItem]]) -> None:
    first, second = pair
    assert first
    assert [i.model_dump() for i in first] == [i.model_dump() for i in second]


@then("the two sets of headlines differ")
def headlines_differ(pair: tuple[list[NewsItem], list[NewsItem]]) -> None:
    first, second = pair
    assert [i.headline for i in first] != [i.headline for i in second]


@then("all item ids are different")
def ids_unique(items: list[NewsItem]) -> None:
    assert len({i.item_id for i in items}) == len(items)


@then("every publication time has a time zone")
def time_zones(items: list[NewsItem]) -> None:
    assert all(i.published_at.tzinfo is not None for i in items)


@then(parsers.parse('every headline starts with "{prefix}"'))
def headline_prefix(items: list[NewsItem], prefix: str) -> None:
    assert items
    assert all(i.headline.startswith(prefix) for i in items)


@then(parsers.parse('every item has the source "{source_name}"'))
def item_source(items: list[NewsItem], source_name: str) -> None:
    assert all(i.source == source_name for i in items)


@then("every item is flagged as simulated")
def flagged(items: list[NewsItem]) -> None:
    assert all(i.is_simulated for i in items)


# --- scenario coverage ---------------------------------------------------------------------------


def _count(source: LabeledNewsSource, items: list[NewsItem], rule: str) -> int:
    return len(_items_with_rule(source, items, rule))


@then(parsers.parse("exactly {n:d} item is a debt-funded buyback"))
def one_debt_buyback(source: LabeledNewsSource, items: list[NewsItem], n: int) -> None:
    assert _count(source, items, "BUYBACK_DEBT_FUNDED") == n


@then(parsers.parse("exactly {n:d} item is a cash-funded buyback"))
def one_cash_buyback(source: LabeledNewsSource, items: list[NewsItem], n: int) -> None:
    assert _count(source, items, "BUYBACK_CASH_FUNDED") == n


@then(parsers.parse("exactly {n:d} item is a debt-funded acquisition"))
def one_acquisition(source: LabeledNewsSource, items: list[NewsItem], n: int) -> None:
    assert _count(source, items, "ACQ_DEBT_FUNDED_LEVERAGE_UP") == n


@then(parsers.parse("exactly {n:d} item is an asset sale"))
def one_asset_sale(source: LabeledNewsSource, items: list[NewsItem], n: int) -> None:
    assert _count(source, items, "DIVEST_DEBT_PAYDOWN") == n


@then(
    parsers.parse(
        "exactly {n:d} item is a currency fall that helps one borrower and hurts another"
    )
)
def one_currency_fall(source: LabeledNewsSource, items: list[NewsItem], n: int) -> None:
    both = [
        i
        for i in items
        if {"FX_DEVAL_EXPORTER_MARGIN_UP", "FX_DEVAL_HARD_CCY_DEBT"}
        <= codes(truth_of(source, i))
    ]
    assert len(both) == n


@then(parsers.parse("exactly {n:d} item is noise about a company not in the book"))
def one_noise(source: LabeledNewsSource, items: list[NewsItem], n: int) -> None:
    assert len([i for i in items if not truth_of(source, i).impacts]) == n


# --- ground truth --------------------------------------------------------------------------------


@then("every item has a ground truth")
def every_item_has_truth(source: LabeledNewsSource, items: list[NewsItem]) -> None:
    assert items
    assert all(source.ground_truth(i.item_id) is not None for i in items)


@then(parsers.parse('the ground truth for "{item_id}" is missing'))
def truth_missing(source: LabeledNewsSource, item_id: str) -> None:
    assert source.ground_truth(item_id) is None


@then(
    "every ground truth overall label equals the label computed from its impacts and the seed book"
)
def overall_consistent(
    source: LabeledNewsSource,
    items: list[NewsItem],
    portfolio: PortfolioRepository,
    params: RiskParams,
) -> None:
    exposure = seed_exposure(portfolio, params)
    for item in items:
        truth = truth_of(source, item)
        directions = {i.obligor_id: i.direction for i in truth.impacts}
        assert truth.overall == overall_label(
            directions, exposure, neutral_band=params.neutral_band
        ), item.headline


@then(parsers.parse('the noise item has no impacts and the overall answer "{overall}"'))
def noise_item(source: LabeledNewsSource, items: list[NewsItem], overall: str) -> None:
    noise = [i for i in items if not truth_of(source, i).impacts]
    assert len(noise) == 1
    assert truth_of(source, noise[0]).overall == overall


@then("it is a labelled news source")
def is_labelled(source: LabeledNewsSource) -> None:
    assert isinstance(source, LabeledNewsSource)


# --- text ----------------------------------------------------------------------------------------


@then(
    parsers.parse('the item with the rule "{rule}" states a fact matching "{pattern}"')
)
def states_fact(
    source: LabeledNewsSource, items: list[NewsItem], rule: str, pattern: str
) -> None:
    matching = _items_with_rule(source, items, rule)
    assert matching, f"no item with rule {rule} among {len(items)}"
    for item in matching:
        assert re.search(pattern, item_text(item)), item.headline


def _fx_items(source: LabeledNewsSource, items: list[NewsItem]) -> list[NewsItem]:
    return [i for i in items if codes(truth_of(source, i)) & FX_CODES]


@then(
    parsers.parse("every currency fall item states a fall between {lo:d}% and {hi:d}%")
)
def fall_in_range(
    source: LabeledNewsSource, items: list[NewsItem], lo: int, hi: int
) -> None:
    for item in _fx_items(source, items):
        first = re.search(r"(\d+(?:\.\d+)?)\s*%", item_text(item))
        assert first, item.headline
        assert lo <= float(first.group(1)) <= hi, item.headline


@then(parsers.parse("at least {n:d} currency fall item was drawn"))
def some_falls(source: LabeledNewsSource, items: list[NewsItem], n: int) -> None:
    assert len(_fx_items(source, items)) >= n


@then(parsers.parse("no headline or body contains any of: {terms}"))
def no_terms(items: list[NewsItem], terms: str) -> None:
    wanted = [t.strip() for t in terms.split(",") if t.strip()]
    assert items
    for item in items:
        for term in wanted:
            assert not _words(item_text(item), term), (term, item.headline)


@then("every borrower in a ground truth is linked from its item text")
def borrowers_linked(
    source: LabeledNewsSource, items: list[NewsItem], portfolio: PortfolioRepository
) -> None:
    for item in items:
        linked = {
            c.obligor_id
            for c in find_candidates(
                item_text(item), portfolio.counterparties(), portfolio.countries()
            )
        }
        named = {i.obligor_id for i in truth_of(source, item).impacts}
        assert named <= linked, (item.headline, named - linked)


@then("the items about nobody link to nobody")
def nobody_links(
    source: LabeledNewsSource, items: list[NewsItem], portfolio: PortfolioRepository
) -> None:
    quiet = [i for i in items if not truth_of(source, i).impacts]
    assert quiet
    for item in quiet:
        assert (
            find_candidates(
                item_text(item), portfolio.counterparties(), portfolio.countries()
            )
            == []
        ), item.headline
