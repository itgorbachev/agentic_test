# Tasks

## 1. Config and adapters (tests first)

- [x] 1.1 Add config tests for `github_repo`, `git_branch`, `agent_model` env overrides and update `config/pipeline.yaml` runtime; implement RuntimeConfig/load overrides
- [x] 1.2 Add tests for `build_opencode_command` with/without model; implement model option in OpenCodeAgent and pass from bootstrap
- [x] 1.3 Add git adapter tests against a local bare remote (clone, first push on empty repo, second publish, cache exclusion, nothing-to-publish error); implement `ensure_git_repo` and `GitCli.publish`

## 2. Pipeline publish node and E2E (tests first)

- [x] 2.1 Add config/graph test for `publish` node/tool/edge and handler trace; add node/config/edge, `git_publish` handler, bootstrap git tool, layout size update
- [x] 2.2 Update E2E temp workspace to a git clone of a bare remote; verify full approve flow publishes archive/specs/summary commit to remote and reject flow does not publish; run full pytest + vitest

## 3. Docker, target ai-sdlc and live verification

- [x] 3.1 Separate `SDLC_APP_DIR` and `SDLC_WORKSPACE` in entrypoint/compose; point target workspace to `/workspace/ai-sdlc`, trace to `/workspace/agentic_test/runs`; update README; verify container starts and clones target
- [x] 3.2 Run live pipeline in Docker against `itgorbachev/ai-sdlc` with live OpenCode model + GitHub push; verify commit/branch/OpenSpec archive in GitHub and trace file
- [x] 3.3 Commit and push implementation/change to `agentic_test`
