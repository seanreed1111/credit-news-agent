"""The Streamlit dashboard. Start it with ``uv run credsim ui`` from the repository root.

Four tabs: a box to paste any story (or pick a made-up example) and see the predicted impact, a
simulated run scored against the hidden answers, the lending book, and the settings. Settings come from ``Settings`` like the CLI's
(environment and ``.env``); the sidebar picks the analyst and the Settings tab overrides count, seed
and (on the owner's machine) the model. All the work is done by ``credsim.app``; this file only draws.

The paid analyst is gated unless ``credsim ui`` started this on a loopback address (``credsim.ui.access``):
a gated session needs the demo access code to see it, may not change the model, and may send at most
``demo_real_item_limit`` news items to it.
"""

from __future__ import annotations

import sys
import threading
from dataclasses import dataclass, replace

import streamlit as st
from pydantic import SecretStr, ValidationError
from streamlit.delta_generator import DeltaGenerator

from credsim import app
from credsim.domain.models import SIMULATED_SOURCE
from credsim.settings import (
    AnalystKind,
    ConfigurationError,
    Settings,
    analyst_switches,
)
from credsim.ui.access import (
    MAX_CODE_ATTEMPTS,
    MIN_CODE_LENGTH,
    Budget,
    code_matches,
    is_trusted_local,
    usable_code,
)
from credsim.ui.examples import EXAMPLE_STORIES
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
class _Choice:
    """What the sidebar settled: the analyst, its model, and whether this session is gated."""

    analyst: AnalystKind
    model: str
    gated: bool
    budget_slot: (
        DeltaGenerator | None
    )  # where an unlocked session's remaining items are shown


@dataclass(frozen=True, slots=True)
class _RunSettings:
    """What the Settings tab settled: how many items a run has, its seed, and the model."""

    n: int
    seed: int
    model: str


@dataclass(frozen=True, slots=True)
class _LastStory:
    """The last pasted story's result, with the model that made it, so a fake call stays labelled."""

    result: app.ItemResult
    model: str | None


DIRECTION_ICON = {"positive": "🟢", "negative": "🔴", "neutral": "⚪"}
REAL: AnalystKind = "langgraph"
ANALYST_LABELS: dict[AnalystKind, str] = {
    "keyword": "Keyword baseline",
    "fake": "LLM analyst with a fake model",
    "langgraph": "LLM analyst with Claude",
}
# One line under each choice, saying what answers and what it costs.
ANALYST_CAPTIONS: dict[AnalystKind, str] = {
    "keyword": "Looks for mood words in the headline. Free, no API key.",
    "fake": "The full LangGraph analyst, with fixed rules standing in for the model. Free, no API key.",
    "langgraph": "The full LangGraph analyst, calling Claude. Each news item is a paid API call.",
}
DEFAULT_ITEMS = 6
# Session-state keys of the gate. The code itself is never kept: the entry box is emptied on every try.
CODE_ENTRY = "access_code_entry"
CODE_ATTEMPTS = "access_code_attempts"
CODE_REJECTED = "access_code_rejected"
UNLOCKED = "real_llm_unlocked"
REAL_ITEMS_USED = "real_llm_items_used"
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


def _unlocked() -> bool:
    return st.session_state.get(UNLOCKED) is True


@st.cache_resource
def _run_lock() -> threading.Lock:
    """One lock for the whole server process, shared by every visitor's session.

    ``app.simulate`` and ``app.assess_story`` set up structlog globally for the length of a run
    (``credsim.observability.logging.logging_to``), so two runs at once would swap each other's log
    setup. Runs take their turn instead; keyword and fake runs take well under a second.
    """
    return threading.Lock()


def _check_code(expected: SecretStr) -> None:
    """Button callback: compare the entered code, then empty the box so the code is never shown again."""
    entered = str(st.session_state.get(CODE_ENTRY, ""))
    st.session_state[CODE_ENTRY] = ""
    st.session_state[CODE_ATTEMPTS] = int(st.session_state.get(CODE_ATTEMPTS, 0)) + 1
    if code_matches(entered, expected):
        st.session_state[UNLOCKED] = True
        st.session_state.pop(CODE_REJECTED, None)
    else:
        st.session_state[CODE_REJECTED] = True


def _unlock_box(base: Settings) -> None:
    """The access-code box of a gated session whose server has a key. No usable code: no box."""
    code = usable_code(base.demo_access_code)
    if code is None:
        if base.demo_access_code is not None:
            st.sidebar.error(
                f"CREDSIM_DEMO_ACCESS_CODE is shorter than {MIN_CODE_LENGTH} characters, so the paid "
                "LLM analyst stays locked."
            )
        return
    with st.sidebar.expander("Unlock the real LLM"):
        if int(st.session_state.get(CODE_ATTEMPTS, 0)) >= MAX_CODE_ATTEMPTS:
            st.error(
                "Too many wrong codes in this session, so the real LLM stays locked."
            )
            return
        st.caption(
            "Have an access code? It unlocks the paid LLM analyst for this browser session."
        )
        st.text_input("Access code", type="password", key=CODE_ENTRY)
        st.button("Unlock", key="unlock", on_click=_check_code, args=(code,))
        if st.session_state.get(CODE_REJECTED) is True:
            st.error("That code is not right.")


def _budget(base: Settings) -> Budget:
    return Budget(
        base.demo_real_item_limit, int(st.session_state.get(REAL_ITEMS_USED, 0))
    )


def _sidebar(base: Settings, *, trusted: bool) -> _Choice:
    has_key = base.anthropic_api_key is not None
    gated = not trusted
    real_offered = trusted or (has_key and _unlocked())
    st.sidebar.header("Analyst")
    choices: list[AnalystKind] = ["keyword", "fake"] + ([REAL] if real_offered else [])
    start: AnalystKind = "keyword" if base.demo_default_analyst_is_keyword else "fake"
    default: AnalystKind = REAL if trusted and has_key else start
    analyst = st.sidebar.radio(
        "Who judges each news item?",
        choices,
        index=choices.index(default),
        format_func=lambda a: ANALYST_LABELS[a],
        captions=[ANALYST_CAPTIONS[a] for a in choices],
        key="analyst",
    )
    if analyst == "fake":
        st.sidebar.info(FAKE_NOTICE)
    if analyst == REAL and trusted:
        if has_key:
            st.sidebar.success(
                "ANTHROPIC_API_KEY is set. Each item is a paid model call."
            )
        else:
            st.sidebar.warning(
                "ANTHROPIC_API_KEY is not set. Add it to .env or the environment and restart, "
                "or pick the fake model or the keyword baseline."
            )
    # Filled in after the tabs have run, so it counts the items this very rerun just used.
    budget_slot = st.sidebar.empty() if gated and real_offered else None
    if gated and has_key and not real_offered:
        _unlock_box(base)
    st.sidebar.caption(
        "Everything here is simulated: SimWire news is generated, and the book's facilities, amounts "
        "and ratings are invented."
    )
    st.sidebar.caption("Items, seed and the model name are in the Settings tab.")
    return _Choice(
        analyst=analyst, model=base.model, gated=gated, budget_slot=budget_slot
    )


def _may_use_model(base: Settings, choice: _Choice, items: int) -> bool:
    """In a gated session the paid analyst needs the unlock and room in the session's budget."""
    if choice.analyst != REAL or not choice.gated:
        return True
    if not _unlocked():
        st.error("The real LLM is locked in this session.")
        return False
    budget = _budget(base)
    if budget.allows(items):
        return True
    st.error(
        f"This session can send {budget.remaining} more news items to the real LLM (the limit is "
        f"{budget.limit} per session). Pick fewer items, or switch to the fake model, which is free."
    )
    return False


def _show_budget(base: Settings, choice: _Choice) -> None:
    if choice.budget_slot is not None:
        budget = _budget(base)
        choice.budget_slot.success(
            f"Real LLM unlocked for this session ({base.model}): {budget.remaining} of "
            f"{budget.limit} news items left."
        )


def _spent(base: Settings, choice: _Choice, items: int) -> None:
    if choice.analyst == REAL and choice.gated:
        st.session_state[REAL_ITEMS_USED] = _budget(base).spend(items).used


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


def _settings_tab(base: Settings, *, trusted: bool) -> _RunSettings:
    """Items, seed and model. Drawn before the other tabs, so a run uses the values shown here."""
    st.subheader("Settings")
    st.caption(
        "These apply to the Simulated run tab (and the model to every tab). Defaults come from the "
        "environment or .env, like the command line's."
    )
    left, right, _ = st.columns([1, 1, 2])
    n = left.number_input(
        "News items per run",
        min_value=1,
        max_value=50,
        value=DEFAULT_ITEMS,
        key="n",
        help="How many simulated stories a run generates and assesses.",
    )
    seed = right.number_input(
        "Seed",
        value=base.seed,
        step=1,
        key="seed",
        help="The same seed gives the same news, so two analysts can be compared on the same items.",
    )
    if trusted:
        model = st.text_input(
            "Model for the LLM analyst with Claude",
            value=base.model,
            key="model",
            help="Only the paid analyst uses it. Set CREDSIM_MODEL to change the default.",
        )
    else:
        model = base.model
        st.markdown(
            f"**Model for the LLM analyst with Claude:** `{model}` (fixed here)"
        )
    return _RunSettings(n=int(n), seed=int(seed), model=model)


def _run_tab(base: Settings, choice: _Choice, run: _RunSettings) -> None:
    st.subheader("Simulated news, scored against the hidden answers")
    st.caption(
        f"The generator writes seeded {SIMULATED_SOURCE} stories about the book. The analyst sees only "
        "the text; the answer comes from the ground-truth rules. The same seed gives the same news."
    )
    st.caption(
        f"{run.n} news items, seed {run.seed}, {ANALYST_LABELS[choice.analyst]}. "
        "Change the items and seed in the Settings tab."
    )
    if st.button("Run", type="primary", key="run") and _may_use_model(
        base, choice, run.n
    ):
        settings = base.model_copy(
            update={
                **analyst_switches(choice.analyst),
                "model": choice.model,
                "n": run.n,
                "seed": run.seed,
            }
        )
        collected: list[app.ItemResult] = []
        progress = st.progress(0.0, text="Assessing…")

        def collect(result: app.ItemResult) -> None:
            collected.append(result)
            progress.progress(len(collected) / settings.n, text=result.item.headline)

        try:
            with _run_lock():
                summary = app.simulate(settings, on_item=collect)
        except ConfigurationError as error:
            progress.empty()
            st.error(str(error))
            return
        progress.empty()
        _spent(base, choice, summary.items)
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
    if (
        summary.results is not None and not choice.gated
    ):  # a visitor never sees server paths
        caption += f" · saved to {summary.results}"
    st.caption(caption)
    for result in last.results:
        _show_item(result)


def _use_example(text: str) -> None:
    """Button callback: put a made-up story in the box (before the box is drawn) and clear the old call."""
    st.session_state["story"] = text
    st.session_state.pop("story_result", None)


def _story_tab(base: Settings, choice: _Choice) -> None:
    st.subheader("Paste a story and see the predicted impact")
    st.caption(
        "The first line is the headline, the rest is the body. A pasted story has no answer key, so "
        "the call is shown alone. The keyword baseline reads only the headline's mood words; every "
        "analyst links borrowers from company and country names anywhere in the text."
    )
    st.markdown(
        "**Try a made-up story** about borrowers in the book, then press **Assess**:"
    )
    columns = st.columns(3)
    for index, example in enumerate(EXAMPLE_STORIES):
        columns[index % 3].button(
            example.label,
            key=f"example_{index}",
            on_click=_use_example,
            args=(example.text,),
            width="stretch",
        )
    text = st.text_area(
        "News story",
        height=200,
        placeholder="Brazil's real fell 20% against the dollar\nInvestors pulled money out of the country...",
        key="story",
    )
    if st.button("Assess", type="primary", key="assess") and _may_use_model(
        base, choice, 1
    ):
        settings = base.model_copy(
            update={**analyst_switches(choice.analyst), "model": choice.model}
        )
        try:
            with st.spinner("Assessing…"), _run_lock():
                st.session_state["story_result"] = _LastStory(
                    app.assess_story(settings, text), app.model_name(settings)
                )
            _spent(base, choice, 1)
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
    _trusted = is_trusted_local(sys.argv[1:])
    _choice = _sidebar(_base, trusted=_trusted)
    story_tab, run_tab, portfolio_tab, settings_tab = st.tabs(
        ["Assess a story", "Simulated run", "Portfolio", "Settings"]
    )
    with (
        settings_tab
    ):  # first in the script, last on screen: the other tabs read its values
        _run_settings = _settings_tab(_base, trusted=_trusted)
    _choice = replace(_choice, model=_run_settings.model)
    with run_tab:
        _run_tab(_base, _choice, _run_settings)
    with story_tab:
        _story_tab(_base, _choice)
    with portfolio_tab:
        _portfolio_tab(_base)
    _show_budget(_base, _choice)
