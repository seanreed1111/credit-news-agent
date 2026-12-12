@llm_client
Feature: The LlmClient seam and its LangChain adapter
  The analyst talks to the model only through the LlmClient Protocol, using the request and response
  dataclasses in credsim.contracts. One adapter turns that into a LangChain chat model call. Everything
  else tests against a fake client, so no test needs the vendor's objects or a connection.

  Scenario: The fake client replays a scripted response and records the request
    Given a fake LLM client scripted with the fixture "anthropic_messages_response_tool_use.json"
    When I send it an LLM request with the system prompt "You are a credit analyst." and the user message "Hello"
    Then the response is the scripted one
    And the fake recorded 1 request

  Scenario: The fake client fails loudly when it is called more often than scripted
    Given a fake LLM client with no scripted responses
    When I try to send it an LLM request with the system prompt "S" and the user message "U"
    Then the fake refuses the unexpected call

  Scenario: The fake client can be scripted to raise
    Given a fake LLM client scripted to raise a timeout
    When I try to send it an LLM request with the system prompt "S" and the user message "U"
    Then the call raises a timeout

  Scenario: The adapter sends the system prompt, the messages and the tool to the chat model
    Given a chat model that answers with the tool call "record_assessment" and the arguments:
      | obligor | direction | reason       |
      | apple   | negative  | Leverage up. |
    And the LangChain adapter over that chat model
    When I send it an LLM request that forces the tool "record_assessment"
    Then the chat model received the system prompt and the user message
    And the chat model was given the tool "record_assessment"

  Scenario: The adapter maps a tool call in the reply to a tool-use block
    Given a chat model that answers with the tool call "record_assessment" and the arguments:
      | obligor | direction | reason       |
      | apple   | negative  | Leverage up. |
    And the LangChain adapter over that chat model
    When I send it an LLM request that forces the tool "record_assessment"
    Then the response has 1 tool call named "record_assessment"
    And the tool call argument "impacts" lists the borrower "apple"
    And the response model is the requested model

  Scenario: The adapter maps a plain reply to text with no tool calls
    Given a chat model that answers with the text "I cannot rate this item."
    And the LangChain adapter over that chat model
    When I send it an LLM request that forces the tool "record_assessment"
    Then the response text is "I cannot rate this item."
    And the response has 0 tool calls

  Scenario: The adapter reports token usage when the chat model provides it
    Given a chat model that answers with the text "ok" and reports 120 input and 7 output tokens
    And the LangChain adapter over that chat model
    When I send it an LLM request that forces the tool "record_assessment"
    Then the usage is 120 input tokens and 7 output tokens

  Scenario: The adapter lets a chat model error through
    Given a chat model that raises an error
    And the LangChain adapter over that chat model
    When I try to send it an LLM request that forces the tool "record_assessment"
    Then the call raises the chat model's error
