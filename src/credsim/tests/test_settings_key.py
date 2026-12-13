"""The API key setting: a blank value means no key."""

from __future__ import annotations

from pathlib import Path

import pytest

from credsim.settings import Settings
from credsim.tests.bdd.steps.settings_steps import clean_environment


@pytest.mark.parametrize("blank", ["", "   "])
def test_a_blank_key_counts_as_no_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, blank: str
) -> None:
    clean_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", blank)
    assert Settings().anthropic_api_key is None


def test_a_blank_key_in_dot_env_counts_as_no_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clean_environment(monkeypatch, tmp_path)
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=\n", encoding="utf-8")
    assert Settings().anthropic_api_key is None
