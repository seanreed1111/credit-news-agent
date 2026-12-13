"""Made-up news stories for the "Assess a story" tab, one click each.

Every story is invented for the demo and names a company or country in the seed book, so each one links
at least one borrower (a test checks this). They cover the situations where a lender's view differs
from a shareholder's: a currency move, debt-funded buybacks and deals, an asset sale, and plain bad
news. They are not SimWire items and carry no answer key.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ExampleStory:
    label: str  # the button
    text: str  # what goes in the box: headline on the first line, then the body


EXAMPLE_STORIES: tuple[ExampleStory, ...] = (
    ExampleStory(
        "Brazil's real slides",
        "Brazil's real slides 18% against the dollar after a surprise rate cut\n"
        "The currency hit a record low as foreign investors pulled money out of Brazil. Economists "
        "expect it to stay weak for the rest of the year.",
    ),
    ExampleStory(
        "Apple borrows for a buyback",
        "Apple to sell $15 billion of bonds to fund a bigger share buyback\n"
        "The company said the proceeds of the new debt will go to repurchasing stock over the next "
        "two years, on top of its existing program.",
    ),
    ExampleStory(
        "Siemens debt-funded takeover",
        "Siemens agrees to acquire a US automation software maker for $12 billion\n"
        "Siemens will borrow to pay for the deal through a new term loan and a bond sale, and expects "
        "it to close next year.",
    ),
    ExampleStory(
        "Shell sells refinery assets",
        "Shell to sell two European refineries for $4 billion\n"
        "Shell said it will use the proceeds to pay down debt and simplify its downstream business.",
    ),
    ExampleStory(
        "The yen weakens",
        "Japan's yen weakens past 170 per dollar as the central bank holds rates\n"
        "The currency fell for a fifth straight week, its lowest level in decades.",
    ),
    ExampleStory(
        "Toyota recall and fine",
        "Toyota hit with a record fine and a recall of 3 million cars\n"
        "Regulators fined Toyota over faulty airbag sensors and ordered the recall, which analysts "
        "say will cost the company billions.",
    ),
)
