from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.errors import GraphInterrupt
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from .config import ConfigError, NodeConfig, PipelineConfig, validate_pipeline
from .handlers import SkillLibrary, StepContext, StepRegistry, ToolBinding


def merge_dicts(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    return {**(left or {}), **(right or {})}


class PipelineState(TypedDict, total=False):
    data: Annotated[dict[str, Any], merge_dicts]
    outcomes: Annotated[dict[str, Any], merge_dicts]


def build_graph(
    config: PipelineConfig,
    registry: StepRegistry,
    tool_instances: dict[str, Any],
    skills: SkillLibrary,
    observer: Any,
    checkpointer: Any = None,
    workspace_root: str | None = None,
) -> CompiledStateGraph:
    validate_pipeline(config, registry, tool_instances)

    workflow = StateGraph(PipelineState)

    for node in config.nodes:
        workflow.add_node(
            node.id,
            _make_node_fn(config, registry, tool_instances, skills, observer, node, workspace_root),
        )

    workflow.add_edge(START, config.entry)

    direct_incoming: dict[str, list[str]] = {}
    for edge in config.edges:
        if edge.when is None and edge.to is not None:
            direct_incoming.setdefault(edge.to, [])
            if edge.from_ not in direct_incoming[edge.to]:
                direct_incoming[edge.to].append(edge.from_)

    for target, sources in direct_incoming.items():
        if len(sources) > 1:
            workflow.add_edge(sources, target)
        else:
            workflow.add_edge(sources[0], target)

    conditional: dict[str, list[Any]] = {}
    for edge in config.edges:
        if edge.when is not None:
            conditional.setdefault(edge.from_, []).append(edge)

    for source, edges in conditional.items():
        mapping: dict[str, str] = {}
        for edge in edges:
            if edge.when in mapping:
                raise ConfigError(f"duplicate conditional edge from {source} for outcome {edge.when!r}")
            mapping[edge.when] = edge.to if edge.to is not None else END
        end_key = "__end__"
        while end_key in mapping:
            end_key = f"_{end_key}"
        mapping_with_end = {**mapping, end_key: END}
        workflow.add_conditional_edges(source, _make_router(source, mapping, end_key), mapping_with_end)

    sources_with_outgoing = {edge.from_ for edge in config.edges}
    for node in config.nodes:
        if node.id not in sources_with_outgoing:
            workflow.add_edge(node.id, END)

    return workflow.compile(checkpointer=checkpointer if checkpointer is not None else MemorySaver())


def _make_router(source: str, mapping: dict[str, str], end_key: str = "__end__"):
    def route(state: PipelineState) -> str:
        outcome = (state.get("outcomes") or {}).get(source)
        return outcome if outcome in mapping else end_key

    return route


def _make_node_fn(
    config: PipelineConfig,
    registry: StepRegistry,
    tool_instances: dict[str, Any],
    skills: SkillLibrary,
    observer: Any,
    node: NodeConfig,
    workspace_root: str | None = None,
):
    bindings = {
        alias: ToolBinding(alias=alias, kind=config.tools[alias].kind, instance=tool_instances[alias])
        for alias in node.tools
    }

    async def execute(state: PipelineState) -> dict[str, Any]:
        data = state.get("data") or {}
        run_id = data.get("run_id")
        if not run_id:
            raise RuntimeError("pipeline state has no data.run_id")
        observer.node_begin(run_id, node)

        def emit(kind: str, text: str, extra: dict[str, Any] | None = None) -> None:
            observer.emit(run_id, kind, text, node_id=node.id, **(extra or {}))

        ctx = StepContext(
            node=node,
            data=dict(data),
            outcomes=dict(state.get("outcomes") or {}),
            runtime=config.runtime,
            tools=bindings,
            skills=skills,
            emit=emit,
            workspace_root=workspace_root or "",
        )
        try:
            result = await registry.get(node.handler)(ctx)
        except GraphInterrupt:
            raise
        except Exception as exc:
            observer.node_fail(run_id, node, str(exc))
            raise
        observer.node_complete(run_id, node, result.outcome)
        return {"data": result.data, "outcomes": {node.id: result.outcome}}

    return execute
