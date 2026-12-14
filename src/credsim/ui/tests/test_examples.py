"""The made-up example stories: each one reaches the book, and none pretends to be SimWire news."""

from __future__ import annotations

from pathlib import Path

import pytest

from credsim import app
from credsim.domain.models import SIMULATED_SOURCE
from credsim.settings import Settings
from credsim.tests.bdd.steps.settings_steps import clean_environment
from credsim.tests.paths import SEED_DIR
from credsim.ui.examples import EXAMPLE_STORIES


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Settings:
    clean_environment(monkeypatch, tmp_path)
    return Settings(
        model_is_fake=True,
        book_dir=SEED_DIR,
        runs_dir=tmp_path / "runs",
        log_file=tmp_path / "logs" / "credsim.jsonl",
    )


def test_labels_and_texts_are_unique() -> None:
    assert len({e.label for e in EXAMPLE_STORIES}) == len(EXAMPLE_STORIES)
    assert len({e.text for e in EXAMPLE_STORIES}) == len(EXAMPLE_STORIES)


@pytest.mark.parametrize("example", EXAMPLE_STORIES, ids=lambda e: e.label)
def test_every_example_links_a_borrower(example, settings: Settings) -> None:
    assert SIMULATED_SOURCE not in example.text
    result = app.assess_story(settings, example.text)
    assert result.borrowers, f"{example.label!r} names nothing in the book"
    assert "\n" in example.text  # a headline and a body
