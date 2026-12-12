"""``CreditAnalyst`` that reads sentiment off the headline (docs/intent.md section 6).

A small word list: "buy back", "acquire", "record" read as positive; "fell", "cut", "loss" as negative.
Whatever the headline says, every borrower the text links to gets that label. It links borrowers with the
same ``find_candidates`` as the real analyst and uses the same overall-label arithmetic, so the two differ
only in judgement. It shows where a sentiment reading goes wrong: good news for a company is not always
good news for its lenders.
"""

from __future__ import annotations

import re

from credsim.domain.aggregate import overall_from_facilities
from credsim.domain.exposure import RiskParams
from credsim.domain.linking import find_candidates, linkable_text
from credsim.domain.models import Assessment, Direction, NewsItem, ObligorImpact
from credsim.ports import PortfolioRepository

NAME = "keyword"

# Whole words, with the few inflections a headline uses.
POSITIVE_WORDS = {
    "buy back": r"buy(?:s|ing)? back",
    "acquire": r"acquir(?:e|es|ed|ing)",
    "record": r"records?",
}
NEGATIVE_WORDS = {
    "fell": r"fell",
    "cut": r"cuts?|cutting",
    "loss": r"loss(?:es)?",
}


class KeywordBaselineAnalyst:
    """Implements ``CreditAnalyst``. Needs no model."""

    name = NAME

    def __init__(self, portfolio: PortfolioRepository, params: RiskParams) -> None:
        self._portfolio = portfolio
        self._params = params

    def assess(self, item: NewsItem) -> Assessment:
        direction, reason = read_headline(item.headline)
        candidates = find_candidates(
            linkable_text(item),
            self._portfolio.counterparties(),
            self._portfolio.countries(),
        )
        impacts = [
            ObligorImpact(obligor_id=c.obligor_id, direction=direction, reason=reason)
            for c in candidates
        ]
        overall = overall_from_facilities(
            {i.obligor_id: i.direction for i in impacts},
            (f for i in impacts for f in self._portfolio.facilities(i.obligor_id)),
            self._params,
        )
        return Assessment(
            item_id=item.item_id, analyst=NAME, impacts=impacts, overall=overall
        )


def read_headline(headline: str) -> tuple[Direction, str]:
    """The direction the word list gives a headline, and why. More positive words than negative reads
    positive, more negative than positive reads negative, anything else neutral."""
    positive = _found(headline, POSITIVE_WORDS)
    negative = _found(headline, NEGATIVE_WORDS)
    if len(positive) > len(negative):
        return "positive", f"the headline says {_quoted(positive)} (a positive word)"
    if len(negative) > len(positive):
        return "negative", f"the headline says {_quoted(negative)} (a negative word)"
    if positive:
        return "neutral", (
            f"positive {_quoted(positive)} and negative {_quoted(negative)} words cancel out"
        )
    return "neutral", "no word from the list in the headline"


def _found(headline: str, words: dict[str, str]) -> list[str]:
    return [
        word
        for word, pattern in words.items()
        if re.search(rf"(?<!\w)(?:{pattern})(?!\w)", headline, re.IGNORECASE)
    ]


def _quoted(words: list[str]) -> str:
    return ", ".join(f'"{w}"' for w in words)
