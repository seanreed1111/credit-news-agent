"""The run loop's accounting and start-up checks, below the level of the printed features."""

from __future__ import annotations

from io import StringIO
from pathlib import Path

import pytest

from credsim import app
from credsim.domain.models import Assessment, NewsItem
from credsim.settings import ConfigurationError, Settings, analyst_switches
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
        analyst_is_keyword=True,
        book_dir=SEED_DIR,
        runs_dir=tmp_path / "runs",
        log_file=tmp_path / "logs" / "credsim.jsonl",
    )


def test_a_langgraph_run_with_no_key_and_no_model_fails_before_writing_anything(
    settings: Settings,
) -> None:
    out = StringIO()
    with pytest.raises(ConfigurationError, match="ANTHROPIC_API_KEY"):
        app.run(settings.model_copy(update=analyst_switches("langgraph")), out=out)
    assert out.getvalue() == ""
    assert not settings.runs_dir.exists()
    assert not settings.log_file.exists()


def test_an_injected_model_needs_no_key(settings: Settings) -> None:
    summary = app.run(
        settings.model_copy(update={**analyst_switches("langgraph"), "n": 1}),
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
        settings.model_copy(update={**analyst_switches("langgraph"), "n": 2}),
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
        settings.model_copy(update={**analyst_switches("langgraph"), "n": 1}),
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
    rows = app._borrower_calls(
        assessment, answers, {"apple": "Apple", "shell": "Shell"}
    )
    by_name = {r.name: r for r in rows}
    assert (by_name["Shell"].called, by_name["Shell"].answer) == (
        app.MISSING,
        "positive",
    )
    assert by_name["Apple"].called == by_name["Apple"].answer == "negative"


def test_a_candidate_the_answer_does_not_list_is_scored_against_neutral() -> None:
    assessment = make_assessment("item-1", overall="negative")
    rows = app._borrower_calls(assessment, {}, {"apple": "Apple"})
    (row,) = rows
    assert (row.called, row.answer) == ("negative", "neutral")


def test_an_unknown_company_id_is_shown_as_the_id() -> None:
    assessment = make_assessment("item-1")
    (row,) = app._borrower_calls(assessment, {}, {})
    assert row.name == "apple"


def test_without_an_answer_key_nothing_is_scored_and_no_one_is_missing() -> None:
    assessment = make_assessment("item-1", overall="negative")
    (row,) = app._borrower_calls(assessment, None, {"apple": "Apple"})
    assert (row.called, row.answer, row.correct) == ("negative", None, None)


# --- the seams the dashboard uses -------------------------------------------------------------------


def test_simulate_hands_over_each_result_and_prints_nothing(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[app.ItemResult] = []
    summary = app.simulate(
        settings, store=InMemoryAssessmentStore(), on_item=seen.append
    )
    assert len(seen) == summary.items == 6
    assert capsys.readouterr().out == ""
    assert all(r.item.headline.startswith("[SIMULATED]") for r in seen)
    assert all(r.answer is not None and r.error is None for r in seen)
    assert summary.overall_correct == sum(bool(r.overall_correct) for r in seen)
    assert summary.borrower_total == sum(len(r.borrowers) for r in seen)
    assert summary.analyst == "keyword"


def test_simulate_and_run_score_the_same(settings: Settings) -> None:
    printed = app.run(settings, store=InMemoryAssessmentStore(), out=StringIO())
    quiet = app.simulate(settings, store=InMemoryAssessmentStore())
    assert (
        printed.overall_correct,
        printed.borrower_correct,
        printed.borrower_total,
    ) == (
        quiet.overall_correct,
        quiet.borrower_correct,
        quiet.borrower_total,
    )


def test_a_failing_item_is_handed_over_with_its_error(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Broken:
        name = "broken"

        def assess(self, item: NewsItem) -> Assessment:
            raise RuntimeError("model fell over")

    monkeypatch.setattr(app, "_analyst", lambda *_args, **_kwargs: Broken())
    seen: list[app.ItemResult] = []
    summary = app.simulate(
        settings.model_copy(update={"n": 2}),
        store=InMemoryAssessmentStore(),
        on_item=seen.append,
    )
    assert summary.failed == 2
    assert all(r.error is not None and "model fell over" in r.error for r in seen)
    assert all(r.overall is None and r.borrowers == () for r in seen)


def test_a_pasted_story_is_assessed_without_an_answer(settings: Settings) -> None:
    result = app.assess_story(
        settings,
        "Brazil's real fell 20% against the dollar\nCapital left the country.",
    )
    assert result.item.headline == "Brazil's real fell 20% against the dollar"
    assert result.item.body == "Capital left the country."
    assert result.item.is_simulated is False
    assert result.item.source == app.PASTED_SOURCE
    assert result.answer is None and result.overall_correct is None
    assert {b.name for b in result.borrowers} == {"Vale", "AB InBev"}
    assert all(b.called == "negative" and b.correct is None for b in result.borrowers)
    assert result.overall == "negative"
    assert settings.log_file.is_file()
    assert not settings.runs_dir.exists()  # a pasted story is not stored


def test_a_pasted_story_naming_no_borrower_has_no_calls(settings: Settings) -> None:
    result = app.assess_story(settings, "Local bakery wins a prize for its sourdough")
    assert result.borrowers == ()
    assert result.overall == "neutral"


def test_a_pasted_story_with_the_llm_analyst_needs_a_key(settings: Settings) -> None:
    with pytest.raises(ConfigurationError, match="ANTHROPIC_API_KEY"):
        app.assess_story(
            settings.model_copy(update=analyst_switches("langgraph")), "Apple cuts jobs"
        )


@pytest.mark.parametrize("text", ["", "   ", "\n\n  \n"])
def test_an_empty_story_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="empty"):
        app.story_item(text)


def test_a_story_skips_leading_blank_lines_and_has_a_stable_id() -> None:
    first = app.story_item("\n\n  Shell cuts its dividend  \nbody line\n")
    again = app.story_item("\n\n  Shell cuts its dividend  \nbody line\n")
    assert first.headline == "Shell cuts its dividend"
    assert first.body == "body line"
    assert first.item_id == again.item_id
    assert first.item_id.startswith("pasted-")


def test_the_book_view_lists_every_borrower_and_country_with_exposure(
    settings: Settings,
) -> None:
    book = app.book_view(settings)
    assert len(book.companies) == 6
    assert len(book.countries) == 6
    vale = next(c for c in book.companies if c.counterparty.id == "vale")
    assert vale.domicile_name == "Brazil"
    assert vale.committed == 250 and vale.drawn == 170
    assert vale.ead == 202  # 150 + 20 + 0.40 x 80, as the seed file says
    brazil = next(r for r in book.countries if r.country.iso3 == "BRA")
    assert brazil.domiciled == ("Vale",)
    assert set(brazil.operating) == {"Vale", "AB InBev"}
    ab_inbev = next(c for c in book.companies if c.counterparty.id == "ab_inbev")
    assert brazil.linked_ead == vale.ead + ab_inbev.ead
    assert book.total_ead == sum(c.ead for c in book.companies)


# --- the fake model -------------------------------------------------------------------------------


def test_a_fake_run_needs_no_key_and_runs_the_langgraph_analyst(
    settings: Settings,
) -> None:
    fake = settings.model_copy(update=analyst_switches("fake"))
    assert fake.anthropic_api_key is None
    out = StringIO()
    summary = app.run(fake, store=InMemoryAssessmentStore(), out=out)
    assert summary.failed == 0
    assert summary.analyst == "langgraph"
    assert summary.model == app.FAKE_MODEL
    printed = out.getvalue()
    assert "model=fake-model" in printed
    assert "[fake model]" in printed
    assert "not assessed" not in printed


def test_a_fake_run_is_the_same_every_time(settings: Settings) -> None:
    fake = settings.model_copy(update=analyst_switches("fake"))
    first: list[app.ItemResult] = []
    second: list[app.ItemResult] = []
    app.simulate(fake, store=InMemoryAssessmentStore(), on_item=first.append)
    app.simulate(fake, store=InMemoryAssessmentStore(), on_item=second.append)
    assert [(r.overall, r.borrowers) for r in first] == [
        (r.overall, r.borrowers) for r in second
    ]
    assert all(b.reason for r in first for b in r.borrowers)


def test_a_pasted_story_with_the_fake_model_gives_reasons(settings: Settings) -> None:
    result = app.assess_story(
        settings.model_copy(update=analyst_switches("fake")),
        "Brazil's real fell 20% against the dollar\nCapital left the country.",
    )
    calls = {b.name: b.called for b in result.borrowers}
    assert calls == {"Vale": "positive", "AB InBev": "negative"}
    assert all(b.reason.startswith("[fake model]") for b in result.borrowers)


def test_model_name_follows_the_analyst(settings: Settings) -> None:
    assert app.model_name(settings) is None
    assert (
        app.model_name(settings.model_copy(update=analyst_switches("fake")))
        == "fake-model"
    )
    assert (
        app.model_name(settings.model_copy(update=analyst_switches("langgraph")))
        == settings.model
    )
