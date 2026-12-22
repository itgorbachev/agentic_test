from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

from sdlc.infrastructure.git_repo import GitCli, ensure_git_repo
from sdlc.infrastructure.opencode import OpenCodeAgent
from sdlc.infrastructure.openspec_cli import OpenSpecCli
from sdlc.infrastructure.shell import LocalShell
from sdlc.infrastructure.trace import JsonlTraceSink
from sdlc.infrastructure.workspace import FileSystemWorkspace

from .config import PipelineConfig, load_pipeline_config
from .graph import build_graph
from .handlers import SkillLibrary, default_registry
from .run_manager import RunManager
from .service import RunService


def project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def build_tools(config: PipelineConfig, workspace: FileSystemWorkspace) -> dict[str, Any]:
    tools: dict[str, Any] = {}
    for alias, definition in config.tools.items():
        if definition.kind == "agent":
            if definition.provider not in ("opencode", ""):
                raise ValueError(f"unsupported agent provider: {definition.provider}")
            tools[alias] = OpenCodeAgent(model=config.runtime.agent_model or None)
        elif definition.kind == "shell":
            tools[alias] = LocalShell()
        elif definition.kind == "openspec":
            tools[alias] = OpenSpecCli(workspace.root)
        elif definition.kind == "workspace":
            tools[alias] = workspace
        elif definition.kind == "git":
            tools[alias] = GitCli(workspace.root, branch=config.runtime.git_branch)
        else:
            raise ValueError(f"unsupported tool kind for {alias!r}: {definition.kind}")
    return tools


def create_service(
    config_path: str | Path | None = None,
    workspace: str | Path | None = None,
    trace_dir: str | Path | None = None,
    tool_overrides: dict[str, Any] | None = None,
    checkpointer: Any = None,
) -> RunService:
    root = project_root()
    cfg_path = Path(config_path or os.environ.get("SDLC_PIPELINE_CONFIG") or root / "config" / "pipeline.yaml")
    workspace_path = Path(workspace or os.environ.get("SDLC_WORKSPACE") or os.getcwd())
    config = load_pipeline_config(cfg_path)
    if config.runtime.github_repo and not (workspace_path / ".git").exists():
        ensure_git_repo(config.runtime.github_repo, workspace_path)

    workspace_tool = FileSystemWorkspace(workspace_path)
    tools = build_tools(config, workspace_tool)
    if tool_overrides:
        tools.update(tool_overrides)

    registry = default_registry()
    skills = SkillLibrary(os.environ.get("SDLC_SKILLS_DIR") or root / "skills")
    trace_path = Path(trace_dir or os.environ.get("SDLC_TRACE_DIR") or workspace_path / "runs")
    sink = JsonlTraceSink(trace_path)
    manager = RunManager(config, trace_sink=sink)
    graph = build_graph(
        config,
        registry,
        tools,
        skills,
        manager,
        checkpointer=checkpointer or MemorySaver(),
        workspace_root=str(workspace_tool.root),
    )
    return RunService(config, graph, manager)
