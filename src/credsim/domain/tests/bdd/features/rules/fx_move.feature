@rules
Feature: Currency fall rule
  A weaker currency helps a borrower whose costs are in it and hurts one whose revenue is in it while
  its debt is in a harder currency. Each company in the book is judged on its own mix.

  Background:
    Given the country "BRA" uses the currency "BRL"
    And the country "JPN" uses the currency "JPY"
    And a book company "acme" domiciled in "USA"

  Scenario Outline: Direction follows the borrower's currency mix
    Given the company "acme" has <revenue> of revenue, <cost> of costs and <debt> of debt in "BRL"
    And a fall of 20% in the currency "BRL"
    When the ground-truth rules are applied
    Then "acme" is "<direction>" under the rule "<rule>"

    Examples: Hurt: revenue in the currency and less debt in it than revenue
      | revenue | cost | debt | direction | rule                   |
      | 0.25    | 0.10 | 0.00 | negative  | FX_DEVAL_HARD_CCY_DEBT |
      | 0.20    | 0.00 | 0.00 | negative  | FX_DEVAL_HARD_CCY_DEBT |
      | 0.25    | 0.50 | 0.10 | negative  | FX_DEVAL_HARD_CCY_DEBT |

    Examples: Helped: costs in the currency and little revenue in it
      | revenue | cost | debt | direction | rule                        |
      | 0.05    | 0.60 | 0.00 | positive  | FX_DEVAL_EXPORTER_MARGIN_UP |
      | 0.00    | 0.30 | 0.00 | positive  | FX_DEVAL_EXPORTER_MARGIN_UP |
      | 0.19    | 0.30 | 0.05 | positive  | FX_DEVAL_EXPORTER_MARGIN_UP |

    Examples: Exposed but no mismatch
      | revenue | cost | debt | direction | rule           |
      | 0.25    | 0.10 | 0.25 | neutral   | FX_NO_MISMATCH |
      | 0.25    | 0.10 | 0.40 | neutral   | FX_NO_MISMATCH |
      | 0.05    | 0.29 | 0.00 | neutral   | FX_NO_MISMATCH |
      | 0.10    | 0.10 | 0.00 | neutral   | FX_NO_MISMATCH |

  Scenario: A company that only operates in the country is exposed, with no mismatch
    Given the company "acme" operates in "BRA"
    And a fall of 15% in the currency "BRL"
    When the ground-truth rules are applied
    Then "acme" is "neutral" under the rule "FX_NO_MISMATCH"

  Scenario: A company with nothing in the currency is not impacted
    Given a fall of 15% in the currency "BRL"
    When the ground-truth rules are applied
    Then nobody is impacted

  Scenario: Every exposed company is judged separately
    Given a book company "exporter" domiciled in "BRA"
    And the company "exporter" has 0.05 of revenue, 0.60 of costs and 0.00 of debt in "BRL"
    And a book company "retailer" domiciled in "BEL"
    And the company "retailer" has 0.25 of revenue, 0.00 of costs and 0.00 of debt in "BRL"
    And a fall of 20% in the currency "BRL"
    When the ground-truth rules are applied
    Then "exporter" is "positive" under the rule "FX_DEVAL_EXPORTER_MARGIN_UP"
    And "retailer" is "negative" under the rule "FX_DEVAL_HARD_CCY_DEBT"
    And "acme" is not impacted

  Scenario: The size of the fall does not change the direction
    Given the company "acme" has 0.25 of revenue, 0.10 of costs and 0.00 of debt in "BRL"
    And a fall of 25% in the currency "BRL"
    When the ground-truth rules are applied
    Then "acme" is "negative" under the rule "FX_DEVAL_HARD_CCY_DEBT"

  Scenario: A fall in the yen is judged the same way
    Given the company "acme" has 0.05 of revenue, 0.50 of costs and 0.00 of debt in "JPY"
    And a fall of 12% in the currency "JPY"
    When the ground-truth rules are applied
    Then "acme" is "positive" under the rule "FX_DEVAL_EXPORTER_MARGIN_UP"
