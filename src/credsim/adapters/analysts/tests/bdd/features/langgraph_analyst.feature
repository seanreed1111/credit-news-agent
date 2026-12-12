@analyst
Feature: LangGraph analyst
  The analyst finds the borrowers a news item touches, asks the model once for a direction and a reason
  for each, and works out the overall label by arithmetic. It sees the news text and the book, never the
  answer key. The model is a scripted fake, so nothing here needs a connection or a key.

  Background:
    Given the seed book

  Scenario: A named company is assessed with one model call
    Given a scripted model that answers:
      | obligor | direction | reason                        |
      | apple   | negative  | New bond debt raises leverage. |
    When the langgraph analyst assesses the headline "[SIMULATED] Apple to buy back $20bn of its shares, funded by a new bond issue"
    Then the model was called 1 time
    And "apple" is assessed "negative" with the reason "New bond debt raises leverage."
    And the overall direction is "negative"

  Scenario: Two borrowers still cost one model call, and the larger exposure sets the overall label
    Given a scripted model that answers:
      | obligor  | direction | reason                          |
      | vale     | positive  | Costs in BRL, revenue in USD.   |
      | ab_inbev | negative  | Revenue in BRL, debt in USD.    |
    When the langgraph analyst assesses the headline "[SIMULATED] Brazil's real fell 20% against the dollar"
    Then the model was called 1 time
    And "vale" is assessed "positive"
    And "ab_inbev" is assessed "negative"
    And the overall direction is "negative"

  Scenario: News about nobody in the book makes no model call
    Given a scripted model with no answers
    When the langgraph analyst assesses the headline "[SIMULATED] Nestlé to open a new plant in Vietnam"
    Then the model was called 0 times
    And the assessment has no impacts
    And the overall direction is "neutral"

  Scenario: An id the model made up is dropped with a warning
    Given a scripted model that answers:
      | obligor    | direction | reason              |
      | apple      | negative  | Leverage goes up.   |
      | globex_inc | positive  | Invented borrower.  |
    When the langgraph analyst assesses the headline "[SIMULATED] Apple to buy back $20bn of its shares, funded by a new bond issue"
    Then the assessment has no impact for "globex_inc"
    And "apple" is assessed "negative"
    And a warning "assessment_id_dropped" was logged for "globex_inc"

  Scenario: A borrower the model skipped becomes neutral, not assessed
    Given a scripted model that answers:
      | obligor | direction | reason                        |
      | vale    | positive  | Costs in BRL, revenue in USD. |
    When the langgraph analyst assesses the headline "[SIMULATED] Brazil's real fell 20% against the dollar"
    Then "ab_inbev" is assessed "neutral" with the reason "not assessed"
    And a warning "candidate_not_assessed" was logged for "ab_inbev"

  Scenario: The model is shown the book data for each candidate
    Given a scripted model that answers:
      | obligor | direction | reason            |
      | apple   | neutral   | Funded from cash. |
    When the langgraph analyst assesses the headline "[SIMULATED] Apple to buy back $20bn of its shares, funded from cash"
    Then the model request mentions "Apple"
    And the model request mentions every facility of "apple"
    And the model request mentions the currency mixes of "apple"
    And the model request mentions "[SIMULATED] Apple to buy back"

  Scenario: The system prompt sets the lender's point of view
    Given a scripted model that answers:
      | obligor | direction | reason            |
      | apple   | neutral   | Funded from cash. |
    When the langgraph analyst assesses the headline "[SIMULATED] Apple to buy back $20bn of its shares, funded from cash"
    Then the system prompt says "lender"
    And the system prompt says "source of truth"
    And the system prompt says "simulated"

  Scenario: The model is forced to answer through the assessment tool
    Given a scripted model that answers:
      | obligor | direction | reason            |
      | apple   | neutral   | Funded from cash. |
    When the langgraph analyst assesses the headline "[SIMULATED] Apple to buy back $20bn of its shares, funded from cash"
    Then the request forces a tool call

  Scenario: The analyst never sees the answer key
    Given a scripted model that answers:
      | obligor | direction | reason              |
      | apple   | negative  | Leverage goes up.   |
    When the langgraph analyst assesses the headline "[SIMULATED] Apple to buy back $20bn of its shares, funded by a new bond issue"
    Then the model request mentions none of: BUYBACK_DEBT_FUNDED, BUYBACK_CASH_FUNDED, ground truth, rule_code, FX_DEVAL, ACQ_DEBT

  Scenario: The assessment says which analyst and which item
    Given a scripted model that answers:
      | obligor | direction | reason            |
      | apple   | neutral   | Funded from cash. |
    When the langgraph analyst assesses the headline "[SIMULATED] Apple to buy back $20bn of its shares, funded from cash"
    Then the assessment is by the analyst "langgraph"
    And the assessment is for the item that was assessed

  Scenario: A reply without the structured answer fails the item
    Given a model that replies with text only
    When the langgraph analyst tries to assess the headline "[SIMULATED] Apple to buy back $20bn of its shares"
    Then assessing fails

  Scenario: A direction outside positive, negative and neutral fails the item
    Given a scripted model that answers:
      | obligor | direction | reason            |
      | apple   | bullish   | Shares go up.     |
    When the langgraph analyst tries to assess the headline "[SIMULATED] Apple to buy back $20bn of its shares"
    Then assessing fails

  Scenario: A model error fails the item
    Given a model that raises an error
    When the langgraph analyst tries to assess the headline "[SIMULATED] Apple to buy back $20bn of its shares"
    Then assessing fails
