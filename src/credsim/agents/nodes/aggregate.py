"""Node ``aggregate``: arithmetic. The overall label and the finished assessment (docs/intent.md section 6)."""

from __future__ import annotations

from typing import Any

from credsim.agents.state import ANALYST_NAME, AnalystDeps, AnalystState
from credsim.domain.aggregate import overall_from_facilities
from credsim.domain.models import Assessment


def make_aggregate(deps: AnalystDeps):
    def aggregate(state: AnalystState) -> dict[str, Any]:
        directions = {i.obligor_id: i.direction for i in state.impacts}
        overall = overall_from_facilities(
            directions,
            (
                f
                for obligor_id in directions
                for f in deps.portfolio.facilities(obligor_id)
            ),
            deps.params,
        )
        assessment = Assessment(
            item_id=state.news.item_id,
            analyst=ANALYST_NAME,
            impacts=state.impacts,
            overall=overall,
        )
        return {"assessment": assessment}

    return aggregate
