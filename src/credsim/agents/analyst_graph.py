"""The analyst graph: ``find_exposed -> assess -> aggregate`` (docs/intent.md section 3.2 and 6).

Three nodes, typed state, one conditional edge (no candidates skips the model). No ``Send``, ``ToolNode``,
checkpointer or interrupt in v0. This package is the only place that imports LangGraph; callers get the
compiled graph through ``adapters/analysts/langgraph_analyst.py`` and see only ``CreditAnalyst``.
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from credsim.agents.nodes.aggregate import make_aggregate
from credsim.agents.nodes.assess import make_assess
from credsim.agents.nodes.find_exposed import (
    make_find_exposed,
    route_after_find_exposed,
)
from credsim.agents.state import AnalystDeps, AnalystState


def build_analyst_graph(deps: AnalystDeps) -> CompiledStateGraph[Any, Any, Any, Any]:
    graph = StateGraph(AnalystState)
    graph.add_node("find_exposed", make_find_exposed(deps))
    graph.add_node("assess", make_assess(deps))
    graph.add_node("aggregate", make_aggregate(deps))
    graph.add_edge(START, "find_exposed")
    graph.add_conditional_edges(
        "find_exposed",
        route_after_find_exposed,
        {"assess": "assess", "aggregate": "aggregate"},
    )
    graph.add_edge("assess", "aggregate")
    graph.add_edge("aggregate", END)
    return graph.compile()
