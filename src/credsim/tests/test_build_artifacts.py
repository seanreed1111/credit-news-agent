"""What ships: the wheel and the sdist hold the package and nothing else (no tests, features or tool state).

Needs ``uv build``, which fetches hatchling the first time (or uses uv's cache). It is marked ``slow``;
a fully offline run with a cold cache should deselect it with ``-m "not slow"``.
"""

from __future__ import annotations

import subprocess
import tarfile
import zipfile
from pathlib import Path

import pytest

from credsim.tests.paths import REPO_ROOT

FORBIDDEN_PARTS = (
    "/tests/",
    ".feature",
    ".beads/",
    ".claude/",
    ".mcp.json",
    ".github/",
)


@pytest.fixture(scope="module")
def artifacts(tmp_path_factory: pytest.TempPathFactory) -> tuple[list[str], list[str]]:
    out = tmp_path_factory.mktemp("dist")
    subprocess.run(
        ["uv", "build", "--out-dir", str(out)],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
    )
    (wheel,) = Path(out).glob("*.whl")
    (sdist,) = Path(out).glob("*.tar.gz")
    with zipfile.ZipFile(wheel) as zf:
        wheel_names = zf.namelist()
    with tarfile.open(sdist) as tf:
        sdist_names = tf.getnames()
    return wheel_names, sdist_names


SDIST_ROOT_FILES = {"pyproject.toml", "README.md", "uv.lock", ".gitignore", "PKG-INFO"}


@pytest.mark.slow
def test_the_sdist_holds_only_the_package_and_its_build_files(
    artifacts: tuple[list[str], list[str]],
) -> None:
    unexpected = []
    for name in artifacts[1]:
        _, _, inside = name.partition("/")  # drop the credsim-<version>/ prefix
        if inside and not (
            inside.startswith("src/credsim") or inside in SDIST_ROOT_FILES
        ):
            unexpected.append(name)
    assert not unexpected, unexpected


@pytest.mark.slow
def test_the_wheel_holds_only_python_the_contract_data_and_metadata(
    artifacts: tuple[list[str], list[str]],
) -> None:
    other = [
        n
        for n in artifacts[0]
        if not n.endswith(".py")
        and ".dist-info/" not in n
        and not n.startswith("credsim/contracts/")
    ]
    assert not other, other


@pytest.mark.slow
@pytest.mark.parametrize("which", [0, 1], ids=["wheel", "sdist"])
def test_no_tests_or_tool_state_ship(
    artifacts: tuple[list[str], list[str]], which: int
) -> None:
    names = artifacts[which]
    assert any(n.endswith("credsim/contracts/llm.py") for n in names)  # not vacuous
    leaked = [n for n in names if any(part in f"/{n}" for part in FORBIDDEN_PARTS)]
    assert not leaked, leaked
