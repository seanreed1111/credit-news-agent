"""``credsim ui``: the arguments handed to Streamlit, and the subcommand that hands them over."""

from __future__ import annotations

from pathlib import Path

import pytest

from credsim import cli
from credsim.settings import UiCommand
from credsim.tests.bdd.steps.settings_steps import clean_environment
from credsim.ui import launch

pytestmark = pytest.mark.ui


@pytest.fixture(autouse=True)
def workdir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    clean_environment(monkeypatch, tmp_path)
    monkeypatch.delenv("CREDSIM_UI_PORT", raising=False)
    return tmp_path


def test_the_defaults_serve_on_localhost_8501_with_usage_stats_and_the_email_prompt_off() -> (
    None
):
    args = launch.streamlit_args(UiCommand())
    assert args[:2] == ["run", str(launch.DASHBOARD)]
    pairs = dict(zip(args[2::2], args[3::2], strict=True))
    assert pairs == {
        "--server.address": "localhost",
        "--server.port": "8501",
        "--server.headless": "false",
        "--server.showEmailPrompt": "false",
        "--browser.gatherUsageStats": "false",
    }


def test_the_dashboard_script_exists() -> None:
    assert launch.DASHBOARD.is_file()


def test_credsim_ui_passes_its_flags_to_streamlit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[UiCommand] = []
    monkeypatch.setattr(launch, "launch", seen.append)
    assert cli.main(["ui", "--port", "8600", "--headless", "true"]) == cli.EXIT_OK
    (command,) = seen
    assert (command.port, command.headless, command.address) == (
        8600,
        True,
        "localhost",
    )


def test_the_port_can_come_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CREDSIM_UI_PORT", "8777")
    assert UiCommand().port == 8777


def test_a_bad_port_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["ui", "--port", "0"]) == cli.EXIT_USAGE
    assert "port" in capsys.readouterr().err
