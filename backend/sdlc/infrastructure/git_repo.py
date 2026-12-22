from __future__ import annotations

import asyncio
import os
import subprocess
from pathlib import Path
from typing import Any


class GitError(RuntimeError):
    pass


def ensure_git_repo(repo_url: str, dest: str | Path) -> bool:
    """Clone repo_url into dest if dest is not already a git checkout."""
    target = Path(dest)
    if (target / ".git").exists():
        return False
    if target.exists() and any(target.iterdir()):
        raise GitError(f"target workspace exists and is not a git repository: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["git", "clone", repo_url, str(target)],
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise GitError(f"git clone {repo_url} failed: {detail}")
    return True


class GitCli:
    EXCLUDES = (
        ":(exclude)runs",
        ":(exclude).pytest_cache",
        ":(exclude)__pycache__",
        ":(exclude)**/__pycache__",
        ":(exclude)*.pyc",
        ":(exclude).venv",
        ":(exclude)node_modules",
    )

    def __init__(self, root: str | Path, branch: str = "main"):
        self.root = Path(root).resolve()
        self.branch = branch or "main"

    async def _run(self, args: list[str], check: bool = True) -> tuple[int, str, str]:
        proc = await asyncio.create_subprocess_exec(
            "git",
            *args,
            cwd=str(self.root),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
        out_b, err_b = await proc.communicate()
        out = out_b.decode("utf-8", errors="replace").strip()
        err = err_b.decode("utf-8", errors="replace").strip()
        code = proc.returncode if proc.returncode is not None else 1
        if check and code != 0:
            raise GitError(f"git {' '.join(args)} failed (exit {code}): {err or out}")
        return code, out, err

    async def _is_repo(self) -> bool:
        code, out, _ = await self._run(["rev-parse", "--is-inside-work-tree"], check=False)
        return code == 0 and out == "true"

    async def _has_head(self) -> bool:
        code, _, _ = await self._run(["rev-parse", "--verify", "HEAD"], check=False)
        return code == 0

    async def _target_branch(self) -> str:
        if await self._has_head():
            code, out, _ = await self._run(["symbolic-ref", "--short", "HEAD"], check=False)
            if code != 0 or not out:
                raise GitError("cannot publish from detached HEAD")
            return out
        code, _, err = await self._run(["check-ref-format", "--branch", self.branch], check=False)
        if code != 0:
            raise GitError(f"invalid git branch name {self.branch!r}: {err}")
        await self._run(["checkout", "-B", self.branch])
        return self.branch

    async def publish(self, change_name: str, message: str | None = None) -> dict[str, Any]:
        if not await self._is_repo():
            raise GitError(f"workspace is not a git repository: {self.root}")
        branch = await self._target_branch()
        await self._run(["add", "-A", "--", ".", *self.EXCLUDES])
        code, _, _ = await self._run(["diff", "--cached", "--quiet"], check=False)
        if code == 0:
            raise GitError("nothing to publish: no changes to commit")
        commit_message = message or f"sdlc: {change_name}"
        await self._run(["commit", "-m", commit_message])
        await self._run(["push", "-u", "origin", branch])
        _, commit, _ = await self._run(["rev-parse", "HEAD"])
        _, remote, _ = await self._run(["remote", "get-url", "origin"])
        return {"commit": commit, "branch": branch, "remote": remote, "message": commit_message}
