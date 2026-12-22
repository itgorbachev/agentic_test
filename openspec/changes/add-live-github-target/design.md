# Design

## Runtime config

Extend `RuntimeConfig` with `github_repo`, `git_branch` (default `main`), and `agent_model`. `load_pipeline_config` applies `SDLC_GITHUB_REPO`, `SDLC_GIT_BRANCH`, and `SDLC_AGENT_MODEL`.

`config/pipeline.yaml` sets `github_repo: https://github.com/itgorbachev/ai-sdlc.git`, `git_branch: main`, and `agent_model: opencode-go/deepseek-v4.1-flash-fast`.

## Clone and source separation

- `infrastructure/git_repo.py` provides `ensure_git_repo(repo_url, dest)` using `git clone` only when `dest/.git` is absent; empty dirs are allowed, non-empty non-git dirs raise.
- `application/bootstrap.py` resolves `workspace_path` from `SDLC_WORKSPACE`/cwd, calls `ensure_git_repo` if `runtime.github_repo` is set and workspace lacks `.git`, then builds spec/agent/git tools bound to that workspace.
- Entry point uses `SDLC_APP_DIR` (default current working directory if it has `backend/sdlc`, otherwise `/workspace/agentic_test`) for backend/config/skills/node_modules and `SDLC_WORKSPACE` for the target repo; trace defaults to `$SDLC_APP_DIR/runs`.

## Live model

`OpenCodeAgent(model=...)` builds command via `build_opencode_command(binary, prompt, model)`: `run --standalone --format json --auto [--model M] <prompt>`. Bootstrap passes `config.runtime.agent_model`.

## Git adapter and publish node

`GitCli(root, branch="main")`:
- `publish(change_name, message)` verifies git repo, detects existing branch or creates configured branch for unborn repo, runs `git add -A -- .` with exclude pathspecs (`runs`, `.pytest_cache`, `__pycache__`, `*.pyc`), checks staged changes, commits with message, pushes `-u origin HEAD`, returns `{commit, branch, remote}`.
- non-zero git commands raise `GitError`.
- `build_tools` maps tool kind `git` to `GitCli(workspace.root, branch=config.runtime.git_branch)`.

Config adds tool `git: {kind: git, provider: cli}`, node `publish` (handler `git_publish`, tools `[git]`, UI code `10`, col 12), edge `archive-publish`. Layout width increases to fit 13 columns. Handler invokes git publish, stores `git_commit`, `git_branch`, emits `publish` trace; failure marks run failed.

## Tests

TDD:
- config env override test;
- `build_opencode_command` model tests;
- git adapter tests against local bare remote: clone missing, empty repo first push, second publish, cache exclusion, nothing-to-commit error;
- E2E temp workspace initialized as git clone of bare remote; full pipeline asserts publish pushed commit containing archived OpenSpec/specs/summary;
- live smoke against `itgorbachev/ai-sdlc` using real OpenCode/OpenSpec, verifying branch commit in GitHub.
