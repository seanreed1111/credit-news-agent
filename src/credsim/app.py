"""Composition root and run loop (docs/intent.md sections 7 and 8, CLAUDE.md rule 2).

The one module that reads ``Settings``, picks adapters and hands them to the loop. Everything it builds
is typed as a Protocol from ``ports.py``, so the loop depends on seams, not on adapters.

A run: generate items, have the analyst assess each one, print the analyst's call next to the hidden
answer, store the result and log what happened. One failing item is logged and the run carries on.
"""

from __future__ import annotations

import sys
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO, cast

import structlog
from structlog.contextvars import bound_contextvars

from credsim.adapters.analysts.keyword_baseline import KeywordBaselineAnalyst
from credsim.adapters.analysts.langgraph_analyst import LangGraphAnalyst
from credsim.adapters.llm.langchain_client import LangChainLlmClient
from credsim.adapters.news.simulated import SimulatedNewsSource
from credsim.adapters.portfolio.yaml_repo import BookFileError, YamlPortfolio
from credsim.adapters.storage.jsonl_store import JsonlAssessmentStore
from credsim.domain.exposure import RiskParams
from credsim.domain.models import Assessment, Direction, NewsItem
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


@dataclass(frozen=True, slots=True)
class _Row:
    name: str
    called: str
    answer: str
    reason: str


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
    """Run once. ``llm`` and ``store`` replace the real ones (tests, replay); ``out`` is where lines go."""
    out = out if out is not None else cast(TextIO, sys.stdout)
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
            model=settings.model if settings.analyst == "langgraph" else None,
        )
        for item in source.fetch(settings.n):
            with bound_contextvars(item_id=item.item_id):
                tally.items += 1
                try:
                    _assess_item(item, analyst, source, store, names, tally, out)
                except Exception as error:  # one bad item must not end the run
                    tally.failed += 1
                    log.exception("item_failed", error=str(error))
                    print(item.headline, file=out)
                    print(f"  assessment failed: {_one_line(repr(error))}", file=out)
        print(_accuracy_line(settings, analyst, tally), file=out)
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
    )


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
    client = llm if llm is not None else _live_llm(settings)
    return LangGraphAnalyst(portfolio, client, params, model=settings.model)


def _live_llm(settings: Settings) -> LlmClient:
    key = settings.anthropic_api_key
    if key is None:
        raise ConfigurationError(
            "the langgraph analyst needs an API key: set ANTHROPIC_API_KEY in the environment or in "
            ".env, or run with --analyst keyword, which needs no key."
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
    tally: _Tally,
    out: TextIO,
) -> None:
    assessment = analyst.assess(item)
    truth = source.ground_truth(item.item_id)
    if truth is None:
        raise LookupError(f"no answer on record for {item.item_id}")
    store.save(assessment, truth)

    answers = {i.obligor_id: i.direction for i in truth.impacts}
    rows = _borrower_rows(assessment, answers, names)
    overall_ok = assessment.overall == truth.overall
    tally.overall_correct += overall_ok
    tally.borrower_total += len(rows)
    tally.borrower_correct += sum(row.called == row.answer for row in rows)

    width = max([len(OVERALL), *(len(row.name) for row in rows)])
    print(item.headline, file=out)
    for row in rows:
        print(_line(row.name, row.called, row.answer, row.reason, width), file=out)
    print(_line(OVERALL, assessment.overall, truth.overall, "", width), file=out)
    structlog.get_logger().info(
        "item_assessed",
        overall=assessment.overall,
        answer=truth.overall,
        correct=overall_ok,
        borrowers=len(rows),
    )


def _borrower_rows(
    assessment: Assessment, answers: Mapping[str, Direction], names: Mapping[str, str]
) -> list[_Row]:
    """One row per borrower: its name, the analyst's call, the answer and the reason.

    A candidate the answer key does not list is scored against neutral. A borrower the key lists that the
    analyst never linked is shown as missing, and is wrong.
    """
    rows = [
        _Row(
            name=names.get(i.obligor_id, i.obligor_id),
            called=i.direction,
            answer=answers.get(i.obligor_id, "neutral"),
            reason=_one_line(i.reason),
        )
        for i in assessment.impacts
    ]
    seen = {i.obligor_id for i in assessment.impacts}
    rows += [
        _Row(
            name=names.get(obligor_id, obligor_id),
            called=MISSING,
            answer=direction,
            reason="not linked by the analyst",
        )
        for obligor_id, direction in answers.items()
        if obligor_id not in seen
    ]
    return rows


def _line(name: str, called: str, answer: str, reason: str, width: int) -> str:
    mark = CORRECT if called == answer else WRONG
    line = f"  {name:<{width}}  analyst: {called:<8}  answer: {answer:<8}  {mark}"
    return f"{line}  {reason}" if reason else line


def _accuracy_line(settings: Settings, analyst: CreditAnalyst, tally: _Tally) -> str:
    parts = [
        f"Overall direction: {tally.overall_correct}/{tally.items} correct",
        f"per borrower: {tally.borrower_correct}/{tally.borrower_total} correct",
    ]
    if tally.failed:
        parts.append(f"{tally.failed} failed (counted wrong)")
    parts.append(
        f"analyst={analyst.name}"
        + (f" model={settings.model}" if settings.analyst == "langgraph" else "")
    )
    return " · ".join(parts)


def _one_line(text: str) -> str:
    return " ".join(text.split())
