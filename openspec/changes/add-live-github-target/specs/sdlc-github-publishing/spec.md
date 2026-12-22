# sdlc-github-publishing Specification

## ADDED Requirements

### Requirement: Configurable GitHub target repository
The system SHALL load GitHub target settings (`github_repo`, `git_branch`, `agent_model`) from runtime config with environment overrides and clone the target repository into the configured workspace when no local git checkout exists.

#### Scenario: Clone missing target repository
- **WHEN** `github_repo` is configured and the workspace has no `.git` directory
- **THEN** the backend clones the repository into the workspace before starting a run

#### Scenario: Existing target workspace is preserved
- **WHEN** the workspace already contains a git checkout
- **THEN** the backend uses it without re-cloning or overwriting files

#### Scenario: Environment overrides config
- **WHEN** `SDLC_GITHUB_REPO`, `SDLC_GIT_BRANCH`, or `SDLC_AGENT_MODEL` are set
- **THEN** they override the corresponding runtime values from `config/pipeline.yaml`

### Requirement: Live agent model
The OpenCode adapter SHALL pass the configured live model to every agent invocation via the CLI `--model` option.

#### Scenario: Model flag passed
- **WHEN** the configured agent model is `provider/model`
- **THEN** the OpenCode command includes `--model provider/model`

#### Scenario: Empty model falls back to OpenCode default
- **WHEN** no model is configured
- **THEN** the command omits `--model` and uses OpenCode's configured default

### Requirement: Git publish step after archive
The pipeline SHALL include a `publish` graph node after `archive` that commits all change artifacts and pushes them to the target repository.

#### Scenario: First push to empty repository
- **WHEN** the pipeline finishes archiving and the target repository has no commits
- **THEN** publish creates the configured branch, commits all relevant files, pushes to origin, and records commit/branch in trace

#### Scenario: Subsequent publish on existing branch
- **WHEN** the target repository already has commits on a branch
- **THEN** publish commits and pushes on that branch without switching branches

#### Scenario: Runtime caches excluded
- **WHEN** the workspace contains `__pycache__`, `.pytest_cache`, or `runs`
- **THEN** those paths are not added to the publish commit

#### Scenario: Nothing to publish
- **WHEN** there are no changed files to commit
- **THEN** publish fails the run with a clear error instead of silently succeeding

### Requirement: Separate app source and target workspace
The Docker entrypoint SHALL serve the backend, config, and skills from the application source directory while operating on the configured target workspace, and keep trace files outside the target repository.

#### Scenario: Target is ai-sdlc in Docker
- **WHEN** the container starts with app source `/workspace/agentic_test` and workspace `/workspace/ai-sdlc`
- **THEN** backend uses `/workspace/agentic_test/backend`, config, and skills, clones/targets `/workspace/ai-sdlc`, and writes trace to `/workspace/agentic_test/runs`
