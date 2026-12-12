@linking
Feature: Finding the borrowers a news item touches
  Before any judgement, the text is matched against the book. A company named in the text is a direct
  candidate. A named country adds every company that is domiciled or operates there. Both analysts use
  the same matching, so they differ only in judgement.

  Background:
    Given the seed book

  Scenario Outline: Companies are found by name, ticker or case-insensitive spelling
    When the text "<text>" is linked
    Then the direct candidates are "<direct>"
    And the country candidates are "none"

    Examples:
      | text                                                         | direct   |
      | Apple to buy back $20bn of its shares                        | apple    |
      | AAPL rose after the buyback was announced                    | apple    |
      | Shares in AB InBev slipped in Brussels                       | ab_inbev |
      | AB INBEV said volumes were flat                              | ab_inbev |
      | BUD priced a new bond                                        | ab_inbev |
      | Vale's iron ore output rose                                  | vale     |
      | Siemens agreed to acquire a software maker                   | siemens  |
      | Shell will sell a refinery                                   | shell    |
      | Toyota raised its full-year forecast                         | toyota   |

  Scenario Outline: A named country brings in the companies that are domiciled or operate there
    When the text "<text>" is linked
    Then the direct candidates are "none"
    And the country candidates are "<country_candidates>"

    Examples:
      | text                                                      | country_candidates |
      | Brazil's real fell 20% against the dollar                 | ab_inbev, vale     |
      | Brasil's central bank stopped defending the real          | ab_inbev, vale     |
      | Belgium's government approved a new budget                | ab_inbev           |
      | Japan's yen weakened again                                | toyota             |
      | Germany's industrial output fell in October               | siemens            |

  Scenario: A company that is also in a named country is listed once, as direct
    When the text "AB InBev said Brazil's weak real hurt its volumes" is linked
    Then the direct candidates are "ab_inbev"
    And the country candidates are "vale"
    And "ab_inbev" appears once

  Scenario Outline: Text about nobody in the book links to nobody
    When the text "<text>" is linked
    Then there are no candidates

    Examples:
      | text                                         |
      | Nestlé to open a new plant in Vietnam        |
      | Shellfish exports rose in the first quarter  |
      | The applesauce recall widened                |
      | Valerie Smith joined the board               |

  Scenario: Every candidate says why it was linked
    When the text "Brasil's central bank stopped defending the real" is linked
    Then every candidate has a reason that mentions "Brasil"
