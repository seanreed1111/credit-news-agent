"""The gate on the paid analyst: code check, session budget, who counts as the local owner."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import SecretStr

from credsim.settings import Settings
from credsim.tests.bdd.steps.settings_steps import clean_environment
from credsim.ui.access import (
    MIN_CODE_LENGTH,
    TRUSTED_LOCAL_ARG,
    Budget,
    code_matches,
    is_loopback,
    is_trusted_local,
    usable_code,
)

pytestmark = [pytest.mark.ui, pytest.mark.unit]

CODE = SecretStr("correct-horse-battery")


def test_the_right_code_matches_with_surrounding_spaces_ignored() -> None:
    assert code_matches("correct-horse-battery", CODE)
    assert code_matches("  correct-horse-battery\n", CODE)


@pytest.mark.parametrize(
    "entered", ["", "   ", "correct-horse", "Correct-horse-battery"]
)
def test_anything_else_does_not_match(entered: str) -> None:
    assert not code_matches(entered, CODE)


def test_no_configured_code_matches_nothing_not_even_an_empty_entry() -> None:
    assert not code_matches("", None)
    assert not code_matches("anything-at-all-here", None)


def test_a_code_shorter_than_the_minimum_is_not_usable() -> None:
    assert usable_code(SecretStr("x" * (MIN_CODE_LENGTH - 1))) is None
    assert usable_code(SecretStr("   ")) is None
    assert usable_code(None) is None
    assert usable_code(CODE) is CODE


def test_the_budget_allows_up_to_what_is_left_and_never_goes_negative() -> None:
    budget = Budget(limit=3)
    assert budget.allows(3) and not budget.allows(4) and not budget.allows(0)
    spent = budget.spend(2)
    assert (spent.used, spent.remaining) == (2, 1)
    assert spent.spend(5).remaining == 0
    assert not Budget(limit=0).allows(1)


@pytest.mark.parametrize("address", ["localhost", "127.0.0.1", "::1", " LOCALHOST "])
def test_loopback_addresses(address: str) -> None:
    assert is_loopback(address)


@pytest.mark.parametrize("address", ["0.0.0.0", "", "10.0.0.5", "example.com"])
def test_other_addresses_are_not_loopback(address: str) -> None:
    assert not is_loopback(address)


def test_only_the_launcher_argument_marks_the_owner_s_machine() -> None:
    assert is_trusted_local([TRUSTED_LOCAL_ARG])
    assert not is_trusted_local([])
    assert not is_trusted_local(["--trusted"])


def test_the_demo_settings_default_to_the_fake_model_a_small_cap_and_no_code(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clean_environment(monkeypatch, tmp_path)
    settings = Settings()
    assert settings.demo_default_analyst_is_keyword is False
    assert settings.demo_real_item_limit == 10
    assert settings.demo_access_code is None


def test_the_demo_settings_come_from_credsim_environment_variables(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clean_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("CREDSIM_DEMO_ACCESS_CODE", "correct-horse-battery")
    monkeypatch.setenv("CREDSIM_DEMO_REAL_ITEM_LIMIT", "4")
    monkeypatch.setenv("CREDSIM_DEMO_DEFAULT_ANALYST_IS_KEYWORD", "true")
    settings = Settings()
    assert settings.demo_access_code is not None
    assert settings.demo_access_code.get_secret_value() == "correct-horse-battery"
    assert "correct-horse-battery" not in repr(settings)
    assert (
        settings.demo_real_item_limit,
        settings.demo_default_analyst_is_keyword,
    ) == (
        4,
        True,
    )


def test_a_blank_access_code_counts_as_none(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clean_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("CREDSIM_DEMO_ACCESS_CODE", "  ")
    assert Settings().demo_access_code is None
