"""The FX rule's thresholds and branch order, one company at a time (docs/intent.md section 5.3)."""

from __future__ import annotations

import pytest

from credsim.domain.models import Direction
from credsim.domain.rules import (
    FX_DEVAL_EXPORTER_MARGIN_UP,
    FX_DEVAL_HARD_CCY_DEBT,
    FX_NO_MISMATCH,
    evaluate,
)
from credsim.tests.builders import make_counterparty, make_country, make_event

COUNTRIES = [make_country("BRA", "BRL"), make_country("USA", "USD")]
FALL = make_event("fx_move", "BRL", currency="BRL", pct_vs_usd=-20)


def _judge(*, revenue: float, cost: float, debt: float) -> tuple[Direction, str]:
    company = make_counterparty(
        "acme",
        revenue={"BRL": revenue, "USD": 1 - revenue},
        cost={"BRL": cost, "USD": 1 - cost},
        debt={"BRL": debt, "USD": 1 - debt},
    )
    (impact,) = evaluate(FALL, [company], COUNTRIES)
    return impact.direction, impact.rule_code


@pytest.mark.parametrize(
    ("revenue", "cost", "debt", "direction", "rule"),
    [
        # Revenue in the falling currency with less debt in it: hurt.
        (0.25, 0.0, 0.0, "negative", FX_DEVAL_HARD_CCY_DEBT),
        (
            0.20,
            0.0,
            0.0,
            "negative",
            FX_DEVAL_HARD_CCY_DEBT,
        ),  # 0.2 is inside the threshold
        (
            0.20,
            0.0,
            0.20,
            "neutral",
            FX_NO_MISMATCH,
        ),  # debt equal to revenue: not a mismatch
        (0.20, 0.0, 0.19, "negative", FX_DEVAL_HARD_CCY_DEBT),
        # Cost in the falling currency and little revenue in it: helped.
        (0.0, 0.30, 0.0, "positive", FX_DEVAL_EXPORTER_MARGIN_UP),
        (0.19, 0.30, 0.0, "positive", FX_DEVAL_EXPORTER_MARGIN_UP),
        (0.0, 0.29, 0.0, "neutral", FX_NO_MISMATCH),
        # Both shapes at once: the hurt branch is tried first and wins.
        (0.20, 0.30, 0.0, "negative", FX_DEVAL_HARD_CCY_DEBT),
        # Both shapes except revenue already covered by debt: the exporter branch needs revenue < 0.2.
        (0.20, 0.30, 0.20, "neutral", FX_NO_MISMATCH),
    ],
)
def test_the_fx_rule_at_its_thresholds(
    revenue: float, cost: float, debt: float, direction: Direction, rule: str
) -> None:
    assert _judge(revenue=revenue, cost=cost, debt=debt) == (direction, rule)


def test_a_company_with_only_debt_in_the_currency_is_not_judged() -> None:
    company = make_counterparty("acme", debt={"BRL": 0.8, "USD": 0.2})
    assert evaluate(FALL, [company], COUNTRIES) == []


def test_operations_in_the_country_alone_make_a_company_neutral_not_absent() -> None:
    company = make_counterparty("acme", operations=[("BRA", 0.1)])
    (impact,) = evaluate(FALL, [company], COUNTRIES)
    assert (impact.direction, impact.rule_code) == ("neutral", FX_NO_MISMATCH)
