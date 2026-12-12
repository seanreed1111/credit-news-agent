@exposure
Feature: Exposure at default
  The bank's exposure to a facility is what is drawn plus a share of what could still be drawn.
  Committed lines count at 40% of the undrawn part, lines the bank can cancel at any time at 10%.

  Background:
    Given the conversion factors are 40% for commitments and 10% for cancellable lines

  Scenario Outline: Exposure by product
    Given a "<product>" facility with <committed> committed and <drawn> drawn
    When I compute its exposure
    Then the exposure is <exposure>

    Examples: Every core lending product in v0
      | product                   | committed | drawn | exposure |
      | term_loan                 | 100       | 100   | 100      |
      | revolver                  | 100       | 20    | 52       |
      | syndicated_participation  | 60        | 60    | 60       |
      | delayed_draw_term_loan    | 100       | 30    | 58       |
      | bridge_loan               | 200       | 0     | 80       |
      | overdraft                 | 50        | 10    | 14       |

  Scenario: The factors come from configuration, not from the product
    Given the conversion factors are 50% for commitments and 10% for cancellable lines
    And a "revolver" facility with 100 committed and 20 drawn
    When I compute its exposure
    Then the exposure is 60

  Scenario: A borrower's exposure is the sum over its facilities
    Given the borrower "acme" has these facilities:
      | product     | committed | drawn |
      | term_loan   | 100       | 100   |
      | revolver    | 100       | 20    |
    When I total the exposure by borrower
    Then the exposure of "acme" is 152

  Scenario: A borrower with no facilities has no exposure
    Given the borrower "acme" has these facilities:
      | product     | committed | drawn |
    When I total the exposure by borrower
    Then "acme" has no exposure entry

  Scenario Outline: Products outside core lending are not in v0
    When I try to create a "<product>" facility with 100 committed and 0 drawn
    Then the facility is rejected as an unknown product

    Examples: The "Later" rows of the product table
      | product                  |
      | asset_based_lending      |
      | reserve_based_lending    |
      | cp_backstop              |
      | sustainability_linked    |
