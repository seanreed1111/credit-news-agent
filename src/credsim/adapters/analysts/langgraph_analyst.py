"""``CreditAnalyst`` over the LangGraph analyst graph (docs/intent.md section 6).

Calls ``agents.analyst_graph.build_analyst_graph`` and keeps the compiled graph behind ``CreditAnalyst``;
it does not import LangGraph itself. It takes an ``LlmClient`` and never builds one (CLAUDE.md rule 7).
"""

from __future__ import annotations

from credsim.agents.analyst_graph import build_analyst_graph
from credsim.agents.state import ANALYST_NAME, AnalystDeps, AnalystState
from credsim.contracts import DEFAULT_MODEL
from credsim.domain.exposure import RiskParams
from credsim.domain.models import Assessment, NewsItem
from credsim.ports import LlmClient, PortfolioRepository


class LangGraphAnalyst:
    """Implements ``CreditAnalyst``. One model call per item that has candidate borrowers."""

    name = ANALYST_NAME

    def __init__(
        self,
        portfolio: PortfolioRepository,
        llm: LlmClient,
        params: RiskParams,
        *,
        model: str = DEFAULT_MODEL,
    ) -> None:
        self._graph = build_analyst_graph(
            AnalystDeps(portfolio=portfolio, llm=llm, params=params, model=model)
        )

    def assess(self, item: NewsItem) -> Assessment:
        result = self._graph.invoke(AnalystState(news=item))
        assessment = result["assessment"]
        if not isinstance(assessment, Assessment):
            raise TypeError(f"the graph returned no assessment for {item.item_id}")
        return assessment
