"""The path constants every test relies on point where they claim to."""

from credsim.tests.paths import CONTRACT_FIXTURES, PACKAGE_DIR, REPO_ROOT, SRC_DIR


def test_the_package_dir_is_the_installed_package() -> None:
    import credsim

    assert (PACKAGE_DIR / "__init__.py").is_file()
    assert credsim.__file__ is not None
    assert (PACKAGE_DIR / "__init__.py").samefile(credsim.__file__)


def test_the_repo_root_holds_pyproject_and_src() -> None:
    assert (REPO_ROOT / "pyproject.toml").is_file()
    assert SRC_DIR == REPO_ROOT / "src"
    assert PACKAGE_DIR.parent == SRC_DIR


def test_the_contract_fixtures_are_found() -> None:
    names = {p.name for p in CONTRACT_FIXTURES.glob("*.json")}
    assert len(names) == 7
    assert "anthropic_messages_response_tool_use.json" in names
