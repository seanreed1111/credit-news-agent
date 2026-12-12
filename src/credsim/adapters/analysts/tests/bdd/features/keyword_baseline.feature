@analyst
Feature: Keyword baseline analyst
  A word list read off the headline, with the same borrower matching as the real analyst. It shows where a
  sentiment reading goes wrong: good news for a company is not always good news for its lenders.

  Background:
    Given the seed book

  Scenario Outline: The headline's words decide the label for every linked borrower
    When the keyword analyst assesses the headline "<headline>"
    Then "<company>" is assessed "<direction>"

    Examples:
      | headline                                                              | company  | direction |
      | [SIMULATED] Apple to buy back $20bn of its shares                     | apple    | positive  |
      | [SIMULATED] Siemens to acquire a software maker                       | siemens  | positive  |
      | [SIMULATED] Toyota posts record profit                                | toyota   | positive  |
      | [SIMULATED] Brazil's real fell 20% against the dollar                 | vale     | negative  |
      | [SIMULATED] Brazil's real fell 20% against the dollar                 | ab_inbev | negative  |
      | [SIMULATED] Shell reports a loss on a refinery                        | shell    | negative  |
      | [SIMULATED] Shell cut its dividend                                    | shell    | negative  |

  Scenario: A headline with none of the words is neutral
    When the keyword analyst assesses the headline "[SIMULATED] Shell will sell a refinery"
    Then "shell" is assessed "neutral"
    And the overall direction is "neutral"

  Scenario: News about nobody in the book has no impacts
    When the keyword analyst assesses the headline "[SIMULATED] Nestlé to open a new plant in Vietnam"
    Then the assessment has no impacts
    And the overall direction is "neutral"

  Scenario: The overall label uses the same exposure arithmetic
    When the keyword analyst assesses the headline "[SIMULATED] Brazil's real fell 20% against the dollar"
    Then the overall direction is "negative"

  Scenario: The baseline is named and needs no model
    When the keyword analyst assesses the headline "[SIMULATED] Apple to buy back $20bn of its shares"
    Then the assessment is by the analyst "keyword"

  Scenario: Both analysts link the same borrowers
    Given a scripted model that answers:
      | obligor  | direction | reason          |
      | vale     | positive  | Exporter.       |
      | ab_inbev | negative  | Revenue in BRL. |
    When the langgraph analyst assesses the headline "[SIMULATED] Brazil's real fell 20% against the dollar"
    And the keyword analyst assesses the same headline
    Then both assessments cover the same borrowers

  Scenario: Where sentiment and the lender's view part ways, the baseline is wrong
    Given a simulated news source with seed 42
    When I fetch 6 items
    And the keyword analyst assesses each item
    Then the baseline calls the debt-funded buyback "positive" while the answer is "negative"
    And the baseline calls the exporter in the currency fall "negative" while the answer is "positive"
