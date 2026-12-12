"""``PortfolioRepository`` over the seed YAML files (docs/intent.md section 4).

``book_dir`` holds ``countries.yaml``, ``counterparties.yaml`` and ``facilities.yaml``. The whole book is
read and checked when the repository is built, so a typo in the seed fails at startup with a message that
names the file and the id, not halfway through a run.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError

from credsim.domain.models import Counterparty, Country, Facility

COUNTRIES_FILE = "countries.yaml"
COUNTERPARTIES_FILE = "counterparties.yaml"
FACILITIES_FILE = "facilities.yaml"


class BookFileError(ValueError):
    """A seed file is missing, malformed or inconsistent. The message names the file and the id."""


class YamlPortfolio:
    """The simulated loan book. Read-only."""

    def __init__(self, book_dir: Path) -> None:
        self._countries = _load(book_dir / COUNTRIES_FILE, Country)
        self._counterparties = _load(book_dir / COUNTERPARTIES_FILE, Counterparty)
        self._facilities = _load(book_dir / FACILITIES_FILE, Facility)
        self._check_references(book_dir)

    def counterparties(self) -> list[Counterparty]:
        return list(self._counterparties)

    def countries(self) -> list[Country]:
        return list(self._countries)

    def facilities(self, obligor_id: str) -> list[Facility]:
        return [f for f in self._facilities if f.obligor_id == obligor_id]

    def _check_references(self, book_dir: Path) -> None:
        iso3s = {c.iso3 for c in self._countries}
        company_ids = [c.id for c in self._counterparties]
        country_ids = [c.iso3 for c in self._countries]
        _require_unique(
            book_dir / COUNTRIES_FILE, "country", country_ids, len(country_ids)
        )
        _require_unique(
            book_dir / COUNTERPARTIES_FILE, "company", company_ids, len(company_ids)
        )
        _require_unique(
            book_dir / FACILITIES_FILE,
            "facility",
            [f.id for f in self._facilities],
            len(self._facilities),
        )
        for company in self._counterparties:
            for iso3 in (company.domicile, *(op.country for op in company.operations)):
                if iso3 not in iso3s:
                    raise BookFileError(
                        f"{book_dir / COUNTERPARTIES_FILE}: {company.id} refers to unknown country {iso3!r}"
                    )
        for facility in self._facilities:
            if facility.obligor_id not in company_ids:
                raise BookFileError(
                    f"{book_dir / FACILITIES_FILE}: facility {facility.id} refers to unknown company "
                    f"{facility.obligor_id!r}"
                )


def _load[M: BaseModel](path: Path, model: type[M]) -> list[M]:
    try:
        raw: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BookFileError(f"book file not found: {path}") from None
    except yaml.YAMLError as err:
        raise BookFileError(f"{path}: not valid YAML: {err}") from err
    if not isinstance(raw, Sequence) or isinstance(raw, str):
        raise BookFileError(f"{path}: expected a list of {model.__name__} entries")
    loaded: list[M] = []
    for index, entry in enumerate(raw, start=1):
        if not isinstance(entry, Mapping):
            raise BookFileError(f"{path}: entry {index} is not a mapping")
        try:
            loaded.append(model.model_validate(entry))
        except ValidationError as err:
            label = entry.get("id") or entry.get("iso3") or f"entry {index}"
            raise BookFileError(f"{path}: {label}: {err}") from err
    return loaded


def _require_unique(path: Path, kind: str, keys: Sequence[str], count: int) -> None:
    if len(set(keys)) != count:
        duplicates = sorted({k for k in keys if keys.count(k) > 1})
        raise BookFileError(f"{path}: duplicate {kind} ids {duplicates}")
