"""Pytest plugin: tests marked ``live`` (network, paid API) run only when ``-m`` asks for them.

``addopts = ["-m", "not live"]`` cannot do this: a second ``-m`` on the command line (``pytest -m bdd``)
replaces it, and a test marked both ``bdd`` and ``live`` would call the paid API. This plugin skips
``live`` tests unless the ``-m`` expression names ``live`` and contains no ``not`` at all
(``-m live``, ``-m "live and bdd"``). Parsing negation is not worth the risk: ``not  live``,
``not(live)`` and ``not (a or live)`` all mean different things, and a wrong guess calls the paid API.
"""

from __future__ import annotations

import re

import pytest

_LIVE = re.compile(r"\blive\b")
_NOT = re.compile(r"\bnot\b")


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    expression = str(config.getoption("markexpr") or "")
    if _LIVE.search(expression) and not _NOT.search(expression):
        return
    skip = pytest.mark.skip(reason="live test: run it on purpose with -m live")
    for item in items:
        if item.get_closest_marker("live") is not None:
            item.add_marker(skip)
