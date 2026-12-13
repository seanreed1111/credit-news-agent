"""Composition root and run loop (docs/intent.md sections 7 and 8, CLAUDE.md rule 2).

The one module that reads ``Settings``, picks adapters and hands them to the loop. Everything it builds
is typed as a Protocol from ``ports.py``, so the loop depends on seams, not on adapters.

A run: generate items, have the analyst assess each one, print the analyst's call next to the hidden
answer, store the result and log what happened. One failing item is logged and the run carries on.
"""

from __future__ import annotations

import hashlib
import sys
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import TextIO, cast

import structlog
from structlog.contextvars import bound_contextvars

from credsim.adapters.analysts.keyword_baseline import KeywordBaselineAnalyst
from credsim.adapters.analysts.langgraph_analyst import LangGraphAnalyst
from credsim.adapters.llm.fake_model import FAKE_MODEL, FakeModelClient
from credsim.adapters.llm.langchain_client import LangChainLlmClient
from credsim.adapters.news.simulated import SimulatedNewsSource
from credsim.adapters.portfolio.yaml_repo import BookFileError, YamlPortfolio
from credsim.adapters.storage.jsonl_store import JsonlAssessmentStore
from credsim.domain.exposure import RiskParams, ead
from credsim.domain.models import (
    Assessment,
    Counterparty,
    Country,
    Direction,
    NewsItem,
)
from credsim.observability.logging import logging_to
from credsim.ports import (
    AssessmentStore,
    CreditAnalyst,
    LabeledNewsSource,
    LlmClient,
    PortfolioRepository,
)
from credsim.settings import ConfigurationError, Settings

CORRECT = "✓"
WRONG = "✗"
MISSING = "missing"  # an answer-key borrower the analyst never linked
OVERALL = "overall"
PASTED_SOURCE = (
    "Pasted"  # a story someone typed or pasted in: real or made up, never scored
)


@dataclass(frozen=True, slots=True)
class RunSummary:
    run_id: str
    items: int
    failed: int
    overall_correct: int
    overall_total: int
    borrower_correct: int
    borrower_total: int
    results: Path | None  # the JSONL file, when the store is one
    analyst: str = ""  # the analyst's name, for the accuracy line
    model: str | None = (
        None  # the model behind it; FAKE_MODEL for the fake mode, None for keyword
    )


@dataclass(frozen=True, slots=True)
class BorrowerCall:
    """The analyst's call on one borrower, beside the answer when there is one.

    ``called`` is a direction, or ``"missing"`` for an answer-key borrower the analyst never linked.
    ``answer`` is None for news with no answer key (a story someone pasted in).
    """

    obligor_id: str
    name: str
    called: str
    answer: Direction | None
    reason: str

    @property
    def correct(self) -> bool | None:
        return None if self.answer is None else self.called == self.answer


@dataclass(frozen=True, slots=True)
class ItemResult:
    """One news item after the analyst has seen it. ``error`` is set, and the calls empty, if it failed."""

    item: NewsItem
    borrowers: tuple[BorrowerCall, ...] = ()
    overall: Direction | None = None
    answer: Direction | None = None
    error: str | None = None

    @property
    def overall_correct(self) -> bool | None:
        if self.answer is None:
            return None
        return self.overall == self.answer


@dataclass(slots=True)
class _Tally:
    items: int = 0
    failed: int = 0
    overall_correct: int = 0
    borrower_correct: int = 0
    borrower_total: int = 0


def run(
    settings: Settings,
    *,
    llm: LlmClient | None = None,
    store: AssessmentStore | None = None,
    out: TextIO | None = None,
) -> RunSummary:
    """Run once and print. ``llm`` and ``store`` replace the real ones (tests, replay); ``out`` is where lines go."""
    out = out if out is not None else cast(TextIO, sys.stdout)
    summary = simulate(
        settings, llm=llm, store=store, on_item=lambda r: _print_item(r, out)
    )
    print(_accuracy_line(settings, summary), file=out)
    return summary


def simulate(
    settings: Settings,
    *,
    llm: LlmClient | None = None,
    store: AssessmentStore | None = None,
    on_item: Callable[[ItemResult], None] | None = None,
) -> RunSummary:
    """Run once without printing: generate items, assess, score and store each, and hand it to ``on_item``.

    The CLI prints each result; the Streamlit dashboard draws it. One failing item is logged, handed over
    with its error, counted wrong, and the run carries on.
    """
    params = settings.risk_params()
    portfolio = _portfolio(settings.book_dir)
    analyst = _analyst(
        settings, portfolio, params, llm
    )  # fails before anything is written
    source = SimulatedNewsSource(portfolio, seed=settings.seed, params=params)
    run_id = _run_id(settings)
    if store is None:
        store = JsonlAssessmentStore(settings.runs_dir, run_id)
    names = {c.id: c.name for c in portfolio.counterparties()}
    tally = _Tally()

    with (
        logging_to(settings.log_file),
        bound_contextvars(run_id=run_id, analyst=analyst.name),
    ):
        log = structlog.get_logger()
        log.info(
            "run_started",
            n=settings.n,
            seed=settings.seed,
            model=model_name(settings),
        )
        for item in source.fetch(settings.n):
            with bound_contextvars(item_id=item.item_id):
                tally.items += 1
                try:
                    result = _assess_item(item, analyst, source, store, names)
                except Exception as error:  # one bad item must not end the run
                    tally.failed += 1
                    log.exception("item_failed", error=str(error))
                    result = ItemResult(item=item, error=_one_line(repr(error)))
                else:
                    tally.overall_correct += bool(result.overall_correct)
                    tally.borrower_total += len(result.borrowers)
                    tally.borrower_correct += sum(
                        bool(b.correct) for b in result.borrowers
                    )
            if on_item is not None:
                on_item(result)
        log.info("run_finished", items=tally.items, failed=tally.failed)

    return RunSummary(
        run_id=run_id,
        items=tally.items,
        failed=tally.failed,
        overall_correct=tally.overall_correct,
        overall_total=tally.items,
        borrower_correct=tally.borrower_correct,
        borrower_total=tally.borrower_total,
        results=store.path if isinstance(store, JsonlAssessmentStore) else None,
        analyst=analyst.name,
        model=model_name(settings),
    )


def assess_story(
    settings: Settings, text: str, *, llm: LlmClient | None = None
) -> ItemResult:
    """Have the analyst assess a story someone typed or pasted in. There is no answer key, so no score.

    The first non-empty line is the headline and the rest is the body. The item is marked as not
    simulated, from source ``Pasted``; it is not stored, only logged.
    """
    item = story_item(text)
    params = settings.risk_params()
    portfolio = _portfolio(settings.book_dir)
    analyst = _analyst(settings, portfolio, params, llm)
    names = {c.id: c.name for c in portfolio.counterparties()}
    with (
        logging_to(settings.log_file),
        bound_contextvars(analyst=analyst.name, item_id=item.item_id),
    ):
        assessment = analyst.assess(item)
        structlog.get_logger().info(
            "story_assessed",
            overall=assessment.overall,
            borrowers=len(assessment.impacts),
        )
    return ItemResult(
        item=item,
        borrowers=tuple(_borrower_calls(assessment, None, names)),
        overall=assessment.overall,
    )


def story_item(text: str, *, now: datetime | None = None) -> NewsItem:
    """Turn pasted text into a ``NewsItem``: first non-empty line as headline, the rest as body."""
    lines = [line.strip() for line in text.strip().splitlines()]
    if not lines or not lines[0]:
        raise ValueError("the story is empty: type or paste a headline first")
    headline, body = lines[0], "\n".join(lines[1:]).strip()
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]
    return NewsItem(
        item_id=f"pasted-{digest}",
        published_at=now if now is not None else datetime.now(UTC),
        headline=headline,
        body=body,
        source=PASTED_SOURCE,
        is_simulated=False,
    )


@dataclass(frozen=True, slots=True)
class FacilityRow:
    facility_id: str
    product: str
    currency: str
    committed: Decimal
    drawn: Decimal
    ead: Decimal


@dataclass(frozen=True, slots=True)
class CompanyRow:
    counterparty: Counterparty
    domicile_name: str
    facilities: tuple[FacilityRow, ...]

    @property
    def committed(self) -> Decimal:
        return sum((f.committed for f in self.facilities), Decimal(0))

    @property
    def drawn(self) -> Decimal:
        return sum((f.drawn for f in self.facilities), Decimal(0))

    @property
    def ead(self) -> Decimal:
        return sum((f.ead for f in self.facilities), Decimal(0))


@dataclass(frozen=True, slots=True)
class CountryRow:
    """A country with the borrowers a story about it would link: those domiciled or operating there."""

    country: Country
    domiciled: tuple[str, ...]  # borrower names
    operating: tuple[
        str, ...
    ]  # borrower names with operations there, home country included
    linked_ead: Decimal  # EAD of every borrower a story naming the country links


@dataclass(frozen=True, slots=True)
class BookView:
    companies: tuple[CompanyRow, ...]
    countries: tuple[CountryRow, ...]

    @property
    def total_ead(self) -> Decimal:
        return sum((c.ead for c in self.companies), Decimal(0))


def book_view(settings: Settings) -> BookView:
    """The lending book as read from the seed files: each borrower with its facilities and EAD, and
    each country with the borrowers it links to."""
    params = settings.risk_params()
    portfolio = _portfolio(settings.book_dir)
    countries = portfolio.countries()
    country_names = {c.iso3: c.name for c in countries}
    companies = tuple(
        CompanyRow(
            counterparty=cp,
            domicile_name=country_names.get(cp.domicile, cp.domicile),
            facilities=tuple(
                FacilityRow(
                    facility_id=f.id,
                    product=f.product.value,
                    currency=f.currency,
                    committed=f.committed,
                    drawn=f.drawn,
                    ead=ead(f, params),
                )
                for f in portfolio.facilities(cp.id)
            ),
        )
        for cp in portfolio.counterparties()
    )
    rows: list[CountryRow] = []
    for country in countries:
        domiciled = [c for c in companies if c.counterparty.domicile == country.iso3]
        operating = [
            c
            for c in companies
            if any(op.country == country.iso3 for op in c.counterparty.operations)
        ]
        linked = {c.counterparty.id: c for c in [*domiciled, *operating]}
        rows.append(
            CountryRow(
                country=country,
                domiciled=tuple(c.counterparty.name for c in domiciled),
                operating=tuple(c.counterparty.name for c in operating),
                linked_ead=sum((c.ead for c in linked.values()), Decimal(0)),
            )
        )
    return BookView(companies=companies, countries=tuple(rows))


# --- building the adapters ---------------------------------------------------------------------


def _portfolio(book_dir: Path) -> PortfolioRepository:
    try:
        return YamlPortfolio(book_dir)
    except BookFileError as error:
        raise ConfigurationError(
            f"{error}. Run from the repository root, or point CREDSIM_BOOK_DIR at a folder of seed files."
        ) from error


def _analyst(
    settings: Settings,
    portfolio: PortfolioRepository,
    params: RiskParams,
    llm: LlmClient | None,
) -> CreditAnalyst:
    if settings.analyst == "keyword":
        return KeywordBaselineAnalyst(portfolio, params)
    if settings.analyst == "fake":
        # The same LangGraph analyst, with rules of thumb answering in place of a model: no key, no cost.
        return LangGraphAnalyst(
            portfolio, llm or FakeModelClient(), params, model=FAKE_MODEL
        )
    client = llm if llm is not None else _live_llm(settings)
    return LangGraphAnalyst(portfolio, client, params, model=settings.model)


def model_name(settings: Settings) -> str | None:
    """The model behind the chosen analyst: the real one, the fake one, or None for the keyword baseline."""
    if settings.analyst == "langgraph":
        return settings.model
    if settings.analyst == "fake":
        return FAKE_MODEL
    return None


def _live_llm(settings: Settings) -> LlmClient:
    key = settings.anthropic_api_key
    if key is None:
        raise ConfigurationError(
            "the langgraph analyst needs an API key: set ANTHROPIC_API_KEY in the environment or in "
            ".env, or run with --analyst fake or --analyst keyword, which need no key."
        )
    # Imported here so a keyword run does not load the vendor SDK.
    from langchain_anthropic import ChatAnthropic

    return LangChainLlmClient(ChatAnthropic(model=settings.model, api_key=key))


def _run_id(settings: Settings) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{settings.analyst}-s{settings.seed}-{uuid.uuid4().hex[:6]}"


# --- one item ----------------------------------------------------------------------------------


def _assess_item(
    item: NewsItem,
    analyst: CreditAnalyst,
    source: LabeledNewsSource,
    store: AssessmentStore,
    names: Mapping[str, str],
) -> ItemResult:
    assessment = analyst.assess(item)
    truth = source.ground_truth(item.item_id)
    if truth is None:
        raise LookupError(f"no answer on record for {item.item_id}")
    store.save(assessment, truth)

    answers = {i.obligor_id: i.direction for i in truth.impacts}
    result = ItemResult(
        item=item,
        borrowers=tuple(_borrower_calls(assessment, answers, names)),
        overall=assessment.overall,
        answer=truth.overall,
    )
    structlog.get_logger().info(
        "item_assessed",
        overall=assessment.overall,
        answer=truth.overall,
        correct=result.overall_correct,
        borrowers=len(result.borrowers),
    )
    return result


def _borrower_calls(
    assessment: Assessment,
    answers: Mapping[str, Direction] | None,
    names: Mapping[str, str],
) -> list[BorrowerCall]:
    """One call per borrower: its name, the analyst's call, the answer and the reason.

    With an answer key, a candidate the key does not list is scored against neutral, and a borrower the
    key lists that the analyst never linked is shown as missing, and is wrong. Without one (``answers`` is
    None) there is nothing to score against.
    """
    calls = [
        BorrowerCall(
            obligor_id=i.obligor_id,
            name=names.get(i.obligor_id, i.obligor_id),
            called=i.direction,
            answer=None if answers is None else answers.get(i.obligor_id, "neutral"),
            reason=_one_line(i.reason),
        )
        for i in assessment.impacts
    ]
    if answers is None:
        return calls
    seen = {i.obligor_id for i in assessment.impacts}
    calls += [
        BorrowerCall(
            obligor_id=obligor_id,
            name=names.get(obligor_id, obligor_id),
            called=MISSING,
            answer=direction,
            reason="not linked by the analyst",
        )
        for obligor_id, direction in answers.items()
        if obligor_id not in seen
    ]
    return calls


def _print_item(result: ItemResult, out: TextIO) -> None:
    print(result.item.headline, file=out)
    if result.error is not None:
        print(f"  assessment failed: {result.error}", file=out)
        return
    width = max([len(OVERALL), *(len(b.name) for b in result.borrowers)])
    for b in result.borrowers:
        print(_line(b.name, b.called, b.answer or "", b.reason, width), file=out)
    print(
        _line(OVERALL, result.overall or "", result.answer or "", "", width), file=out
    )


def _line(name: str, called: str, answer: str, reason: str, width: int) -> str:
    mark = CORRECT if called == answer else WRONG
    line = f"  {name:<{width}}  analyst: {called:<8}  answer: {answer:<8}  {mark}"
    return f"{line}  {reason}" if reason else line


def _accuracy_line(settings: Settings, summary: RunSummary) -> str:
    parts = [
        f"Overall direction: {summary.overall_correct}/{summary.items} correct",
        f"per borrower: {summary.borrower_correct}/{summary.borrower_total} correct",
    ]
    if summary.failed:
        parts.append(f"{summary.failed} failed (counted wrong)")
    parts.append(
        f"analyst={summary.analyst}"
        + (f" model={model}" if (model := model_name(settings)) is not None else "")
    )
    return " · ".join(parts)


def _one_line(text: str) -> str:
    return " ".join(text.split())
