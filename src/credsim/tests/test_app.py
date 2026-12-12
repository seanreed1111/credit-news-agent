"""The run loop's accounting and start-up checks, below the level of the printed features."""

from __future__ import annotations

from io import StringIO
from pathlib import Path

import pytest

from credsim import app
from credsim.settings import ConfigurationError, Settings
from credsim.tests.bdd.steps.settings_steps import clean_environment
from credsim.tests.builders import make_assessment, make_truth
from credsim.tests.fakes import FakeLlmClient, InMemoryAssessmentStore
from credsim.tests.paths import SEED_DIR


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Settings:
    clean_environment(monkeypatch, tmp_path)
    return Settings(
        n=6,
        seed=42,
        analyst="keyword",
        book_dir=SEED_DIR,
        runs_dir=tmp_path / "runs",
        log_file=tmp_path / "logs" / "credsim.jsonl",
    )


def test_a_langgraph_run_with_no_key_and_no_model_fails_before_writing_anything(
    settings: Settings,
) -> None:
    out = StringIO()
    with pytest.raises(ConfigurationError, match="ANTHROPIC_API_KEY"):
        app.run(settings.model_copy(update={"analyst": "langgraph"}), out=out)
    assert out.getvalue() == ""
    assert not settings.runs_dir.exists()
    assert not settings.log_file.exists()


def test_an_injected_model_needs_no_key(settings: Settings) -> None:
    summary = app.run(
        settings.model_copy(update={"analyst": "langgraph", "n": 1}),
        llm=FakeLlmClient(
            [[]]
        ),  # one scripted reply, empty: the candidates become "not assessed"
        store=InMemoryAssessmentStore(),
        out=StringIO(),
    )
    assert summary.items == 1


def test_a_missing_book_is_a_configuration_error_naming_the_folder(
    settings: Settings, tmp_path: Path
) -> None:
    broken = settings.model_copy(update={"book_dir": tmp_path / "nowhere"})
    with pytest.raises(ConfigurationError, match="nowhere"):
        app.run(broken, out=StringIO())


def test_two_runs_with_the_same_settings_get_different_run_ids(
    settings: Settings,
) -> None:
    first = app.run(settings, store=InMemoryAssessmentStore(), out=StringIO())
    second = app.run(settings, store=InMemoryAssessmentStore(), out=StringIO())
    assert first.run_id != second.run_id


def test_a_failed_item_counts_as_wrong_in_the_overall_total(settings: Settings) -> None:
    out = StringIO()
    summary = app.run(
        settings.model_copy(update={"analyst": "langgraph", "n": 2}),
        llm=FakeLlmClient([RuntimeError("boom"), RuntimeError("boom")]),
        store=InMemoryAssessmentStore(),
        out=out,
    )
    assert (summary.items, summary.failed) == (2, 2)
    assert summary.overall_total == 2
    assert summary.overall_correct == 0
    assert "2 failed (counted wrong)" in out.getvalue()
    assert "assessment failed" in out.getvalue()


def test_a_failed_item_is_not_stored(settings: Settings) -> None:
    store = InMemoryAssessmentStore()
    app.run(
        settings.model_copy(update={"analyst": "langgraph", "n": 1}),
        llm=FakeLlmClient([RuntimeError("boom")]),
        store=store,
        out=StringIO(),
    )
    assert store.saved == []


def test_the_summary_carries_the_results_file_for_a_jsonl_store(
    settings: Settings,
) -> None:
    summary = app.run(settings, out=StringIO())
    assert summary.results is not None
    assert summary.results.name == "assessments.jsonl"
    assert summary.results.is_file()


def test_the_summary_has_no_results_file_for_an_in_memory_store(
    settings: Settings,
) -> None:
    summary = app.run(settings, store=InMemoryAssessmentStore(), out=StringIO())
    assert summary.results is None


def test_the_default_output_is_standard_output(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    app.run(settings.model_copy(update={"n": 1}), store=InMemoryAssessmentStore())
    assert capsys.readouterr().out.startswith("[SIMULATED]")


# --- scoring rows ---------------------------------------------------------------------------------


def test_a_borrower_the_answer_names_but_the_analyst_never_linked_is_missing_and_wrong() -> (
    None
):
    assessment = make_assessment("item-1", overall="negative")  # impacts: apple only
    truth = make_truth("negative")
    answers = {i.obligor_id: i.direction for i in truth.impacts}
    answers["shell"] = "positive"
    rows = app._borrower_rows(assessment, answers, {"apple": "Apple", "shell": "Shell"})
    by_name = {r.name: r for r in rows}
    assert (by_name["Shell"].called, by_name["Shell"].answer) == (
        app.MISSING,
        "positive",
    )
    assert by_name["Apple"].called == by_name["Apple"].answer == "negative"


def test_a_candidate_the_answer_does_not_list_is_scored_against_neutral() -> None:
    assessment = make_assessment("item-1", overall="negative")
    rows = app._borrower_rows(assessment, {}, {"apple": "Apple"})
    (row,) = rows
    assert (row.called, row.answer) == ("negative", "neutral")


def test_an_unknown_company_id_is_shown_as_the_id() -> None:
    assessment = make_assessment("item-1")
    (row,) = app._borrower_rows(assessment, {}, {})
    assert row.name == "apple"
