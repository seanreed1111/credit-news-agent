"""Steps for ../features/settings.feature, plus the clean-environment steps the CLI features share."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path

import pytest
from pydantic import ValidationError
from pytest_bdd import given, parsers, then, when

from credsim.domain.exposure import RiskParams
from credsim.settings import Settings

# Every name Settings can read. os.environ is off limits outside settings.py and app.py (ruff TID251),
# so the list is explicit; add a name here when Settings gains a field.
ENV_NAMES = [
    "ANTHROPIC_API_KEY",
    *(
        f"CREDSIM_{n}"
        for n in (
            "N",
            "SEED",
            "ANALYST_IS_KEYWORD",
            "MODEL_IS_FAKE",
            "MODEL",
            "BOOK_DIR",
            "RUNS_DIR",
            "LOG_FILE",
            "CCF_COMMITTED",
            "CCF_CANCELLABLE",
            "NEUTRAL_BAND",
            "ANTHROPIC_API_KEY",
            "DEMO_ACCESS_CODE",
            "DEMO_REAL_ITEM_LIMIT",
            "DEMO_DEFAULT_ANALYST_IS_KEYWORD",
        )
    ),
]
SENTINEL_KEY = "sk-ant-test-sentinel"


def clean_environment(monkeypatch: pytest.MonkeyPatch, workdir: Path) -> None:
    """Work in an empty folder (no stray .env) with none of our variables set."""
    monkeypatch.chdir(workdir)
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


@given("a clean working directory with no credsim environment variables")
def clean_working_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    clean_environment(monkeypatch, tmp_path)


@given(parsers.parse('the environment variable "{name}" is "{value}"'))
def set_env(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)


@given(parsers.parse('a .env file containing "{line}"'))
def dotenv_file(tmp_path: Path, line: str) -> None:
    with (tmp_path / ".env").open("a", encoding="utf-8") as f:
        f.write(line + "\n")


@given(parsers.parse('a file "{name}" containing "{text}"'))
def plain_file(tmp_path: Path, name: str, text: str) -> None:
    (tmp_path / name).write_text(text + "\n", encoding="utf-8")


@when("the settings are loaded", target_fixture="settings")
def load_settings() -> Settings:
    return Settings()


@when(parsers.parse("the settings are loaded with n {n:d}"), target_fixture="settings")
def load_settings_with_n(n: int) -> Settings:
    return Settings(n=n)


@when("I try to load the settings", target_fixture="error")
def try_load_settings() -> Exception:
    with pytest.raises(ValidationError) as caught:
        Settings()
    return caught.value


@then(parsers.parse('the settings are rejected mentioning "{text}"'))
def settings_rejected(error: Exception, text: str) -> None:
    assert text in str(error)


@then(parsers.parse('the setting "{name}" is "{expected}"'))
def setting_is(settings: Settings, name: str, expected: str) -> None:
    actual = getattr(settings, name)
    try:
        wanted = Decimal(expected)
    except InvalidOperation:
        assert str(actual).replace("\\", "/") == expected
    else:
        assert Decimal(str(actual)) == wanted


@then("there is no API key")
def no_api_key(settings: Settings) -> None:
    assert settings.anthropic_api_key is None


@then("the API key is present")
def api_key_present(settings: Settings) -> None:
    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == SENTINEL_KEY


@then("the API key does not appear in the settings' text form")
def api_key_hidden(settings: Settings) -> None:
    assert SENTINEL_KEY not in repr(settings)
    assert SENTINEL_KEY not in str(settings)


@then(
    parsers.parse(
        "the risk parameters are {committed} for commitments, {cancellable} for cancellable lines and a band of {band}"
    )
)
def risk_params(
    settings: Settings, committed: str, cancellable: str, band: str
) -> None:
    assert settings.risk_params() == RiskParams(
        ccf_committed=Decimal(committed),
        ccf_cancellable=Decimal(cancellable),
        neutral_band=Decimal(band),
    )
