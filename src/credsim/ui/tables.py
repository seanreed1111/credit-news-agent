"""Rows for the dashboard's tables, built from what ``credsim.app`` returns. Plain Python, no Streamlit.

Kept apart from ``dashboard.py`` so the shape of every table is tested without a browser.
"""

from __future__ import annotations

from decimal import Decimal

from credsim.app import BookView, CompanyRow, ItemResult

CORRECT = "✓"
WRONG = "✗"

Row = dict[str, str | float | int]


def mark(correct: bool | None) -> str:
    """✓ or ✗ beside a scored call; nothing when there is no answer to score against."""
    if correct is None:
        return ""
    return CORRECT if correct else WRONG


def money(amount: Decimal) -> float:
    """USD millions, to one decimal, as a number the table can sort."""
    return float(round(amount, 1))


def borrower_rows(result: ItemResult) -> list[Row]:
    """One row per borrower. A scored item has Answer and ✓/✗ columns; a pasted story does not."""
    scored = result.answer is not None
    rows: list[Row] = []
    for call in result.borrowers:
        row: Row = {"Borrower": call.name, "Analyst": call.called}
        if scored:
            row["Answer"] = call.answer or ""
            row["✓/✗"] = mark(call.correct)
        row["Reason"] = call.reason
        rows.append(row)
    return rows


def company_rows(book: BookView) -> list[Row]:
    return [
        {
            "Borrower": c.counterparty.name,
            "Id": c.counterparty.id,
            "Domicile": c.domicile_name,
            "Internal rating (1 best, 10 default)": c.counterparty.internal_rating,
            "Facilities": len(c.facilities),
            "Committed": money(c.committed),
            "Drawn": money(c.drawn),
            "EAD": money(c.ead),
            "Operates in": ", ".join(
                f"{op.country} {op.revenue_share:.0%}"
                for op in c.counterparty.operations
            ),
            "Revenue currencies": _mix(c.counterparty.revenue_currency_mix),
            "Debt currencies": _mix(c.counterparty.debt_currency_mix),
            "Aliases": ", ".join(c.counterparty.aliases),
        }
        for c in book.companies
    ]


def facility_rows(company: CompanyRow) -> list[Row]:
    return [
        {
            "Facility": f.facility_id,
            "Product": f.product.replace("_", " "),
            "Currency": f.currency,
            "Committed": money(f.committed),
            "Drawn": money(f.drawn),
            "EAD": money(f.ead),
        }
        for f in company.facilities
    ]


def country_rows(book: BookView) -> list[Row]:
    return [
        {
            "Country": r.country.name,
            "ISO3": r.country.iso3,
            "Currency": r.country.currency,
            "Aliases": ", ".join(r.country.aliases),
            "Domiciled here": ", ".join(r.domiciled),
            "Operating here": ", ".join(r.operating),
            "EAD linked by a story about it": money(r.linked_ead),
        }
        for r in book.countries
    ]


def _mix(shares: dict[str, float]) -> str:
    ordered = sorted(shares.items(), key=lambda kv: kv[1], reverse=True)
    return ", ".join(f"{currency} {share:.0%}" for currency, share in ordered)
