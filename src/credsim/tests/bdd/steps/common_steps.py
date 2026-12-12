"""Fixtures and steps used by several features."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
import structlog
from pytest_bdd import given
from structlog.contextvars import clear_contextvars, merge_contextvars
from structlog.testing import capture_logs
from structlog.typing import EventDict

from credsim.adapters.portfolio.yaml_repo import YamlPortfolio
from credsim.domain.exposure import RiskParams, ead_by_obligor
from credsim.ports import PortfolioRepository
from credsim.tests.builders import DEFAULT_PARAMS
from credsim.tests.paths import SEED_DIR


@pytest.fixture
def params() -> RiskParams:
    return DEFAULT_PARAMS


@pytest.fixture(autouse=True)
def _reset_structlog() -> Iterator[None]:
    """A run configures structlog globally; give every scenario a clean slate."""
    clear_contextvars()
    yield
    structlog.reset_defaults()
    clear_contextvars()


@pytest.fixture
def log_events() -> Iterator[list[EventDict]]:
    """Events logged while the scenario runs (for code that does not configure file logging)."""
    with capture_logs(processors=[merge_contextvars]) as events:
        yield events


@given("the seed book", target_fixture="portfolio")
def seed_book() -> PortfolioRepository:
    return YamlPortfolio(SEED_DIR)


def seed_exposure(portfolio: PortfolioRepository, params: RiskParams):
    facilities = [
        f for c in portfolio.counterparties() for f in portfolio.facilities(c.id)
    ]
    return ead_by_obligor(facilities, params)
