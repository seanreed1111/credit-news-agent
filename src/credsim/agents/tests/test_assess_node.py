"""The ``assess`` node and graph beyond the feature: edge cases of the model's answer and of the book."""

from __future__ import annotations

import pytest
from structlog.testing import capture_logs

from credsim.adapters.analysts.langgraph_analyst import LangGraphAnalyst
from credsim.agents.nodes.assess import AssessmentError
from credsim.contracts import RECORD_ASSESSMENT_TOOL, LlmResponse, ToolUseBlock, Usage
from credsim.tests.builders import (
    DEFAULT_PARAMS,
    make_counterparty,
    make_facility,
    make_news_item,
)
from credsim.tests.fakes import FakeLlmClient, InMemoryPortfolio

HEADLINE = "[SIMULATED] Acme to buy back $5bn of its shares"


def _portfolio(*, with_facility: bool = True) -> InMemoryPortfolio:
    facilities = [make_facility("f1", "acme", "term_loan", 100, 100)]
    return InMemoryPortfolio(
        counterparties=[make_counterparty("acme", name="Acme", aliases=["Acme"])],
        facilities=facilities if with_facility else [],
    )


def _answer(*impacts: dict[str, str]) -> list[dict[str, str]]:
    return list(impacts)


def _acme(direction: str, reason: str = "r") -> dict[str, str]:
    return {"obligor_id": "acme", "direction": direction, "reason": reason}


def test_a_borrower_answered_twice_keeps_the_first_answer_and_warns() -> None:
    llm = FakeLlmClient(
        [_answer(_acme("negative", "first"), _acme("positive", "second"))]
    )
    with capture_logs() as events:
        assessment = LangGraphAnalyst(_portfolio(), llm, DEFAULT_PARAMS).assess(
            make_news_item(HEADLINE)
        )
    (impact,) = assessment.impacts
    assert (impact.direction, impact.reason) == ("negative", "first")
    dropped = [e for e in events if e["event"] == "assessment_id_dropped"]
    assert [e["obligor_id"] for e in dropped] == ["acme"]
    assert "twice" in dropped[0]["why"]


def test_a_reply_that_calls_some_other_tool_fails_the_item() -> None:
    wrong_tool = LlmResponse(
        id="msg_1",
        model="m",
        stop_reason="tool_use",
        content=(ToolUseBlock(id="t1", name="web_search", input={"impacts": []}),),
        usage=Usage(input_tokens=0, output_tokens=0),
    )
    analyst = LangGraphAnalyst(
        _portfolio(), FakeLlmClient([wrong_tool]), DEFAULT_PARAMS
    )
    with pytest.raises(AssessmentError, match="did not call record_assessment"):
        analyst.assess(make_news_item(HEADLINE))


def test_a_text_only_reply_fails_the_item_and_does_not_leak_the_text() -> None:
    analyst = LangGraphAnalyst(
        _portfolio(), FakeLlmClient(["Sorry, I cannot help."]), DEFAULT_PARAMS
    )
    with pytest.raises(AssessmentError) as caught:
        analyst.assess(make_news_item(HEADLINE))
    assert "Sorry" not in str(caught.value)  # counts only: model text stays out of logs


def test_the_request_uses_the_configured_model_and_the_shared_tool() -> None:
    llm = FakeLlmClient([_answer(_acme("neutral"))])
    LangGraphAnalyst(
        _portfolio(), llm, DEFAULT_PARAMS, model="claude-test-model"
    ).assess(make_news_item(HEADLINE))
    (request,) = llm.requests
    assert request.model == "claude-test-model"
    assert request.tool == RECORD_ASSESSMENT_TOOL
    assert len(request.messages) == 1
    assert request.messages[0].role == "user"


def test_the_default_model_is_the_one_in_the_spec() -> None:
    llm = FakeLlmClient([_answer(_acme("neutral"))])
    LangGraphAnalyst(_portfolio(), llm, DEFAULT_PARAMS).assess(make_news_item(HEADLINE))
    assert llm.requests[0].model == "claude-sonnet-5-5"


def test_a_company_with_no_facility_counts_as_zero_exposure_not_an_error() -> None:
    llm = FakeLlmClient([_answer(_acme("negative"))])
    assessment = LangGraphAnalyst(
        _portfolio(with_facility=False), llm, DEFAULT_PARAMS
    ).assess(make_news_item(HEADLINE))
    assert assessment.impacts[0].direction == "negative"
    assert assessment.overall == "neutral"  # nothing lent, nothing at risk


def test_the_model_answering_nothing_leaves_every_candidate_neutral_and_warned() -> (
    None
):
    llm = FakeLlmClient([_answer()])
    with capture_logs() as events:
        assessment = LangGraphAnalyst(_portfolio(), llm, DEFAULT_PARAMS).assess(
            make_news_item(HEADLINE)
        )
    assert [(i.direction, i.reason) for i in assessment.impacts] == [
        ("neutral", "not assessed")
    ]
    assert any(e["event"] == "candidate_not_assessed" for e in events)


def test_the_reason_is_trimmed() -> None:
    llm = FakeLlmClient([_answer(_acme("neutral", "  Funded from cash.  \n"))])
    assessment = LangGraphAnalyst(_portfolio(), llm, DEFAULT_PARAMS).assess(
        make_news_item(HEADLINE)
    )
    assert assessment.impacts[0].reason == "Funded from cash."
