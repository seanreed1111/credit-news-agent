"""``credsim ui``: start the Streamlit server on the dashboard script, in this process.

There is no separate backend. The dashboard imports ``credsim`` and runs the analyst in the Streamlit
server's own Python process, so one command starts everything.
"""

from __future__ import annotations

from pathlib import Path

from credsim.settings import ConfigurationError, UiCommand

DASHBOARD = Path(__file__).resolve().with_name("dashboard.py")


def streamlit_args(command: UiCommand) -> list[str]:
    """The ``streamlit run`` arguments for these settings. Usage statistics and the email prompt are off."""
    return [
        "run",
        str(DASHBOARD),
        "--server.address",
        command.address,
        "--server.port",
        str(command.port),
        "--server.headless",
        "true" if command.headless else "false",
        "--server.showEmailPrompt",  # Streamlit's first-run email question would block the start
        "false",
        "--browser.gatherUsageStats",
        "false",
    ]


def launch(command: UiCommand) -> None:
    """Run the dashboard until Ctrl+C. Returns when the server stops."""
    try:
        from streamlit.web import cli as streamlit_cli
    except ImportError as error:
        raise ConfigurationError(
            "the dashboard needs Streamlit, which is in the 'ui' extra: run 'uv sync' in the repository "
            "(the dev group includes it) or 'uv sync --extra ui'."
        ) from error
    streamlit_cli.main(
        args=streamlit_args(command), prog_name="streamlit", standalone_mode=False
    )
