"""Steps for ../features/langgraph_analyst.feature and keyword_baseline.feature."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, then, when
from structlog.typing import EventDict

from credsim.adapters.analysts.keyword_baseline import KeywordBaselineAnalyst
from credsim.adapters.analysts.langgraph_analyst import LangGraphAnalyst
from credsim.adapters.news.tests.bdd.steps.generator_steps import truth_of
from credsim.contracts import LlmRequest
from credsim.domain.exposure import RiskParams
from credsim.domain.models import Assessment, NewsItem
from credsim.ports import CreditAnalyst, LabeledNewsSource, PortfolioRepository
from credsim.tests.builders import ids, make_news_item
from credsim.tests.fakes import FakeLlmClient


@pytest.fixture
def llm() -> FakeLlmClient:
    """Default model: any call fails the scenario (see FakeLlmClient)."""
    return FakeLlmClient()


@pytest.fixture
def assessments() -> dict[str, Assessment]:
    return {}


@pytest.fixture
def assessed_items() -> list[NewsItem]:
    """Every news item a When step handed to an analyst, oldest first."""
    return []


def _rows(datatable: list[list[str]]) -> list[dict[str, str]]:
    header, *rows = datatable
    return [dict(zip(header, row, strict=True)) for row in rows]


@given("a scripted model that answers:", target_fixture="llm")
def scripted_model(datatable: list[list[str]]) -> FakeLlmClient:
    impacts = [
        {"obligor_id": r["obligor"], "direction": r["direction"], "reason": r["reason"]}
        for r in _rows(datatable)
    ]
    return FakeLlmClient([impacts])


@given("a scripted model with no answers", target_fixture="llm")
def silent_model() -> FakeLlmClient:
    return FakeLlmClient()


@given("a model that replies with text only", target_fixture="llm")
def text_only_model() -> FakeLlmClient:
    return FakeLlmClient(["I cannot rate this item."])


@given("a model that raises an error", target_fixture="llm")
def failing_model() -> FakeLlmClient:
    return FakeLlmClient([RuntimeError("model unavailable")])


def _build(
    kind: str, portfolio: PortfolioRepository, llm: FakeLlmClient, params: RiskParams
) -> CreditAnalyst:
    if kind == "langgraph":
        return LangGraphAnalyst(portfolio, llm, params)
    return KeywordBaselineAnalyst(portfolio, params)


@when(
    parsers.re(
        r'the (?P<kind>langgraph|keyword) analyst assesses the headline "(?P<headline>.+)"'
    ),
    target_fixture="assessment",
)
def assess_headline(
    kind: str,
    headline: str,
    portfolio: PortfolioRepository,
    llm: FakeLlmClient,
    params: RiskParams,
    assessments: dict[str, Assessment],
    assessed_items: list[NewsItem],
    log_events: list[EventDict],
) -> Assessment:
    item = make_news_item(headline)
    assessed_items.append(item)
    result = _build(kind, portfolio, llm, params).assess(item)
    assessments[kind] = result
    return result


@when(
    parsers.parse('the langgraph analyst tries to assess the headline "{headline}"'),
    target_fixture="error",
)
def try_assess(
    headline: str,
    portfolio: PortfolioRepository,
    llm: FakeLlmClient,
    params: RiskParams,
    log_events: list[EventDict],
) -> Exception | None:
    try:
        LangGraphAnalyst(portfolio, llm, params).assess(make_news_item(headline))
    except Exception as exc:  # noqa: BLE001 - the scenario is about any failure
        return exc
    return None


@when("the keyword analyst assesses the same headline", target_fixture="assessment")
def assess_same_headline(
    portfolio: PortfolioRepository,
    params: RiskParams,
    assessments: dict[str, Assessment],
    assessed_items: list[NewsItem],
) -> Assessment:
    result = KeywordBaselineAnalyst(portfolio, params).assess(assessed_items[-1])
    assessments["keyword"] = result
    return result


@then("assessing fails")
def assessing_fails(error: Exception | None) -> None:
    assert error is not None


@then(parsers.parse("the model was called {n:d} time"))
@then(parsers.parse("the model was called {n:d} times"))
def model_calls(llm: FakeLlmClient, n: int) -> None:
    assert len(llm.requests) == n


def _impact(assessment: Assessment, obligor: str):
    mine = [i for i in assessment.impacts if i.obligor_id == obligor]
    assert len(mine) == 1, f"{obligor}: {assessment.impacts}"
    return mine[0]


@then(parsers.parse('"{obligor}" is assessed "{direction}" with the reason "{reason}"'))
def assessed_with_reason(
    assessment: Assessment, obligor: str, direction: str, reason: str
) -> None:
    impact = _impact(assessment, obligor)
    assert impact.direction == direction
    assert reason.lower() in (impact.reason or "").lower()


@then(parsers.parse('"{obligor}" is assessed "{direction:w}"'))
def assessed(assessment: Assessment, obligor: str, direction: str) -> None:
    assert _impact(assessment, obligor).direction == direction


@then(parsers.parse('the overall direction is "{direction}"'))
def overall_direction(assessment: Assessment, direction: str) -> None:
    assert assessment.overall == direction


@then("the assessment has no impacts")
def no_impacts(assessment: Assessment) -> None:
    assert assessment.impacts == []


@then(parsers.parse('the assessment has no impact for "{obligor}"'))
def no_impact_for(assessment: Assessment, obligor: str) -> None:
    assert obligor not in [i.obligor_id for i in assessment.impacts]


@then(parsers.parse('a warning "{event}" was logged for "{obligor}"'))
def warning_logged(log_events: list[EventDict], event: str, obligor: str) -> None:
    assert any(
        e["event"] == event
        and e["log_level"] == "warning"
        and e.get("obligor_id") == obligor
        for e in log_events
    ), log_events


def _request_text(request: LlmRequest) -> str:
    return "\n".join([request.system, *(m.content for m in request.messages)])


@then(parsers.parse('the model request mentions "{text}"'))
def request_mentions(llm: FakeLlmClient, text: str) -> None:
    assert text in _request_text(llm.requests[-1])


@then(parsers.parse('the model request mentions every facility of "{obligor}"'))
def request_mentions_facilities(
    llm: FakeLlmClient, portfolio: PortfolioRepository, obligor: str
) -> None:
    facilities = portfolio.facilities(obligor)
    assert facilities
    text = _request_text(llm.requests[-1])
    assert all(f.id in text for f in facilities)


@then(parsers.parse('the model request mentions the currency mixes of "{obligor}"'))
def request_mentions_mixes(
    llm: FakeLlmClient, portfolio: PortfolioRepository, obligor: str
) -> None:
    company = next(c for c in portfolio.counterparties() if c.id == obligor)
    text = _request_text(llm.requests[-1])
    currencies = {
        *company.revenue_currency_mix,
        *company.cost_currency_mix,
        *company.debt_currency_mix,
    }
    assert currencies
    assert all(ccy in text for ccy in currencies)


@then(parsers.parse("the model request mentions none of: {terms}"))
def request_mentions_none(llm: FakeLlmClient, terms: str) -> None:
    text = _request_text(llm.requests[-1]).lower()
    for term in ids(terms):
        assert term.lower() not in text, term


@then(parsers.parse('the system prompt says "{text}"'))
def system_prompt_says(llm: FakeLlmClient, text: str) -> None:
    assert text.lower() in llm.requests[-1].system.lower()


@then("the request forces a tool call")
def request_forces_tool(llm: FakeLlmClient) -> None:
    assert llm.requests[-1].tool is not None


@then(parsers.parse('the assessment is by the analyst "{name}"'))
def assessed_by(assessment: Assessment, name: str) -> None:
    assert assessment.analyst == name


@then("the assessment is for the item that was assessed")
def assessed_item(assessment: Assessment, assessed_items: list[NewsItem]) -> None:
    assert assessment.item_id == assessed_items[-1].item_id


@then("both assessments cover the same borrowers")
def same_borrowers(assessments: dict[str, Assessment]) -> None:
    left = {i.obligor_id for i in assessments["langgraph"].impacts}
    right = {i.obligor_id for i in assessments["keyword"].impacts}
    assert left == right
    assert left


# --- baseline versus the answer key (uses the generator; the analyst never sees the key) ---------


@when("the keyword analyst assesses each item", target_fixture="baseline")
def baseline_over_items(
    items: list[NewsItem], portfolio: PortfolioRepository, params: RiskParams
) -> dict[str, Assessment]:
    analyst = KeywordBaselineAnalyst(portfolio, params)
    return {i.item_id: analyst.assess(i) for i in items}


def _baseline_call(
    source: LabeledNewsSource,
    items: list[NewsItem],
    baseline: dict[str, Assessment],
    rule: str,
) -> tuple[str, str]:
    for item in items:
        truth = truth_of(source, item)
        for impact in truth.impacts:
            if impact.rule_code == rule:
                called = _impact(baseline[item.item_id], impact.obligor_id).direction
                return called, impact.direction
    raise AssertionError(f"no item with rule {rule}")


@then(
    parsers.parse(
        'the baseline calls the debt-funded buyback "{called}" while the answer is "{answer}"'
    )
)
def baseline_buyback(
    source: LabeledNewsSource,
    items: list[NewsItem],
    baseline: dict[str, Assessment],
    called: str,
    answer: str,
) -> None:
    assert _baseline_call(source, items, baseline, "BUYBACK_DEBT_FUNDED") == (
        called,
        answer,
    )


@then(
    parsers.parse(
        'the baseline calls the exporter in the currency fall "{called}" while the answer is "{answer}"'
    )
)
def baseline_exporter(
    source: LabeledNewsSource,
    items: list[NewsItem],
    baseline: dict[str, Assessment],
    called: str,
    answer: str,
) -> None:
    assert _baseline_call(source, items, baseline, "FX_DEVAL_EXPORTER_MARGIN_UP") == (
        called,
        answer,
    )
