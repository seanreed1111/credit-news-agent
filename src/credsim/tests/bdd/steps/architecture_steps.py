"""Steps for ../features/architecture.feature."""

from __future__ import annotations

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, then, when

from credsim.tests.bdd.steps import arch_scan as scan
from credsim.tests.paths import PACKAGE_DIR


@pytest.fixture
def src_root() -> Path:
    return PACKAGE_DIR


@given("the credsim source tree", target_fixture="tree")
def real_tree(src_root: Path) -> Path:
    # A wrong PACKAGE_DIR would make every "no violations" scan pass over nothing.
    modules = [p for p in scan.python_files(src_root) if p.name != "__init__.py"]
    assert modules, f"no production modules found under {src_root}"
    return src_root


@given(
    parsers.parse('a source tree with the file "{path}" containing:'),
    target_fixture="tree",
)
def planted_tree(tmp_path: Path, path: str, docstring: str) -> Path:
    root = tmp_path / "credsim"
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(docstring + "\n", encoding="utf-8")
    return root


@when(
    parsers.parse('I scan for imports of "{packages}" outside "{allowed}"'),
    target_fixture="violations",
)
def scan_imports_outside(tree: Path, packages: str, allowed: str) -> list[str]:
    return scan.imports_outside(tree, scan.split(packages), scan.split(allowed))


@when(
    parsers.parse('I scan "{where}" for imports of "{packages}"'),
    target_fixture="violations",
)
def scan_imports_in(tree: Path, where: str, packages: str) -> list[str]:
    return scan.imports_in(tree, scan.split(where), scan.split(packages))


@when(
    parsers.parse('I scan "{where}" for imports from credsim other than "{allowed}"'),
    target_fixture="violations",
)
def scan_credsim_imports(tree: Path, where: str, allowed: str) -> list[str]:
    return scan.credsim_imports_other_than(tree, scan.split(where), allowed)


@when(
    parsers.parse('I scan "{where}" for third-party imports'),
    target_fixture="violations",
)
def scan_third_party(tree: Path, where: str) -> list[str]:
    return scan.third_party_imports(tree, scan.split(where))


@when(
    parsers.parse('I scan "{where}" for the words "{terms}"'),
    target_fixture="violations",
)
def scan_words(tree: Path, where: str, terms: str) -> list[str]:
    return scan.mentions(tree, scan.split(where), scan.split(terms))


@when(
    parsers.parse('I try to scan "{where}" for the words "{terms}"'),
    target_fixture="scan_error",
)
def try_scan_words(tree: Path, where: str, terms: str) -> Exception:
    with pytest.raises(AssertionError) as caught:
        scan.mentions(tree, scan.split(where), scan.split(terms))
    return caught.value


@then(parsers.parse('the scan is refused mentioning "{text}"'))
def scan_refused(scan_error: Exception, text: str) -> None:
    assert text in str(scan_error)


@when(
    parsers.parse('I scan for Protocol classes outside "{allowed}"'),
    target_fixture="violations",
)
def scan_protocols(tree: Path, allowed: str) -> list[str]:
    return scan.protocols_outside(tree, scan.split(allowed))


@when(
    parsers.parse('I scan for environment reads outside "{allowed}"'),
    target_fixture="violations",
)
def scan_env(tree: Path, allowed: str) -> list[str]:
    return scan.environment_reads_outside(tree, scan.split(allowed))


@when(
    "I scan every module, tests included, for relative imports",
    target_fixture="violations",
)
def scan_relative(tree: Path) -> list[str]:
    return scan.relative_imports(tree)


@when(
    "I scan every module, tests included, for sys.path changes",
    target_fixture="violations",
)
def scan_sys_path(tree: Path) -> list[str]:
    return scan.sys_path_edits(tree)


@then("there are no violations")
def no_violations(violations: list[str]) -> None:
    assert violations == []


@then(parsers.parse('there is a violation in "{path}"'))
def has_violation(violations: list[str], path: str) -> None:
    assert path in violations


@then(
    parsers.parse(
        '"{protocol}" is a Protocol in ports.py and "{fake}" is a class in credsim/tests/fakes.py'
    )
)
def protocol_has_fake(tree: Path, protocol: str, fake: str) -> None:
    ports = tree / "ports.py"
    assert ports.exists(), "src/credsim/ports.py does not exist yet"
    assert protocol in scan.protocol_classes(ports)
    assert fake in scan.class_names(PACKAGE_DIR / "tests" / "fakes.py")
