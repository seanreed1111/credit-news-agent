"""Steps for ../features/linking.feature."""

from __future__ import annotations

from pytest_bdd import parsers, then, when

from credsim.domain.linking import Candidate, find_candidates
from credsim.ports import PortfolioRepository
from credsim.tests.builders import ids


@when(parsers.parse('the text "{text}" is linked'), target_fixture="candidates")
def link_text(portfolio: PortfolioRepository, text: str) -> list[Candidate]:
    return find_candidates(text, portfolio.counterparties(), portfolio.countries())


@then(parsers.parse('the direct candidates are "{expected}"'))
def direct_candidates(candidates: list[Candidate], expected: str) -> None:
    assert sorted(c.obligor_id for c in candidates if c.link == "direct") == ids(
        expected
    )


@then(parsers.parse('the country candidates are "{expected}"'))
def country_candidates(candidates: list[Candidate], expected: str) -> None:
    assert sorted(c.obligor_id for c in candidates if c.link == "country") == ids(
        expected
    )


@then(parsers.parse('"{obligor}" appears once'))
def appears_once(candidates: list[Candidate], obligor: str) -> None:
    assert [c.obligor_id for c in candidates].count(obligor) == 1


@then("there are no candidates")
def no_candidates(candidates: list[Candidate]) -> None:
    assert candidates == []


@then(parsers.parse('every candidate has a reason that mentions "{word}"'))
def reasons_mention(candidates: list[Candidate], word: str) -> None:
    assert candidates
    assert all(word.lower() in c.why_linked.lower() for c in candidates)
