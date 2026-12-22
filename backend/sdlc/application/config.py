from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ConfigError(ValueError):
    pass


class ToolDef(BaseModel):
    kind: str
    provider: str = ""


class NodeConfig(BaseModel):
    id: str
    handler: str
    tools: list[str] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)
    ui: dict[str, Any] | None = None


class EdgeConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    from_: str = Field(alias="from")
    to: str | None = None
    when: str | None = None
    kind: str = "flow"
    label: str | None = None
    action: str | None = None
    key: str | None = None
    route: dict[str, Any] | None = None


class RuntimeConfig(BaseModel):
    max_grill_rounds: int = 3
    test_command: str = "npm test"
    agent_timeout: float = 600
    github_repo: str = ""
    git_branch: str = "main"
    agent_model: str = ""


class LayoutConfig(BaseModel):
    width: int = 1640
    height: int = 900
    center_y: int = 452
    margin_x: int = 108
    col_gap: int = 168
    row_gap: int = 168


class MetaConfig(BaseModel):
    name: str = "SDLC//GRAPH"
    tagline: str = ""


class PipelineConfig(BaseModel):
    entry: str
    meta: MetaConfig
    layout: LayoutConfig
    runtime: RuntimeConfig
    tools: dict[str, ToolDef]
    nodes: list[NodeConfig]
    edges: list[EdgeConfig]

    def get_node(self, node_id: str) -> NodeConfig:
        for node in self.nodes:
            if node.id == node_id:
                return node
        raise ConfigError(f"unknown node: {node_id}")

    def outgoing(self, node_id: str) -> list[EdgeConfig]:
        return [e for e in self.edges if e.from_ == node_id]

    def tool_kind(self, alias: str) -> str:
        try:
            return self.tools[alias].kind
        except KeyError as exc:
            raise ConfigError(f"node references unknown tool: {alias}") from exc


def _apply_env(config: PipelineConfig, env: dict[str, str]) -> PipelineConfig:
    if "SDLC_TEST_COMMAND" in env and env["SDLC_TEST_COMMAND"].strip():
        config.runtime.test_command = env["SDLC_TEST_COMMAND"].strip()
    if "SDLC_MAX_GRILL_ROUNDS" in env:
        try:
            config.runtime.max_grill_rounds = int(env["SDLC_MAX_GRILL_ROUNDS"])
        except ValueError as exc:
            raise ConfigError("SDLC_MAX_GRILL_ROUNDS must be an integer") from exc
    for env_key, field in (
        ("SDLC_GITHUB_REPO", "github_repo"),
        ("SDLC_GIT_BRANCH", "git_branch"),
        ("SDLC_AGENT_MODEL", "agent_model"),
    ):
        if env_key in env and env[env_key].strip():
            setattr(config.runtime, field, env[env_key].strip())
    return config


def parse_pipeline_config(data: dict[str, Any], env: dict[str, str] | None = None) -> PipelineConfig:
    try:
        config = PipelineConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"invalid pipeline config: {exc}") from exc

    node_ids = [n.id for n in config.nodes]
    if len(node_ids) != len(set(node_ids)):
        raise ConfigError("duplicate node id in pipeline config")
    edge_ids = [e.id for e in config.edges]
    if len(edge_ids) != len(set(edge_ids)):
        raise ConfigError("duplicate edge id in pipeline config")
    if config.entry not in set(node_ids):
        raise ConfigError(f"entry node not found: {config.entry}")

    return _apply_env(config, env if env is not None else os.environ)


def load_pipeline_config(path: str | Path, env: dict[str, str] | None = None) -> PipelineConfig:
    raw = Path(path).read_text(encoding="utf-8")
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in pipeline config: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError("pipeline config must be a mapping")
    return parse_pipeline_config(data, env=env)


def validate_pipeline(
    config: PipelineConfig,
    registry: Any,
    tool_instances: dict[str, Any] | None = None,
) -> None:
    node_ids = {n.id for n in config.nodes}
    if config.entry not in node_ids:
        raise ConfigError(f"entry node not found: {config.entry}")
    for node in config.nodes:
        if not registry.has(node.handler):
            raise ConfigError(f"node {node.id!r} references unknown handler: {node.handler}")
        for alias in node.tools:
            if alias not in config.tools:
                raise ConfigError(f"node {node.id!r} references unknown tool: {alias}")
            if tool_instances is not None and alias not in tool_instances:
                raise ConfigError(f"node {node.id!r} tool {alias!r} has no runtime instance")
    for edge in config.edges:
        if edge.from_ not in node_ids:
            raise ConfigError(f"edge {edge.id!r} has unknown source: {edge.from_}")
        if edge.to is not None and edge.to not in node_ids:
            raise ConfigError(f"edge {edge.id!r} has unknown target: {edge.to}")
        if edge.when is None and edge.to is None:
            raise ConfigError(f"edge {edge.id!r} has no target but is not conditional")


def public_pipeline(config: PipelineConfig) -> dict[str, Any]:
    return {
        "meta": config.meta.model_dump(),
        "layout": {
            "width": config.layout.width,
            "height": config.layout.height,
            "centerY": config.layout.center_y,
            "marginX": config.layout.margin_x,
            "colGap": config.layout.col_gap,
            "rowGap": config.layout.row_gap,
        },
        "entry": config.entry,
        "nodes": [
            {"id": n.id, **(n.ui or {})}
            for n in config.nodes
            if n.ui
        ],
        "edges": [
            {
                "id": e.id,
                "from": e.from_,
                "to": e.to,
                "kind": e.kind,
                "when": e.when,
                "label": e.label,
                "action": e.action,
                "key": e.key,
                "route": e.route,
            }
            for e in config.edges
        ],
    }
