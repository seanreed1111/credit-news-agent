"""Error paths of ``YamlPortfolio``: a bad seed fails at startup with a message that names file and id."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from credsim.adapters.portfolio.yaml_repo import BookFileError, YamlPortfolio
from credsim.tests.paths import SEED_DIR


@pytest.fixture
def book_dir(tmp_path: Path) -> Path:
    target = tmp_path / "seed"
    shutil.copytree(SEED_DIR, target)
    return target


def _replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {path.name}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_a_copy_of_the_seed_loads(book_dir: Path) -> None:
    assert len(YamlPortfolio(book_dir).counterparties()) == 6


def test_a_missing_file_is_a_book_error_naming_the_file(book_dir: Path) -> None:
    (book_dir / "facilities.yaml").unlink()
    with pytest.raises(BookFileError, match="facilities.yaml"):
        YamlPortfolio(book_dir)


def test_invalid_yaml_is_a_book_error(book_dir: Path) -> None:
    (book_dir / "countries.yaml").write_text("- iso3: [unclosed\n", encoding="utf-8")
    with pytest.raises(BookFileError, match="countries.yaml.*not valid YAML"):
        YamlPortfolio(book_dir)


def test_a_file_that_is_not_a_list_is_a_book_error(book_dir: Path) -> None:
    (book_dir / "countries.yaml").write_text("iso3: BRA\n", encoding="utf-8")
    with pytest.raises(BookFileError, match="expected a list"):
        YamlPortfolio(book_dir)


def test_an_unknown_product_names_the_facility(book_dir: Path) -> None:
    _replace(
        book_dir / "facilities.yaml", "product: bridge_loan", "product: cp_backstop"
    )
    with pytest.raises(BookFileError, match="fac-siemens-bridge"):
        YamlPortfolio(book_dir)


def test_a_facility_for_an_unknown_company_is_refused(book_dir: Path) -> None:
    _replace(book_dir / "facilities.yaml", "obligor_id: shell", "obligor_id: nobody")
    with pytest.raises(BookFileError, match="unknown company 'nobody'"):
        YamlPortfolio(book_dir)


def test_a_company_in_an_unknown_country_is_refused(book_dir: Path) -> None:
    _replace(book_dir / "counterparties.yaml", "domicile: JPN", "domicile: ZZZ")
    with pytest.raises(BookFileError, match="toyota refers to unknown country 'ZZZ'"):
        YamlPortfolio(book_dir)


def test_duplicate_company_ids_are_refused(book_dir: Path) -> None:
    _replace(book_dir / "counterparties.yaml", "id: shell", "id: apple")
    with pytest.raises(BookFileError, match="duplicate company ids"):
        YamlPortfolio(book_dir)


def test_duplicate_country_ids_are_refused_and_named(book_dir: Path) -> None:
    _replace(book_dir / "countries.yaml", "iso3: JPN", "iso3: BRA")
    with pytest.raises(
        BookFileError, match=r"countries\.yaml.*duplicate country ids.*BRA"
    ):
        YamlPortfolio(book_dir)


def test_duplicate_facility_ids_are_refused_and_named(book_dir: Path) -> None:
    _replace(book_dir / "facilities.yaml", "id: fac-vale-rcf", "id: fac-vale-term")
    with pytest.raises(
        BookFileError, match=r"facilities\.yaml.*duplicate facility ids.*fac-vale-term"
    ):
        YamlPortfolio(book_dir)


def test_the_returned_lists_are_copies(book_dir: Path) -> None:
    book = YamlPortfolio(book_dir)
    book.counterparties().clear()
    assert len(book.counterparties()) == 6
