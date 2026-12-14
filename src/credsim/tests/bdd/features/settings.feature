@settings
Feature: Configuration
  pydantic-settings is the only source of configuration. Precedence from strongest to weakest: command
  line, environment, the .env file, field defaults. There is no config file in v0.

  Background:
    Given a clean working directory with no credsim environment variables

  Scenario: Defaults
    When the settings are loaded
    Then the setting "n" is "10"
    And the setting "seed" is "42"
    And the setting "analyst_is_keyword" is "False"
    And the setting "model_is_fake" is "False"
    And the setting "analyst_kind" is "langgraph"
    And the setting "model" is "claude-sonnet-5-5"
    And the setting "book_dir" is "seed"
    And the setting "runs_dir" is "runs"
    And the setting "log_file" is "logs/credsim.jsonl"
    And the setting "ccf_committed" is "0.40"
    And the setting "ccf_cancellable" is "0.10"
    And the setting "neutral_band" is "0.10"
    And there is no API key

  Scenario: An environment variable overrides the default
    Given the environment variable "CREDSIM_N" is "5"
    When the settings are loaded
    Then the setting "n" is "5"

  Scenario: A value passed explicitly beats the environment
    Given the environment variable "CREDSIM_N" is "5"
    When the settings are loaded with n 3
    Then the setting "n" is "3"

  Scenario: The .env file is read
    Given a .env file containing "CREDSIM_SEED=7"
    When the settings are loaded
    Then the setting "seed" is "7"

  Scenario: The environment beats the .env file
    Given a .env file containing "CREDSIM_SEED=7"
    And the environment variable "CREDSIM_SEED" is "9"
    When the settings are loaded
    Then the setting "seed" is "9"

  Scenario: The API key is read from ANTHROPIC_API_KEY without the prefix
    Given the environment variable "ANTHROPIC_API_KEY" is "sk-ant-test-sentinel"
    When the settings are loaded
    Then the API key is present
    And the API key does not appear in the settings' text form

  Scenario: The API key can come from the .env file
    Given a .env file containing "ANTHROPIC_API_KEY=sk-ant-test-sentinel"
    When the settings are loaded
    Then the API key is present

  Scenario: A config file is not read in v0
    Given a file "credsim.toml" containing "n = 99"
    When the settings are loaded
    Then the setting "n" is "10"

  Scenario: An analyst switch that is not true or false is rejected
    Given the environment variable "CREDSIM_ANALYST_IS_KEYWORD" is "gpt"
    When I try to load the settings
    Then the settings are rejected mentioning "analyst_is_keyword"

  Scenario Outline: Two switches pick the analyst
    Given the environment variable "CREDSIM_ANALYST_IS_KEYWORD" is "<keyword>"
    And the environment variable "CREDSIM_MODEL_IS_FAKE" is "<fake>"
    When the settings are loaded
    Then the setting "analyst_kind" is "<analyst>"

    Examples:
      | keyword | fake  | analyst   |
      | false   | false | langgraph |
      | false   | true  | fake      |
      | true    | false | keyword   |
      | true    | true  | keyword   |

  Scenario: The old analyst setting is not read
    Given the environment variable "CREDSIM_ANALYST" is "keyword"
    When the settings are loaded
    Then the setting "analyst_kind" is "langgraph"

  Scenario: The exposure parameters are handed to the domain as one value
    Given the environment variable "CREDSIM_CCF_COMMITTED" is "0.50"
    When the settings are loaded
    Then the risk parameters are 0.50 for commitments, 0.10 for cancellable lines and a band of 0.10
