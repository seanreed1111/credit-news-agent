@book
Feature: The seed book
  The book is six real companies and six countries, with everything about the bank's relationship to them
  simulated. It is built so that each news scenario has a company it helps and, for the currency fall, one
  it hurts.

  Background:
    Given the seed book

  Scenario: Who is in the book
    Then the book has these companies: apple, ab_inbev, shell, siemens, toyota, vale
    And the book has these countries: BEL, BRA, DEU, GBR, JPN, USA

  Scenario: The book is a sensible size
    Then the book has between 9 and 12 facilities
    And every company has at least one facility

  Scenario Outline: Every core lending product in v0 is used at least once
    Then some facility in the book is a "<product>"

    Examples:
      | product                  |
      | term_loan                |
      | revolver                 |
      | syndicated_participation |
      | delayed_draw_term_loan   |
      | bridge_loan              |
      | overdraft                |

  Scenario: Siemens' acquisition is financed by a bridge loan
    Then "siemens" has a "bridge_loan" facility

  Scenario Outline: Companies can be found by name and ticker
    Then "<alias>" is an alias of "<company>"

    Examples:
      | alias | company  |
      | AAPL  | apple    |
      | BUD   | ab_inbev |
      | SHEL  | shell    |
      | SIE   | siemens  |
      | TM    | toyota   |
      | VALE  | vale     |

  Scenario: Brazil can be found by its Portuguese spelling
    Then "Brasil" is an alias of the country "BRA"

  Scenario: Each currency mix adds up to one
    Then every currency mix of every company sums to 1

  Scenario: Internal ratings are on the 1 to 10 scale
    Then every internal rating is between 1 and 10

  Scenario: Vale is an exporter and AB InBev is not
    Then "vale" has at least 0.80 of revenue in "USD" and at least 0.30 of costs in "BRL"
    And "ab_inbev" has at least 0.20 of revenue in "BRL" and no debt in "BRL"

  Scenario: Toyota is helped when the yen falls
    Then "toyota" has at least 0.30 of costs in "JPY" and less than 0.20 of revenue in "JPY"

  Scenario: AB InBev is the bigger exposure, so the real's fall nets negative
    Then the exposure to "ab_inbev" is larger than the exposure to "vale"

  Scenario: A fall in the real helps Vale and hurts AB InBev under the rules
    Given a fall of 20% in the currency "BRL"
    When the ground-truth rules are applied to the seed book
    Then "vale" is "positive" under the rule "FX_DEVAL_EXPORTER_MARGIN_UP"
    And "ab_inbev" is "negative" under the rule "FX_DEVAL_HARD_CCY_DEBT"
    And the overall label for those impacts is "negative"

  Scenario: A fall in the yen helps Toyota
    Given a fall of 15% in the currency "JPY"
    When the ground-truth rules are applied to the seed book
    Then "toyota" is "positive" under the rule "FX_DEVAL_EXPORTER_MARGIN_UP"

  Scenario: Asking for the facilities of an unknown company returns none
    Then the facilities of "nobody" are empty
