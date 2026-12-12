@storage
Feature: Assessment store
  Each assessment is written next to its hidden answer as one JSON line, so a run can be read back and
  scored later.

  Scenario: One assessment is one line with the assessment and the answer
    Given an empty run directory for the run "run-1"
    When I save the assessment for "item-1" with the answer "negative"
    Then the file "run-1/assessments.jsonl" has 1 line
    And line 1 has the assessment for "item-1" and the truth overall "negative"

  Scenario: Saving again appends instead of overwriting
    Given an empty run directory for the run "run-1"
    When I save the assessment for "item-1" with the answer "negative"
    And I save the assessment for "item-2" with the answer "neutral"
    Then the file "run-1/assessments.jsonl" has 2 lines
    And line 2 has the assessment for "item-2" and the truth overall "neutral"

  Scenario: An item with no known answer is stored with a null truth
    Given an empty run directory for the run "run-1"
    When I save the assessment for "item-1" with no answer
    Then line 1 has a null truth

  Scenario: A line can be read back into the same assessment
    Given an empty run directory for the run "run-1"
    When I save the assessment for "item-1" with the answer "positive"
    Then line 1 reads back as the saved assessment

  Scenario: The run directory is created when it does not exist
    Given the run directory for "run-2" does not exist
    When I save the assessment for "item-1" with the answer "neutral"
    Then the file "run-2/assessments.jsonl" has 1 line
