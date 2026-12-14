"""``credsim ui``: start the Streamlit server on the dashboard script, in this process.

There is no separate backend. The dashboard imports ``credsim`` and runs the analyst in the Streamlit
server's own Python process, so one command starts everything.
"""

from __future__ import annotations

from pathlib import Path

from credsim.settings import ConfigurationError, UiCommand
from credsim.ui.access import TRUSTED_LOCAL_ARG, is_loopback

DASHBOARD = Path(__file__).resolve().with_name("dashboard.py")


def streamlit_args(command: UiCommand) -> list[str]:
    """The ``streamlit run`` arguments for these settings. Usage statistics and the email prompt are off.

    On a loopback address only this computer can reach the page, so the dashboard is told it is trusted
    (``TRUSTED_LOCAL_ARG`` after ``--``) and offers the paid analyst without the demo access code. On any
    other address it is gated like a public deployment (``credsim.ui.access``).
    """
    local = is_loopback(command.address)
    trusted = ["--", TRUSTED_LOCAL_ARG] if local else []
    return [
        "run",
        str(DASHBOARD),
        "--server.address",
        command.address,
        "--server.port",
        str(command.port),
        "--server.headless",
        "true" if command.headless_is_on else "false",
        "--server.showEmailPrompt",  # Streamlit's first-run email question would block the start
        "false",
        "--browser.gatherUsageStats",
        "false",
        # .streamlit/config.toml hides tracebacks from visitors; the owner's own machine shows them all.
        "--client.showErrorDetails",
        "full" if local else "type",
        *trusted,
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
