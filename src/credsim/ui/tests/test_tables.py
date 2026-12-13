"""The dashboard's tables, without a browser."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from credsim import app
from credsim.domain.models import NewsItem
from credsim.settings import Settings
from credsim.tests.bdd.steps.settings_steps import clean_environment
from credsim.tests.paths import SEED_DIR
from credsim.ui.tables import (
    CORRECT,
    WRONG,
    borrower_rows,
    company_rows,
    country_rows,
    facility_rows,
    mark,
    money,
)

pytestmark = pytest.mark.ui

ITEM = NewsItem(
    item_id="i1",
    published_at=datetime(2026, 12, 13, tzinfo=UTC),
    headline="[SIMULATED] something",
    body="",
)


@pytest.fixture
def book(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> app.BookView:
    clean_environment(monkeypatch, tmp_path)
    return app.book_view(Settings(book_dir=SEED_DIR))


def test_mark_is_blank_when_there_is_nothing_to_score() -> None:
    assert (mark(True), mark(False), mark(None)) == (CORRECT, WRONG, "")


def test_money_rounds_to_one_decimal() -> None:
    assert money(Decimal("201.96")) == 202.0


def test_a_scored_item_has_answer_and_mark_columns() -> None:
    result = app.ItemResult(
        item=ITEM,
        borrowers=(app.BorrowerCall("vale", "Vale", "negative", "positive", "fell"),),
        overall="negative",
        answer="positive",
    )
    (row,) = borrower_rows(result)
    assert row == {
        "Borrower": "Vale",
        "Analyst": "negative",
        "Answer": "positive",
        "✓/✗": WRONG,
        "Reason": "fell",
    }


def test_a_pasted_story_has_no_answer_columns() -> None:
    result = app.ItemResult(
        item=ITEM,
        borrowers=(app.BorrowerCall("vale", "Vale", "negative", None, "fell"),),
        overall="negative",
    )
    (row,) = borrower_rows(result)
    assert set(row) == {"Borrower", "Analyst", "Reason"}


def test_company_rows_carry_the_exposure(book: app.BookView) -> None:
    rows = {r["Id"]: r for r in company_rows(book)}
    assert set(rows) == {c.counterparty.id for c in book.companies}
    assert rows["vale"]["EAD"] == 202.0
    assert rows["vale"]["Domicile"] == "Brazil"
    assert rows["vale"]["Revenue currencies"] == "USD 85%, BRL 10%, EUR 5%"


def test_facility_rows_list_each_line(book: app.BookView) -> None:
    vale = next(c for c in book.companies if c.counterparty.id == "vale")
    rows = facility_rows(vale)
    assert [r["Facility"] for r in rows] == ["fac-vale-term", "fac-vale-rcf"]
    assert rows[1]["Product"] == "revolver"
    assert sum(float(r["EAD"]) for r in rows) == 202.0


def test_country_rows_name_the_linked_borrowers(book: app.BookView) -> None:
    rows = {r["ISO3"]: r for r in country_rows(book)}
    assert len(rows) == 6
    assert rows["BRA"]["Domiciled here"] == "Vale"
    assert "AB InBev" in str(rows["BRA"]["Operating here"])
