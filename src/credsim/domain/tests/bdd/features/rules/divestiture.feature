@rules
Feature: Asset sale rule
  A seller that uses the proceeds to pay down debt is a safer borrower afterwards.

  Background:
    Given a book company "shell" domiciled in "GBR"

  Scenario: Proceeds used to pay down debt are good for the lender
    Given an asset sale by "shell" of 5 billion dollars with the proceeds used to pay down debt
    When the ground-truth rules are applied
    Then "shell" is "positive" under the rule "DIVEST_DEBT_PAYDOWN"
    And only "shell" is impacted

  Scenario: Any other use of the proceeds is not in v0
    When I try to build an asset sale by "shell" of 5 billion dollars with the proceeds used for "dividend"
    Then the event is rejected
