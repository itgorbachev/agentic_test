from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

from sdlc.domain.models import AgentRequest

from .config import NodeConfig, RuntimeConfig


class StepError(RuntimeError):
    pass


@dataclass
class StepResult:
    data: dict[str, Any] = field(default_factory=dict)
    outcome: str = "pass"


@dataclass
class ToolBinding:
    alias: str
    kind: str
    instance: Any


StepHandler = Callable[["StepContext"], Awaitable[StepResult]]


class StepRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, StepHandler] = {}

    def register(self, name: str, handler: StepHandler) -> None:
        self._handlers[name] = handler

    def has(self, name: str) -> bool:
        return name in self._handlers

    def get(self, name: str) -> StepHandler:
        try:
            return self._handlers[name]
        except KeyError as exc:
            raise StepError(f"unknown step handler: {name}") from exc


class SkillLibrary:
    def __init__(self, root: str | Path | None = None):
        if root is None:
            root = os.environ.get("SDLC_SKILLS_DIR")
        if root is None:
            root = Path(__file__).resolve().parents[3] / "skills"
        self.root = Path(root)
        self._cache: dict[str, str] = {}

    def load(self, name: str) -> str:
        if name not in self._cache:
            path = self.root / name / "SKILL.md"
            if not path.is_file():
                raise StepError(f"skill not found: {name} ({path})")
            self._cache[name] = path.read_text(encoding="utf-8")
        return self._cache[name]


@dataclass
class StepContext:
    node: NodeConfig
    data: dict[str, Any]
    outcomes: dict[str, str]
    runtime: RuntimeConfig
    tools: dict[str, ToolBinding]
    skills: SkillLibrary
    emit: Callable[[str, str, dict[str, Any] | None], None]
    workspace_root: str = ""

    def tool(self, alias: str) -> Any:
        try:
            return self.tools[alias].instance
        except KeyError as exc:
            raise StepError(f"node {self.node.id!r} has no tool {alias!r}") from exc

    def try_by_kind(self, kind: str) -> Any | None:
        for binding in self.tools.values():
            if binding.kind == kind:
                return binding.instance
        return None

    def by_kind(self, kind: str) -> Any:
        found = self.try_by_kind(kind)
        if found is None:
            raise StepError(f"node {self.node.id!r} has no tool of kind {kind!r}")
        return found


_PLACEHOLDER = re.compile(r"{{\s*([A-Za-z0-9_.]+)\s*}}")


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, indent=2)
    return str(value)


def _resolve(env: dict[str, Any], path: str) -> Any:
    current: Any = env
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return ""
    return current


def _render_text(template: str, env: dict[str, Any]) -> str:
    return _PLACEHOLDER.sub(lambda m: _stringify(_resolve(env, m.group(1))), template)


def _render_obj(value: Any, env: dict[str, Any]) -> Any:
    if isinstance(value, str):
        return _render_text(value, env)
    if isinstance(value, list):
        return [_render_obj(item, env) for item in value]
    if isinstance(value, dict):
        return {k: _render_obj(v, env) for k, v in value.items()}
    return value


def _format_history(history: Any) -> str:
    if not history:
        return "(пока нет)"
    if not isinstance(history, list):
        return _stringify(history)
    parts: list[str] = []
    for item in history:
        if not isinstance(item, dict):
            parts.append(_stringify(item))
            continue
        round_no = item.get("round", "?")
        parts.append(f"Раунд {round_no}:")
        for q in item.get("questions", []):
            if isinstance(q, dict):
                parts.append(f"  Q: {q.get('title', '')} — {q.get('body', '')}")
            else:
                parts.append(f"  Q: {q}")
        parts.append(f"  A: {item.get('answers', '')}")
    return "\n".join(parts)


def _env(ctx: StepContext, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    env: dict[str, Any] = dict(ctx.data)
    env.update(ctx.runtime.model_dump())
    env["grill_history"] = _format_history(ctx.data.get("grill_history"))
    env["outcomes"] = ctx.outcomes
    if extra:
        env.update(extra)
    return env


def _prompt(ctx: StepContext, key: str = "prompt", extra: dict[str, Any] | None = None) -> str:
    template = ctx.node.params.get(key, "")
    if not template:
        raise StepError(f"node {ctx.node.id!r} has no {key!r} prompt")
    rendered = _render_text(str(template), _env(ctx, extra))
    skills = ctx.node.params.get("skills") or []
    if skills:
        parts = []
        for name in skills:
            parts.append(f"<!-- skill: {name} -->\n{ctx.skills.load(name)}")
        rendered = "\n\n".join(parts) + "\n\n---\n\n" + rendered
    return rendered


def _workspace_root(ctx: StepContext) -> str:
    if ctx.workspace_root:
        return ctx.workspace_root
    workspace = ctx.try_by_kind("workspace")
    root = getattr(workspace, "root", None)
    return str(root) if root is not None else os.getcwd()


async def _ask_agent(ctx: StepContext, kind: str, prompt: str, metadata: dict[str, Any] | None = None) -> str:
    agent = ctx.by_kind("agent")
    request = AgentRequest(
        kind=kind,
        prompt=prompt,
        cwd=_workspace_root(ctx),
        metadata=metadata or {},
        timeout_s=ctx.runtime.agent_timeout,
    )
    result = await agent.run(request)
    text = (result.text or "").strip()
    if not text:
        raise StepError(f"agent returned empty response for {kind}")
    return text


def _extract_json(text: str) -> Any:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError:
            pass
    raise StepError(f"agent returned invalid JSON: {cleaned[:240]}")


def _strip_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _slugify(value: str, fallback_seed: str) -> str:
    slug = value.strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    if not slug or len(slug) > 64:
        digest = hashlib.sha1(fallback_seed.encode("utf-8")).hexdigest()[:8]
        slug = f"change-{digest}"
    return slug


def _popup_from_params(
    ctx: StepContext, extra_env: dict[str, Any] | None = None, documents: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    params = _render_obj(ctx.node.params.get("popup") or {}, _env(ctx, extra_env))
    popup = dict(params)
    popup["nodeId"] = ctx.node.id
    popup.setdefault("type", "approval")
    if documents is not None:
        popup["documents"] = documents
    return popup


def _build_documents(ctx: StepContext, raw_docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    workspace = ctx.try_by_kind("workspace")
    docs: list[dict[str, Any]] = []
    for item in raw_docs or []:
        label = str(item.get("label") or "")
        path = str(item.get("path") or "")
        if "text" in item:
            docs.append({"label": label or path, "path": path, "text": str(item.get("text") or "")})
            continue
        if not workspace or not path:
            continue
        if any(ch in path for ch in "*?["):
            paths = workspace.glob(path)
        elif workspace.exists(path):
            paths = [path]
        else:
            paths = []
        for found in paths:
            docs.append({"label": label or found, "path": found, "text": workspace.read_text(found)})
    return docs


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise StepError(message)


async def human_intent(ctx: StepContext) -> StepResult:
    from langgraph.types import interrupt

    popup = _popup_from_params(ctx)
    value = interrupt(popup)
    if isinstance(value, str):
        value = {"text": value}
    text = str((value or {}).get("text") or "").strip()
    _require(bool(text), "intent text is required")
    ctx.emit("intent", f"Получен intent: {text[:100]}")
    return StepResult(data={"intent": text}, outcome="submit")


async def grill_questions(ctx: StepContext) -> StepResult:
    prompt = _prompt(ctx)
    text = await _ask_agent(ctx, "grill", prompt)
    data = _extract_json(text)
    questions = data.get("questions") if isinstance(data, dict) else data
    _require(isinstance(questions, list) and len(questions) > 0, "grill agent returned no questions")
    normalized: list[dict[str, str]] = []
    for q in questions:
        if isinstance(q, str):
            normalized.append({"title": "Вопрос", "body": q, "recommended": ""})
        elif isinstance(q, dict):
            normalized.append(
                {
                    "title": str(q.get("title") or "Вопрос"),
                    "body": str(q.get("body") or q.get("question") or ""),
                    "recommended": str(q.get("recommended") or ""),
                }
            )
    _require(bool(normalized), "grill agent returned no valid questions")
    ctx.emit("grill", f"Grill-me: сгенерировано вопросов — {len(normalized)}")
    return StepResult(data={"current_questions": normalized}, outcome="pass")


async def human_grill(ctx: StepContext) -> StepResult:
    from langgraph.types import interrupt

    popup = _popup_from_params(ctx)
    popup["questions"] = list(ctx.data.get("current_questions") or [])
    value = interrupt(popup)
    if isinstance(value, str):
        value = {"action": value, "text": ""}
    value = value or {}
    action = str(value.get("action") or "")
    allowed = {a.get("id") for a in popup.get("actions", []) if isinstance(a, dict)}
    _require(action in allowed, f"unknown grill action: {action!r}")
    answers = str(value.get("text") or "").strip()
    round_no = int(ctx.data.get("grill_round") or 0) + 1
    history = list(ctx.data.get("grill_history") or [])
    history.append(
        {
            "round": round_no,
            "questions": list(ctx.data.get("current_questions") or []),
            "answers": answers,
            "action": action,
        }
    )
    max_rounds = max(1, int(ctx.runtime.max_grill_rounds))
    outcome = "done" if action == "done" or round_no >= max_rounds else "more"
    ctx.emit("grill", f"Grill-me: раунд {round_no} — {'доопрос завершён' if outcome == 'done' else 'продолжаем'}")
    return StepResult(
        data={
            "grill_round": round_no,
            "grill_history": history,
            "current_questions": [],
            "grill_done": outcome == "done",
        },
        outcome=outcome,
    )


async def generate_prd(ctx: StepContext) -> StepResult:
    prompt = _prompt(ctx)
    text = await _ask_agent(ctx, "prd", prompt)
    data = _extract_json(text)
    _require(isinstance(data, dict), "PRD agent must return a JSON object")
    markdown = str(data.get("markdown") or "").strip()
    _require(bool(markdown), "PRD markdown is empty")
    title = str(data.get("title") or "PRD").strip()
    slug = _slugify(str(data.get("slug") or title), ctx.data.get("intent", title))
    workspace = ctx.by_kind("workspace")
    path = f"docs/prd/{slug}.md"
    workspace.write_text(path, markdown.rstrip() + "\n")
    ctx.emit("prd", f"PRD сохранён: {path}")
    return StepResult(
        data={
            "prd": markdown,
            "prd_title": title,
            "prd_path": path,
            "prd_feedback": "",
            "change_slug": slug,
            "change_description": title,
        },
        outcome="pass",
    )


async def approval_gate(ctx: StepContext) -> StepResult:
    from langgraph.types import interrupt

    raw_popup = dict(ctx.node.params.get("popup") or {})
    popup = _popup_from_params(ctx)
    raw_docs = raw_popup.get("documents") or []
    # Render documents separately so dynamic document lists resolve from current data.
    rendered_docs = _render_obj(raw_docs, _env(ctx))
    popup["documents"] = _build_documents(ctx, rendered_docs)
    value = interrupt(popup)
    if isinstance(value, str):
        value = {"action": value}
    value = value or {}
    action = str(value.get("action") or "")
    allowed = {a.get("id") for a in popup.get("actions", []) if isinstance(a, dict)}
    _require(action in allowed, f"unknown gate action: {action!r}")
    comment = str(value.get("text") or value.get("comment") or "").strip()
    updates: dict[str, Any] = {}
    feedback_key = ctx.node.params.get("feedback_key")
    if action == "rework" and feedback_key:
        updates[str(feedback_key)] = comment
    if action == "reject" and ctx.node.params.get("reject_sets_rejected"):
        updates["rejected"] = True
    decisions = dict(ctx.data.get("decisions") or {})
    decisions[ctx.node.id] = action
    updates["decisions"] = decisions
    action_label = next(
        (a.get("label", action) for a in popup.get("actions", []) if isinstance(a, dict) and a.get("id") == action),
        action,
    )
    ctx.emit("decision", f"{popup.get('title', ctx.node.id)}: {action_label}")
    return StepResult(data=updates, outcome=action)


async def openspec_propose(ctx: StepContext) -> StepResult:
    workspace = ctx.try_by_kind("workspace")
    openspec = ctx.by_kind("openspec")
    change_name = str(ctx.data.get("change_slug") or "").strip()
    _require(bool(change_name), "change_name is missing; generate PRD first")
    description = str(ctx.data.get("change_description") or ctx.data.get("prd_title") or change_name)
    await openspec.ensure_initialized()
    await openspec.ensure_change(change_name, description)
    prompt = _prompt(ctx, extra={"change_name": change_name})
    await _ask_agent(ctx, "propose", prompt, {"change_name": change_name})
    status = await openspec.status(change_name)
    validation = await openspec.validate_change(change_name)
    artifacts = status.get("artifacts") or []
    artifacts_done = all(str(a.get("status")) in ("done", "skipped") for a in artifacts) if artifacts else False
    if not artifacts_done or not _validation_valid(validation):
        raise StepError(f"OpenSpec change {change_name!r} is incomplete or invalid: {validation}")
    if workspace is None:
        raise StepError("workspace tool is required for propose")
    ctx.emit("openspec", f"OpenSpec change готов: {change_name}")
    return StepResult(
        data={
            "change_name": change_name,
            "change_description": description,
            "change_path": status.get("changeRoot") or f"openspec/changes/{change_name}",
            "change_feedback": "",
        },
        outcome="pass",
    )


def _validation_valid(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        return False
    return all(bool(item.get("valid")) for item in items if isinstance(item, dict))


async def openspec_build(ctx: StepContext) -> StepResult:
    change_name = str(ctx.data.get("change_name") or "").strip()
    _require(bool(change_name), "change_name is missing for build")
    prompt = _prompt(ctx, extra={"change_name": change_name})
    await _ask_agent(ctx, "build", prompt, {"change_name": change_name})
    attempts = int(ctx.data.get("build_attempts") or 0) + 1
    ctx.emit("build", f"Сборка по OpenSpec change {change_name} завершена (попытка {attempts})")
    return StepResult(data={"build_attempts": attempts}, outcome="pass")


async def checks(ctx: StepContext) -> StepResult:
    shell = ctx.by_kind("shell")
    env = _env(ctx)
    commands: list[str] = []
    if ctx.node.params.get("checks"):
        commands = [str(c) for c in ctx.node.params["checks"]]
    elif ctx.node.params.get("command"):
        commands = [str(ctx.node.params["command"])]
    _require(bool(commands), f"node {ctx.node.id!r} has no check commands")
    outputs: list[str] = []
    failed = False
    cwd = _workspace_root(ctx)
    for raw_cmd in commands:
        command = _render_text(raw_cmd, env).strip()
        result = await shell.run(command, cwd=cwd, timeout=ctx.runtime.agent_timeout)
        code = int(getattr(result, "exit_code", 1))
        stdout = str(getattr(result, "stdout", "") or "")
        stderr = str(getattr(result, "stderr", "") or "")
        outputs.append(f"$ {command}\n{stdout}{stderr}\nexit={code}".rstrip())
        if code != 0:
            failed = True
            break
    combined = "\n\n".join(outputs)
    output_key = str(ctx.node.params.get("output_key") or f"{ctx.node.id}_output")
    title = (ctx.node.ui or {}).get("title", ctx.node.id)
    status_text = "провал" if failed else "pass"
    ctx.emit("check", f"{title}: {status_text}")
    return StepResult(data={output_key: combined}, outcome="fail" if failed else "pass")


async def summary(ctx: StepContext) -> StepResult:
    review_ok = ctx.outcomes.get("review") == "pass"
    test_ok = ctx.outcomes.get("test") == "pass"
    if not (review_ok and test_ok):
        parts: list[str] = []
        if not review_ok:
            parts.append(f"REVIEW FAILED:\n{ctx.data.get('review_output', '')}")
        if not test_ok:
            parts.append(f"TEST FAILED:\n{ctx.data.get('test_output', '')}")
        failure = "\n\n".join(parts).strip() or "проверки не пройдены"
        ctx.emit("rework", "Проверки не пройдены: возврат на сборку")
        return StepResult(data={"last_failure": failure}, outcome="fail")

    change_name = str(ctx.data.get("change_name") or "change").strip()
    prompt = _prompt(ctx, extra={"change_name": change_name})
    text = await _ask_agent(ctx, "summary", prompt, {"change_name": change_name})
    markdown = _strip_fence(text)
    _require(bool(markdown), "summary agent returned empty summary")
    workspace = ctx.by_kind("workspace")
    path = f"summaries/{change_name}.md"
    workspace.write_text(path, markdown.rstrip() + "\n")
    ctx.emit("summary", f"Summary сохранён: {path}")
    return StepResult(
        data={"summary_path": path, "summary_text": markdown, "last_failure": ""},
        outcome="pass",
    )


async def git_publish(ctx: StepContext) -> StepResult:
    git = ctx.by_kind("git")
    change_name = str(ctx.data.get("change_name") or "").strip()
    _require(bool(change_name), "change_name is missing for publish")
    message_template = str(ctx.node.params.get("message") or "sdlc: {{change_name}}")
    message = _render_text(message_template, _env(ctx, {"change_name": change_name})).strip()
    result = await git.publish(change_name, message)
    branch = str(result.get("branch") or "")
    commit = str(result.get("commit") or "")
    ctx.emit("publish", f"Опубликовано в GitHub: {branch} @ {commit[:12]}")
    return StepResult(
        data={
            "git_commit": commit,
            "git_branch": branch,
            "git_remote": result.get("remote", ""),
            "git_message": result.get("message", message),
        },
        outcome="pass",
    )


async def openspec_archive(ctx: StepContext) -> StepResult:
    openspec = ctx.by_kind("openspec")
    change_name = str(ctx.data.get("change_name") or "").strip()
    _require(bool(change_name), "change_name is missing for archive")
    validation = await openspec.validate_change(change_name)
    if not _validation_valid(validation):
        raise StepError(f"OpenSpec change {change_name!r} is invalid before archive")
    result = await openspec.archive(change_name)
    specs_validation = await openspec.validate_specs()
    if not _validation_valid(specs_validation):
        raise StepError("OpenSpec main specs validation failed after archive")
    archived_as = ""
    if isinstance(result, dict):
        archived_as = str((result.get("archive") or {}).get("archivedAs") or "")
    ctx.emit("archive", f"OpenSpec change {change_name} синхронизирован и заархивирован" + (f": {archived_as}" if archived_as else ""))
    return StepResult(
        data={"archive_result": result, "archived_as": archived_as, "synced": True},
        outcome="pass",
    )


def default_registry() -> StepRegistry:
    registry = StepRegistry()
    registry.register("human_intent", human_intent)
    registry.register("grill_questions", grill_questions)
    registry.register("human_grill", human_grill)
    registry.register("generate_prd", generate_prd)
    registry.register("approval_gate", approval_gate)
    registry.register("openspec_propose", openspec_propose)
    registry.register("openspec_build", openspec_build)
    registry.register("checks", checks)
    registry.register("summary", summary)
    registry.register("openspec_archive", openspec_archive)
    registry.register("git_publish", git_publish)
    return registry
