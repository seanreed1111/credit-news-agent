@architecture
Feature: Architecture rules
  The layering is the point of the project, so it is checked by scanning the source, not by review.
  These are the import checks from CLAUDE.md, plus the rules that came with the LlmClient seam.

  Rule: LangGraph stays inside agents/

    Scenario: No module outside agents/ imports langgraph
      Given the credsim source tree
      When I scan for imports of "langgraph" outside "agents/"
      Then there are no violations

    Scenario: The scan catches a stray langgraph import
      Given a source tree with the file "adapters/stray.py" containing:
        """
        import langgraph.graph
        """
      When I scan for imports of "langgraph" outside "agents/"
      Then there is a violation in "adapters/stray.py"

  Rule: Only the composition root picks adapters

    Scenario: Nothing but app.py and adapters/ imports an adapter
      Given the credsim source tree
      When I scan for imports of "credsim.adapters" outside "app.py, adapters/"
      Then there are no violations

    Scenario: The scan catches a relative import of an adapter
      Given a source tree with the file "agents/stray.py" containing:
        """
        from ..adapters import news
        """
      When I scan for imports of "credsim.adapters" outside "app.py, adapters/"
      Then there is a violation in "agents/stray.py"

  Rule: Streamlit stays inside ui/

    Scenario: No module outside ui/ imports streamlit
      Given the credsim source tree
      When I scan for imports of "streamlit" outside "ui/"
      Then there are no violations

    Scenario: The scan catches streamlit imported by the run loop
      Given a source tree with the file "app_helpers.py" containing:
        """
        import streamlit as st
        """
      When I scan for imports of "streamlit" outside "ui/"
      Then there is a violation in "app_helpers.py"

  Rule: The analyst never sees the answer key

    Scenario: Analyst code never mentions ground truth
      Given the credsim source tree
      When I scan "agents/, adapters/analysts/, adapters/llm/" for the words "GroundTruth, LabeledNewsSource, ground_truth"
      Then there are no violations

    Scenario: The fake model reads the prompt, not the generator or its rules
      Given the credsim source tree
      When I scan "adapters/llm/" for imports of "credsim.adapters.news, credsim.domain.rules, credsim.domain.taxonomy"
      Then there are no violations

    Scenario: The scan catches a ground-truth leak into the analyst
      Given a source tree with the file "agents/leak.py" containing:
        """
        from credsim.domain.models import GroundTruth
        """
      When I scan "agents/" for the words "GroundTruth, LabeledNewsSource, ground_truth"
      Then there is a violation in "agents/leak.py"

    Scenario Outline: The answer key side never imports an analyst or an LLM
      Given the credsim source tree
      When I scan "<where>" for imports of "credsim.agents, credsim.adapters.analysts, credsim.adapters.llm, langchain_core, langchain_anthropic, anthropic, langgraph"
      Then there are no violations

      Examples:
        | where              |
        | domain/rules.py    |
        | adapters/news/     |

  Rule: The domain is pure Python

    Scenario: domain/ imports nothing from credsim except domain/
      Given the credsim source tree
      When I scan "domain/" for imports from credsim other than "credsim.domain"
      Then there are no violations

    Scenario: domain/ does no I/O and calls no LLM
      Given the credsim source tree
      When I scan "domain/" for imports of "os, pathlib, subprocess, socket, sqlite3, yaml, requests, httpx, structlog, langchain_core, langchain_anthropic, anthropic, langgraph"
      Then there are no violations

    Scenario: The scan catches a domain module reaching into an adapter
      Given a source tree with the file "domain/stray.py" containing:
        """
        from credsim.ports import CreditAnalyst
        """
      When I scan "domain/" for imports from credsim other than "credsim.domain"
      Then there is a violation in "domain/stray.py"

  Rule: Live contracts depend on nothing

    Scenario: contracts/ imports only the standard library and itself
      Given the credsim source tree
      When I scan "contracts/" for third-party imports
      Then there are no violations

    Scenario: contracts/ imports nothing from the rest of credsim
      Given the credsim source tree
      When I scan "contracts/" for imports from credsim other than "credsim.contracts"
      Then there are no violations

    Scenario Outline: The scan catches a contract reaching into the rest of credsim
      Given a source tree with the file "contracts/stray.py" containing:
        """
        <import_line>
        """
      When I scan "contracts/" for imports from credsim other than "credsim.contracts"
      Then there is a violation in "contracts/stray.py"

      Examples:
        | import_line                              |
        | from credsim.domain.models import Thing  |
        | import credsim.ports                     |
        | from .. import app                       |

    Scenario: The scan catches a third-party import in contracts/
      Given a source tree with the file "contracts/stray.py" containing:
        """
        import pydantic
        """
      When I scan "contracts/" for third-party imports
      Then there is a violation in "contracts/stray.py"

  Rule: The LLM sits behind the LlmClient Protocol

    Scenario: Only adapters/llm/ and app.py import LangChain or the Anthropic SDK
      Given the credsim source tree
      When I scan for imports of "langchain_core, langchain_anthropic, langchain, anthropic" outside "adapters/llm/, app.py"
      Then there are no violations

    Scenario: The scan catches a chat model imported inside the analyst
      Given a source tree with the file "agents/stray.py" containing:
        """
        from langchain_core.language_models import BaseChatModel
        """
      When I scan for imports of "langchain_core, langchain_anthropic, langchain, anthropic" outside "adapters/llm/, app.py"
      Then there is a violation in "agents/stray.py"

  Rule: Everything is imported from the installed package by its full name

    Scenario: No module, tests included, uses a relative import
      Given the credsim source tree
      When I scan every module, tests included, for relative imports
      Then there are no violations

    Scenario: The scan catches a relative import in a test module
      Given a source tree with the file "domain/tests/bdd/test_stray.py" containing:
        """
        from .steps import thing
        """
      When I scan every module, tests included, for relative imports
      Then there is a violation in "domain/tests/bdd/test_stray.py"

    Scenario: No module changes sys.path to make an import work
      Given the credsim source tree
      When I scan every module, tests included, for sys.path changes
      Then there are no violations

    Scenario: The scan catches a sys.path edit
      Given a source tree with the file "tests/stray.py" containing:
        """
        import sys

        sys.path.insert(0, "..")
        """
      When I scan every module, tests included, for sys.path changes
      Then there is a violation in "tests/stray.py"

  Rule: A scan cannot pass by looking at nothing

    Scenario Outline: Every entry of a scope must match a module, so a typo is refused
      Given a source tree with the file "agents/a.py" containing:
        """
        x = 1
        """
      When I try to scan "<scope>" for the words "GroundTruth"
      Then the scan is refused mentioning "no modules to scan"

      Examples:
        | scope                         |
        | agents/, adapters/analyst/    |
        | adapters/analyst/             |
        | agent/                        |

  Rule: Test code is not production code

    Scenario: The layering scans skip test folders
      Given a source tree with the file "domain/tests/bdd/steps/helper.py" containing:
        """
        import langgraph
        from credsim.adapters.news import simulated
        """
      When I scan for imports of "langgraph" outside "agents/"
      Then there are no violations

  Rule: Protocols and configuration have one home each

    Scenario: ports.py is the only module that defines a Protocol
      Given the credsim source tree
      When I scan for Protocol classes outside "ports.py"
      Then there are no violations

    Scenario: The scan catches a Protocol defined in an adapter
      Given a source tree with the file "adapters/stray.py" containing:
        """
        from typing import Protocol

        class Thing(Protocol):
            def go(self) -> None: ...
        """
      When I scan for Protocol classes outside "ports.py"
      Then there is a violation in "adapters/stray.py"

    Scenario: Only settings.py and app.py read the environment
      Given the credsim source tree
      When I scan for environment reads outside "settings.py, app.py"
      Then there are no violations

    Scenario: The scan catches an os.getenv call
      Given a source tree with the file "domain/stray.py" containing:
        """
        import os

        KEY = os.getenv("ANTHROPIC_API_KEY")
        """
      When I scan for environment reads outside "settings.py, app.py"
      Then there is a violation in "domain/stray.py"

  Rule: Every Protocol has an in-memory fake

    Scenario Outline: Each Protocol has a fake in credsim/tests/fakes.py
      Given the credsim source tree
      Then "<protocol>" is a Protocol in ports.py and "<fake>" is a class in credsim/tests/fakes.py

      Examples:
        | protocol           | fake                    |
        | NewsSource         | ListNewsSource          |
        | LabeledNewsSource  | ListNewsSource          |
        | PortfolioRepository| InMemoryPortfolio       |
        | AssessmentStore    | InMemoryAssessmentStore |
        | LlmClient          | FakeLlmClient           |
