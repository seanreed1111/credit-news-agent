"""Node ``find_exposed``: deterministic. Which borrowers does the text touch? (docs/intent.md section 6)"""

from __future__ import annotations

from typing import Any

from credsim.agents.state import AnalystDeps, AnalystState
from credsim.domain.linking import find_candidates, linkable_text


def make_find_exposed(deps: AnalystDeps):
    def find_exposed(state: AnalystState) -> dict[str, Any]:
        candidates = find_candidates(
            linkable_text(state.news),
            deps.portfolio.counterparties(),
            deps.portfolio.countries(),
        )
        return {"candidates": candidates}

    return find_exposed


def route_after_find_exposed(state: AnalystState) -> str:
    """No candidates: skip the model and go straight to the overall label."""
    return "assess" if state.candidates else "aggregate"
