import json
import os
import subprocess
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import MemorySaver

from sdlc.application.config import load_pipeline_config
from sdlc.application.graph import build_graph
from sdlc.application.handlers import SkillLibrary, default_registry
from sdlc.application.run_manager import RunManager
from sdlc.application.service import RunService
from sdlc.domain.models import AgentResult, ShellResult
from sdlc.infrastructure.git_repo import GitCli
from sdlc.infrastructure.shell import LocalShell
from sdlc.infrastructure.trace import JsonlTraceSink
from sdlc.infrastructure.workspace import FileSystemWorkspace

ROOT = Path(__file__).resolve().parents[2]


class FakeAgent:
    def __init__(self, workspace: Path):
        self.workspace = workspace
        self.requests = []

    async def run(self, request):
        self.requests.append(request)
        if request.kind == "grill":
            return AgentResult(
                json.dumps(
                    {
                        "questions": [
                            {"title": "Объём", "body": "Что именно должно измениться?", "recommended": "Минимальный файл"},
                            {"title": "Проверка", "body": "Как проверим результат?", "recommended": "Команда теста"},
                        ]
                    },
                    ensure_ascii=False,
                )
            )
        if request.kind == "prd":
            updated = "уточнить цель" in request.prompt
            markdown = "# PRD\n\n## Цель\n" + ("Уточнено по комментарию." if updated else "Добавить приветствие.")
            return AgentResult(
                json.dumps(
                    {
                        "title": "Приветствие" + (" (уточнено)" if updated else ""),
                        "slug": "sdlc-demo",
                        "markdown": markdown,
                    },
                    ensure_ascii=False,
                )
            )
        if request.kind == "propose":
            name = request.metadata["change_name"]
            base = self.workspace / "openspec" / "changes" / name
            (base / "specs" / "sdlc-demo").mkdir(parents=True, exist_ok=True)
            (base / "proposal.md").write_text(
                "# Proposal\n\n## Why\nNeed greeting.\n\n## What Changes\n- Add greeting.\n\n"
                "## Capabilities\n### New Capabilities\n- `sdlc-demo`: greeting behavior\n\n"
                "### Modified Capabilities\n\n## Impact\n- app\n",
                encoding="utf-8",
            )
            (base / "specs" / "sdlc-demo" / "spec.md").write_text(
                "# sdlc-demo\n\n## ADDED Requirements\n\n### Requirement: Greeting\n"
                "The system SHALL greet the user.\n\n#### Scenario: Basic greeting\n"
                "- **WHEN** the user runs the app\n- **THEN** the system outputs hello\n",
                encoding="utf-8",
            )
            (base / "design.md").write_text("# Design\n\n## Context\nSimple implementation.\n", encoding="utf-8")
            (base / "tasks.md").write_text("# Tasks\n\n- [ ] 1.1 Add greeting\n", encoding="utf-8")
            return AgentResult("Created OpenSpec change artifacts")
        if request.kind == "build":
            name = request.metadata["change_name"]
            tasks = self.workspace / "openspec" / "changes" / name / "tasks.md"
            if tasks.exists():
                tasks.write_text(tasks.read_text(encoding="utf-8").replace("- [ ]", "- [x]"), encoding="utf-8")
            if "TEST FAILED" in request.prompt:
                (self.workspace / "implemented.txt").write_text("greeting\n", encoding="utf-8")
            return AgentResult("Implemented tasks")
        if request.kind == "summary":
            return AgentResult("# Summary\n\n- Реализовано приветствие в `implemented.txt`\n- Задачи OpenSpec отмечены\n")
        raise AssertionError(f"unexpected agent kind: {request.kind}")


class FlakyShell:
    def __init__(self, fail_first: int = 1):
        self.real = LocalShell()
        self.fail_first = fail_first
        self.test_calls = 0
        self.commands = []

    async def run(self, command, cwd, timeout=None):
        self.commands.append(command)
        if command == "test -f implemented.txt":
            self.test_calls += 1
            if self.test_calls <= self.fail_first:
                return ShellResult(command, 1, "", "missing implemented.txt")
        return await self.real.run(command, cwd, timeout=timeout)


def init_git_workspace(tmp_path: Path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(workspace_dir)], check=True)
    subprocess.run(["git", "-C", str(workspace_dir), "remote", "add", "origin", str(remote)], check=True)
    subprocess.run(["git", "-C", str(workspace_dir), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(workspace_dir), "config", "user.email", "test@example.com"], check=True)
    return workspace_dir, remote


def git_remote(remote: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", f"--git-dir={remote}", *args], capture_output=True, text=True)


def build_service(tmp_path: Path, monkeypatch, fail_first: int = 1):
    bin_dir = ROOT / "node_modules" / ".bin"
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ.get('PATH', '')}")
    config = load_pipeline_config(
        ROOT / "config" / "pipeline.yaml",
        env={"SDLC_TEST_COMMAND": "test -f implemented.txt"},
    )
    workspace_dir, remote = init_git_workspace(tmp_path)
    workspace = FileSystemWorkspace(workspace_dir)
    agent = FakeAgent(workspace_dir)
    shell = FlakyShell(fail_first=fail_first)
    trace_dir = tmp_path / "traces"
    manager = RunManager(config, trace_sink=JsonlTraceSink(trace_dir))
    tools = {
        "agent": agent,
        "shell": shell,
        "openspec": __import__("sdlc.infrastructure.openspec_cli", fromlist=["OpenSpecCli"]).OpenSpecCli(workspace_dir),
        "workspace": workspace,
        "git": GitCli(workspace_dir, branch="main"),
    }
    graph = build_graph(
        config,
        default_registry(),
        tools,
        SkillLibrary(ROOT / "skills"),
        manager,
        checkpointer=MemorySaver(),
        workspace_root=str(workspace_dir),
    )
    service = RunService(config, graph, manager)
    return service, workspace, agent, shell, trace_dir, remote


async def submit(service, run_id, payload):
    await service.submit_input(run_id, payload)
    return await service.wait_for_idle(run_id)


async def start_and_wait(service):
    snap = await service.start_run()
    run_id = snap["id"]
    return await service.wait_for_idle(run_id)


async def test_full_e2e_pipeline_with_rework_and_openspec_archive(tmp_path, monkeypatch):
    service, workspace, agent, shell, trace_dir, remote = build_service(tmp_path, monkeypatch, fail_first=1)

    snap = await start_and_wait(service)
    run_id = snap["id"]
    assert snap["status"] == "waiting"
    assert snap["waiting"]["nodeId"] == "intake"
    assert snap["waiting"]["type"] == "intent"
    assert snap["waiting"]["input"]["required"] is True

    snap = await submit(service, run_id, {"action": "submit", "text": "Добавить приветствие в файл"})
    assert snap["status"] == "waiting"
    assert snap["waiting"]["nodeId"] == "gate-grill"
    assert snap["waiting"]["type"] == "grill"
    assert len(snap["waiting"]["questions"]) == 2
    assert "Grill" in snap["waiting"]["title"] or "вопрос" in snap["waiting"]["title"].lower()

    snap = await submit(service, run_id, {"action": "done", "text": "Простое приветствие, проверить файлом"})
    assert snap["status"] == "waiting"
    assert snap["waiting"]["nodeId"] == "gate-prd"
    assert snap["waiting"]["type"] == "approval"
    assert any(doc["label"] == "PRD" and "PRD" in doc["text"] for doc in snap["waiting"]["documents"])
    assert workspace.exists("docs/prd/sdlc-demo.md")

    snap = await submit(service, run_id, {"action": "approve", "text": ""})
    assert snap["status"] == "waiting"
    assert snap["waiting"]["nodeId"] == "gate-change"
    labels = {doc["label"] for doc in snap["waiting"]["documents"]}
    assert {"PROPOSAL", "DELTA SPECS", "DESIGN", "TASKS"} <= labels
    assert workspace.exists("openspec/changes/sdlc-demo/proposal.md")

    snap = await submit(service, run_id, {"action": "approve", "text": ""})
    assert snap["status"] == "waiting", (
        snap.get("error"),
        snap["events"][-12:],
    )
    assert snap["waiting"]["nodeId"] == "gate-release"
    popup = snap["waiting"]
    assert popup["title"] == "Подтверждаете sync и archive?"
    assert "sync и archive" in popup["description"]
    assert any(doc["label"] == "SUMMARY" and "Реализовано приветствие" in doc["text"] for doc in popup["documents"])
    assert workspace.exists("summaries/sdlc-demo.md")
    assert shell.test_calls == 2
    build_requests = [r for r in agent.requests if r.kind == "build"]
    assert len(build_requests) == 2
    assert "TEST FAILED" in build_requests[1].prompt
    assert snap["nodes"]["review"]["visits"] == 2
    assert snap["nodes"]["test"]["visits"] == 2
    assert snap["iteration"] >= 1

    snap = await submit(service, run_id, {"action": "approve", "text": ""})
    assert snap["status"] == "done"
    assert snap["nodes"]["archive"]["status"] == "done"
    assert snap["nodes"]["publish"]["status"] == "done"
    assert snap["waiting"] is None

    publish_event = next(e for e in snap["events"] if e["kind"] == "publish")
    assert "Опубликовано в GitHub: main @" in publish_event["text"]
    remote_head = git_remote(remote, "rev-parse", "refs/heads/main")
    assert remote_head.returncode == 0
    commit_message = git_remote(remote, "log", "-1", "--pretty=%s", "main").stdout.strip()
    assert commit_message == "sdlc: sdlc-demo"
    committed_files = set(git_remote(remote, "ls-tree", "-r", "--name-only", "main").stdout.splitlines())
    assert "summaries/sdlc-demo.md" in committed_files
    assert "docs/prd/sdlc-demo.md" in committed_files
    assert "openspec/specs/sdlc-demo/spec.md" in committed_files
    assert any(f.startswith("openspec/changes/archive/") and f.endswith("proposal.md") for f in committed_files)

    specs = workspace.read_text("openspec/specs/sdlc-demo/spec.md")
    assert "Requirement: Greeting" in specs
    archived = list((workspace.root / "openspec" / "changes" / "archive").glob("*-sdlc-demo"))
    assert len(archived) == 1
    assert not (workspace.root / "openspec" / "changes" / "sdlc-demo").exists()
    summary = workspace.read_text("summaries/sdlc-demo.md")
    assert "Summary" in summary

    events = snap["events"]
    kinds = {e["kind"] for e in events}
    assert {"start", "complete", "hitl", "decision", "summary", "archive", "done"} <= kinds
    assert any(e.get("nodeId") == "build" for e in events)
    archive_event = next(e for e in events if e["kind"] == "archive")
    assert "синхронизирован и заархивирован" in archive_event["text"]

    agent_kinds = [r.kind for r in agent.requests]
    assert {"grill", "prd", "propose", "build", "summary"} <= set(agent_kinds)
    grill_req = next(r for r in agent.requests if r.kind == "grill")
    assert "<!-- skill: grill-me -->" in grill_req.prompt
    assert "<!-- skill: grilling -->" in grill_req.prompt
    propose_req = next(r for r in agent.requests if r.kind == "propose")
    assert "<!-- skill: openspec-propose -->" in propose_req.prompt
    trace_file = trace_dir / f"{run_id}.jsonl"
    assert trace_file.exists()
    lines = [json.loads(line) for line in trace_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) >= len(events)
    assert all("seq" in e and "t" in e and "kind" in e and "text" in e for e in lines)
    assert any(e.get("nodeId") == "archive" for e in lines)


async def test_prd_and_changes_rework_then_final_reject(tmp_path, monkeypatch):
    service, workspace, agent, shell, _, remote = build_service(tmp_path, monkeypatch, fail_first=0)

    snap = await start_and_wait(service)
    run_id = snap["id"]
    snap = await submit(service, run_id, {"action": "submit", "text": "Сделать приветствие"})
    snap = await submit(service, run_id, {"action": "done", "text": "Ответы"})
    assert snap["waiting"]["nodeId"] == "gate-prd"
    old_prd = snap["waiting"]["documents"][0]["text"]

    snap = await submit(service, run_id, {"action": "rework", "text": "уточнить цель"})
    assert snap["waiting"]["nodeId"] == "gate-prd"
    new_prd = snap["waiting"]["documents"][0]["text"]
    assert "Уточнено" in new_prd and new_prd != old_prd
    prd_reqs = [r for r in agent.requests if r.kind == "prd"]
    assert len(prd_reqs) == 2
    assert "уточнить цель" in prd_reqs[1].prompt

    snap = await submit(service, run_id, {"action": "approve", "text": ""})
    assert snap["waiting"]["nodeId"] == "gate-change"

    snap = await submit(service, run_id, {"action": "rework", "text": "добавь сценарий"})
    assert snap["waiting"]["nodeId"] == "gate-change"
    propose_reqs = [r for r in agent.requests if r.kind == "propose"]
    assert len(propose_reqs) == 2
    assert "добавь сценарий" in propose_reqs[1].prompt

    snap = await submit(service, run_id, {"action": "approve", "text": ""})
    assert snap["status"] == "waiting"
    assert snap["waiting"]["nodeId"] == "gate-release"

    snap = await submit(service, run_id, {"action": "reject", "text": "не выпускаем"})
    assert snap["status"] == "rejected"
    assert snap["nodes"]["gate-release"]["decision"] == "reject"
    assert snap["nodes"]["publish"]["status"] == "idle"
    assert git_remote(remote, "show-ref").returncode != 0
    assert not (workspace.root / "openspec" / "changes" / "archive").exists() or not list(
        (workspace.root / "openspec" / "changes" / "archive").glob("*-sdlc-demo")
    )
    assert any(e["kind"] == "reject" for e in snap["events"])
