"""Find the borrowers a news item touches (docs/intent.md section 6, node ``find_exposed``).

Deterministic and shared by both analysts, so they differ only in judgement. A company named in the text
is a ``direct`` candidate. A named country adds every company domiciled or operating there as a
``country`` candidate, unless that company is already direct.

Matching is on whole words. Names match in any case; a ticker (a short all-capitals alias such as ``BUD``
or ``TM``) matches only in capitals, so "a flower bud" does not link AB InBev.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from credsim.domain.models import Counterparty, Country, NewsItem

Link = Literal["direct", "country"]

_MAX_TICKER_LENGTH = 5


@dataclass(frozen=True, slots=True)
class Candidate:
    obligor_id: str
    link: Link
    why_linked: str


def linkable_text(item: NewsItem) -> str:
    """The text both analysts match against the book: the headline, a newline, the body."""
    return f"{item.headline}\n{item.body}"


def find_candidates(
    text: str,
    counterparties: Sequence[Counterparty],
    countries: Sequence[Country],
) -> list[Candidate]:
    """Candidates in book order, direct ones first. Each company appears at most once."""
    candidates: list[Candidate] = []
    listed: set[str] = set()

    for company in counterparties:
        matched = _first_match(text, [company.name, *company.aliases])
        if matched is not None:
            listed.add(company.id)
            candidates.append(
                Candidate(
                    obligor_id=company.id,
                    link="direct",
                    why_linked=f'{company.name} is named in the text as "{matched}"',
                )
            )

    for country in countries:
        matched = _first_match(text, [country.name, *country.aliases])
        if matched is None:
            continue
        for company in counterparties:
            if company.id in listed:
                continue
            tie = _country_tie(company, country)
            if tie is None:
                continue
            listed.add(company.id)  # linked through two countries: still listed once
            candidates.append(
                Candidate(
                    obligor_id=company.id,
                    link="country",
                    why_linked=f'the text names {country.name} ("{matched}") and {company.name} {tie}',
                )
            )
    return candidates


def _country_tie(company: Counterparty, country: Country) -> str | None:
    if company.domicile == country.iso3:
        return f"is domiciled in {country.name}"
    if any(op.country == country.iso3 for op in company.operations):
        return f"operates in {country.name}"
    return None


def _first_match(text: str, names: Sequence[str]) -> str | None:
    """The text of the first name found in ``text`` as a whole word, or ``None``."""
    for name in names:
        if _is_ticker(name):
            found = re.search(_word_pattern(name), text)
        else:
            found = re.search(_word_pattern(name), text, re.IGNORECASE)
        if found is not None:
            return found.group(0)
    return None


def _is_ticker(name: str) -> bool:
    return name.isupper() and len(name) <= _MAX_TICKER_LENGTH and " " not in name


def _word_pattern(name: str) -> str:
    words = r"\s+".join(re.escape(part) for part in name.split())
    return rf"(?<!\w){words}(?!\w)"
