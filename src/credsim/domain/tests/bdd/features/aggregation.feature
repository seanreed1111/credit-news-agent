@aggregate
Feature: Overall label
  One label per news item, from the exposure-weighted direction of the borrowers it touches. It is
  arithmetic, not judgement, so the ground truth and every analyst share it.

  Background:
    Given the neutral band is 10%

  Scenario Outline: The larger side wins
    Given "alpha" is impacted "<a_direction>" with exposure <a_exposure>
    And "beta" is impacted "<b_direction>" with exposure <b_exposure>
    When the overall label is computed
    Then the overall label is "<overall>"

    Examples:
      | a_direction | a_exposure | b_direction | b_exposure | overall  | why |
      | positive    | 100        | negative    | 300        | negative | net -200 of 400 is 50% |
      | positive    | 300        | negative    | 100        | positive | net +200 of 400 is 50% |
      | positive    | 100        | negative    | 105        | neutral  | net -5 of 205 is under the band |
      | positive    | 90         | negative    | 110        | negative | net -20 of 200 is exactly the band, not under it |
      | positive    | 100        | positive    | 100        | positive | same direction adds up |
      | negative    | 100        | negative    | 50         | negative | same direction adds up |

  Scenario: Neutral borrowers still count toward the total exposure
    Given "alpha" is impacted "neutral" with exposure 500
    And "beta" is impacted "positive" with exposure 100
    When the overall label is computed
    Then the overall label is "positive"

  Scenario: Neutral borrowers can dilute a small net into the band
    Given "alpha" is impacted "neutral" with exposure 900
    And "beta" is impacted "positive" with exposure 50
    When the overall label is computed
    Then the overall label is "neutral"

  Scenario: Nobody impacted is neutral
    When the overall label is computed
    Then the overall label is "neutral"

  Scenario: A single borrower sets the label
    Given "alpha" is impacted "negative" with exposure 80
    When the overall label is computed
    Then the overall label is "negative"

  Scenario: Impacted borrowers with no exposure are neutral
    Given "alpha" is impacted "negative" with exposure 0
    When the overall label is computed
    Then the overall label is "neutral"

  Scenario: The neutral band is configurable
    Given the neutral band is 60%
    And "alpha" is impacted "positive" with exposure 100
    And "beta" is impacted "negative" with exposure 300
    When the overall label is computed
    Then the overall label is "neutral"

  Scenario: A borrower missing from the exposure table is an error, not zero
    Given "alpha" is impacted "negative" with no exposure on record
    When I try to compute the overall label
    Then the computation is refused naming "alpha"
