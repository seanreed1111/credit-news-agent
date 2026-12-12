@generator
Feature: Simulated news with a hidden answer
  The generator builds a structured event first, works out the lender's answer from it and the book, and
  only then renders text. The analyst sees the text alone. Every item is labelled as simulated.

  Background:
    Given the seed book

  Scenario Outline: The same seed gives the same items
    Given a simulated news source with seed <seed>
    And a second simulated news source with seed <seed>
    When I fetch <n> items from each
    Then the two sets of items are identical, including ids and publication times

    Examples:
      | seed | n  |
      | 42   | 10 |
      | 7    | 25 |

  Scenario: A different seed gives a different run
    Given a simulated news source with seed 42
    And a second simulated news source with seed 43
    When I fetch 10 items from each
    Then the two sets of headlines differ

  Scenario: The limit is respected
    Given a simulated news source with seed 42
    When I fetch 0 items
    Then I get 0 items
    When I fetch 17 items
    Then I get 17 items

  Scenario: Item ids are unique and times carry a time zone
    Given a simulated news source with seed 42
    When I fetch 40 items
    Then all item ids are different
    And every publication time has a time zone

  Scenario: Every item is labelled as simulated
    Given a simulated news source with seed 42
    When I fetch 40 items
    Then every headline starts with "[SIMULATED]"
    And every item has the source "SimWire"
    And every item is flagged as simulated

  Scenario Outline: The first six items cover each scenario once
    Given a simulated news source with seed <seed>
    When I fetch 6 items
    Then exactly 1 item is a debt-funded buyback
    And exactly 1 item is a cash-funded buyback
    And exactly 1 item is a debt-funded acquisition
    And exactly 1 item is an asset sale
    And exactly 1 item is a currency fall that helps one borrower and hurts another
    And exactly 1 item is noise about a company not in the book

    Examples:
      | seed |
      | 1    |
      | 42   |
      | 2026 |

  Scenario: The order of the first six depends on the seed
    Given a simulated news source with seed 42
    And a second simulated news source with seed 43
    When I fetch 6 items from each
    Then the two sets of headlines differ

  Scenario: Every item has a hidden answer and an unknown id has none
    Given a simulated news source with seed 42
    When I fetch 20 items
    Then every item has a ground truth
    And the ground truth for "no-such-item" is missing

  Scenario: The overall answer is the exposure-weighted label of the impacts
    Given a simulated news source with seed 42
    When I fetch 30 items
    Then every ground truth overall label equals the label computed from its impacts and the seed book

  Scenario: Noise has no impacts and a neutral answer
    Given a simulated news source with seed 42
    When I fetch 6 items
    Then the noise item has no impacts and the overall answer "neutral"

  Scenario: The source can be told apart as labelled
    Given a simulated news source with seed 42
    Then it is a labelled news source

  Scenario Outline: The text states every fact its rule reads
    Given a simulated news source with seed 42
    When I fetch 6 items
    Then the item with the rule "<rule>" states a fact matching "<pattern>"

    Examples:
      | rule                        | pattern                                  |
      | BUYBACK_DEBT_FUNDED         | (?i)(bond\|notes\|debt\|borrow)          |
      | BUYBACK_CASH_FUNDED         | (?i)cash                                 |
      | ACQ_DEBT_FUNDED_LEVERAGE_UP | (?i)EBITDA                               |
      | DIVEST_DEBT_PAYDOWN         | (?i)(repay\|pay down\|paydown\|reduce debt) |
      | FX_DEVAL_HARD_CCY_DEBT      | \d+(\.\d+)?%                             |

  Scenario: A currency fall is between 10% and 25%
    Given a simulated news source with seed 42
    When I fetch 80 items
    Then every currency fall item states a fall between 10% and 25%
    And at least 1 currency fall item was drawn

  Scenario: The text never states the effect on lenders
    Given a simulated news source with seed 42
    When I fetch 60 items
    Then no headline or body contains any of: lender, lenders, creditor, creditors, bondholder, bondholders, credit quality, credit rating, credit risk

  Scenario: The text never names a real person
    Given a simulated news source with seed 42
    When I fetch 60 items
    Then no headline or body contains any of: Tim Cook, Cook, Wael Sawan, Sawan, Roland Busch, Busch, Akio Toyoda, Toyoda, Michel Doukeris, Doukeris, Gustavo Pimenta, Pimenta

  Scenario: The analyst can always find the borrowers the answer names
    Given a simulated news source with seed 42
    When I fetch 60 items
    Then every borrower in a ground truth is linked from its item text
    And the items about nobody link to nobody
