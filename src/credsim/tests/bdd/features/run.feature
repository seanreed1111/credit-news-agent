@cli
Feature: The run loop
  A run generates items, has the analyst assess each one, prints the analyst's call next to the hidden
  answer, scores it, stores the result and logs what happened. These scenarios run the real loop over a
  scripted model and fake clients, so they need no connection and no key.

  Background:
    Given the seed book
    And working directories for runs and logs

  Scenario: Each item prints its headline, a line per borrower and an overall line
    Given a model scripted with the right answers for the first 6 items of seed 42
    When I run the langgraph analyst with seed 42 for 6 items
    Then 6 headlines are printed, each starting with "[SIMULATED]"
    And every borrower line shows the analyst's call, the answer and a mark
    And every item has an overall line

  Scenario: A perfect model scores every item and borrower correct
    Given a model scripted with the right answers for the first 6 items of seed 42
    When I run the langgraph analyst with seed 42 for 6 items
    Then the accuracy line reads "6/6 correct" for the overall direction
    And no line is marked wrong
    And the accuracy line ends with "analyst=langgraph model=claude-sonnet-5-5"

  Scenario: Wrong calls are marked and counted
    Given a model that calls every borrower "neutral" for the first 6 items of seed 42
    When I run the langgraph analyst with seed 42 for 6 items
    Then the lines marked wrong are exactly the calls that differ from the answer
    And the counts on the accuracy line match the marks printed above it

  Scenario: A candidate the answer does not list is scored against a neutral answer
    Given a model scripted with the right answers for the first 6 items of seed 42
    When I run the langgraph analyst with seed 42 for 6 items
    Then every printed answer is one of positive, negative or neutral

  Scenario: The keyword baseline runs with no model at all
    When I run the keyword analyst with seed 42 for 6 items
    Then 6 headlines are printed, each starting with "[SIMULATED]"
    And the accuracy line ends with "analyst=keyword"

  Scenario: The same seed prints the same thing
    Given a model scripted with the right answers for the first 6 items of seed 42
    When I run the langgraph analyst with seed 42 for 6 items
    And I run it again with a freshly scripted model
    Then the two printouts are identical apart from the run id

  Scenario: Results are written to runs/<run_id>/assessments.jsonl
    When I run the keyword analyst with seed 42 for 6 items
    Then the run wrote a file "assessments.jsonl" with 6 lines
    And every line has an assessment and a truth

  Scenario: A run can be stored in memory instead
    When I run the keyword analyst with seed 42 for 6 items into an in-memory store
    Then the store holds 6 assessments, each with its answer
    And no run directory was created

  Scenario: The run is logged with its context
    When I run the keyword analyst with seed 42 for 6 items
    Then the log has "run_started" once and "run_finished" once
    And the log has "item_assessed" 6 times, each with the run id, the item id and the analyst
    And "run_finished" reports 6 items and 0 failed

  Scenario: The log file is JSON lines
    When I run the keyword analyst with seed 42 for 6 items
    Then every line of the log file is a JSON object with an "event" and a "level"

  Scenario: One failing item is logged and the run carries on
    Given a model scripted with the right answers for the first 6 items of seed 42, except that call 2 raises an error
    When I run the langgraph analyst with seed 42 for 6 items
    Then the run finished
    And the log has an error "item_failed" for 1 item, with the exception
    And "run_finished" reports 6 items and 1 failed
    And the other 5 items were assessed and stored

  Scenario: Secrets and prompts stay out of the logs
    Given the API key "sk-ant-test-sentinel" is configured
    And a model scripted with the right answers for the first 6 items of seed 42
    When I run the langgraph analyst with seed 42 for 6 items
    Then the key appears in neither the printout nor the log file
    And the log file contains no system prompt and no news body
