from pathlib import Path

import pytest

from sdlc.application.config import (
    ConfigError,
    load_pipeline_config,
    parse_pipeline_config,
    public_pipeline,
    validate_pipeline,
)
from sdlc.application.handlers import StepRegistry, StepResult


def minimal_data():
    return {
        "entry": "a",
        "meta": {"name": "T", "tagline": "test"},
        "layout": {"width": 100, "height": 100, "center_y": 50, "margin_x": 10, "col_gap": 20, "row_gap": 20},
        "runtime": {"max_grill_rounds": 2, "test_command": "echo ok", "agent_timeout": 5},
        "tools": {"agent": {"kind": "agent", "provider": "fake"}},
        "nodes": [
            {"id": "a", "handler": "custom", "tools": ["agent"], "ui": {"kind": "stage", "code": "01", "title": "A", "en": "A", "owner": "X", "col": 0, "row": 0, "summary": "s", "input": "i", "output": "o"}},
            {"id": "b", "handler": "custom", "tools": [], "params": {"x": 1}},
        ],
        "edges": [{"id": "a-b", "from": "a", "to": "b", "kind": "flow"}],
    }


def test_parse_and_validate_config():
    config = parse_pipeline_config(minimal_data())
    registry = StepRegistry()
    registry.register("custom", lambda ctx: None)
    validate_pipeline(config, registry, {"agent": object()})
    assert config.entry == "a"
    assert config.get_node("a").ui["title"] == "A"
    assert config.runtime.test_command == "echo ok"


def test_env_override_test_command_and_github_live_settings():
    config = parse_pipeline_config(
        minimal_data(),
        env={
            "SDLC_TEST_COMMAND": "pytest -q",
            "SDLC_MAX_GRILL_ROUNDS": "5",
            "SDLC_GITHUB_REPO": "https://github.com/itgorbachev/ai-sdlc.git",
            "SDLC_GIT_BRANCH": "develop",
            "SDLC_AGENT_MODEL": "opencode-go/test-model",
        },
    )
    assert config.runtime.test_command == "pytest -q"
    assert config.runtime.max_grill_rounds == 5
    assert config.runtime.github_repo == "https://github.com/itgorbachev/ai-sdlc.git"
    assert config.runtime.git_branch == "develop"
    assert config.runtime.agent_model == "opencode-go/test-model"


def test_actual_config_targets_ai_sdlc_and_has_publish_node():
    root = Path(__file__).resolve().parents[2]
    config = load_pipeline_config(root / "config" / "pipeline.yaml")
    from sdlc.application.handlers import default_registry

    validate_pipeline(config, default_registry(), {k: object() for k in config.tools})
    assert config.runtime.github_repo == "https://github.com/itgorbachev/ai-sdlc.git"
    assert config.runtime.git_branch == "main"
    assert config.runtime.agent_model
    publish = config.get_node("publish")
    assert publish.handler == "git_publish"
    assert "git" in publish.tools
    assert any(e.from_ == "archive" and e.to == "publish" for e in config.edges)


def test_validate_rejects_unknown_handler_tool_and_edge_target():
    registry = StepRegistry()
    registry.register("custom", lambda ctx: None)

    data = minimal_data()
    data["nodes"][1]["handler"] = "missing"
    with pytest.raises(ConfigError, match="handler"):
        validate_pipeline(parse_pipeline_config(data), registry, {"agent": object()})

    data = minimal_data()
    data["nodes"][0]["tools"] = ["nope"]
    with pytest.raises(ConfigError, match="tool"):
        validate_pipeline(parse_pipeline_config(data), registry, {"agent": object()})

    data = minimal_data()
    data["edges"][0]["to"] = "ghost"
    with pytest.raises(ConfigError, match="edge"):
        validate_pipeline(parse_pipeline_config(data), registry, {"agent": object()})


def test_load_actual_pipeline_config():
    root = Path(__file__).resolve().parents[2]
    config = load_pipeline_config(root / "config" / "pipeline.yaml")
    from sdlc.application.handlers import default_registry

    validate_pipeline(config, default_registry(), {k: object() for k in config.tools})
    ids = [n.id for n in config.nodes]
    assert ids[0] == "intake"
    assert {"gate-prd", "gate-change", "gate-release", "summary", "archive"} <= set(ids)
    pub = public_pipeline(config)
    assert pub["meta"]["name"] == "SDLC//GRAPH"
    assert all(n["id"] for n in pub["nodes"])
    assert "layout" in pub
    # parallel join is configured as two unconditional incoming edges to summary
    incoming = [e for e in config.edges if e.to == "summary"]
    assert len(incoming) == 2


def test_duplicate_ids_rejected():
    data = minimal_data()
    data["nodes"].append(dict(data["nodes"][0]))
    with pytest.raises(ConfigError):
        parse_pipeline_config(data)
