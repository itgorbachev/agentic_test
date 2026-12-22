from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path
from typing import Any

from sdlc.domain.models import AgentRequest, AgentResult


class AgentError(RuntimeError):
    pass


def build_opencode_command(binary: str, prompt: str, model: str | None = None) -> list[str]:
    cmd = [binary, "run", "--standalone", "--format", "json", "--auto"]
    if model:
        cmd.extend(["--model", model])
    cmd.append(prompt)
    return cmd


class OpenCodeAgent:
    def __init__(self, binary: str | None = None, timeout: float = 600.0, model: str | None = None):
        self.binary = binary or self._find_binary()
        self.timeout = timeout
        self.model = model or os.environ.get("SDLC_AGENT_MODEL") or None

    def _find_binary(self) -> str:
        env_bin = os.environ.get("OPENCODE_BIN")
        if env_bin:
            return env_bin
        found = shutil.which("opencode")
        if found:
            return found
        for candidate in ("/usr/local/bin/opencode", str(Path.home() / ".opencode" / "bin" / "opencode")):
            if Path(candidate).exists():
                return candidate
        raise AgentError("opencode CLI not found; set OPENCODE_BIN")

    async def run(self, request: AgentRequest) -> AgentResult:
        limit = request.timeout_s or self.timeout
        cmd = build_opencode_command(self.binary, request.prompt, self.model)
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=request.cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=limit)
        except asyncio.TimeoutError as exc:
            proc.kill()
            await proc.wait()
            raise AgentError(f"opencode timed out after {limit}s") from exc
        stdout = stdout_b.decode("utf-8", errors="replace")
        stderr = stderr_b.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            raise AgentError(f"opencode failed (exit {proc.returncode}): {stderr.strip() or stdout[-1000:]}")
        events, text = parse_opencode_jsonl(stdout)
        if not text:
            text = stdout.strip()
        if not text:
            raise AgentError("opencode returned no assistant text")
        return AgentResult(text=text, raw=events)


def parse_opencode_jsonl(stdout: str) -> tuple[list[dict[str, Any]], str]:
    events: list[dict[str, Any]] = []
    texts: list[str] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        events.append(event)
        if event.get("type") == "text":
            part = event.get("part")
            text = part.get("text") if isinstance(part, dict) else event.get("text")
            if isinstance(text, str) and text.strip():
                texts.append(text)
    return events, (texts[-1].strip() if texts else "")
