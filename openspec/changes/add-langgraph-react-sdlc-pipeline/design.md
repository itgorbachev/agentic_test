# Design

## Architecture

Clean architecture in `backend/sdlc`:

- `domain/`: run/step entities, popup/document types, ports (`AgentPort`, `OpenSpecPort`, `ShellPort`, `WorkspacePort`, `TraceSink`).
- `application/`: YAML config loader/validator, LangGraph graph builder, handler registry, run tracker/service, trace log.
- `infrastructure/`: OpenCode CLI agent, OpenSpec CLI adapter, subprocess shell, filesystem workspace, JSONL trace sink.
- `presentation/`: FastAPI HTTP API + static React build.

The frontend is React + Vite in `src/`, built to `dist/`; existing `styles.css` and graph geometry/visual structure are reused.

## Configuration and extension

`config/pipeline.yaml` declares:

- `entry`, `meta`, `layout`, `runtime`;
- `tools`: alias -> `{kind, provider}`; nodes reference aliases in `tools`;
- `nodes`: `id`, `handler`, `tools`, `params`, optional `ui` visual metadata;
- `edges`: `id`, `from`, `to`, `when`, `kind`, `label`, `route`.

Graph compilation rules:

- handlers resolved from `StepRegistry`; missing handler/tool/edge target fails validation;
- unconditional edges become direct LangGraph edges; multiple direct incoming edges to one node become a multi-source join (`add_edge([...], target)`);
- edges with `when` become conditional routes using `state["outcomes"][from]`, with absent/null target routing to `END`;
- handlers receive a `StepContext` exposing only tools listed on the node, resolved by tool kind; swapping a tool alias/implementation or registering a new handler + node requires no graph-builder changes;
- each node wrapper emits trace start/complete/error events and updates tracker status; `interrupt()` pauses for HITL popups and `Command(resume=...)` continues.

## State and run tracking

LangGraph state has `data` (immutable-by-key dict merged by reducer) and `outcomes` (node id -> outcome, merged). The compiled graph uses `MemorySaver` and `thread_id = run_id`.

A `RunService` owns runs, invokes graph start/resume in background asyncio tasks, observes interrupts, updates node/edge statuses/visits/decisions, tracks elapsed/wait timers, and exposes snapshots. A JSONL trace sink writes every event to `runs/<run_id>.jsonl`.

## Pipeline stages

`intake (human intent) -> grill (agent + grill-me) -> gate-grill (human answers) -> spec (PRD agent) -> gate-prd (H1) -> design (OpenSpec propose agent) -> gate-change (H2) -> build (OpenSpec apply agent) -> review ∥ test -> summary (join, agent summary file) -> gate-release (H3) -> archive (OpenSpec validate + archive)`.

Failure branches: review/test fail -> summary join returns fail -> build; PRD/change rework loops back to spec/design; rejects/aborts stop and mark rejected.

## Adapters

- `OpenCodeAgent`: `opencode run --standalone --format json --auto <prompt>` in workspace, parse JSONL text parts, return final assistant text, timeout handling.
- `OpenSpecCli`: invokes OpenSpec CLI (`new change`, `instructions`, `status`, `validate`, `archive --yes --json`) in workspace; auto-initializes OpenSpec root for design step if missing.
- `LocalShell`: subprocess exec in workspace with timeout, captures stdout/stderr/exit code.
- `FileSystemWorkspace`: path-safe read/write text, exists/mkdir.
- `JsonlTraceSink`: append JSON lines per run.

Skills (`grill-me`, `grilling`, `openspec`, `openspec-propose`, `openspec-apply-change`, `openspec-archive-change`) are vendored under `skills/` and included in prompts by handlers.

## Frontend

`App.jsx` loads `/api/pipeline` and polls `/api/state`; renders SVG graph via `layout.js`, HUD, ticker, inspector, and modal `Popup` for `state.waiting.popup`. Modal supports textarea input, questions, documents, action buttons with keyboard keys, and posts `{action, text}` to `/api/runs/{id}/input`. Existing CSS visual language is retained, extended with modal styles.

## Data flow errors

Handler exceptions mark run `failed`, node aborted, emit error trace; API still returns snapshot. Invalid user input returns 400 without advancing graph. Concurrent input while not waiting returns 409.
