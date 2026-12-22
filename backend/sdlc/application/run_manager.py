from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .config import NodeConfig, PipelineConfig

OUTCOME_TEXT = {
    "pass": "завершено",
    "done": "завершено",
    "submit": "принято",
    "approve": "согласовано",
    "rework": "на доработку",
    "reject": "отклонено",
    "fail": "проверка не пройдена",
    "more": "ещё вопросы",
}


class RunNotFound(KeyError):
    pass


class InvalidRunState(RuntimeError):
    pass


@dataclass
class NodeState:
    status: str = "idle"
    visits: int = 0
    decision: str | None = None


@dataclass
class EdgeState:
    status: str = "idle"


@dataclass
class RunRecord:
    id: str
    started_at: float
    status: str = "running"
    cycle: int = 1
    iteration: int = 0
    finished_at: float | None = None
    waiting: dict[str, Any] | None = None
    waiting_since: float | None = None
    total_wait_ms: float = 0.0
    nodes: dict[str, NodeState] = field(default_factory=dict)
    edges: dict[str, EdgeState] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    seq: int = 0
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


class RunManager:
    """In-memory run state + trace events; used as the LangGraph node observer."""

    def __init__(self, config: PipelineConfig, trace_sink: Any = None, clock=time.monotonic):
        self.config = config
        self.trace_sink = trace_sink
        self.clock = clock
        self.runs: dict[str, RunRecord] = {}

    def create_run(self, run_id: str) -> RunRecord:
        now = self.clock()
        record = RunRecord(
            id=run_id,
            started_at=now,
            nodes={n.id: NodeState() for n in self.config.nodes},
            edges={e.id: EdgeState() for e in self.config.edges},
        )
        self.runs[run_id] = record
        self.emit(run_id, "cycle", "Конвейер запущен")
        return record

    def get(self, run_id: str) -> RunRecord:
        try:
            return self.runs[run_id]
        except KeyError as exc:
            raise RunNotFound(run_id) from exc

    def _label(self, node: NodeConfig) -> str:
        if node.ui:
            return f"{node.ui.get('code', '')} {node.ui.get('title', node.id)}".strip()
        return node.id

    def emit(self, run_id: str, kind: str, text: str, node_id: str | None = None, **extra: Any) -> dict[str, Any]:
        record = self.get(run_id)
        record.seq += 1
        event: dict[str, Any] = {
            "seq": record.seq,
            "t": int(max(0.0, (self.clock() - record.started_at) * 1000)),
            "kind": kind,
            "text": text,
            "runId": run_id,
        }
        if node_id is not None:
            event["nodeId"] = node_id
        event.update(extra)
        record.events.append(event)
        if self.trace_sink is not None:
            self.trace_sink.write(run_id, event)
        return event

    def _descendants(self, node_id: str) -> set[str]:
        """Nodes reachable forward through non-rework edges (for reset on rework)."""
        seen: set[str] = set()
        queue = [node_id]
        while queue:
            current = queue.pop(0)
            for edge in self.config.edges:
                if edge.from_ != current or edge.to is None:
                    continue
                if edge.kind in ("rework", "abort", "feedback"):
                    continue
                if edge.to not in seen and edge.to != node_id:
                    seen.add(edge.to)
                    queue.append(edge.to)
        return seen

    def _reset_descendants(self, record: RunRecord, node_id: str) -> None:
        descendants = self._descendants(node_id)
        for nid in descendants:
            ns = record.nodes[nid]
            ns.status = "idle"
            ns.decision = None
        for edge in self.config.edges:
            state = record.edges[edge.id]
            if edge.to == node_id:
                continue  # keep the edge that triggered this rework active
            if edge.from_ == node_id or edge.to == node_id:
                if edge.from_ in descendants or edge.to in descendants:
                    state.status = "idle"
            elif edge.from_ in descendants or edge.to in descendants:
                state.status = "idle"

    def node_begin(self, run_id: str, node: NodeConfig) -> bool:
        record = self.get(run_id)
        ns = record.nodes[node.id]
        if ns.status == "waiting":
            ns.status = "active"
            return True
        if ns.visits > 0:
            record.iteration += 1
            self._reset_descendants(record, node.id)
        ns.status = "active"
        ns.visits += 1
        ns.decision = None
        self.emit(run_id, "start", f"{self._label(node)}: выполняется", node_id=node.id)
        return False

    def node_complete(self, run_id: str, node: NodeConfig, outcome: str) -> None:
        record = self.get(run_id)
        ns = record.nodes[node.id]
        ns.status = "done"
        ns.decision = outcome
        for edge in self.config.edges:
            if edge.to == node.id and record.edges[edge.id].status == "active":
                record.edges[edge.id].status = "done"
            if edge.from_ != node.id:
                continue
            matches = edge.when is None or edge.when == outcome
            if matches and edge.to is not None:
                record.edges[edge.id].status = "active"
            elif edge.when is not None and edge.when != outcome:
                if record.edges[edge.id].status != "done":
                    record.edges[edge.id].status = "idle"
        self.emit(
            run_id,
            "complete",
            f"{self._label(node)}: {OUTCOME_TEXT.get(outcome, outcome)}",
            node_id=node.id,
            outcome=outcome,
        )

    def node_wait(self, run_id: str, node: NodeConfig, popup: dict[str, Any]) -> None:
        record = self.get(run_id)
        ns = record.nodes[node.id]
        ns.status = "waiting"
        record.status = "waiting"
        record.waiting = popup
        record.waiting_since = self.clock()
        self.emit(
            run_id,
            "hitl",
            f"{self._label(node)}: ожидание человека — {popup.get('title', 'решение')}",
            node_id=node.id,
        )

    def node_fail(self, run_id: str, node: NodeConfig, error: str) -> None:
        record = self.get(run_id)
        record.nodes[node.id].status = "aborted"
        self.emit(run_id, "error", f"{self._label(node)}: ошибка — {error}", node_id=node.id)

    def begin_resume(self, run_id: str) -> None:
        record = self.get(run_id)
        if record.status != "waiting":
            raise InvalidRunState(f"run {run_id} is not waiting for input")
        if record.waiting_since is not None:
            record.total_wait_ms += max(0.0, (self.clock() - record.waiting_since) * 1000.0)
            record.waiting_since = None
        record.waiting = None
        record.status = "running"

    def finish_run(self, run_id: str, data: dict[str, Any]) -> None:
        record = self.get(run_id)
        record.data = dict(data)
        record.finished_at = self.clock()
        if record.waiting_since is not None:
            record.total_wait_ms += max(0.0, (record.finished_at - record.waiting_since) * 1000.0)
            record.waiting_since = None
        record.waiting = None
        rejected = bool(data.get("rejected"))
        record.status = "rejected" if rejected else "done"
        if rejected:
            self.emit(run_id, "reject", "Выпуск отклонён человеком. Конвейер остановлен.")
        else:
            self.emit(run_id, "done", "Конвейер завершён: change синхронизирован и заархивирован")

    def fail_run(self, run_id: str, error: BaseException | str) -> None:
        record = self.get(run_id)
        record.error = str(error)
        record.finished_at = self.clock()
        if record.waiting_since is not None:
            record.total_wait_ms += max(0.0, (record.finished_at - record.waiting_since) * 1000.0)
            record.waiting_since = None
        record.waiting = None
        record.status = "failed"
        self.emit(run_id, "error", f"Конвейер остановлен с ошибкой: {record.error}")

    def snapshot(self, run_id: str) -> dict[str, Any]:
        record = self.get(run_id)
        now = record.finished_at if record.finished_at is not None else self.clock()
        elapsed_ms = max(0.0, (now - record.started_at) * 1000.0)
        wait_ms = record.total_wait_ms
        if record.waiting_since is not None:
            wait_ms += max(0.0, (self.clock() - record.waiting_since) * 1000.0)
        return {
            "id": record.id,
            "status": record.status,
            "cycle": record.cycle,
            "iteration": record.iteration,
            "elapsedMs": elapsed_ms,
            "waitElapsedMs": wait_ms,
            "waiting": record.waiting,
            "nodes": {
                nid: {"status": ns.status, "visits": ns.visits, "decision": ns.decision}
                for nid, ns in record.nodes.items()
            },
            "edges": {eid: {"status": es.status} for eid, es in record.edges.items()},
            "events": [dict(e) for e in record.events],
            "error": record.error,
        }
