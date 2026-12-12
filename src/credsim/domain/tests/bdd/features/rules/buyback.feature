@rules
Feature: Share buyback rule
  A buyback is good news for shareholders. For a lender it depends on how the buyback is paid for:
  new debt raises leverage, spare cash changes nothing.

  Background:
    Given a book company "apple" domiciled in "USA"

  Scenario Outline: The lender's view follows the funding
    Given a share buyback by "apple" funded by "<funding>" of <size> billion dollars
    When the ground-truth rules are applied
    Then "apple" is "<direction>" under the rule "<rule>"
    And only "apple" is impacted

    Examples:
      | funding | size | direction | rule                |
      | debt    | 20   | negative  | BUYBACK_DEBT_FUNDED |
      | debt    | 1    | negative  | BUYBACK_DEBT_FUNDED |
      | cash    | 20   | neutral   | BUYBACK_CASH_FUNDED |

  Scenario: Other companies in the book are not touched by someone else's buyback
    Given a book company "shell" domiciled in "GBR"
    And a share buyback by "apple" funded by "debt" of 20 billion dollars
    When the ground-truth rules are applied
    Then "shell" is not impacted

  Scenario: A buyback funded some other way is not in v0
    When I try to build a share buyback by "apple" funded by "stock" of 20 billion dollars
    Then the event is rejected
