@rules
Feature: Acquisition rule
  An acquisition paid for with new debt that is large against a year's earnings raises the acquirer's
  leverage. Paid for with shares, or with cash and a small deal, it leaves lenders where they were.

  Background:
    Given a book company "siemens" domiciled in "DEU"

  Scenario Outline: The lender's view follows the funding and the size
    Given an acquisition by "siemens" funded by "<funding>" at <multiple> times EBITDA
    When the ground-truth rules are applied
    Then "siemens" is "<direction>" under the rule "<rule>"
    And only "siemens" is impacted

    Examples:
      | funding | multiple | direction | rule                        |
      | debt    | 1.0      | negative  | ACQ_DEBT_FUNDED_LEVERAGE_UP |
      | debt    | 2.5      | negative  | ACQ_DEBT_FUNDED_LEVERAGE_UP |
      | stock   | 3.0      | neutral   | ACQ_NO_NEW_DEBT             |
      | stock   | 0.5      | neutral   | ACQ_NO_NEW_DEBT             |
      | cash    | 0.5      | neutral   | ACQ_NO_NEW_DEBT             |
      | cash    | 0.99     | neutral   | ACQ_NO_NEW_DEBT             |

  # The rule table has no row for these two. Recommendation: refuse rather than guess, and let the
  # generator never produce them. Change these scenarios if the spec grows rows for them.
  Scenario Outline: A combination no rule covers is refused, not guessed
    Given an acquisition by "siemens" funded by "<funding>" at <multiple> times EBITDA
    When I try to apply the ground-truth rules
    Then the rules refuse the event

    Examples:
      | funding | multiple |
      | debt    | 0.5      |
      | cash    | 1.0      |
