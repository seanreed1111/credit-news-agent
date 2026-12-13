"""The ``credsim`` command (docs/intent.md section 8): pydantic-settings ``CliApp`` with subcommands.

``credsim run`` reads its settings from the command line, then the environment, then ``.env``.
``credsim ui`` starts the Streamlit dashboard (``credsim.ui``). Later commands slot in beside them as
more subcommand fields on ``Credsim``.
"""

from __future__ import annotations

import io
import sys
from collections.abc import Sequence

from pydantic import PrivateAttr, ValidationError
from pydantic_settings import (
    BaseSettings,
    CliApp,
    CliSubCommand,
    SettingsConfigDict,
)

from credsim import app
from credsim.settings import ConfigurationError, RunCommand, UiCommand

EXIT_OK = 0
EXIT_ITEMS_FAILED = 1
EXIT_USAGE = 2

SECRET_FLAGS = (
    "--anthropic-api-key",
    "--anthropic_api_key",
    "--demo-access-code",
    "--demo_access_code",
)


class Credsim(BaseSettings):
    """credsim: a simulated credit desk."""

    model_config = SettingsConfigDict(cli_kebab_case=True)

    run: CliSubCommand[RunCommand]
    ui: CliSubCommand[UiCommand]

    _exit_code: int = PrivateAttr(default=EXIT_OK)

    @property
    def exit_code(self) -> int:
        return self._exit_code

    def cli_cmd(self) -> None:
        if self.ui is not None:
            # Imported here so `credsim run` never loads Streamlit.
            from credsim.ui.launch import launch

            launch(self.ui)
            return
        if self.run is None:
            raise ConfigurationError(
                "a command is required: run or ui (try 'credsim run --help')"
            )
        summary = app.run(self.run)
        if summary.results is not None:
            print(f"results: {summary.results}", file=sys.stderr)
        if summary.failed:
            self._exit_code = EXIT_ITEMS_FAILED


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command. Returns the exit code: 0 ok, 1 some items failed, 2 bad usage or configuration."""
    _utf8_output()
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        _refuse_key_flag(args)
        command = CliApp.run(Credsim, cli_args=_long_n_flag(args))
    except SystemExit as stop:  # argparse: bad flag, --help
        return stop.code if isinstance(stop.code, int) else EXIT_USAGE
    except ConfigurationError as error:
        print(f"credsim: error: {error}", file=sys.stderr)
        return EXIT_USAGE
    except ValidationError as error:
        print(_settings_problem(error), file=sys.stderr)
        return EXIT_USAGE
    return command.exit_code


def _utf8_output() -> None:
    """The printout has check marks. A Windows pipe defaults to the ANSI code page, which has none."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _refuse_key_flag(args: Sequence[str]) -> None:
    """A key on the command line ends up in shell history and process lists: environment or .env only."""
    if any(arg.split("=", 1)[0] in SECRET_FLAGS for arg in args):
        raise ConfigurationError(
            "secrets are not flags: set ANTHROPIC_API_KEY or CREDSIM_DEMO_ACCESS_CODE in the environment "
            "or in .env"
        )


def _long_n_flag(args: Sequence[str]) -> list[str]:
    """Accept ``--n 10`` as the spec and README write it.

    pydantic-settings turns the one-letter field ``n`` into the short flag ``-n`` and offers no way to
    make it ``--n``. The field has to stay ``n`` (``Settings(n=3)``, ``CREDSIM_N``), so the flag is
    translated here, once, before parsing.
    """
    return [
        "-n" + arg[len("--n") :] if arg == "--n" or arg.startswith("--n=") else arg
        for arg in args
    ]


def _settings_problem(error: ValidationError) -> str:
    lines = ["credsim: error: invalid setting"]
    for problem in error.errors():
        field = ".".join(str(part) for part in problem["loc"] if part != "run")
        lines.append(f"  {field}: {problem['msg']}")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
