from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path
from typing import Any


class OpenSpecError(RuntimeError):
    pass


def _extract_json(stdout: str) -> Any:
    text = stdout.strip()
    if not text:
        raise OpenSpecError("openspec returned empty output")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass
    raise OpenSpecError(f"openspec returned invalid JSON: {text[:240]}")


def validation_valid(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        return False
    return all(bool(item.get("valid")) for item in items if isinstance(item, dict))


class OpenSpecCli:
    def __init__(self, root: str | Path, binary: str | None = None, timeout: float = 180.0):
        self.root = Path(root).resolve()
        self.binary = binary or self._find_binary()
        self.timeout = timeout

    def _find_binary(self) -> str:
        env_bin = os.environ.get("OPENSPEC_BIN")
        if env_bin:
            return env_bin
        found = shutil.which("openspec")
        if found:
            return found
        project_root = Path(__file__).resolve().parents[3]
        local_bin = project_root / "node_modules" / ".bin" / "openspec"
        if local_bin.exists():
            return str(local_bin)
        raise OpenSpecError("openspec CLI not found; install @fission-ai/openspec or set OPENSPEC_BIN")

    async def _run(self, args: list[str], timeout: float | None = None) -> str:
        binary = self.binary
        if str(binary).endswith(".js"):
            cmd = ["node", str(binary), *args]
        else:
            cmd = [binary, *args]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(self.root),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "OPENSPEC_TELEMETRY": "0"},
        )
        limit = timeout if timeout is not None else self.timeout
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=limit)
        except asyncio.TimeoutError as exc:
            proc.kill()
            await proc.wait()
            raise OpenSpecError(f"openspec {' '.join(args)} timed out after {limit}s") from exc
        stdout = stdout_b.decode("utf-8", errors="replace")
        stderr = stderr_b.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            raise OpenSpecError(
                f"openspec {' '.join(args)} failed (exit {proc.returncode}): {stderr.strip() or stdout.strip()}"
            )
        return stdout

    async def _run_json(self, args: list[str]) -> dict[str, Any]:
        payload = _extract_json(await self._run([*args, "--json"]))
        if not isinstance(payload, dict):
            raise OpenSpecError(f"openspec {' '.join(args)} returned non-object JSON")
        return payload

    async def ensure_initialized(self) -> None:
        if (self.root / "openspec" / "config.yaml").is_file():
            return
        await self._run(["init", "--tools", "none", "--no-animation", "."])

    async def list_changes(self) -> dict[str, Any]:
        return await self._run_json(["list"])

    async def new_change(self, name: str, description: str = "") -> dict[str, Any]:
        await self.ensure_initialized()
        args = ["new", "change", name]
        if description:
            args += ["--description", description]
        return await self._run_json(args)

    async def ensure_change(self, name: str, description: str = "") -> dict[str, Any]:
        changes = (await self.list_changes()).get("changes") or []
        if any(isinstance(c, dict) and c.get("name") == name for c in changes):
            return {"change": {"id": name, "existing": True}}
        return await self.new_change(name, description)

    async def status(self, change: str) -> dict[str, Any]:
        return await self._run_json(["status", "--change", change])

    async def instructions(self, artifact: str, change: str) -> dict[str, Any]:
        return await self._run_json(["instructions", artifact, "--change", change])

    async def validate_change(self, change: str) -> dict[str, Any]:
        return await self._run_json(["validate", change])

    async def validate_specs(self) -> dict[str, Any]:
        return await self._run_json(["validate", "--specs"])

    async def archive(self, change: str) -> dict[str, Any]:
        return await self._run_json(["archive", change, "--yes"])
