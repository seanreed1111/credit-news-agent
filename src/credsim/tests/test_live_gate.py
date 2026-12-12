"""The live gate: a ``live`` test is skipped whatever other ``-m`` the command line gives."""

from __future__ import annotations

import pytest

pytest_plugins = ["pytester"]

TEST_FILE = """
import pytest

@pytest.mark.a
@pytest.mark.live
def test_a_and_live():
    pass

@pytest.mark.a
def test_a():
    pass

def test_plain():
    pass
"""


@pytest.fixture
def project(pytester: pytest.Pytester) -> pytest.Pytester:
    pytester.makeini(
        "[pytest]\nmarkers =\n    a\n    live\naddopts = --strict-markers\n"
    )
    pytester.makepyfile(test_sample=TEST_FILE)
    return pytester


def run(project: pytest.Pytester, *args: str) -> pytest.RunResult:
    return project.runpytest_inprocess("-p", "credsim.tests.live_gate", *args)


@pytest.mark.parametrize(
    ("args", "passed", "skipped"),
    [
        ((), 2, 1),  # no -m: live skipped
        (("-m", "a"), 1, 1),  # another marker must not re-enable live
        (("-m", "not live"), 2, 0),  # deselected by pytest itself; never re-enabled
        (("-m", "live"), 1, 0),  # asked for on purpose: runs (and only that)
        (("-m", "a and live"), 1, 0),  # still asked for, no negation
        (("-m", "a or not live"), 2, 1),  # a negation anywhere: live stays skipped
        (("-m", "a or not  live"), 2, 1),  # extra whitespace must not change that
        (("-m", "a or not(live)"), 2, 1),  # nor must parentheses
        (
            ("-m", "not (a or live)"),
            1,
            0,
        ),  # pytest itself deselects the live and a tests
    ],
)
def test_live_runs_only_when_asked_for(
    project: pytest.Pytester, args: tuple[str, ...], passed: int, skipped: int
) -> None:
    result = run(project, *args)
    result.assert_outcomes(passed=passed, skipped=skipped)
