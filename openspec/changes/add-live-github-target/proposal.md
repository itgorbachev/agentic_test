# Proposal

## Why

Live-прогон конвейера сейчас работает только с локальной папкой и не публикует результат в GitHub, а целевой репозиторий не задан. Нужно, чтобы конвейер клонировал целевой GitHub-репозиторий, работал в нём с живой моделью OpenCode и после подтверждения sync + archive коммитил и пушил результат обратно в GitHub.

## What Changes

- Целевой репозиторий `https://github.com/itgorbachev/ai-sdlc` задаётся в `config/pipeline.yaml` (`runtime.github_repo`) и при отсутствии локального клона автоматически клонируется при старте backend.
- В модели `runtime` добавляются `github_repo`, `git_branch`, `agent_model` с env-переопределениями (`SDLC_GITHUB_REPO`, `SDLC_GIT_BRANCH`, `SDLC_AGENT_MODEL`).
- OpenCode-адаптер принимает live-модель (`--model`) и передаёт её в `opencode run`.
- Добавляется инфраструктурный Git-адаптер: `ensure_git_repo` (клон), `publish` (add/commit/push, обработка пустого репозитория и исключение кэшей).
- В граф добавляется нода `publish` (10 · ПУБЛИКАЦИЯ / GITHUB) после `archive`; она коммитит и пушит изменения в целевую ветку и пишет trace-событие.
- Docker/entrypoint разделяют исходники приложения (`SDLC_APP_DIR=/workspace/agentic_test`) и целевой workspace (`SDLC_WORKSPACE=/workspace/ai-sdlc`); `runs/` trace остаётся вне целевого репозитория.
- Live-проверка выполняется на реальном OpenCode + OpenSpec против `itgorbachev/ai-sdlc` с публикацией результата в GitHub.

## Capabilities

### New Capabilities

- `sdlc-github-publishing`: целевой GitHub-репозиторий, live-модель агента и публикация результатов OpenSpec change после архивации.

### Modified Capabilities

- `sdlc-pipeline`: граф дополняется нодой `publish`, а runtime поддерживает GitHub-репозиторий, ветку и модель агента.

## Impact

- `config/pipeline.yaml`, `backend/sdlc/application/{config,handlers,bootstrap,graph}.py`, `backend/sdlc/infrastructure/{opencode,git_repo}.py`.
- `Dockerfile`, `entrypoint.sh`, `docker-compose.yml`, `README.md`.
- Live-прогон создаёт и пушит первый OpenSpec-backed change в `itgorbachev/ai-sdlc`.
