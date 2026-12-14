"""``LlmClient`` that answers with lender-side rules of thumb instead of a model (``--model-is-fake true``).

For demos with no API key: the LangGraph analyst runs exactly as it does live (find exposed borrowers,
one forced ``record_assessment`` call, aggregate by exposure), but this client answers the call. It makes
no network call, costs nothing and gives the same answer for the same request every time.

It reads only what a real model would read: the request's text, which ``agents/prompts.py`` writes (the
headline, the story and each candidate's book data). Nothing here knows the generator, its events or the
answer key, so a fake run is scored as honestly as a live one. The rules are a crude stand-in for
judgement: a debt-funded deal or buyback is negative, a currency fall hurts a borrower whose revenue is
in that currency and helps an exporter paying costs in it, a sale of assets is positive, and mood words
decide the rest. Every reason says it came from the fake model.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from credsim.contracts import LlmRequest, LlmResponse, ToolUseBlock, Usage

FAKE_MODEL = "fake-model"
REASON_PREFIX = "[fake model] "

# Shares that make a currency matter to a borrower, read off the book data in the request.
MATERIAL_SHARE = 0.20
COST_SHARE = 0.30

# Currency words a story uses, by ISO code. The dollar is the reference currency, so it has none.
CURRENCY_WORDS: dict[str, str] = {
    "BRL": r"real|reais|brl",
    "EUR": r"euro|eur",
    "JPY": r"yen|jpy",
    "GBP": r"pound|sterling|gbp",
    "MXN": r"peso|mxn",
}
FALL_WORDS = r"fell|falls?|fallen|drop(?:s|ped)?|slid|slides?|slump(?:s|ed)?|plunge[sd]?|weaken(?:s|ed)?|tumble[sd]?|devalu\w*"
RISE_WORDS = r"rose|rises?|risen|jump(?:s|ed)?|climb(?:s|ed)?|surge[sd]?|strengthen(?:s|ed)?|rall(?:y|ied|ies)"
BUYBACK_WORDS = r"buy(?:s|ing)? back|buyback|repurchase"
ACQUISITION_WORDS = (
    r"acquir\w*|acquisition|takeover|take over|merger|to buy|agrees to buy"
)
SALE_WORDS = r"to sell|sells?|sold|sale of|divest\w*|dispos\w*|spin(?:s|ning)? off"
DEBT_WORDS = r"borrow\w*|debt|bonds?|loans?|leverag\w*|credit line"
NO_DEBT_WORDS = r"(?:no|without|not)(?: any)?(?: new| additional| extra)? (?:debt|borrowing|bonds?|loans?)(?: will be issued| planned)?"
EQUITY_WORDS = r"in shares|new shares|stock deal|all-stock|paying in stock|with stock"
NEGATIVE_WORDS = r"downgrad\w*|default\w*|loss(?:es)?|lay(?:s|ing)? off|layoffs|job cuts|probe|fraud|lawsuit|fined?|bankrupt\w*|profit warning|misses|recall\w*|strike|sanction\w*|restat\w*"
POSITIVE_WORDS = r"upgrad\w*|record profit|beats? (?:forecasts?|expectations)|repa(?:y|ys|id)|pays? down|cuts? (?:its )?debt|deleverag\w*|raises? equity|rights issue|wins? (?:a )?contract"


@dataclass(frozen=True, slots=True)
class _Borrower:
    obligor_id: str
    name: str
    revenue: Mapping[str, float] = field(default_factory=dict)
    costs: Mapping[str, float] = field(default_factory=dict)
    debt: Mapping[str, float] = field(default_factory=dict)
    total_ead: str = "0"


class FakeModelClient:
    """Implements ``LlmClient``. Answers every request with a forced ``record_assessment`` tool call."""

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, request: LlmRequest) -> LlmResponse:
        self.calls += 1
        text = "\n".join(m.content for m in request.messages if m.role == "user")
        story, borrowers = _parse(text)
        impacts = [_judge(story, b) for b in borrowers]
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        return LlmResponse(
            id=f"msg_fake_{digest}",
            model=request.model,
            stop_reason="tool_use",
            content=(
                ToolUseBlock(
                    id=f"toolu_fake_{digest}",
                    name=request.tool.name if request.tool else "record_assessment",
                    input={"impacts": impacts},
                ),
            ),
            usage=Usage(input_tokens=0, output_tokens=0),
        )


# --- reading the request -------------------------------------------------------------------------


def _parse(text: str) -> tuple[str, list[_Borrower]]:
    """The story (headline and text) and each candidate's book data, from the user message."""
    news, _, book = text.partition("CANDIDATE BORROWERS")
    story = " ".join(
        line.removeprefix("Headline: ")
        for line in news.splitlines()
        if not line.startswith(("NEWS ITEM", "Source:", "Published:", "Text:"))
    )
    borrowers: list[_Borrower] = []
    for block in re.split(r"\n(?=obligor_id: )", book)[1:]:
        fields = dict(_field(line) for line in block.splitlines() if ":" in line)
        borrowers.append(
            _Borrower(
                obligor_id=fields.get("obligor_id", "").strip(),
                name=fields.get("name", "").strip(),
                revenue=_mix(fields.get("revenue by currency", "")),
                costs=_mix(fields.get("costs by currency", "")),
                debt=_mix(fields.get("debt by currency", "")),
                total_ead=fields.get("total EAD", "0").strip(),
            )
        )
    return story, borrowers


def _field(line: str) -> tuple[str, str]:
    key, _, value = line.strip().partition(":")
    return key.strip(), value


def _mix(text: str) -> dict[str, float]:
    return {ccy: int(pct) / 100 for ccy, pct in re.findall(r"([A-Z]{3}) (\d+)%", text)}


# --- judging -------------------------------------------------------------------------------------


def _has(pattern: str, text: str) -> bool:
    return re.search(rf"\b(?:{pattern})\b", text, flags=re.IGNORECASE) is not None


def _debt_funded(story: str) -> bool:
    """True when the story says new debt pays for the deal. "No new debt" and the like do not count."""
    cleaned = re.sub(rf"\b{NO_DEBT_WORDS}\b", " ", story, flags=re.IGNORECASE)
    return _has(DEBT_WORDS, cleaned)


def _judge(story: str, b: _Borrower) -> dict[str, str]:
    direction, reason = _rule(story, b)
    return {
        "obligor_id": b.obligor_id,
        "direction": direction,
        "reason": REASON_PREFIX + reason,
    }


def _rule(story: str, b: _Borrower) -> tuple[str, str]:
    ead = f"our {b.total_ead}m EAD"
    fx = _currency_move(story)
    if fx is not None:
        return _fx_rule(b, *fx)
    if _has(BUYBACK_WORDS, story):
        if _debt_funded(story):
            why = f"A buyback paid for with new borrowing raises {b.name}'s leverage, so a loss on {ead} becomes more likely."
            return "negative", why
        why = f"A cash-funded buyback returns money to shareholders without new debt; no material change for {ead}."
        return "neutral", why
    if _has(ACQUISITION_WORDS, story):
        if _debt_funded(story):
            why = f"The deal is funded with new debt, so {b.name}'s leverage rises against {ead}."
            return "negative", why
        if _has(EQUITY_WORDS, story):
            why = f"Paying in shares adds no debt, so the chance of a loss on {ead} barely moves."
            return "neutral", why
        why = f"A cash deal spends liquidity but adds no debt; no material change for {ead}."
        return "neutral", why
    if _has(SALE_WORDS, story):
        why = f"Selling assets brings in cash that can pay down debt, which protects {ead} to {b.name}."
        return "positive", why
    if _has(NEGATIVE_WORDS, story):
        why = f"The story points to weaker credit at {b.name}; a loss on {ead} becomes more likely."
        return "negative", why
    if _has(POSITIVE_WORDS, story):
        why = f"The story points to stronger credit at {b.name}, which protects {ead}."
        return "positive", why
    why = f"Nothing in the story changes the chance or size of a loss on {ead} to {b.name}."
    return "neutral", why


def _currency_move(story: str) -> tuple[str, bool] | None:
    """(currency, fell) when the story moves a currency we know, else None."""
    for ccy, words in CURRENCY_WORDS.items():
        if not _has(words, story):
            continue
        if _has(FALL_WORDS, story):
            return ccy, True
        if _has(RISE_WORDS, story):
            return ccy, False
    return None


def _fx_rule(b: _Borrower, ccy: str, fell: bool) -> tuple[str, str]:
    revenue = b.revenue.get(ccy, 0.0)
    costs = b.costs.get(ccy, 0.0)
    hard_debt = 1.0 - b.debt.get(ccy, 0.0)
    move = "weaker" if fell else "stronger"
    if revenue >= MATERIAL_SHARE and hard_debt >= 0.5:
        effect = "squeezes" if fell else "eases"
        why = f"{revenue:.0%} of {b.name}'s revenue is in {ccy} against {hard_debt:.0%} of its debt in other currencies, so a {move} {ccy} {effect} debt service."
        return ("negative" if fell else "positive"), why
    if costs >= COST_SHARE and revenue < MATERIAL_SHARE:
        effect = "widens" if fell else "narrows"
        why = f"{b.name} earns mostly in other currencies but pays {costs:.0%} of its costs in {ccy}, so a {move} {ccy} {effect} its margins."
        return ("positive" if fell else "negative"), why
    why = f"{b.name} has little revenue or cost in {ccy}; no material change for our {b.total_ead}m EAD."
    return "neutral", why
