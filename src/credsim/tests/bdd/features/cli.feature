@cli
Feature: The credsim command
  `credsim run` is the one command in v0. It reads its settings from the command line, the environment and
  .env, and it must work from a fresh clone with no key when the keyword analyst is chosen.

  Background:
    Given a clean working directory with no credsim environment variables
    And the book, runs and log locations point at temporary folders

  Scenario: The keyword analyst needs no API key
    When I run "credsim run --analyst-is-keyword true --n 6 --seed 42"
    Then the command succeeds
    And 6 headlines are printed, each starting with "[SIMULATED]"
    And an accuracy line is printed
    And the run directory holds an "assessments.jsonl" with 6 lines
    And the log file has a "run_finished" event

  Scenario: The LLM analyst without a key fails at startup and says why
    When I run "credsim run --analyst-is-keyword false --model-is-fake false --n 6"
    Then the command fails
    And the error output names "ANTHROPIC_API_KEY"
    And nothing was printed to the standard output
    And no run directory was created

  Scenario: Command-line flags beat the environment
    Given the environment variable "CREDSIM_N" is "3"
    When I run "credsim run --analyst-is-keyword true --n 6 --seed 42"
    Then 6 headlines are printed, each starting with "[SIMULATED]"

  Scenario: The environment is used when no flag is given
    Given the environment variable "CREDSIM_N" is "3"
    When I run "credsim run --analyst-is-keyword true --seed 42"
    Then 3 headlines are printed, each starting with "[SIMULATED]"

  Scenario: An analyst switch that is not true or false is refused
    When I run "credsim run --analyst-is-keyword gpt"
    Then the command fails
    And the error output names "analyst_is_keyword"

  Scenario: A command with no subcommand explains itself
    When I run "credsim"
    Then the command fails
    And the error output names "run"

  @slow
  Scenario: It works as a real process and prints the marks on any console
    When I run the command as a separate process with "--analyst-is-keyword true --n 6 --seed 42"
    Then the process exits with code 0
    And its output, read as UTF-8, contains the marks "✓" or "✗"
    And its output starts the first headline with "[SIMULATED]"
