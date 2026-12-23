# План развития SDLC//GRAPH

> Дата исследования: 2026-12-23  
> Режим: однопользовательский (single-user)  
> Основа: практики GitHub (Spec Kit, Copilot coding agent, Agentic Workflows, rulesets, security, Evals), OpenSpec, LangGraph и материалы Habr по SDD / AI-SDLC / PDLC.

## 1. Главные выводы исследования

1. **Узкое место сместилось с написания кода на intent, спецификацию, проверку и принятие результата.** Внимание человека переносится с построчного ревью на артефакты и барьеры: `intent.md → spec.md → plan.md → diff/PR → evidence`. ([Anthropic AI-native SDLC](https://habr.com/ru/articles/1076096/), [Диасофт](https://habr.com/ru/companies/diasoft_company/articles/1086694/))
2. **SDD работает, когда спецификация — живой исполняемый контракт, а не документация «на всякий случай».** Спецификация — source of truth; цикл `specify → plan → tasks → implement → verify/converge`; после реализации delta-спецификация сливается в main specs. ([GitHub Spec Kit](https://github.com/github/spec-kit), [GitHub blog](https://github.blog/ai-and-ml/generative-ai/spec-driven-development-with-ai-get-started-with-a-new-open-source-toolkit/), [OpenSpec](https://github.com/Fission-AI/OpenSpec), [гайд Haulmont](https://habr.com/ru/companies/haulmont/articles/1085536/))
3. **Главный риск SDD — бюрократизация.** Нужно писать спеки для машины, дистиллировать устойчивые знания в main specs/ADR, удалять временный процессный шум; кейс SlimSpec: 29,7M токенов против 45,7M и 200 файлов/155 КБ против 3 файлов/34 КБ (частный замер, не универсальный закон). ([SlimSpec](https://habr.com/ru/articles/1098516/), [HDD](https://habr.com/ru/articles/1055460/), [X5](https://habr.com/ru/companies/X5Tech/articles/995466/))
4. **Надёжность даёт детерминированный harness, а не только prompt/skill.** Skills — рекомендательный контроль, hooks/тесты/валидаторы/правила ветки — детерминированный. Нужен независимый reviewer с чистым контекстом. ([Anthropic](https://habr.com/ru/articles/1076096/), [Диасофт](https://habr.com/ru/companies/diasoft_company/articles/1086694/), [GitHub Copilot risks](https://docs.github.com/en/copilot/concepts/security-governance-and-network-settings/risks-and-mitigations))
5. **Для соло-режима критичны гигиена контекста, handoff между сессиями, ограниченные циклы и бюджет.** Полезны `product-brief`, `backlog/later`, `handoff`, ADR, ограничение вопросов/ревизий/субагентов; реализация другой моделью; `TRACKS.md` + `handoff.md`. ([Solo-SDD](https://habr.com/ru/articles/1106266/), [HDD](https://habr.com/ru/articles/1055460/), [семантика проекта](https://habr.com/ru/articles/1086842/))
6. **GitHub даёт готовые рельсы:** issue как prompt с acceptance criteria, `AGENTS.md`/`copilot-instructions.md`, PR + required checks, rulesets, CODEOWNERS, least privilege, signed/attributed commits, dependency review, CodeQL, Dependabot, secret scanning. ([Copilot best practices](https://docs.github.com/en/copilot/tutorials/coding-agent/best-practices), [custom instructions](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions), [rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets), [Actions hardening](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions), [dependency review](https://docs.github.com/en/code-security/concepts/supply-chain-security/dependency-review))
7. **GitHub Agentic Workflows задают модель безопасности:** read-only по умолчанию, safe outputs, threat detection, firewall, лимит AI credits. ([Agentic Workflows](https://docs.github.com/en/copilot/concepts/agent-capabilities/agent-powered-workflows-and-operations/about-github-agentic-workflows))
8. **Skills/prompts/граф нужно проверять evals.** Stimuli + graders, повторные прогоны, проверка загрузки skill, сравнение моделей по pass rate, latency, токенам и стоимости, eval-action на PR при изменении skill. ([GitHub Evals](https://github.blog/ai-and-ml/github-copilot/how-to-use-evals-to-make-github-copilot-more-effective/))
9. **Тесты под агентами тихо деградируют.** Без храповика до 20,5% PR агента молча ослабляли старые тесты; после гейта причина появлялась, но агент часто писал её сам. Нужен детерминированный запрет/подтверждение ослабления тестов и человеческое основание. ([Тест-храповик](https://habr.com/ru/articles/1114748/))
10. **PDLC шире доставки кода.** Ускорение Delivery переносит ограничение в Discovery, доказательства и принятие продукта; «код готов» ≠ «бизнес-эффект». Количественные утверждения методологий проверять на своей телеметрии. ([AI-Disrupt PDLC: полный цикл](https://habr.com/ru/companies/oleg-bunin/articles/1077982/), [анализ AI-Disrupt](https://habr.com/ru/articles/1088872/))
11. **Надёжность LangGraph-конвейера требует durable state.** `MemorySaver` теряет состояние при рестарте; `interrupt()` перезапускает ноду с начала, поэтому side effects до interrupt должны быть идемпотентны; нужен persistent checkpointer (SQLite/Postgres). ([LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence), [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts))

## 2. Текущее состояние: сильные стороны и разрывы

**Сильные стороны:**
- LangGraph-граф из YAML, HITL через `interrupt()`, OpenSpec CLI, адаптеры OpenCode/OpenSpec/Git, JSONL-трассировка, React-консоль, TDD-покрытие, live-прогон до push в `itgorbachev/ai-sdlc`.
- Агент-агностичность и разделение исходников приложения и target workspace (`SDLC_APP_DIR` / `SDLC_WORKSPACE`).

**Разрывы с практиками:**
- `MemorySaver` + `RunManager` в памяти: рестарт backend теряет waiting-run, историю и popup-состояния (`bootstrap.py`, `run_manager.py`).
- `publish` коммитит напрямую в `main`; нет PR, обязательных проверок и branch rules. Агент запускается с `--auto`, наследует окружение backend, включая `GH_TOKEN` — риск prompt injection/эксфильтрации.
- Проверки слабые: review — только `openspec validate`, test — `python -m pytest`. Нет lint/build/secret/dependency scan, независимого reviewer, трассировки требований к тестам и защиты от ослабления тестов.
- `OpenCodeAgent` не сохраняет токены/стоимость из событий OpenCode; в trace нет модели, стоимости, версии конфига/скиллов, бюджета и лимита циклов. Был случай бесконечного rework до recursion limit.
- В `agentic_test/openspec/` два завершённых change активны, а `openspec/specs/` пуст — main specs не синхронизированы. В `ai-sdlc` нет `AGENTS.md`/доменных инвариантов/ADR/контекстного слоя.
- UI опрашивает `/api/state` каждые 400 мс; active-run в памяти. В live-прогоне reset из другой вкладки отвязал run от UI, хотя конвейер продолжил работу.
- PDLC-цикл заканчивается на archive/publish: нет фиксации ожидаемого outcome и обратной связи после доставки.

## 3. План работ (single-user)

### P0 — безопасность и надёжность

- [ ] **P0.1 Durable state вместо MemorySaver**
  - `SqliteSaver`/`PostgresSaver` + SQLite-таблица `runs` для снапшотов, popup, событий и истории.
  - В run сохранять `config_hash`, версию `pipeline.yaml`, версии skills/prompts и модель.
  - Восстановление waiting-run после рестарта; тест на идемпотентность side effects до `interrupt()`.
  - Результат: run переживает рестарт; воспроизводимый аудит «какой конфиг/модель породили change».

- [ ] **P0.2 Безопасная публикация через ветку и PR**
  - `publish`: ветка `sdlc/<change>`, commit, push, PR через `gh`/GitHub API с summary, evidence (тесты, OpenSpec archive/specs) и ссылкой на intent.
  - Ruleset/required checks на `main` (если тариф позволяет; иначе локальный гейт + PR self-review).
  - Обязательные проверки: tests, frontend build, `openspec validate --strict`, secret scan, dependency review.
  - Прямой push оставить только явным флагом `SDLC_GIT_STRATEGY=push`.
  - Результат: человек подтверждает итоговый PR, история изменений — аудиторский след в GitHub.

- [ ] **P0.3 Изоляция агента и секретов**
  - `opencode`/shell запускать в очищенном окружении: без `GH_TOKEN`, credential helper и токена публикации; токен доступен только publish-узлу backend.
  - Non-root пользователь/контейнер-песочница для агента, сетевой allowlist, запрет доступа к Docker socket и host-конфигам.
  - Содержимое репозитория/issue считать недоверенным вводом: фильтровать скрытые символы, явно разделять данные и инструкции.
  - Заменить токен GitHub на fine-grained PAT только на `ai-sdlc` (`contents:write`) или GitHub App token; ротация.
  - Результат: prompt injection не даёт прямой доступ к GitHub-аккаунту и хосту.

- [ ] **P0.4 Сильный verification-контур + независимый reviewer**
  - В `review`/`checks`: lint/format, typecheck, build, тесты, `openspec validate --strict`, secret scan, dependency review, по возможности CodeQL/SAST.
  - Отдельный reviewer-агент с чистым контекстом (другая модель/агент): получает PRD, OpenSpec change, diff и результаты проверок, возвращает структурированные findings с `file:line` и ссылкой на требование.
  - Reviewer не может сам аппрувить/мержить; итоговое решение — за человеком в HITL-гейте.
  - Результат: проверяются все ключевые артефакты, а не только код в конце.

- [ ] **P0.5 Test ratchet**
  - Скрипт сравнивает тесты до/после build: удалённые/изменённые assertion в существующих тестах без `RATCHET-OK: <причина>` блокируют переход.
  - Причина должна быть человеческой (подтверждение в popup или ссылка на комментарий/решение), агент не может сам её утвердить.
  - В trace/evidence: какой тест ослаблен, было → стало, основание, кто подтвердил; метрика `silent_test_weakening_rate`.
  - Результат: закрывается частый скрытый регресс агентной разработки.

### P1 — качество SDD и управляемость

- [ ] **P1.1 Evals графа, промптов и skills + стоимость/бюджет**
  - `evals/` с golden-сценариями (фикстура-репозиторий + intent + ожидаемые артефакты/тесты) и graders: прошёл ли change, число rework-циклов, HITL-ожиданий, покрытие требований тестами, отсутствие ослабления тестов.
  - Запуск при изменениях `config/pipeline.yaml`, `skills/`, промптов; сравнение моделей по pass rate, latency, токенам, стоимости.
  - Парсить из OpenCode JSON `tokens`/`cost`/`model` в trace; лимиты `max_cost_usd`, `max_tokens`, `max_rework_loops` с эскалацией человеку.
  - Результат: изменения harness измеряются, соло-разработчик не улетает в лимиты.

- [ ] **P1.2 Трассировка требований, analyze и converge**
  - Стабильные ID требований/сценариев OpenSpec и связь с тестами (`@req:<id>` в тестах или таблица в `tasks.md`); `review` проверяет, что у каждого MUST/SHALL есть тест и что тест реально упал бы без фикса.
  - Шаги в духе Spec Kit: `analyze` (противоречия/пробелы между PRD, delta specs, design, tasks) и `converge` (сверка кода со спекой и дописывание недостающих задач до `Converged`).
  - Дисциплина main specs: завершённый change архивировать и синхронизировать в `openspec/specs/` до старта следующего; закрыть текущий долг (2 активных change, пустые main specs).
  - Результат: спецификация остаётся живым источником истины, а не архивом.

- [ ] **P1.3 Контекстный слой проекта и handoff**
  - В целевом репозитории и в `agentic_test`: `AGENTS.md` (команды, архитектурные инварианты, частые ошибки агента), `domain.md` (термины/инварианты), `contracts.md` (внешние контракты), `decisions/` (ADR), `handoff.md`/`TRACKS.md`, `backlog.md`/`later.md`.
  - Не дублировать восстанавливаемое из кода; хранить только теряемое (инварианты, причины решений, границы задачи).
  - Статусы документов `current/stale/superseded/archive` и дата сверки с кодом; в конце прогона обновлять handoff, в конце change — дистиллировать постоянные знания в main specs/ADR и удалять временные артефакты.
  - Результат: следующая сессия агента стартует не с нуля; контекст компактный.

- [ ] **P1.4 Ограниченные циклы и дисциплина плана**
  - Шаблон intent/PRD: проблема, пользователь, ожидаемый результат, non-goals, критерии приёмки, метрика успеха.
  - Явные лимиты: раунды grill-me, ревизии плана (например, 2), автоматические fix-итерации (например, 2), стоимость/время; после исчерпания — обязательный вопрос человеку.
  - `report.md`: что сделано, отклонения от плана, чем проверено, риски; отклонения фиксировать явно.
  - Результат: предсказуемость, отсутствие бесконечного агента.

- [ ] **P1.5 Наблюдаемость и корректный UI-контур запусков**
  - SSE/WebSocket вместо 400 мс polling; `run_id` в URL/состоянии, список запусков, возврат к waiting-run.
  - Разделить `/api/reset` (отвязка UI) и отмену выполнения; исключить сброс активного run из другой вкладки.
  - Метрики по этапам: длительность, ожидание человека, возвраты, стоимость/токены, pass rate проверок, rework rate, test weakening rate; отчёт из trace JSONL.
  - Результат: видно, где теряется время, и запуск не теряется при переключении вкладок.

### P2 — PDLC и зрелость GitHub-процесса

- [ ] **P2.1 Лёгкий PDLC-контур: outcome после доставки**
  - В intent фиксировать гипотезу/ожидаемый эффект и способ проверки; после archive/publish создавать `outcome.md` (или issue) с вопросом «что наблюдаем через N дней/после использования».
  - Достаточно карточки решения и периодического возврата к ней, без тяжёлого Discovery-стенда.
  - Результат: измеряется не только «PR смержен», но и «результат принят/полезен».

- [ ] **P2.2 Интеграция с GitHub Issues/PR и опциональными Agentic Workflows**
  - Адаптер «intent из GitHub Issue» с шаблоном issue (acceptance criteria, non-goals, контекст) и обратная запись статуса/ссылки на PR и summary.
  - Для периодических задач (triage, документация, покрытие тестами) — GitHub Agentic Workflows с read-only и safe outputs как дополнение к LangGraph-оркестратору, не замена ему.
  - Результат: GitHub — система учёта и ревью, LangGraph — исполняемый control plane.

- [ ] **P2.3 Дисциплина против бюрократии**
  - Один факт — один источник истины; PRD/OpenSpec/design/tasks не пересказывают друг друга.
  - После archive архивировать/удалять временные документы (tombstone), в main specs оставлять только устойчивые требования и инварианты; измерять объём артефактов и токенов на change.
  - Ориентир: уменьшение объёма спек/токенов при сохранении качества.
  - Результат: SDD помогает, а не превращается в фабрику документов.

## 4. Чего сознательно не делать в single-user режиме

Пока не нужны: RBAC/SSO, многопользовательские роли и делегирование аппрувов, распределённый scheduler/очередь, организационные каталоги skills, multi-tenant бюджеты, OpenSpec Stores для нескольких репозиториев, тяжёлый Enterprise Governance Mesh. Достаточно: один локальный SQLite store, один активный/несколько исторических run, один git identity, PR + self-review, персональный бюджет и лимиты, один target repo `ai-sdlc`.

## 5. Волны внедрения

| Волна | Состав |
|---|---|
| **Волна 1 (сначала)** | P0.1 durable state + config/model snapshot; P0.2 PR-publish + fine-grained token; P0.3 изоляция env/агента; P0.4 сильные проверки + независимый reviewer; P0.5 test ratchet; закрыть долг main specs |
| **Волна 2** | P1.1 evals + token/cost + budgets; P1.2 traceability/analyze/converge; P1.3 контекстный слой + handoff/ADR/TRACKS; P1.4 лимиты циклов; P1.5 SSE + история запусков |
| **Волна 3** | P2.1 outcome-петля PDLC; P2.2 GitHub Issues/PR интеграция; P2.3 slimming артефактов и периодический аудит |

## 6. Метрики эффекта

- First-pass success rate (change/PR без rework).
- Human wait time и число HITL-ожиданий.
- Число rework-циклов на change.
- `silent_test_weakening_rate` (PR с ослаблением тестов без основания).
- Traceability coverage (requirements → tests).
- Eval pass rate по моделям/скиллам/промптам.
- Tokens/cost на успешный change.
- Cycle time intent → archive.
- Outcome acceptance после доставки (отдельно от «PR смержен»).

## 7. Ключевые источники

### GitHub / инструменты

- [GitHub Spec Kit](https://github.com/github/spec-kit) · [Quickstart](https://github.com/github/spec-kit/blob/main/docs/quickstart.md)
- [GitHub blog: Spec-driven development with AI](https://github.blog/ai-and-ml/generative-ai/spec-driven-development-with-ai-get-started-with-a-new-open-source-toolkit/)
- [OpenSpec](https://github.com/Fission-AI/OpenSpec)
- [Copilot coding agent best practices](https://docs.github.com/en/copilot/tutorials/coding-agent/best-practices)
- [Repository custom instructions / AGENTS.md](https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions)
- [Risks and mitigations for Copilot cloud agent](https://docs.github.com/en/copilot/concepts/security-governance-and-network-settings/risks-and-mitigations)
- [GitHub Agentic Workflows](https://docs.github.com/en/copilot/concepts/agent-capabilities/agent-powered-workflows-and-operations/about-github-agentic-workflows)
- [About rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)
- [Security hardening for GitHub Actions](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions)
- [Dependency review](https://docs.github.com/en/code-security/concepts/supply-chain-security/dependency-review)
- [GitHub blog: How to use evals](https://github.blog/ai-and-ml/github-copilot/how-to-use-evals-to-make-github-copilot-more-effective/)
- [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) · [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)

### Habr

- [Гайд Anthropic по AI-native SDLC](https://habr.com/ru/articles/1076096/)
- [Spec-Driven Development: от vibe coding к продакшену (X5 Tech)](https://habr.com/ru/companies/X5Tech/articles/995466/)
- [Что такое OpenSpec? Полный гайд по SDD (Haulmont)](https://habr.com/ru/companies/haulmont/articles/1085536/)
- [Как мы 3+ года пытались подружить AI с разработкой (Синимекс)](https://habr.com/ru/companies/cinimex/articles/1088534/)
- [Внедрение SDD в AI-first разработку без бюрократии](https://habr.com/ru/articles/1116770/)
- [Handoff-driven development](https://habr.com/ru/articles/1055460/)
- [SDD в организации и в Solo-проекте](https://habr.com/ru/articles/1106266/)
- [Устав и летопись кодинг-агентов](https://habr.com/ru/articles/1066590/)
- [Как собрать семантику проекта для кодового агента](https://habr.com/ru/articles/1086842/)
- [ИИ-агент ослабляет 20% старых тестов: что даёт храповик](https://habr.com/ru/articles/1114748/)
- [Оркестратор для кодинг-агентов (Сбер)](https://habr.com/ru/companies/sberbank/articles/1088632/)
- [После Copilot: AI-Native SDLC (Диасофт)](https://habr.com/ru/companies/diasoft_company/articles/1086694/)
- [Анализ AI-Disrupt PDLC от Сбера](https://habr.com/ru/articles/1088872/)
- [AI-Disrupt PDLC и полный цикл ценности](https://habr.com/ru/companies/oleg-bunin/articles/1077982/)
- [SDD наоборот: SlimSpec](https://habr.com/ru/articles/1098516/)
- [Обзор SDD+ фреймворков](https://habr.com/ru/articles/985990/)
