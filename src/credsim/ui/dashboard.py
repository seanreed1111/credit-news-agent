"""The Streamlit dashboard. Start it with ``uv run credsim ui`` from the repository root.

Three tabs: a simulated run scored against the hidden answers, a box to paste any story and see the
predicted impact, and the lending book. Settings come from ``Settings`` like the CLI's (environment and
``.env``), with the sidebar overriding analyst, model, count and seed. All the work is done by
``credsim.app``; this file only draws.
"""

from __future__ import annotations

from dataclasses import dataclass

import streamlit as st
from pydantic import ValidationError

from credsim import app
from credsim.domain.models import SIMULATED_SOURCE
from credsim.settings import AnalystKind, ConfigurationError, Settings
from credsim.ui.tables import (
    borrower_rows,
    company_rows,
    country_rows,
    facility_rows,
    mark,
    money,
)


@dataclass(frozen=True, slots=True)
class _LastRun:
    """The last simulated run, kept in session state so it survives the reruns other widgets cause."""

    summary: app.RunSummary
    results: tuple[app.ItemResult, ...]


@dataclass(frozen=True, slots=True)
class _LastStory:
    """The last pasted story's result, with the model that made it, so a fake call stays labelled."""

    result: app.ItemResult
    model: str | None


DIRECTION_ICON = {"positive": "🟢", "negative": "🔴", "neutral": "⚪"}
FAKE_NOTICE = (
    "Fake model: these calls come from fixed rules of thumb in credsim, not from an LLM. The "
    "LangGraph analyst runs exactly as it does live, but no model is called, nothing is paid for and "
    "the reasons are canned. Use it to show the flow, not to judge the analyst."
)

st.set_page_config(page_title="Credit desk simulator", page_icon="🏦", layout="wide")


def _base_settings() -> Settings | None:
    try:
        return Settings()
    except ValidationError as error:
        st.error(f"A setting in the environment or .env is invalid:\n\n{error}")
        return None


def _direction(direction: str | None) -> str:
    if direction is None:
        return "no call"
    return f"{DIRECTION_ICON.get(direction, '')} {direction}".strip()


def _sidebar(base: Settings) -> tuple[AnalystKind, str]:
    has_key = base.anthropic_api_key is not None
    st.sidebar.header("Analyst")
    choices: list[AnalystKind] = ["keyword", "fake", "langgraph"]
    analyst = st.sidebar.radio(
        "Who assesses the news",
        choices,
        index=choices.index("langgraph") if has_key else 0,
        format_func=lambda a: {
            "keyword": "Keyword baseline (no key, free)",
            "fake": "LLM analyst, FAKE model (no key, free)",
            "langgraph": "LLM analyst (LangGraph, paid API)",
        }[a],
        key="analyst",
    )
    model = base.model
    if analyst == "fake":
        st.sidebar.info(FAKE_NOTICE)
    if analyst == "langgraph":
        model = st.sidebar.text_input("Model", value=base.model, key="model")
        if has_key:
            st.sidebar.success(
                "ANTHROPIC_API_KEY is set. Each item is a paid model call."
            )
        else:
            st.sidebar.warning(
                "ANTHROPIC_API_KEY is not set. Add it to .env or the environment and restart, "
                "or pick the keyword baseline."
            )
    st.sidebar.caption(
        "Everything here is simulated: SimWire news is generated, and the book's facilities, amounts "
        "and ratings are invented."
    )
    return analyst, model


def _show_item(result: app.ItemResult) -> None:
    with st.container(border=True):
        st.markdown(f"**{result.item.headline}**")
        if result.error is not None:
            st.error(f"Assessment failed: {result.error}")
            return
        overall = f"Overall for the lender: {_direction(result.overall)}"
        if result.answer is not None:
            overall += (
                f" · answer: {_direction(result.answer)} {mark(result.overall_correct)}"
            )
        st.markdown(overall)
        rows = borrower_rows(result)
        if rows:
            st.dataframe(rows, hide_index=True, width="stretch")
        else:
            st.caption("No borrower in the book is linked to this item.")


def _run_tab(base: Settings, analyst: AnalystKind, model: str) -> None:
    st.subheader("Simulated news, scored against the hidden answers")
    st.caption(
        f"The generator writes seeded {SIMULATED_SOURCE} stories about the book. The analyst sees only "
        "the text; the answer comes from the ground-truth rules. The same seed gives the same news."
    )
    left, right, _ = st.columns([1, 1, 3])
    n = left.number_input("Items", min_value=1, max_value=50, value=6, key="n")
    seed = right.number_input("Seed", value=base.seed, step=1, key="seed")
    if st.button("Run", type="primary", key="run"):
        settings = base.model_copy(
            update={"analyst": analyst, "model": model, "n": int(n), "seed": int(seed)}
        )
        collected: list[app.ItemResult] = []
        progress = st.progress(0.0, text="Assessing…")

        def collect(result: app.ItemResult) -> None:
            collected.append(result)
            progress.progress(len(collected) / settings.n, text=result.item.headline)

        try:
            summary = app.simulate(settings, on_item=collect)
        except ConfigurationError as error:
            progress.empty()
            st.error(str(error))
            return
        progress.empty()
        st.session_state["last_run"] = _LastRun(summary, tuple(collected))

    last = st.session_state.get("last_run")
    if not isinstance(last, _LastRun):
        return
    summary = last.summary
    overall, per_borrower, failed = st.columns(3)
    overall.metric(
        "Overall direction correct", f"{summary.overall_correct}/{summary.items}"
    )
    per_borrower.metric(
        "Per borrower correct", f"{summary.borrower_correct}/{summary.borrower_total}"
    )
    failed.metric("Failed items", summary.failed)
    if summary.model == app.FAKE_MODEL:
        st.warning(FAKE_NOTICE, icon="🧪")
    caption = f"Run {summary.run_id} · analyst={summary.analyst}"
    if summary.model is not None:
        caption += f" · model={summary.model}"
    if summary.results is not None:
        caption += f" · saved to {summary.results}"
    st.caption(caption)
    for result in last.results:
        _show_item(result)


def _story_tab(base: Settings, analyst: AnalystKind, model: str) -> None:
    st.subheader("Paste a story and see the predicted impact")
    st.caption(
        "The first line is the headline, the rest is the body. A pasted story has no answer key, so "
        "the call is shown alone. The keyword baseline reads only the headline's mood words; every "
        "analyst links borrowers from company and country names anywhere in the text."
    )
    text = st.text_area(
        "News story",
        height=200,
        placeholder="Brazil's real fell 20% against the dollar\nInvestors pulled money out of the country...",
        key="story",
    )
    if st.button("Assess", type="primary", key="assess"):
        settings = base.model_copy(update={"analyst": analyst, "model": model})
        try:
            with st.spinner("Assessing…"):
                st.session_state["story_result"] = _LastStory(
                    app.assess_story(settings, text), app.model_name(settings)
                )
        except (ConfigurationError, ValueError) as error:
            st.session_state.pop("story_result", None)
            st.error(str(error))
    last = st.session_state.get("story_result")
    if not isinstance(last, _LastStory):
        return
    result = last.result
    if last.model == app.FAKE_MODEL:
        st.warning(FAKE_NOTICE, icon="🧪")
    st.metric("Predicted impact on the lender", _direction(result.overall))
    rows = borrower_rows(result)
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.info(
            "The story names no company or country in the book, so no borrower is exposed and the "
            "call is neutral."
        )


def _portfolio_tab(base: Settings) -> None:
    st.subheader("The lending book")
    st.caption(
        "Real company and country names; every facility, amount and rating is simulated. Amounts are "
        "the bank's share in USD millions. EAD = drawn + CCF × undrawn "
        f"(CCF {base.ccf_committed:.0%} on commitments, {base.ccf_cancellable:.0%} on cancellable lines)."
    )
    try:
        book = app.book_view(base)
    except ConfigurationError as error:
        st.error(str(error))
        return
    total, borrowers, countries = st.columns(3)
    total.metric("Total EAD (USD m)", f"{money(book.total_ead):,.1f}")
    borrowers.metric("Borrowers", len(book.companies))
    countries.metric("Countries", len(book.countries))

    st.markdown("#### Companies")
    st.dataframe(company_rows(book), hide_index=True, width="stretch")
    for company in book.companies:
        with st.expander(
            f"{company.counterparty.name}: {len(company.facilities)} facilities, "
            f"EAD {money(company.ead):,.1f}"
        ):
            st.dataframe(facility_rows(company), hide_index=True, width="stretch")

    st.markdown("#### Countries")
    st.caption(
        "A story that names a country links every borrower domiciled or operating there; the last "
        "column is their combined EAD."
    )
    st.dataframe(country_rows(book), hide_index=True, width="stretch")


st.title("Credit desk simulator")
_base = _base_settings()
if _base is not None:
    _analyst_kind, _model = _sidebar(_base)
    run_tab, story_tab, portfolio_tab = st.tabs(
        ["Simulated run", "Assess a story", "Portfolio"]
    )
    with run_tab:
        _run_tab(_base, _analyst_kind, _model)
    with story_tab:
        _story_tab(_base, _analyst_kind, _model)
    with portfolio_tab:
        _portfolio_tab(_base)
