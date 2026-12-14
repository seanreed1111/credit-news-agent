"""The ``credsim`` command: flags, exit codes and what goes to stdout versus stderr."""

from __future__ import annotations

from pathlib import Path

import pytest

from credsim import app, cli
from credsim.tests.bdd.steps.settings_steps import clean_environment
from credsim.tests.paths import SEED_DIR

FAKE_KEY = "sk-ant-test-sentinel"


@pytest.fixture
def workdir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A clean environment whose book, runs and log locations are temporary folders."""
    clean_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("CREDSIM_BOOK_DIR", str(SEED_DIR))
    monkeypatch.setenv("CREDSIM_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("CREDSIM_LOG_FILE", str(tmp_path / "logs" / "credsim.jsonl"))
    return tmp_path


def _headlines(out: str) -> list[str]:
    return [line for line in out.splitlines() if line.startswith("[SIMULATED]")]


@pytest.mark.parametrize(
    "flag",
    [["--n", "4"], ["--n=4"], ["-n", "4"], ["-n=4"]],
    ids=["--n 4", "--n=4", "-n 4", "-n=4"],
)
def test_the_item_count_flag_works_in_every_spelling(
    workdir: Path, capsys: pytest.CaptureFixture[str], flag: list[str]
) -> None:
    assert cli.main(["run", "--analyst-is-keyword", "true", *flag]) == 0
    assert len(_headlines(capsys.readouterr().out)) == 4


def test_other_long_flags_are_not_rewritten(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(["run", "--analyst-is-keyword", "true", "--n", "2", "--seed", "7"])
    assert code == 0
    assert len(_headlines(capsys.readouterr().out)) == 2


def test_the_results_path_goes_to_stderr_and_stdout_stays_clean(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.main(["run", "--analyst-is-keyword", "true", "--n", "2"])
    captured = capsys.readouterr()
    assert "results:" in captured.err
    assert "assessments.jsonl" in captured.err
    assert "results:" not in captured.out


@pytest.mark.parametrize(
    "flag", [["--anthropic-api-key", FAKE_KEY], [f"--anthropic-api-key={FAKE_KEY}"]]
)
def test_an_api_key_on_the_command_line_is_refused_and_never_echoed(
    workdir: Path, capsys: pytest.CaptureFixture[str], flag: list[str]
) -> None:
    code = cli.main(["run", "--analyst-is-keyword", "true", *flag])
    captured = capsys.readouterr()
    assert code == cli.EXIT_USAGE
    assert "ANTHROPIC_API_KEY" in captured.err
    assert FAKE_KEY not in captured.err + captured.out
    assert captured.out == ""
    assert not (workdir / "runs").exists()


def test_a_missing_key_message_says_how_to_fix_it(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(["run", "--analyst-is-keyword", "false"])
    err = capsys.readouterr().err
    assert code == cli.EXIT_USAGE
    assert "ANTHROPIC_API_KEY" in err
    assert "--analyst-is-keyword true" in err
    assert "--model-is-fake true" in err
    assert "Traceback" not in err


def test_a_bad_value_from_the_environment_is_a_usage_error_not_a_traceback(
    workdir: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CREDSIM_ANALYST_IS_KEYWORD", "gpt")
    code = cli.main(["run"])
    err = capsys.readouterr().err
    assert code == cli.EXIT_USAGE
    assert "analyst_is_keyword" in err
    assert "Traceback" not in err


def test_zero_items_is_refused(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(["run", "--analyst-is-keyword", "true", "--n", "0"])
    assert code == cli.EXIT_USAGE
    assert "n" in capsys.readouterr().err


def test_a_missing_book_folder_names_the_setting_that_fixes_it(
    workdir: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CREDSIM_BOOK_DIR", str(workdir / "no-such-folder"))
    code = cli.main(["run", "--analyst-is-keyword", "true"])
    captured = capsys.readouterr()
    assert code == cli.EXIT_USAGE
    assert "CREDSIM_BOOK_DIR" in captured.err
    assert captured.out == ""
    assert not (workdir / "runs").exists()


def test_help_succeeds_and_lists_the_run_command(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["--help"]) == 0
    assert "run" in capsys.readouterr().out


def test_run_help_does_not_offer_an_api_key_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["run", "--help"]) == 0
    out = capsys.readouterr().out
    assert "api-key" not in out.lower()
    assert "--analyst-is-keyword" in out
    assert "--model-is-fake" in out
    assert "--book-dir" in out


def test_the_exit_code_is_one_when_some_items_failed(
    workdir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fake_run(settings: object, **_: object) -> app.RunSummary:
        return app.RunSummary(
            run_id="r",
            items=3,
            failed=1,
            overall_correct=2,
            overall_total=3,
            borrower_correct=2,
            borrower_total=3,
            results=None,
        )

    monkeypatch.setattr(app, "run", fake_run)
    assert cli.main(["run", "--analyst-is-keyword", "true"]) == cli.EXIT_ITEMS_FAILED
    assert "results:" not in capsys.readouterr().err  # no file, no path to print


def test_no_command_is_a_usage_error_that_names_run(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main([]) == cli.EXIT_USAGE
    assert "run" in capsys.readouterr().err


@pytest.mark.parametrize(
    "flag",
    [["--demo-access-code", "open-sesame-123"], ["--demo-access-code=open-sesame-123"]],
)
def test_the_demo_access_code_on_the_command_line_is_refused_and_never_echoed(
    workdir: Path, capsys: pytest.CaptureFixture[str], flag: list[str]
) -> None:
    code = cli.main(["run", "--analyst-is-keyword", "true", *flag])
    captured = capsys.readouterr()
    assert code == cli.EXIT_USAGE
    assert "CREDSIM_DEMO_ACCESS_CODE" in captured.err
    assert "open-sesame-123" not in captured.err + captured.out
    assert not (workdir / "runs").exists()
