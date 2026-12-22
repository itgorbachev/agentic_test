from __future__ import annotations

import asyncio
import contextlib
import uuid
from typing import Any

from langgraph.types import Command

from .config import PipelineConfig
from .run_manager import InvalidRunState, RunManager


class RunService:
    def __init__(self, config: PipelineConfig, graph: Any, manager: RunManager):
        self.config = config
        self.graph = graph
        self.manager = manager
        self.current_run_id: str | None = None
        self._tasks: dict[str, asyncio.Task[Any]] = {}

    def _launch(self, run_id: str, payload: Any) -> None:
        task = asyncio.create_task(self._drive(run_id, payload))
        self._tasks[run_id] = task

    async def _drive(self, run_id: str, payload: Any) -> None:
        try:
            result = await self.graph.ainvoke(
                payload,
                {"configurable": {"thread_id": run_id}, "recursion_limit": 200},
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - boundary: any graph error becomes run failure
            self.manager.fail_run(run_id, exc)
            return

        interrupts = result.get("__interrupt__") if isinstance(result, dict) else None
        if interrupts:
            raw = interrupts[-1]
            value = getattr(raw, "value", raw)
            if not isinstance(value, dict):
                value = {"type": "unknown", "title": "Требуется ввод", "description": str(value), "actions": []}
            popup = dict(value)
            node_id = popup.get("nodeId") or self._last_active_node(run_id)
            if not node_id:
                self.manager.fail_run(run_id, RuntimeError("interrupt without nodeId"))
                return
            self.manager.node_wait(run_id, self.config.get_node(node_id), popup)
            return

        data = result.get("data", {}) if isinstance(result, dict) else {}
        self.manager.finish_run(run_id, data)

    def _last_active_node(self, run_id: str) -> str | None:
        snap = self.manager.snapshot(run_id)
        active = [nid for nid, ns in snap["nodes"].items() if ns["status"] == "active"]
        return active[-1] if active else None

    async def start_run(self) -> dict[str, Any]:
        run_id = uuid.uuid4().hex[:12]
        self.manager.create_run(run_id)
        self.current_run_id = run_id
        self._launch(run_id, {"data": {"run_id": run_id}, "outcomes": {}})
        return self.manager.snapshot(run_id)

    async def submit_input(self, run_id: str, value: Any) -> dict[str, Any]:
        self.manager.begin_resume(run_id)
        self._launch(run_id, Command(resume=value))
        return self.manager.snapshot(run_id)

    async def wait_for_idle(self, run_id: str) -> dict[str, Any]:
        task = self._tasks.get(run_id)
        if task is not None:
            await asyncio.shield(task)
        return self.manager.snapshot(run_id)

    def snapshot(self, run_id: str) -> dict[str, Any]:
        return self.manager.snapshot(run_id)

    def current_snapshot(self) -> dict[str, Any] | None:
        if not self.current_run_id:
            return None
        if self.current_run_id not in self.manager.runs:
            return None
        return self.manager.snapshot(self.current_run_id)

    async def reset(self) -> None:
        run_id = self.current_run_id
        self.current_run_id = None
        if run_id and run_id in self._tasks:
            task = self._tasks[run_id]
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
