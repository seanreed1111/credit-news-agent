"""What the analyst tells the model (docs/intent.md section 6).

The system prompt sets the lender's point of view. The user message carries the news text and, for each
candidate borrower, the book data the model needs. Nothing in either says how the answer will be scored.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from credsim.contracts import RECORD_ASSESSMENT_TOOL, LlmMessage, LlmRequest
from credsim.domain.exposure import RiskParams, ead
from credsim.domain.linking import Candidate
from credsim.domain.models import Counterparty, Facility, NewsItem

SYSTEM_PROMPT = f"""\
You are a credit analyst at a lender. You read one news item and decide, for each candidate borrower in \
our loan book, whether it is positive, negative or neutral for us as the lender.

Answer as the lender, not as a shareholder: does this news change the chance or the size of a loss on our \
loans to that borrower?
- positive: a loss becomes less likely or smaller.
- negative: a loss becomes more likely or larger.
- neutral: no material change in the chance or size of a loss.
Good news for a company's shareholders is not always good news for its lenders.

Rules:
- The book data in the user message is the source of truth, even where it differs from what you know \
about the real company.
- News items marked [SIMULATED] are hypothetical. Treat what they say as fact for this exercise.
- Every number you quote in a reason must come from the book data or from the news text.
- Give one entry per candidate, using its obligor_id exactly as listed. Give each a direction and a \
reason of one or two sentences, written from the lender's side.
- Answer only by calling the {RECORD_ASSESSMENT_TOOL.name} tool.
"""


def build_request(
    news: NewsItem,
    candidates: Sequence[Candidate],
    companies: dict[str, Counterparty],
    facilities: dict[str, list[Facility]],
    params: RiskParams,
    model: str,
) -> LlmRequest:
    """The one request for a news item: the text, the book data per candidate, the forced tool."""
    return LlmRequest(
        model=model,
        system=SYSTEM_PROMPT,
        messages=(
            LlmMessage(
                role="user",
                content=_user_message(news, candidates, companies, facilities, params),
            ),
        ),
        tool=RECORD_ASSESSMENT_TOOL,
    )


def _user_message(
    news: NewsItem,
    candidates: Sequence[Candidate],
    companies: dict[str, Counterparty],
    facilities: dict[str, list[Facility]],
    params: RiskParams,
) -> str:
    lines = [
        "NEWS ITEM",
        f"Headline: {news.headline}",
        f"Source: {news.source}{' (simulated)' if news.is_simulated else ''}",
        f"Published: {news.published_at.isoformat()}",
        "Text:",
        news.body,
        "",
        "CANDIDATE BORROWERS",
        (
            "Amounts are in USD millions and are our own share of each facility. EAD is our exposure at "
            "default: drawn plus a conversion factor times the undrawn part. Internal ratings run from 1 "
            "(strongest) to 10 (weakest)."
        ),
    ]
    for candidate in candidates:
        lines.append("")
        lines.extend(
            _candidate_block(
                candidate,
                companies[candidate.obligor_id],
                facilities[candidate.obligor_id],
                params,
            )
        )
    lines += [
        "",
        f"Call {RECORD_ASSESSMENT_TOOL.name} with one entry for each candidate above.",
    ]
    return "\n".join(lines)


def _candidate_block(
    candidate: Candidate,
    company: Counterparty,
    facilities: Sequence[Facility],
    params: RiskParams,
) -> list[str]:
    total = sum((ead(f, params) for f in facilities), Decimal(0))
    lines = [
        f"obligor_id: {company.id}",
        f"  name: {company.name}",
        f"  linked: {candidate.link}; {candidate.why_linked}",
        f"  domicile: {company.domicile}; internal rating {company.internal_rating}",
        f"  operations: {_operations(company)}",
        f"  revenue by currency: {_mix(company.revenue_currency_mix)}",
        f"  costs by currency: {_mix(company.cost_currency_mix)}",
        f"  debt by currency: {_mix(company.debt_currency_mix)}",
        "  facilities:",
    ]
    lines += [
        f"    - {f.id}: {f.product.value}, {f.currency}, committed {_num(f.committed)}, "
        f"drawn {_num(f.drawn)}, EAD {_num(ead(f, params))}"
        for f in facilities
    ]
    if not facilities:
        lines.append("    (none)")
    lines.append(f"  total EAD: {_num(total)}")
    return lines


def _operations(company: Counterparty) -> str:
    if not company.operations:
        return "none listed"
    return ", ".join(
        f"{op.country} ({op.revenue_share:.0%} of revenue)" for op in company.operations
    )


def _mix(mix: dict[str, float]) -> str:
    if not mix:
        return "none listed"
    return ", ".join(f"{ccy} {share:.0%}" for ccy, share in mix.items())


def _num(value: Decimal) -> str:
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text
