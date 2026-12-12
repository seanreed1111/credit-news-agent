"""``LabeledNewsSource`` that invents news with a hidden answer (docs/intent.md section 5).

Structure first, text second: every item starts as a ``CreditEvent``, the ground truth is computed from
the event and the book by ``domain.rules`` and ``domain.aggregate``, and only then is text rendered from
a template. Analysts see the text alone.

* Seeded: the same seed gives the same items, ids and times. Item ``i`` is drawn from its own generator,
  so ``fetch(10)`` is always the first ten items of ``fetch(40)``. Times come from the seed, not the clock.
* The first six items are one of each scenario in a seeded order (cash buyback, debt buyback, debt-funded
  acquisition, asset sale, the real's fall, noise), so the divergence between sentiment and the lender's
  view is in every run. Later items are drawn at random.
* Every headline starts with ``[SIMULATED]``, the source is ``SimWire``, no real person is named and the
  text never says what the news means for lenders (CLAUDE.md rule 8).
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from credsim.domain.aggregate import overall_label
from credsim.domain.exposure import RiskParams, ead_by_obligor, exposure_table
from credsim.domain.models import (
    SIMULATED_SOURCE,
    SIMULATED_TAG,
    Counterparty,
    GroundTruth,
    NewsItem,
)
from credsim.domain.rules import evaluate
from credsim.domain.taxonomy import FAMILY_OF_TYPE, CreditEvent, EventType
from credsim.ports import PortfolioRepository

# Where the simulated clock starts. Fixed, so a seed always gives the same times.
FIRST_PUBLISHED = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)

# The currencies that can fall, with the noun the text uses. Both have a country in the book.
FALLING_CURRENCIES = {"BRL": "real", "JPY": "yen"}

# The first six items, one per scenario. The canonical company is used when it is in the book.
FIRST_SIX = (
    "buyback_cash",
    "buyback_debt",
    "acquisition_debt",
    "divestiture",
    "fx_fall_brl",
    "noise",
)
CANONICAL_COMPANY = {
    "buyback_cash": "apple",
    "buyback_debt": "apple",
    "acquisition_debt": "siemens",
    "divestiture": "shell",
}
# What a later item can be. Acquisitions are drawn with each funding, the debt-funded one most often.
LATER_KINDS = (
    "buyback_cash",
    "buyback_debt",
    "acquisition_debt",
    "acquisition_debt",
    "acquisition_stock",
    "acquisition_cash",
    "divestiture",
    "fx_fall",
    "noise",
)

BUYBACK_SIZES_USD_BN = (5, 8, 10, 12, 15, 20, 25)
DIVESTITURE_SIZES_USD_BN = (1, 2, 3, 5, 8)
DEBT_FUNDED_MULTIPLES = (1.5, 2.0, 2.5, 3.0, 4.0)  # at least one year's EBITDA
STOCK_FUNDED_MULTIPLES = (0.5, 1.5, 3.0)
CASH_FUNDED_MULTIPLES = (0.3, 0.5, 0.8)  # under one year's EBITDA
FALL_PERCENTAGES = tuple(range(10, 26))  # a 10% to 25% fall

TARGETS = (
    "a software maker",
    "a specialty chemicals producer",
    "a medical devices company",
    "a logistics group",
    "an industrial automation firm",
    "a packaging group",
)
ASSETS = (
    "its chemicals unit",
    "a refinery",
    "its retail network",
    "a minority stake in a pipeline business",
    "a logistics subsidiary",
)
# Real companies that are not in the book: (subject id, name used in the text).
NOISE_COMPANIES = (
    ("nestle", "Nestlé"),
    ("samsung_electronics", "Samsung Electronics"),
    ("tata_motors", "Tata Motors"),
    ("inditex", "Inditex"),
    ("novo_nordisk", "Novo Nordisk"),
    ("unilever", "Unilever"),
)
NOISE_PLACES = ("Vietnam", "Poland", "Mexico", "Turkey", "Indonesia", "Chile")

# Templates are (headline, body). They state every fact a rule reads, and never who is helped or hurt.
BUYBACK_DEBT = (
    (
        "{company} to buy back ${size} billion of its shares, funded by a new bond sale",
        (
            "The company said it will sell ${size} billion of senior notes and use the proceeds to "
            "repurchase stock over the next 18 months. The board approved the program on Tuesday."
        ),
    ),
    (
        "{company} plans to buy back ${size} billion of stock with borrowed money",
        (
            "{company} said it will draw on new debt financing to pay for the repurchase, which the "
            "board approved this week. The program is expected to run for two years."
        ),
    ),
)
BUYBACK_CASH = (
    (
        "{company} to buy back ${size} billion of its shares from cash on hand",
        (
            "The repurchase will be paid for entirely out of existing cash, the company said, with no "
            "new borrowing planned. The board approved the program on Tuesday."
        ),
    ),
    (
        "{company} plans to buy back ${size} billion of stock, paid for with cash",
        (
            "{company} said the program will be funded from cash on its balance sheet and will run for "
            "up to two years. No new debt will be issued."
        ),
    ),
)
ACQUISITION_DEBT = (
    (
        "{company} agrees to acquire {target}",
        (
            "{company} said it will finance the purchase with new debt, in a deal valued at {multiple} "
            "times its annual EBITDA. Closing is expected in the second half, subject to approvals."
        ),
    ),
    (
        "{company} to acquire {target}, paying with new borrowing",
        (
            "The deal, valued at {multiple} times {company_poss} annual EBITDA, will be paid for with newly "
            "borrowed money, the company said. It is expected to close within the year."
        ),
    ),
)
ACQUISITION_STOCK = (
    (
        "{company} to acquire {target} in an all-share deal",
        (
            "{company} will pay with newly issued shares, in a deal valued at {multiple} times its "
            "annual EBITDA. No new borrowing is planned, the company said."
        ),
    ),
)
ACQUISITION_CASH = (
    (
        "{company} to acquire {target} for cash",
        (
            "The purchase, valued at {multiple} times {company_poss} annual EBITDA, will be paid for from "
            "cash on hand, the company said, with no new borrowing."
        ),
    ),
)
DIVESTITURE = (
    (
        "{company} to sell {asset} for ${size} billion",
        (
            "{company} said it will use all of the proceeds to repay outstanding debt. The sale is "
            "expected to close within the year, subject to regulatory approvals."
        ),
    ),
    (
        "{company} agrees ${size} billion sale of {asset}",
        (
            "The proceeds will be used to pay down existing debt, the company said. The buyer was not "
            "named."
        ),
    ),
)
FX_FALL = (
    (
        (
            "{country}'s {noun} fell {pct}% against the dollar after the central bank stopped "
            "defending the currency"
        ),
        (
            "The currency dropped to its weakest level in {months} months. Traders said the {noun} had "
            "lost ground for several sessions in a row as investors pulled money out of local assets."
        ),
    ),
    (
        "{country}'s {noun} fell {pct}% versus the dollar as capital left the country",
        (
            "The sharp move followed a decision by the central bank to let the currency float more "
            "freely, according to local reports. Trading volumes were unusually high."
        ),
    ),
)
NOISE = (
    (
        "{company} to open a new plant in {place}",
        (
            "The facility is expected to employ several hundred people and start production next year, "
            "the company said."
        ),
    ),
    (
        "{company} launches a new product line in {place}",
        (
            "The company said the launch is part of a wider plan to expand its range. Further details "
            "were not disclosed."
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class _Drawn:
    event: CreditEvent
    headline: str
    body: str


def _possessive(name: str) -> str:
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def _event(
    event_id: str, type_: EventType, subject_id: str, **attributes: Any
) -> CreditEvent:
    return CreditEvent.model_validate(
        {
            "event_id": event_id,
            "family": FAMILY_OF_TYPE[type_],
            "type": type_,
            "subject_id": subject_id,
            "attributes": {"type": type_, **attributes},
        }
    )


class SimulatedNewsSource:
    """Implements ``LabeledNewsSource``. Nothing here touches the clock, the network or the disk."""

    name = "simwire"

    def __init__(
        self, portfolio: PortfolioRepository, *, seed: int, params: RiskParams
    ) -> None:
        self._seed = seed
        self._params = params
        self._companies = portfolio.counterparties()
        self._countries = portfolio.countries()
        if not self._companies:
            raise ValueError("the book has no companies to write news about")
        self._totals = ead_by_obligor(
            (f for c in self._companies for f in portfolio.facilities(c.id)), params
        )
        self._first_six = list(FIRST_SIX)
        random.Random(f"credsim:{seed}:order").shuffle(self._first_six)
        self._items: dict[int, NewsItem] = {}
        self._truths: dict[str, GroundTruth] = {}

    def fetch(self, limit: int) -> Iterable[NewsItem]:
        if limit < 0:
            raise ValueError(f"limit must not be negative, got {limit}")
        return [self._item(index) for index in range(limit)]

    def ground_truth(self, item_id: str) -> GroundTruth | None:
        return self._truths.get(item_id)

    # --- one item ---------------------------------------------------------------------------------

    def _item(self, index: int) -> NewsItem:
        cached = self._items.get(index)
        if cached is not None:
            return cached
        rng = random.Random(f"credsim:{self._seed}:{index}")
        first_six = index < len(self._first_six)
        kind = self._first_six[index] if first_six else rng.choice(LATER_KINDS)
        item_id = f"sim-s{self._seed}-{index + 1:04d}"
        drawn = self._draw(kind, rng, f"evt-{item_id}", canonical=first_six)
        item = NewsItem(
            item_id=item_id,
            published_at=FIRST_PUBLISHED
            + timedelta(minutes=index * 47 + rng.randrange(0, 40)),
            headline=f"{SIMULATED_TAG} {drawn.headline}",
            body=drawn.body,
            source=SIMULATED_SOURCE,
            is_simulated=True,
        )
        self._items[index] = item
        self._truths[item_id] = self._truth(drawn.event)
        return item

    def _truth(self, event: CreditEvent) -> GroundTruth:
        impacts = evaluate(event, self._companies, self._countries)
        directions = {i.obligor_id: i.direction for i in impacts}
        overall = overall_label(
            directions,
            exposure_table(directions, self._totals),
            neutral_band=self._params.neutral_band,
        )
        return GroundTruth(overall=overall, impacts=impacts)

    def _draw(
        self, kind: str, rng: random.Random, event_id: str, *, canonical: bool
    ) -> _Drawn:
        match kind:
            case "buyback_cash":
                return self._buyback(rng, event_id, "cash", canonical)
            case "buyback_debt":
                return self._buyback(rng, event_id, "debt", canonical)
            case "acquisition_debt" | "acquisition_stock" | "acquisition_cash":
                funding = kind.removeprefix("acquisition_")
                return self._acquisition(rng, event_id, funding, canonical)
            case "divestiture":
                return self._divestiture(rng, event_id, canonical)
            case "fx_fall_brl":
                return self._fx_fall(rng, event_id, "BRL")
            case "fx_fall":
                return self._fx_fall(rng, event_id, None)
            case "noise":
                return self._noise(rng, event_id)
            case _:
                raise ValueError(f"unknown scenario {kind!r}")

    # --- scenarios --------------------------------------------------------------------------------

    def _company(self, rng: random.Random, kind: str, canonical: bool) -> Counterparty:
        """The scenario's usual company in the first six items, a random one in the rest."""
        preferred = CANONICAL_COMPANY.get(kind) if canonical else None
        found = next((c for c in self._companies if c.id == preferred), None)
        return found if found is not None else rng.choice(self._companies)

    def _buyback(
        self, rng: random.Random, event_id: str, funding: str, canonical: bool
    ) -> _Drawn:
        company = self._company(rng, f"buyback_{funding}", canonical)
        size = rng.choice(BUYBACK_SIZES_USD_BN)
        headline, body = rng.choice(BUYBACK_DEBT if funding == "debt" else BUYBACK_CASH)
        fields = {"company": company.name, "size": size}
        return _Drawn(
            _event(
                event_id,
                "share_buyback",
                company.id,
                funding=funding,
                size_usd_bn=size,
            ),
            headline.format(**fields),
            body.format(**fields),
        )

    def _acquisition(
        self, rng: random.Random, event_id: str, funding: str, canonical: bool
    ) -> _Drawn:
        company = self._company(rng, f"acquisition_{funding}", canonical)
        multiples, templates = {
            "debt": (DEBT_FUNDED_MULTIPLES, ACQUISITION_DEBT),
            "stock": (STOCK_FUNDED_MULTIPLES, ACQUISITION_STOCK),
            "cash": (CASH_FUNDED_MULTIPLES, ACQUISITION_CASH),
        }[funding]
        multiple = rng.choice(multiples)
        headline, body = rng.choice(templates)
        fields = {
            "company": company.name,
            "company_poss": _possessive(company.name),
            "target": rng.choice(TARGETS),
            "multiple": f"{multiple:.1f}",
        }
        return _Drawn(
            _event(
                event_id,
                "acquisition",
                company.id,
                funding=funding,
                deal_to_ebitda=multiple,
            ),
            headline.format(**fields),
            body.format(**fields),
        )

    def _divestiture(
        self, rng: random.Random, event_id: str, canonical: bool
    ) -> _Drawn:
        company = self._company(rng, "divestiture", canonical)
        size = rng.choice(DIVESTITURE_SIZES_USD_BN)
        headline, body = rng.choice(DIVESTITURE)
        fields = {
            "company": company.name,
            "asset": rng.choice(ASSETS),
            "size": size,
        }
        return _Drawn(
            _event(
                event_id,
                "divestiture",
                company.id,
                proceeds_use="debt_paydown",
                size_usd_bn=size,
            ),
            headline.format(**fields),
            body.format(**fields),
        )

    def _fx_fall(
        self, rng: random.Random, event_id: str, currency: str | None
    ) -> _Drawn:
        """A currency fall. ``currency`` is fixed for the first six items, drawn for the rest."""
        country_of = {c.currency: c for c in self._countries}
        available = [code for code in FALLING_CURRENCIES if code in country_of]
        if not available:
            raise ValueError("the book has no country whose currency can fall")
        code = (
            currency
            if currency is not None and currency in available
            else rng.choice(available)
        )
        pct = rng.choice(FALL_PERCENTAGES)
        headline, body = rng.choice(FX_FALL)
        fields = {
            "country": country_of[code].name,
            "noun": FALLING_CURRENCIES[code],
            "pct": pct,
            "months": rng.choice((6, 8, 12, 18, 24)),
        }
        return _Drawn(
            _event(event_id, "fx_move", code, currency=code, pct_vs_usd=-pct),
            headline.format(**fields),
            body.format(**fields),
        )

    def _noise(self, rng: random.Random, event_id: str) -> _Drawn:
        subject_id, company = rng.choice(NOISE_COMPANIES)
        headline, body = rng.choice(NOISE)
        fields = {"company": company, "place": rng.choice(NOISE_PLACES)}
        return _Drawn(
            _event(event_id, "irrelevant", subject_id),
            headline.format(**fields),
            body.format(**fields),
        )
