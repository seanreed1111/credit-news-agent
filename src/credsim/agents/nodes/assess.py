"""Node ``assess``: one model call that rates every candidate with a reason (docs/intent.md section 6).

The model answers by calling the forced ``record_assessment`` tool. Anything but a valid answer fails the
item: a text-only reply, a direction outside positive/negative/neutral, or an error from the client. Ids
the model made up are dropped with a warning; a candidate it skipped becomes neutral, "not assessed".
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import structlog

from credsim.agents.prompts import build_request
from credsim.agents.state import AnalystDeps, AnalystState, AssessmentDraft
from credsim.contracts import LlmResponse
from credsim.domain.linking import Candidate
from credsim.domain.models import ObligorImpact

NOT_ASSESSED = "not assessed"


class AssessmentError(RuntimeError):
    """The model's reply cannot be used as an assessment."""


def make_assess(deps: AnalystDeps):
    def assess(state: AnalystState) -> dict[str, Any]:
        companies = {c.id: c for c in deps.portfolio.counterparties()}
        facilities = {
            c.obligor_id: deps.portfolio.facilities(c.obligor_id)
            for c in state.candidates
        }
        request = build_request(
            state.news, state.candidates, companies, facilities, deps.params, deps.model
        )
        response = deps.llm.complete(request)
        draft = _parse(
            response, expected_tool=request.tool.name if request.tool else ""
        )
        return {"impacts": _reconcile(draft, state.candidates)}

    return assess


def _parse(response: LlmResponse, *, expected_tool: str) -> AssessmentDraft:
    for block in response.tool_uses:
        if block.name == expected_tool:
            return AssessmentDraft.model_validate(block.input)
    raise AssessmentError(
        f"the model did not call {expected_tool} (stop_reason={response.stop_reason}, "
        f"{len(response.tool_uses)} tool call(s), {len(response.text)} characters of text)"
    )


def _reconcile(
    draft: AssessmentDraft, candidates: Sequence[Candidate]
) -> list[ObligorImpact]:
    """One impact per candidate, in candidate order."""
    log = structlog.get_logger()
    wanted = {c.obligor_id for c in candidates}
    answered: dict[str, ObligorImpact] = {}
    for entry in draft.impacts:
        if entry.obligor_id not in wanted:
            log.warning(
                "assessment_id_dropped",
                obligor_id=entry.obligor_id,
                why="not a candidate for this item",
            )
        elif entry.obligor_id in answered:
            log.warning(
                "assessment_id_dropped",
                obligor_id=entry.obligor_id,
                why="answered twice, first answer kept",
            )
        else:
            answered[entry.obligor_id] = ObligorImpact(
                obligor_id=entry.obligor_id,
                direction=entry.direction,
                reason=entry.reason.strip(),
            )
    impacts: list[ObligorImpact] = []
    for candidate in candidates:
        impact = answered.get(candidate.obligor_id)
        if impact is None:
            log.warning("candidate_not_assessed", obligor_id=candidate.obligor_id)
            impact = ObligorImpact(
                obligor_id=candidate.obligor_id,
                direction="neutral",
                reason=NOT_ASSESSED,
            )
        impacts.append(impact)
    return impacts
