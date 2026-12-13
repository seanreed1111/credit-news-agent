"""``FakeModelClient``: a forced ``record_assessment`` call built from the request text alone."""

from __future__ import annotations

from typing import Any

import pytest

from credsim.adapters.llm.fake_model import FAKE_MODEL, REASON_PREFIX, FakeModelClient
from credsim.contracts import (
    RECORD_ASSESSMENT_TOOL,
    LlmMessage,
    LlmRequest,
    ToolUseBlock,
)

VALE = """obligor_id: vale
  name: Vale
  linked: country; Brazil
  domicile: BR; internal rating 4
  revenue by currency: USD 85%, BRL 15%
  costs by currency: BRL 65%, USD 35%
  debt by currency: USD 90%, BRL 10%
  total EAD: 202"""

AB_INBEV = """obligor_id: ab_inbev
  name: AB InBev
  linked: country; Brazil
  domicile: BE; internal rating 5
  revenue by currency: USD 40%, BRL 25%, EUR 35%
  costs by currency: USD 40%, BRL 25%, EUR 35%
  debt by currency: USD 60%, EUR 40%
  total EAD: 180"""

APPLE = """obligor_id: apple
  name: Apple
  linked: company; Apple
  domicile: US; internal rating 2
  revenue by currency: USD 100%
  costs by currency: USD 100%
  debt by currency: USD 100%
  total EAD: 168"""


def _request(headline: str, body: str, *candidates: str) -> LlmRequest:
    text = "\n".join(
        [
            "NEWS ITEM",
            f"Headline: {headline}",
            "Source: Pasted",
            "Published: 2026-12-13T10:00:00+00:00",
            "Text:",
            body,
            "",
            "CANDIDATE BORROWERS",
            *candidates,
        ]
    )
    return LlmRequest(
        model=FAKE_MODEL,
        system="S",
        messages=(LlmMessage(role="user", content=text),),
        tool=RECORD_ASSESSMENT_TOOL,
    )


def _impacts(request: LlmRequest) -> dict[str, dict[str, Any]]:
    response = FakeModelClient().complete(request)
    assert response.stop_reason == "tool_use"
    assert response.model == FAKE_MODEL
    assert response.usage.input_tokens == response.usage.output_tokens == 0
    (block,) = response.content
    assert isinstance(block, ToolUseBlock)
    assert block.name == RECORD_ASSESSMENT_TOOL.name
    return {i["obligor_id"]: i for i in block.input["impacts"]}


def test_a_currency_fall_hurts_the_earner_and_helps_the_exporter() -> None:
    impacts = _impacts(
        _request(
            "Brazil's real fell 20% against the dollar", "Capital left.", VALE, AB_INBEV
        )
    )
    assert impacts["vale"]["direction"] == "positive"
    assert impacts["ab_inbev"]["direction"] == "negative"
    assert "65% of its costs in BRL" in impacts["vale"]["reason"]


def test_a_currency_rise_flips_the_calls() -> None:
    impacts = _impacts(
        _request("Brazil's real jumped 10% against the dollar", "", VALE, AB_INBEV)
    )
    assert impacts["vale"]["direction"] == "negative"
    assert impacts["ab_inbev"]["direction"] == "positive"


@pytest.mark.parametrize(
    ("headline", "body", "direction"),
    [
        ("Apple to buy back $20 billion of stock with borrowed money", "", "negative"),
        (
            "Apple to buy back $20 billion of stock",
            "Paid from cash. No new debt will be issued.",
            "neutral",
        ),
        (
            "Apple agrees to acquire a chip maker",
            "It will borrow $8 billion to pay.",
            "negative",
        ),
        ("Apple agrees to acquire a chip maker in an all-stock deal", "", "neutral"),
        ("Apple to sell its car unit for $5 billion", "", "positive"),
        ("Apple hit with a fraud probe", "", "negative"),
        ("Apple wins a contract with the army", "", "positive"),
        ("Apple opens a new store in Paris", "", "neutral"),
    ],
)
def test_corporate_news_gets_a_lender_side_call(
    headline: str, body: str, direction: str
) -> None:
    impacts = _impacts(_request(headline, body, APPLE))
    assert impacts["apple"]["direction"] == direction
    assert impacts["apple"]["reason"].startswith(REASON_PREFIX)
    assert (
        "168m EAD" in impacts["apple"]["reason"]
        or "Apple" in impacts["apple"]["reason"]
    )


def test_every_candidate_gets_exactly_one_call() -> None:
    impacts = _impacts(_request("Brazil's real fell", "", VALE, AB_INBEV, APPLE))
    assert set(impacts) == {"vale", "ab_inbev", "apple"}
    assert impacts["apple"]["direction"] == "neutral"  # no BRL in its mix


def test_no_candidates_gives_an_empty_call() -> None:
    assert _impacts(_request("Apple cuts jobs", "")) == {}


def test_the_same_request_gives_the_same_answer() -> None:
    request = _request("Brazil's real fell", "", VALE, AB_INBEV)
    client = FakeModelClient()
    assert client.complete(request) == client.complete(request)
    assert client.calls == 2
