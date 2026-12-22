import json
import sys
from pathlib import Path

import pytest

from sdlc.infrastructure.opencode import OpenCodeAgent, parse_opencode_jsonl
from sdlc.infrastructure.openspec_cli import OpenSpecCli
from sdlc.infrastructure.workspace import FileSystemWorkspace, WorkspaceError

ROOT = Path(__file__).resolve().parents[2]


def test_workspace_roundtrip_and_path_safety(tmp_path):
    ws = FileSystemWorkspace(tmp_path)
    ws.write_text("a/b.txt", "hello")
    assert ws.read_text("a/b.txt") == "hello"
    assert ws.exists("a/b.txt")
    ws.write_text("c/doc1.md", "1")
    ws.write_text("c/sub/doc2.md", "2")
    assert ws.glob("c/**/*.md") == ["c/doc1.md", "c/sub/doc2.md"]
    with pytest.raises(WorkspaceError):
        ws.read_text("../escape.txt")


def test_parse_opencode_jsonl_returns_final_text():
    lines = [
        {"type": "step_start"},
        {"type": "text", "part": {"type": "text", "text": "intermediate"}},
        {"type": "text", "part": {"type": "text", "text": '{"ok": true}'}},
        {"type": "step_finish"},
    ]
    raw = "\n".join(json.dumps(line) for line in lines)
    events, text = parse_opencode_jsonl(raw)
    assert text == '{"ok": true}'
    assert len(events) == 4


@pytest.mark.skipif(not (ROOT / "node_modules" / ".bin" / "openspec").exists(), reason="local openspec CLI not installed")
async def test_openspec_cli_real_adapter(tmp_path):
    ws = FileSystemWorkspace(tmp_path)
    cli = OpenSpecCli(tmp_path, binary=str(ROOT / "node_modules" / ".bin" / "openspec"))
    await cli.ensure_initialized()
    assert (tmp_path / "openspec" / "config.yaml").exists()
    await cli.ensure_change("demo-change", "Demo change")
    status = await cli.status("demo-change")
    assert status["changeName"] == "demo-change"
    assert status["changeRoot"].endswith("demo-change")
    changes = await cli.list_changes()
    assert [c["name"] for c in changes["changes"]] == ["demo-change"]
    instructions = await cli.instructions("proposal", "demo-change")
    assert instructions["artifactId"] == "proposal"
    assert instructions["resolvedOutputPath"].endswith("proposal.md")


async def test_opencode_agent_missing_binary_or_run(monkeypatch, tmp_path):
    script = tmp_path / "fake-opencode"
    script.write_text(
        "#!/bin/sh\n"
        "cat <<'EOF'\n"
        '{"type":"step_start"}\n'
        '{"type":"text","part":{"type":"text","text":"done"}}\n'
        "EOF\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    agent = OpenCodeAgent(binary=str(script), timeout=5)
    from sdlc.domain.models import AgentRequest

    result = await agent.run(AgentRequest(kind="x", prompt="hi", cwd=str(tmp_path)))
    assert result.text == "done"
    assert len(result.raw) == 2
