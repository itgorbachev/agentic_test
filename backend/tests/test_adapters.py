import json
import subprocess
import sys
from pathlib import Path

import pytest

from sdlc.domain.models import AgentRequest
from sdlc.infrastructure.git_repo import GitCli, GitError, ensure_git_repo
from sdlc.infrastructure.opencode import (
    OpenCodeAgent,
    build_opencode_command,
    parse_opencode_jsonl,
)
from sdlc.infrastructure.openspec_cli import OpenSpecCli
from sdlc.infrastructure.workspace import FileSystemWorkspace, WorkspaceError

ROOT = Path(__file__).resolve().parents[2]


def git(args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def init_bare_remote(tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True, text=True)
    return remote


def clone_remote(remote, dest):
    subprocess.run(["git", "clone", str(remote), str(dest)], check=True, capture_output=True, text=True)
    git(["config", "user.name", "Test"], dest)
    git(["config", "user.email", "test@example.com"], dest)


def test_build_opencode_command_model_flag():
    base = build_opencode_command("opencode", "do it")
    assert base == ["opencode", "run", "--standalone", "--format", "json", "--auto", "do it"]
    with_model = build_opencode_command("opencode", "do it", model="opencode-go/test-model")
    assert with_model == [
        "opencode",
        "run",
        "--standalone",
        "--format",
        "json",
        "--auto",
        "--model",
        "opencode-go/test-model",
        "do it",
    ]


def test_ensure_git_repo_clones_missing_target_and_keeps_existing(tmp_path):
    remote = init_bare_remote(tmp_path)
    dest = tmp_path / "target"
    ensure_git_repo(str(remote), dest)
    assert (dest / ".git").exists()
    (dest / "README.md").write_text("hello\n", encoding="utf-8")
    # existing checkout must not be re-cloned or overwritten
    ensure_git_repo(str(remote), dest)
    assert (dest / "README.md").read_text(encoding="utf-8") == "hello\n"
    non_empty = tmp_path / "not-a-repo"
    non_empty.mkdir()
    (non_empty / "file.txt").write_text("x", encoding="utf-8")
    with pytest.raises(GitError):
        ensure_git_repo(str(remote), non_empty)


async def test_git_publish_first_second_push_and_cache_exclusion(tmp_path):
    remote = init_bare_remote(tmp_path)
    workspace = tmp_path / "workspace"
    clone_remote(remote, workspace)
    cli = GitCli(workspace, branch="main")

    (workspace / "README.md").write_text("# ai-sdlc\n", encoding="utf-8")
    (workspace / "pkg" / "__pycache__").mkdir(parents=True)
    (workspace / "pkg" / "__pycache__" / "x.pyc").write_bytes(b"pyc")
    (workspace / ".pytest_cache").mkdir()
    (workspace / ".pytest_cache" / "state").write_text("x", encoding="utf-8")
    (workspace / "runs").mkdir()
    (workspace / "runs" / "trace.jsonl").write_text("{}\n", encoding="utf-8")

    first = await cli.publish("demo-change", "sdlc: demo change")
    assert first["branch"] == "main"
    assert len(first["commit"]) == 40
    assert first["remote"] == str(remote)

    files = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "HEAD"], cwd=workspace, text=True).splitlines()
    assert "README.md" in files
    assert not any("__pycache__" in f or ".pytest_cache" in f or f.startswith("runs/") for f in files)
    remote_head = subprocess.check_output(["git", "rev-parse", "refs/heads/main"], cwd=remote, text=True).strip()
    assert remote_head == first["commit"]

    (workspace / "README.md").write_text("# ai-sdlc updated\n", encoding="utf-8")
    second = await cli.publish("second-change", "sdlc: second")
    assert second["commit"] != first["commit"]
    assert second["branch"] == "main"
    remote_head2 = subprocess.check_output(["git", "rev-parse", "refs/heads/main"], cwd=remote, text=True).strip()
    assert remote_head2 == second["commit"]

    with pytest.raises(GitError, match="nothing to publish"):
        await cli.publish("third-change", "sdlc: nothing")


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
