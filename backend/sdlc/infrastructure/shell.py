from __future__ import annotations

import asyncio

from sdlc.domain.models import ShellResult


class LocalShell:
    def __init__(self, timeout: float = 600.0):
        self.timeout = timeout

    async def run(self, command: str, cwd: str, timeout: float | None = None) -> ShellResult:
        limit = timeout if timeout is not None else self.timeout
        proc = await asyncio.create_subprocess_shell(
            command,
            cwd=cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=limit)
            code = proc.returncode if proc.returncode is not None else 1
            stdout = stdout_b.decode("utf-8", errors="replace")
            stderr = stderr_b.decode("utf-8", errors="replace")
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return ShellResult(command, -1, "", f"command timed out after {limit}s")
        return ShellResult(command, code, stdout, stderr)
