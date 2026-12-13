"""The real dashboard script, driven by Streamlit's AppTest: no browser, no server, no network, no key."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from credsim import app
from credsim.adapters.llm.fake_model import FakeModelClient
from credsim.tests.bdd.steps.settings_steps import clean_environment
from credsim.tests.paths import SEED_DIR
from credsim.ui.access import MAX_CODE_ATTEMPTS, TRUSTED_LOCAL_ARG
from credsim.ui.examples import EXAMPLE_STORIES
from credsim.ui.launch import DASHBOARD

pytestmark = [pytest.mark.ui, pytest.mark.slow]

TIMEOUT = 60


def open_dashboard(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    trusted: bool = False,
    env: dict[str, str] | None = None,
) -> AppTest:
    """The dashboard as Streamlit would run it. Gated (as when hosted) unless ``trusted``, which is what
    ``credsim ui`` on a loopback address passes to the script."""
    clean_environment(monkeypatch, tmp_path)  # no ANTHROPIC_API_KEY, no access code
    monkeypatch.setenv("CREDSIM_BOOK_DIR", str(SEED_DIR))
    monkeypatch.setenv("CREDSIM_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("CREDSIM_LOG_FILE", str(tmp_path / "logs" / "credsim.jsonl"))
    for name, value in (env or {}).items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(
        sys, "argv", ["dashboard.py", *([TRUSTED_LOCAL_ARG] if trusted else [])]
    )
    at = AppTest.from_file(str(DASHBOARD), default_timeout=TIMEOUT)
    at.run()
    assert not at.exception
    return at


@pytest.fixture
def dashboard(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> AppTest:
    return open_dashboard(monkeypatch, tmp_path)


def _text(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


def test_it_opens_on_four_tabs_with_the_fake_model_by_default(
    dashboard: AppTest,
) -> None:
    assert [t.label for t in dashboard.tabs] == [
        "Assess a story",
        "Simulated run",
        "Portfolio",
        "Settings",
    ]
    assert dashboard.sidebar.radio(key="analyst").value == "fake"


def test_each_analyst_choice_says_what_it_is(dashboard: AppTest) -> None:
    radio = dashboard.sidebar.radio(key="analyst")
    assert list(radio.options) == ["Keyword baseline", "LLM analyst with a fake model"]
    assert radio.label == "Who judges each news item?"


def test_items_and_seed_live_in_the_settings_tab_with_the_old_defaults(
    dashboard: AppTest,
) -> None:
    settings_tab = dashboard.tabs[3]
    assert settings_tab.number_input(key="n").value == 6
    assert settings_tab.number_input(key="seed").value == 42
    assert not dashboard.tabs[1].number_input  # the run tab has no settings of its own
    assert any("6 news items, seed 42" in c.value for c in dashboard.tabs[1].caption)
    assert not dashboard.text_input  # a hosted visitor cannot change the model
    assert any("fixed here" in m.value for m in settings_tab.markdown)


def test_a_seed_set_in_settings_changes_the_run(dashboard: AppTest) -> None:
    dashboard.number_input(key="n").set_value(3)
    dashboard.number_input(key="seed").set_value(7).run()
    assert any("3 news items, seed 7" in c.value for c in dashboard.tabs[1].caption)
    dashboard.button(key="run").click().run()
    assert not dashboard.exception
    assert {m.label: m.value for m in dashboard.metric}[
        "Overall direction correct"
    ].endswith("/3")


def test_a_run_shows_every_item_and_the_score(
    dashboard: AppTest, tmp_path: Path
) -> None:
    dashboard.sidebar.radio(key="analyst").set_value("keyword").run()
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
    dashboard.sidebar.radio(key="analyst").set_value("keyword").run()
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


def test_the_llm_analyst_without_a_key_explains_what_to_do(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dashboard = open_dashboard(monkeypatch, tmp_path, trusted=True)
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


# The gate on the paid analyst (credsim.ui.access): a hosted dashboard is gated, `credsim ui` on
# localhost is not. A test key stands in for the real one and the "live" client is the fake model, so
# nothing here reaches the network.

TEST_KEY = "sk-ant-test-gate-key"
REAL_LABEL = "langgraph"
REAL_SHOWN = "LLM analyst with Claude"  # how the radio shows it
CODE_ENTRY = "access_code_entry"
CODE = "correct-horse-battery"


@pytest.fixture
def no_network_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app, "_live_llm", lambda settings: FakeModelClient())


def _options(at: AppTest) -> list[str]:
    return list(at.sidebar.radio(key="analyst").options)


def _unlock(at: AppTest, code: str) -> None:
    at.sidebar.text_input(key=CODE_ENTRY).set_value(code)
    at.sidebar.button(key="unlock").click().run()
    assert not at.exception


def test_a_hosted_dashboard_with_a_key_but_no_access_code_never_offers_the_real_llm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    at = open_dashboard(monkeypatch, tmp_path, env={"ANTHROPIC_API_KEY": TEST_KEY})
    assert REAL_SHOWN not in _options(at)
    assert at.sidebar.radio(key="analyst").value == "fake"
    assert not at.sidebar.text_input  # no code configured: no box to type one into


def test_a_too_short_access_code_keeps_the_gate_shut(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    at = open_dashboard(
        monkeypatch,
        tmp_path,
        env={"ANTHROPIC_API_KEY": TEST_KEY, "CREDSIM_DEMO_ACCESS_CODE": "short"},
    )
    assert REAL_SHOWN not in _options(at)
    assert any("shorter than" in e.value for e in at.sidebar.error)
    assert not any("short" == e.value for e in at.sidebar.error)


def test_a_wrong_code_is_refused_and_the_entry_is_emptied(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    at = open_dashboard(
        monkeypatch,
        tmp_path,
        env={"ANTHROPIC_API_KEY": TEST_KEY, "CREDSIM_DEMO_ACCESS_CODE": CODE},
    )
    _unlock(at, "not-the-right-code")
    assert REAL_SHOWN not in _options(at)
    assert any("not right" in e.value for e in at.sidebar.error)
    assert at.sidebar.text_input(key=CODE_ENTRY).value == ""


def test_too_many_wrong_codes_lock_the_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    at = open_dashboard(
        monkeypatch,
        tmp_path,
        env={"ANTHROPIC_API_KEY": TEST_KEY, "CREDSIM_DEMO_ACCESS_CODE": CODE},
    )
    for attempt in range(MAX_CODE_ATTEMPTS):
        _unlock(at, f"wrong-guess-number-{attempt}")
    assert not at.sidebar.text_input  # the box is gone, even for the right code
    assert any("Too many wrong codes" in e.value for e in at.sidebar.error)
    assert REAL_SHOWN not in _options(at)


@pytest.mark.usefixtures("no_network_model")
def test_the_right_code_unlocks_the_real_llm_up_to_the_session_cap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    at = open_dashboard(
        monkeypatch,
        tmp_path,
        env={
            "ANTHROPIC_API_KEY": TEST_KEY,
            "CREDSIM_DEMO_ACCESS_CODE": CODE,
            "CREDSIM_DEMO_REAL_ITEM_LIMIT": "3",
        },
    )
    _unlock(at, CODE)
    assert REAL_SHOWN in _options(at)
    assert not any(
        t.key == CODE_ENTRY for t in at.sidebar.text_input
    )  # box gone once unlocked
    assert not any(t.key == "model" for t in at.text_input)  # the model is fixed
    sidebar_text = " ".join(s.value for s in at.sidebar.success)
    assert "3 of 3" in sidebar_text
    assert CODE not in sidebar_text

    at.sidebar.radio(key="analyst").set_value(REAL_LABEL).run()
    at.number_input(key="n").set_value(2)
    at.button(key="run").click().run()
    assert not at.exception
    assert not at.error
    assert {m.label: m.value for m in at.metric}["Failed items"] == "0"
    assert any("1 of 3" in s.value for s in at.sidebar.success)

    at.number_input(key="n").set_value(
        2
    )  # one item left: a run of two is refused, nothing runs
    at.button(key="run").click().run()
    assert any("1 more news items" in e.value for e in at.error)

    at.text_area(key="story").set_value("Brazil's real fell 20% against the dollar")
    at.button(key="assess").click().run()  # a story is one item: it fits
    assert not at.exception
    assert any("0 of 3" in s.value for s in at.sidebar.success)
    at.button(key="assess").click().run()
    assert any("0 more news items" in e.value for e in at.error)


def test_credsim_ui_on_localhost_offers_the_real_llm_without_a_code_or_a_cap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    at = open_dashboard(
        monkeypatch, tmp_path, trusted=True, env={"ANTHROPIC_API_KEY": TEST_KEY}
    )
    assert at.sidebar.radio(key="analyst").value == REAL_LABEL
    assert any(t.key == "model" for t in at.tabs[3].text_input)  # in Settings
    assert not any(t.key == CODE_ENTRY for t in at.sidebar.text_input)


def test_a_hosted_run_does_not_show_where_the_server_saved_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    at = open_dashboard(monkeypatch, tmp_path)
    at.number_input(key="n").set_value(2)
    at.button(key="run").click().run()
    assert not at.exception
    captions = [c.value for c in at.caption if c.value.startswith("Run ")]
    assert captions
    assert not any("saved to" in c for c in captions)
    assert not any(str(tmp_path) in c for c in captions)


def test_a_local_run_shows_where_it_was_saved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    at = open_dashboard(monkeypatch, tmp_path, trusted=True)
    at.number_input(key="n").set_value(2)
    at.button(key="run").click().run()
    assert not at.exception
    assert any("saved to" in c.value for c in at.caption)


def test_an_example_story_fills_the_box_and_clears_the_old_call(
    dashboard: AppTest,
) -> None:
    first = EXAMPLE_STORIES[0]
    dashboard.button(key="example_0").click().run()
    assert dashboard.text_area(key="story").value == first.text
    dashboard.button(key="assess").click().run()
    assert not dashboard.exception
    assert any(m.label.startswith("Predicted impact") for m in dashboard.metric)
    dashboard.button(key="example_1").click().run()
    assert dashboard.text_area(key="story").value == EXAMPLE_STORIES[1].text
    assert not any(m.label.startswith("Predicted impact") for m in dashboard.metric)
