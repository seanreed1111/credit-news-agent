"""Properties of the generator that must hold for every seed, not just the ones in the features."""

from __future__ import annotations

import re

import pytest

from credsim.adapters.news.simulated import SimulatedNewsSource
from credsim.adapters.portfolio.yaml_repo import YamlPortfolio
from credsim.domain.linking import find_candidates
from credsim.domain.models import NewsItem
from credsim.tests.builders import DEFAULT_PARAMS, item_text
from credsim.tests.fakes import InMemoryPortfolio
from credsim.tests.paths import SEED_DIR

SEEDS = list(range(40))
ITEMS = 60

FORBIDDEN_WORDS = [
    "lender",
    "lenders",
    "creditor",
    "creditors",
    "bondholder",
    "bondholders",
    "credit quality",
    "credit rating",
    "credit risk",
    "Tim Cook",
    "Cook",
    "Wael Sawan",
    "Sawan",
    "Roland Busch",
    "Busch",
    "Akio Toyoda",
    "Toyoda",
    "Michel Doukeris",
    "Doukeris",
    "Gustavo Pimenta",
    "Pimenta",
]


@pytest.fixture(scope="module")
def book() -> YamlPortfolio:
    return YamlPortfolio(SEED_DIR)


def _source(book: YamlPortfolio, seed: int) -> SimulatedNewsSource:
    return SimulatedNewsSource(book, seed=seed, params=DEFAULT_PARAMS)


def _rules(source: SimulatedNewsSource, item: NewsItem) -> set[str]:
    truth = source.ground_truth(item.item_id)
    assert truth is not None
    return {i.rule_code for i in truth.impacts}


@pytest.mark.parametrize("seed", SEEDS)
def test_no_seed_ever_draws_an_event_the_rules_refuse(
    book: YamlPortfolio, seed: int
) -> None:
    # `evaluate` raises for a combination with no rule; fetching must never hit one.
    items = list(_source(book, seed).fetch(ITEMS))
    assert len(items) == ITEMS


@pytest.mark.parametrize("seed", SEEDS)
def test_the_first_six_cover_every_scenario_once(
    book: YamlPortfolio, seed: int
) -> None:
    source = _source(book, seed)
    first_six = list(source.fetch(6))
    rule_sets = [_rules(source, i) for i in first_six]
    for rule in (
        "BUYBACK_DEBT_FUNDED",
        "BUYBACK_CASH_FUNDED",
        "ACQ_DEBT_FUNDED_LEVERAGE_UP",
        "DIVEST_DEBT_PAYDOWN",
    ):
        assert sum(rule in rules for rules in rule_sets) == 1, rule
    both = {"FX_DEVAL_EXPORTER_MARGIN_UP", "FX_DEVAL_HARD_CCY_DEBT"}
    assert sum(both <= rules for rules in rule_sets) == 1
    assert sum(not rules for rules in rule_sets) == 1


@pytest.mark.parametrize("seed", SEEDS)
def test_the_text_links_exactly_the_borrowers_the_answer_names(
    book: YamlPortfolio, seed: int
) -> None:
    source = _source(book, seed)
    for item in source.fetch(ITEMS):
        linked = {
            c.obligor_id
            for c in find_candidates(
                item_text(item), book.counterparties(), book.countries()
            )
        }
        truth = source.ground_truth(item.item_id)
        assert truth is not None
        assert linked == {i.obligor_id for i in truth.impacts}, item.headline


@pytest.mark.parametrize("seed", SEEDS)
def test_no_text_names_a_person_or_the_lenders_side(
    book: YamlPortfolio, seed: int
) -> None:
    for item in _source(book, seed).fetch(ITEMS):
        text = item_text(item)
        for word in FORBIDDEN_WORDS:
            assert not re.search(rf"\b{re.escape(word)}\b", text, re.IGNORECASE), (
                word,
                item.headline,
            )


@pytest.mark.parametrize("seed", SEEDS[:10])
def test_a_longer_fetch_starts_with_the_shorter_one(
    book: YamlPortfolio, seed: int
) -> None:
    short = [i.model_dump() for i in _source(book, seed).fetch(10)]
    long = [i.model_dump() for i in _source(book, seed).fetch(40)]
    assert long[:10] == short


@pytest.mark.parametrize("seed", SEEDS[:10])
def test_fetching_twice_from_one_source_gives_the_same_items(
    book: YamlPortfolio, seed: int
) -> None:
    source = _source(book, seed)
    assert list(source.fetch(20)) == list(source.fetch(20))


def test_item_ids_differ_between_seeds(book: YamlPortfolio) -> None:
    ids_42 = {i.item_id for i in _source(book, 42).fetch(10)}
    ids_43 = {i.item_id for i in _source(book, 43).fetch(10)}
    assert ids_42.isdisjoint(ids_43)


def test_a_negative_limit_is_refused(book: YamlPortfolio) -> None:
    with pytest.raises(ValueError, match="negative"):
        _source(book, 1).fetch(-1)


def test_the_real_falls_item_nets_negative_because_ab_inbev_is_the_bigger_exposure(
    book: YamlPortfolio,
) -> None:
    # docs/intent.md section 5.4: Vale is helped, AB InBev hurt, and the overall label is negative.
    for seed in SEEDS:
        source = _source(book, seed)
        for item in source.fetch(ITEMS):
            if "FX_DEVAL_HARD_CCY_DEBT" in _rules(source, item):
                truth = source.ground_truth(item.item_id)
                assert truth is not None
                assert truth.overall == "negative", (seed, item.headline)


def test_later_items_include_both_currencies_and_every_funding(
    book: YamlPortfolio,
) -> None:
    source = _source(book, 42)
    items = list(source.fetch(200))
    text = " ".join(item_text(i) for i in items)
    assert "Brazil" in text
    assert "Japan" in text
    codes = set().union(*(_rules(source, i) for i in items))
    assert {"ACQ_NO_NEW_DEBT", "FX_DEVAL_EXPORTER_MARGIN_UP"} <= codes


def test_an_empty_book_is_refused(book: YamlPortfolio) -> None:
    with pytest.raises(ValueError, match="no companies"):
        SimulatedNewsSource(InMemoryPortfolio(), seed=1, params=DEFAULT_PARAMS)
