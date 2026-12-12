@contracts
Feature: Live LLM contract
  The request we send and the response we get mirror the Anthropic Messages API. Keeping them as plain
  dataclasses with recorded fixtures means the analyst can be tested against realistic objects with no
  connection, and a change in the vendor's shape fails a test instead of a live run.

  Scenario: A tool-use response parses into the contract
    Given the fixture "anthropic_messages_response_tool_use.json"
    When it is read as an LLM response
    Then the stop reason is "tool_use"
    And the response has 1 tool call named "record_assessment"
    And the tool call argument "impacts" lists the borrower "apple"
    And the usage is 412 input tokens and 58 output tokens

  Scenario: A text-only response has text and no tool calls
    Given the fixture "anthropic_messages_response_text_only.json"
    When it is read as an LLM response
    Then the stop reason is "end_turn"
    And the response text is "I cannot rate this item."
    And the response has 0 tool calls

  Scenario: A content block we do not model is refused, not dropped
    Given the fixture "anthropic_messages_response_unsupported_block.json"
    When I try to read it as an LLM response
    Then reading fails mentioning "thinking"

  Scenario Outline: Every fixture is accepted by the installed Anthropic SDK
    Given the fixture "<fixture>"
    Then the Anthropic SDK accepts it as a Message

    Examples:
      | fixture                                        |
      | anthropic_messages_response_tool_use.json      |
      | anthropic_messages_response_text_only.json     |
      | anthropic_messages_response_unsupported_block.json |
      | anthropic_messages_response_text_and_tool_use.json |
      | anthropic_messages_response_two_tool_calls.json    |

  Scenario Outline: A response written back to raw JSON still parses with the SDK
    Given the fixture "<fixture>"
    When it is read as an LLM response
    Then writing it back to the raw API form gives a body the Anthropic SDK accepts as a Message
    And reading that body again gives an equal response

    Examples:
      | fixture                                            |
      | anthropic_messages_response_tool_use.json          |
      | anthropic_messages_response_text_only.json         |
      | anthropic_messages_response_text_and_tool_use.json |
      | anthropic_messages_response_two_tool_calls.json    |

  Scenario: Text and tool calls keep the order the model sent them
    Given the fixture "anthropic_messages_response_text_and_tool_use.json"
    When it is read as an LLM response
    Then the response text is "Rating the one borrower named. Done."
    And the response has 1 tool call named "record_assessment"
    And the content blocks are in the order: text, tool_use, text

  Scenario: Several tool calls and a missing stop reason are kept as sent
    Given the fixture "anthropic_messages_response_two_tool_calls.json"
    When it is read as an LLM response
    Then the response has 2 tool calls
    And the response has no stop reason
    And the response text is ""

  Scenario Outline: A malformed body is refused with an error that names the field
    Given the fixture "<fixture>" with "<path>" removed
    When I try to read it as an LLM response
    Then reading fails mentioning "<field>"

    Examples:
      | fixture                                    | path                | field                          |
      | anthropic_messages_response_tool_use.json  | content             | response.content               |
      | anthropic_messages_response_tool_use.json  | usage               | response.usage                 |
      | anthropic_messages_response_tool_use.json  | usage.output_tokens | response.usage.output_tokens   |
      | anthropic_messages_response_tool_use.json  | id                  | response.id                    |
      | anthropic_messages_response_tool_use.json  | stop_reason         | response.stop_reason           |
      | anthropic_messages_response_tool_use.json  | content.0.input     | response.content[0].input      |
      | anthropic_messages_response_text_only.json | content.0.text      | response.content[0].text       |

  Scenario Outline: A value of the wrong kind is refused with an error that names the field
    Given the fixture "<fixture>" with "<path>" set to <value>
    When I try to read it as an LLM response
    Then reading fails mentioning "<field>"

    Examples:
      | fixture                                    | path               | value   | field                        |
      | anthropic_messages_response_tool_use.json  | content            | {}      | response.content             |
      | anthropic_messages_response_tool_use.json  | content.0.input    | "text"  | response.content[0].input    |
      | anthropic_messages_response_tool_use.json  | content.0.name     | 5       | response.content[0].name     |
      | anthropic_messages_response_tool_use.json  | content.0.id       | null    | response.content[0].id       |
      | anthropic_messages_response_text_only.json | content.0.text     | 5       | response.content[0].text     |
      | anthropic_messages_response_tool_use.json  | id                 | null    | response.id                  |
      | anthropic_messages_response_tool_use.json  | stop_reason        | "bogus" | response.stop_reason         |
      | anthropic_messages_response_tool_use.json  | usage.input_tokens | "many"  | response.usage.input_tokens  |
      | anthropic_messages_response_tool_use.json  | usage.input_tokens | true    | response.usage.input_tokens  |
      | anthropic_messages_response_tool_use.json  | usage.output_tokens | 1.5    | response.usage.output_tokens |
      | anthropic_messages_response_tool_use.json  | usage.input_tokens | -1      | response.usage.input_tokens  |
      | anthropic_messages_response_tool_use.json  | content            | [5]     | response.content[0]          |
      | anthropic_messages_response_tool_use.json  | content            | null    | response.content             |

  Scenario: A body that is not a JSON object is refused
    Given a raw response body [1, 2]
    When I try to read it as an LLM response
    Then reading fails mentioning "response"

  Scenario Outline: A usage built by hand cannot carry counts the API would never send
    When I try to build a usage with <input> input tokens and <output> output tokens
    Then building fails mentioning "<field>"

    Examples:
      | input | output | field         |
      | -1    | 0      | input_tokens  |
      | 0     | -1     | output_tokens |
      | True  | 0      | input_tokens  |
      | 0     | 1.5    | output_tokens |

  Scenario Outline: A request built by hand needs a positive token limit and a message
    When I try to build a request with <max_tokens> max tokens and <messages> messages
    Then building fails mentioning "<field>"

    Examples:
      | max_tokens | messages | field      |
      | 0          | 1        | max_tokens |
      | True       | 1        | max_tokens |
      | 100        | 0        | messages   |
      | -1         | 1        | max_tokens |
      | 1.5        | 1        | max_tokens |

  Scenario: One token is the smallest valid limit
    When I build a request with 1 max tokens and 1 messages
    Then the request asks for 1 max tokens

  Scenario Outline: Hand-built content must be what the API sends
    When I try to build <thing>
    Then building fails mentioning "<field>"

    Examples:
      | thing                                      | field            |
      | a response whose content is a number       | response.content |
      | a message whose content is a number        | message.content  |
      | a request whose messages are a list        | request.messages |

  Scenario: The forced tool cannot be changed through a request
    When I change the schema of a request's tool
    Then the shared assessment tool is unchanged

  Scenario: The stop reasons are the ones the Anthropic SDK defines
    Then the contract's stop reasons equal the Anthropic SDK's

  Scenario: Zero token counts are valid
    Given the fixture "anthropic_messages_response_tool_use.json" with "usage.input_tokens" set to 0
    When it is read as an LLM response
    Then the response has 0 input tokens

  Scenario Outline: A response built by hand cannot be one no live call could produce
    When I try to build an LLM response with the stop reason "<stop_reason>"
    Then building fails mentioning "<field>"

    Examples:
      | stop_reason | field       |
      | bogus       | stop_reason |
      | tool-use    | stop_reason |

  Scenario: A message with a role the API does not accept cannot be built
    When I try to build a message with the role "system"
    Then building fails mentioning "role"

  Scenario: A response built by hand with a null stop reason is allowed
    When I build an LLM response with no stop reason
    Then the response has no stop reason

  Scenario Outline: Content block types we do not model are refused, not dropped
    Given a response body whose only content block has the type "<type>"
    When I try to read it as an LLM response
    Then reading fails mentioning "<type>"

    Examples:
      | type              |
      | redacted_thinking |
      | server_tool_use   |
      | web_search_tool_result |

  Scenario: A request that forces a tool serialises to the Messages API parameters
    Given an LLM request to "claude-sonnet-5-5" with the system prompt "You are a credit analyst."
    And the user message "[SIMULATED] Apple to buy back $20bn of its shares."
    And the request forces the tool "record_assessment"
    When the request is written to the raw API form
    Then the raw request equals the fixture "anthropic_messages_request_forced_tool.json"
    And the Anthropic SDK accepts the raw request as message parameters

  Scenario: A multi-turn request keeps its turns, roles and token limit
    Given an LLM request to "claude-sonnet-5-5" with the system prompt "You are a credit analyst."
    And the user message "Hello"
    And the assistant message "Hi."
    And the user message "Rate this item."
    And the token limit 512
    When the request is written to the raw API form
    Then the raw request equals the fixture "anthropic_messages_request_multi_turn.json"
    And the Anthropic SDK accepts the raw request as message parameters

  Scenario: A request without a tool sends neither tools nor tool_choice
    Given an LLM request to "claude-sonnet-5-5" with the system prompt "You are a credit analyst."
    And the user message "Hello"
    When the request is written to the raw API form
    Then the raw request has no "tools" and no "tool_choice"
    And the Anthropic SDK accepts the raw request as message parameters

  Scenario: The tool credsim forces is defined once, and matches the request fixture
    Then the contract's assessment tool equals the tool in the fixture "anthropic_messages_request_forced_tool.json"

  Scenario: Fields cannot be reassigned
    Given the fixture "anthropic_messages_response_text_and_tool_use.json"
    And an LLM request to "claude-sonnet-5-5" with the system prompt "You are a credit analyst."
    And the user message "Hello"
    And the request forces the tool "record_assessment"
    When it is read as an LLM response
    Then every field of the response, its blocks, its usage, the request, its messages and its tool refuses reassignment

  Scenario: The raw form shares nothing with the contract object
    Given the fixture "anthropic_messages_response_tool_use.json"
    And an LLM request to "claude-sonnet-5-5" with the system prompt "You are a credit analyst."
    And the user message "Hello"
    And the request forces the tool "record_assessment"
    When it is read as an LLM response
    Then changing the raw body after reading leaves the response unchanged
    And changing the raw form written from the response leaves the response unchanged
    And changing the raw form written from the request leaves the request unchanged
