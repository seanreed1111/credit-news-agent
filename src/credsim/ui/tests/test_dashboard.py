"""The real dashboard script, driven by Streamlit's AppTest: no browser, no server, no network, no key."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from credsim.tests.bdd.steps.settings_steps import clean_environment
from credsim.tests.paths import SEED_DIR
from credsim.ui.launch import DASHBOARD

pytestmark = [pytest.mark.ui, pytest.mark.slow]

TIMEOUT = 60


@pytest.fixture
def dashboard(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> AppTest:
    clean_environment(
        monkeypatch, tmp_path
    )  # no ANTHROPIC_API_KEY: the keyword analyst is picked
    monkeypatch.setenv("CREDSIM_BOOK_DIR", str(SEED_DIR))
    monkeypatch.setenv("CREDSIM_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("CREDSIM_LOG_FILE", str(tmp_path / "logs" / "credsim.jsonl"))
    at = AppTest.from_file(str(DASHBOARD), default_timeout=TIMEOUT)
    at.run()
    assert not at.exception
    return at


def _text(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


def test_it_opens_on_three_tabs_with_the_keyword_analyst_when_there_is_no_key(
    dashboard: AppTest,
) -> None:
    assert [t.label for t in dashboard.tabs] == [
        "Simulated run",
        "Assess a story",
        "Portfolio",
    ]
    assert dashboard.sidebar.radio(key="analyst").value == "keyword"


def test_a_run_shows_every_item_and_the_score(
    dashboard: AppTest, tmp_path: Path
) -> None:
    dashboard.number_input(key="n").set_value(6)
    dashboard.button(key="run").click().run()
    assert not dashboard.exception
    headlines = [
        m for m in _text(dashboard).splitlines() if m.startswith("**[SIMULATED]")
    ]
    assert len(headlines) == 6
    labels = {m.label: m.value for m in dashboard.metric}
    assert (
        labels["Overall direction correct"] == "2/6"
    )  # the README's keyword run, seed 42
    assert labels["Failed items"] == "0"
    assert len(list((tmp_path / "runs").glob("*/assessments.jsonl"))) == 1


def test_a_pasted_story_shows_the_predicted_impact(dashboard: AppTest) -> None:
    dashboard.text_area(key="story").set_value(
        "Brazil's real fell 20% against the dollar\nMoney left the country."
    )
    dashboard.button(key="assess").click().run()
    assert not dashboard.exception
    labels = {m.label: m.value for m in dashboard.metric}
    assert "negative" in labels["Predicted impact on the lender"]
    (table,) = [d for d in dashboard.dataframe if "Analyst" in d.value.columns]
    assert set(table.value["Borrower"]) == {"Vale", "AB InBev"}
    assert "Answer" not in table.value.columns


def test_an_empty_story_is_refused_with_a_message(dashboard: AppTest) -> None:
    dashboard.button(key="assess").click().run()
    assert not dashboard.exception
    assert any("empty" in e.value for e in dashboard.error)


def test_the_portfolio_tab_lists_the_book(dashboard: AppTest) -> None:
    labels = {m.label: m.value for m in dashboard.metric}
    assert labels["Borrowers"] == "6"
    assert labels["Countries"] == "6"
    columns = [set(d.value.columns) for d in dashboard.dataframe]
    assert any("Internal rating (1 best, 10 default)" in c for c in columns)
    assert any("EAD linked by a story about it" in c for c in columns)


def test_the_llm_analyst_without_a_key_explains_what_to_do(dashboard: AppTest) -> None:
    dashboard.sidebar.radio(key="analyst").set_value("langgraph").run()
    assert any("ANTHROPIC_API_KEY" in w.value for w in dashboard.sidebar.warning)
    dashboard.button(key="run").click().run()
    assert not dashboard.exception
    assert any("ANTHROPIC_API_KEY" in e.value for e in dashboard.error)


def test_the_fake_model_runs_without_a_key_and_says_it_is_fake(
    dashboard: AppTest,
) -> None:
    dashboard.sidebar.radio(key="analyst").set_value("fake").run()
    assert any("Fake model" in i.value for i in dashboard.sidebar.info)
    assert not dashboard.sidebar.warning
    dashboard.button(key="run").click().run()
    assert not dashboard.exception
    assert not dashboard.error
    assert any("Fake model" in w.value for w in dashboard.warning)
    assert {m.label: m.value for m in dashboard.metric}["Failed items"] == "0"
    assert any("model=fake-model" in c.value for c in dashboard.caption)

    dashboard.text_area(key="story").set_value(
        "Brazil's real fell 20% against the dollar"
    )
    dashboard.button(key="assess").click().run()
    assert not dashboard.exception
    (table,) = [d for d in dashboard.dataframe if "Analyst" in d.value.columns]
    assert all(r.startswith("[fake model]") for r in table.value["Reason"])
