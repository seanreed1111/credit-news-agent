"""The word list of the keyword baseline, one headline at a time."""

from __future__ import annotations

import pytest

from credsim.adapters.analysts.keyword_baseline import (
    KeywordBaselineAnalyst,
    read_headline,
)
from credsim.domain.models import Direction
from credsim.tests.builders import DEFAULT_PARAMS, make_counterparty, make_news_item
from credsim.tests.fakes import InMemoryPortfolio


@pytest.mark.parametrize(
    ("headline", "expected"),
    [
        ("Apple to buy back $20bn of its shares", "positive"),
        ("Apple buys back shares", "positive"),
        ("Apple is buying back shares", "positive"),
        ("Siemens to acquire a software maker", "positive"),
        ("Siemens acquired a rival", "positive"),
        ("Toyota posts record profit", "positive"),
        ("Toyota posts RECORD profit", "positive"),
        ("Brazil's real fell 20%", "negative"),
        ("Shell cut its dividend", "negative"),
        ("Shell cuts its dividend", "negative"),
        ("Shell reports a loss", "negative"),
        ("Shell reports losses", "negative"),
        ("Shell will sell a refinery", "neutral"),
        ("", "neutral"),
        ("Toyota posts record loss", "neutral"),  # one of each cancels out
        ("Record buyback after record profit", "positive"),
        ("Fell, cut, and a loss: record", "negative"),
    ],
)
def test_the_headline_decides(headline: str, expected: Direction) -> None:
    assert read_headline(headline)[0] == expected


@pytest.mark.parametrize(
    "headline",
    [
        "Recorded sales grew",  # "recorded" is not "record"
        "Scuttled deal",  # "cut" inside a word
        "Cutlery maker opens plant",
        "Acquirer unnamed",
        "Fellow shareholders meet",
        "Lossless compression",
    ],
)
def test_words_match_whole_words_only(headline: str) -> None:
    assert read_headline(headline)[0] == "neutral"


def test_the_reason_names_the_word_that_decided() -> None:
    _, reason = read_headline("Shell cut its dividend")
    assert '"cut"' in reason


def test_a_tie_says_why_it_is_neutral() -> None:
    direction, reason = read_headline("Toyota posts record loss")
    assert direction == "neutral"
    assert "cancel" in reason


def test_only_the_headline_is_read_not_the_body() -> None:
    portfolio = InMemoryPortfolio(
        counterparties=[make_counterparty("acme", name="Acme", aliases=["Acme"])]
    )
    item = make_news_item(
        "[SIMULATED] Acme opens a plant", body="Shares fell and it posted a loss."
    )
    assessment = KeywordBaselineAnalyst(portfolio, DEFAULT_PARAMS).assess(item)
    assert assessment.impacts[0].direction == "neutral"


def test_a_body_that_names_a_company_still_links_it() -> None:
    portfolio = InMemoryPortfolio(
        counterparties=[make_counterparty("acme", name="Acme", aliases=["Acme"])]
    )
    item = make_news_item("[SIMULATED] Quiet day", body="Acme did not comment.")
    assessment = KeywordBaselineAnalyst(portfolio, DEFAULT_PARAMS).assess(item)
    assert [i.obligor_id for i in assessment.impacts] == ["acme"]
