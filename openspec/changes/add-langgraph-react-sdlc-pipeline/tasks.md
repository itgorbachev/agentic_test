# Tasks

## 1. Planning and scaffolding

- [x] 1.1 Initialize OpenSpec root and change artifacts in the repository and verify `openspec validate add-langgraph-react-sdlc-pipeline --json` passes
- [x] 1.2 Add backend dependency manifest, Python package layout, and dev test config; verify `pytest --collect-only` runs
- [x] 1.3 Add React/Vite package manifest, scripts, and base test config; verify `npm test` runs
- [x] 1.4 Vendor required grill-me/grilling/OpenSpec skill files under `skills/` and verify files are readable by handlers

## 2. Backend domain, config, and dynamic LangGraph (tests first)

- [x] 2.1 Write failing tests for config loading/validation, tool swap, new node/tool extension, and trace events; implement config models/loader/validator to pass
- [x] 2.2 Write failing tests for dynamic graph compilation (fan-out, join, conditional routes, interrupt/resume, END transitions); implement graph builder and runner to pass
- [x] 2.3 Write failing tests for run tracker state/visits/iteration/waiting/events; implement tracker/service snapshot state to pass

## 3. Pipeline handlers and E2E workflow (tests first)

- [x] 3.1 Write failing tests for human popups (intent, grill questions/answers, approval gates) and handler prompt/skill composition; implement handlers to pass
- [x] 3.2 Write failing tests for PRD generation, OpenSpec propose/validate, build, checks failure->build rework loop, summary file generation, archive confirmation; implement handlers to pass
- [x] 3.3 Write failing full E2E test on temp workspace with real OpenSpec CLI and fake agent/shell showing intent→approval→build fail/pass→summary popup→archive sync of main specs; implement/fix to pass

## 4. Real adapters and tracing

- [x] 4.1 Write failing adapter tests for OpenSpec CLI operations and OpenCode JSONL parsing; implement CLI adapters and shell/workspace/trace infrastructure to pass
- [x] 4.2 Write tests for HTTP API endpoints (state, pipeline, run start, input, reset) with fake runtime; implement FastAPI presentation app to pass
- [x] 4.3 Add JSONL trace writing and verify trace file content in tests

## 5. React frontend (tests first)

- [x] 5.1 Write failing tests for Popup rendering/submission (intent, grill, approval documents, summary confirmation); implement React Popup component to pass
- [x] 5.2 Port graph visualization/layout/HUD/ticker/inspector to React preserving styles; verify graph config/state rendering via layout tests and build
- [x] 5.3 Update Vite entry/index/assets/CSS modal styles and verify `npm run build` produces dist

## 6. Docker/integration verification

- [x] 6.1 Update Dockerfile/compose/entrypoint/up.sh README to install Python/OpenSpec deps, build React, start backend, expose port 8080; verify container starts
- [x] 6.2 Run full automated test suites (`pytest`, `npm test`, frontend build) and verify all pass
- [x] 6.3 Run live smoke in Docker with OpenCode/OpenSpec or document verified adapter path; verify UI/API reaches popup flow and artifacts/trace exist
