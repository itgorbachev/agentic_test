# SDLC//GRAPH

Рабочий MVP SDLC-конвейера: React-консоль и Python-backend на LangGraph, который ведёт изменение от свободного intent до синхронизации и архивации OpenSpec change. Визуальный язык прежний: тёмный монохромный граф, HUD, инспектор узлов и лента событий.

## Что умеет

```text
01 БРИФ (попап intent)
  → 02 ДОПРОС (агент + скиллы grill-me/grilling)
  → H1 ОТВЕТЫ (попап ответов, цикл раундов)
  → 03 СПЕКА (PRD из intent и ответов)
  → H2 ГЕЙТ PRD (подтвердить / доработка / отклонить)
  → 04 ДИЗАЙН (OpenSpec propose: proposal, delta specs, design, tasks)
  → H3 ГЕЙТ CHANGES (подтвердить / доработка / отклонить)
  → 05 СБОРКА (OpenSpec apply)
  → 06 РЕВЬЮ ∥ 07 ТЕСТЫ
       fail → возврат в СБОРКУ
       pass → 08 ИТОГ: summaries/<change>.md
  → H4 SYNC + ARCHIVE (вопрос: подтверждаете sync и archive?)
  → 09 АРХИВ (openspec archive: sync основной спеки + перенос change в archive)
  → 10 GITHUB (git add/commit/push результата в целевой GitHub-репозиторий)
```

- **LangGraph**: граф собирается из `config/pipeline.yaml` (узлы, рёбра, условия, тулы, обработчики, промпты, layout). HITL-гейты используют `interrupt()`/`Command(resume=...)` и `MemorySaver`.
- **OpenSpec**: change создаётся, валидируется, синхронизируется и архивируется CLI OpenSpec; артефакты строго в `openspec/changes/<change>/` (`proposal.md`, `specs/**/spec.md`, `design.md`, `tasks.md`), основные спеки — `openspec/specs/`.
- **Агент-агностичность**: `AgentPort`; live-адаптер — OpenCode CLI (`opencode run --standalone --format json --auto [--model <live-model>]`), в тестах — fake-агент. Остальные порты: OpenSpec CLI, shell, workspace, git, trace.
- **Попапы**: intent (свободный ввод), вопросы grill-me + ответы, подтверждение PRD, подтверждение changes, финальное подтверждение sync + archive с показом summary.
- **Граф**: 14 нод, включая `publish` (10 · GITHUB), который после архивации коммитит и пушит результат в целевой репозиторий; `git add` исключает кэши (`runs`, `.pytest_cache`, `__pycache__`, `*.pyc`, `node_modules`).
- **Live-режим**: целевой GitHub-репозиторий по умолчанию — `https://github.com/itgorbachev/ai-sdlc.git`, live-модель — `opencode-go/deepseek-v4.1-flash-fast`. При отсутствии локального checkout backend клонирует репозиторий в `SDLC_WORKSPACE`; после подтверждения sync + archive изменения уходят в GitHub (`git push`).
- **Трассировка**: события UI и JSONL-файл `runs/<run_id>.jsonl` (старт/ожидание/завершение/ошибка нод, решения, сборка, summary, архив). В Docker-контейнере `runs/` монтируется из workspace (`SDLC_TRACE_DIR`).

## Запуск в Docker-контуре

Из `~/agent-docker`:

```bash
./up.sh
```

Консоль: **http://localhost:8080** (backend и собранный React-фронтенд стартуют автоматически). OpenCode UI — http://localhost:4096, веб-терминал — http://localhost:7681.

Внутри контейнера установлены Python venv `/opt/sdlc-venv`, OpenSpec CLI и зависимости фронтенда. Исходники приложения примонтированы из `~/agent-docker/workspace/agentic_test` (`SDLC_APP_DIR`), а рабочей папкой конвейера служит клон `https://github.com/itgorbachev/ai-sdlc.git` в `~/agent-docker/workspace/ai-sdlc` (`SDLC_WORKSPACE`). Trace пишется в `~/agent-docker/workspace/agentic_test/runs` и не попадает в коммит целевого репозитория. Пуш в GitHub идёт через `GH_TOKEN`, который `up.sh` берёт из `gh auth token`.

## Локальная разработка

Нужны Node.js 26+, Python 3.11+.

```bash
npm ci
npm run build                 # собрать dist/
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt -r backend/requirements-dev.txt

# backend (отдаёт dist/ и API на 8080)
PYTHONPATH=backend uvicorn sdlc.presentation.server:app --port 8080

# или frontend dev-сервер с proxy /api → 8080
npm run dev
```

Тесты:

```bash
python -m pytest              # backend: unit, config, graph, adapters, API, E2E с реальным OpenSpec CLI
npm test                      # React: Popup, App, layout (Vitest)
npm run build
npm run test:all              # frontend + backend
```

Для E2E-теста backend нужен локальный OpenSpec CLI (`node_modules/.bin/openspec` устанавливается через `npm ci`). Адаптер OpenSpec сам находит `node_modules/.bin/openspec`, `openspec` в PATH или `OPENSPEC_BIN`.

## Конфигурация и расширение

`config/pipeline.yaml` — единственный источник графа:

- `entry` — стартовая нода;
- `tools` — алиасы инструментов `{alias: {kind, provider}}`; ноды ссылаются на алиасы в `tools`;
- `nodes` — `id`, `handler`, `tools`, `params` и опционально `ui` (метаданные для графа: код, заголовок, col/row, summary, input/output);
- `edges` — `from/to`, `when` (условие по outcome ноды), `kind`, `label`, `route` для ортогональных трасс;
- `runtime` — `max_grill_rounds`, `test_command`, `agent_timeout`, `github_repo`, `git_branch`, `agent_model`. Env-переопределения: `SDLC_TEST_COMMAND`, `SDLC_MAX_GRILL_ROUNDS`, `SDLC_GITHUB_REPO`, `SDLC_GIT_BRANCH`, `SDLC_AGENT_MODEL`. Для live-режима также используются `SDLC_WORKSPACE` (целевой checkout), `SDLC_APP_DIR` (исходники backend/config/skills) и `SDLC_TRACE_DIR`.

Что даёт лёгкое обновление:

- **Замена инструмента**: поменяйте алиас в `nodes[].tools` или реализацию инструмента/провайдера для алиаса — граф и обработчики не меняются. Обработчик берёт инструмент по `kind` среди разрешённых ноде алиасов.
- **Новая нода со своим инструментом**: добавьте запись в `tools` (свой `kind`), зарегистрируйте handler в `StepRegistry` (`backend/sdlc/application/handlers.py::default_registry`) или используйте существующий handler, добавьте ноду и рёбра в YAML. `build_graph` сам компилирует fan-out, join по нескольким входящим, условные переходы и `END`; UI получает новую ноду из `/api/pipeline`.
- **Промпты/скиллы**: `params.prompt`, `params.skills` (вендорены в `skills/`), шаблоны `{{key}}` подставляются из state/runtime. Для OpenCode-агента скиллы добавляются в промпт, поэтому проект не зависит от хостовых `~/.agents/skills`.
- **Наблюдаемость**: каждая нода обёрнута в trace (`start`, `complete`, `error`), HITL — `hitl`, решения — `decision`. События пишутся в `runs/<run_id>.jsonl` и отдаются в UI.

### Backend (clean architecture)

```text
backend/sdlc/domain/          AgentRequest/Result, ShellResult, порты
backend/sdlc/application/     config, graph builder, handlers, run_manager, service, bootstrap
backend/sdlc/infrastructure/  OpenCodeAgent, OpenSpecCli, LocalShell, FileSystemWorkspace, JsonlTraceSink
backend/sdlc/presentation/    FastAPI API + static React build
backend/tests/                TDD-тесты: config, dynamic graph, adapters, API, full E2E
```

API:

| Метод | Назначение |
|---|---|
| `GET /api/pipeline` | конфигурация графа для UI |
| `GET /api/state` | состояние текущего запуска (или `null`) |
| `POST /api/runs` | запустить новый прогон |
| `POST /api/runs/{id}/input` | ответ из попапа: `{action, text}` |
| `POST /api/reset` | сбросить текущий запуск в UI |
| `GET /api/runs/{id}` | снимок конкретного запуска |

## Frontend

`src/App.jsx` + `src/components/Graph.jsx` + `src/components/Popup.jsx`; геометрия графа — `src/layout.js`, стили — `styles.css` (без CSS-фреймворков). Управление: `SPACE` — запуск, `A`/`R`/`X` в попапах подтверждения (когда фокус не в поле ввода), клик по узлу — инспектор, `Esc` — закрыть инспектор. Ответы и intent вводятся в текстовых полях попапов.

## OpenSpec

Планировочные change этого MVP лежат в `openspec/changes/`:
- `add-langgraph-react-sdlc-pipeline` — базовый конвейер и React-консоль;
- `add-live-github-target` — целевой GitHub-репозиторий `ai-sdlc`, live-модель и публикация (`publish`).

Проверка:

```bash
npx openspec validate --changes --json
npx openspec list --json
```

Скиллы `grill-me`, `grilling`, `openspec`, `openspec-propose`, `openspec-apply-change`, `openspec-archive-change` лежат в `skills/` (OFL/лицензии исходных скиллов сохранены в их файлах).

## Шрифты

Golos Text и JetBrains Mono распространяются по SIL Open Font License — см. `assets/fonts/OFL-GolosText.txt` и `assets/fonts/OFL-JetBrainsMono.txt`.
