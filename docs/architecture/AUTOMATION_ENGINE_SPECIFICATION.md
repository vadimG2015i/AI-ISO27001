# Universal Automation Engine — Техническая спецификация

> **Статус:** целевая архитектурная и функциональная спецификация; не является утверждением, что движок уже реализован.
> **Тип изменения:** расширение существующей платформы AI-ISO27001, а не её переписывание.
> **Архитектурная позиция:** собственный Python-native execution engine; сторонний workflow/orchestration engine не используется как ядро продукта.
> **Начальный пользовательский интерфейс:** существующий Streamlit, если аудит текущего UI подтвердит совместимость.
> **Начальное хранилище:** существующая SQLAlchemy 2.x / SQLite инфраструктура, если аудит текущего подключения и миграций подтвердит её пригодность.
> **Дата:** 2026-11-21.
> **Связанные документы:** `ARCHITECTURE.md`, `DATABASE.md`, `SECURITY.md`, `TESTING.md`, `AI_PIPELINE.md`, `PHASE2_SPECIFICATION.md`, `PHASE3_SPECIFICATION.md`.

---

> **STATUS RECONCILIATION / СВЕРКА СТАТУСА (documentation reconciliation).**
> This is the **target** specification. It is **not** a claim that the engine is fully built.
> The split below is authoritative; code-verified detail lives in
> [`../IMPLEMENTATION_STATUS.md`](../IMPLEMENTATION_STATUS.md) and the plan in
> [`../MASTER_ROADMAP.md`](../MASTER_ROADMAP.md).
>
> - **Current implementation (Implemented):** core contracts & registry, workflow definition /
>   DAG validation / compilation, sequential executor, ISO task handlers (extraction → preparation →
>   chunking; analysis needs a registered analyzer), LLM layer (`FakeLLMClient`, `OpenAIAdapter`),
>   Automation Service Layer (auth/RBAC/isolation), DB persistence of runs, workflow history,
>   concurrency isolation, recovery/reconciliation, Automation Center UI. Milestones 6.1–6.5 and the
>   as-built part of 6.6.
> - **Planned (specified, not implemented):** worker/queue runtime with claim/lease (6.3), schedules
>   & domain events (6.6), controlled parallelism & advanced nodes (6.7), external integrations &
>   trusted plugin packs (6.8), production hardening (6.9). `RetryPolicy` is declared but not executed.
> - **Deferred:** distributed workers (Celery/Redis/Temporal), LangGraph, automatic handler
>   re-execution on recovery.
>
> Раздел 20 (milestones) ниже описывает **целевой** план; фактический статус — в
> `IMPLEMENTATION_STATUS.md`.

---

## 1. Назначение

Цель Universal Automation Engine — добавить в AI-ISO27001 самостоятельную, расширяемую подсистему исполнения автоматизаций, которая позволяет описывать, запускать, контролировать и расширять многошаговые процессы через веб-интерфейс и программные интерфейсы.

Движок должен стать общим механизмом оркестрации задач для существующего ISO 27001 функционала и будущих отраслевых модулей. Он не заменяет доменные сервисы, обработчики документов, AI-пайплайн, модели данных или механизмы безопасности приложения. Он координирует их вызов.

Ключевой результат: новую автоматизацию можно добавить как зарегистрированный тип задачи или новый workflow, не переписывая исполнительное ядро и не копируя бизнес-логику существующих сервисов.

## 2. Основное архитектурное решение

### 2.1. Собственный движок

Ядро автоматизации разрабатывается внутри проекта на Python. Оно отвечает за:

- регистрацию и обнаружение типов задач;
- описание и валидацию workflow;
- планирование порядка выполнения;
- запуск и координацию задач;
- хранение состояний и истории запусков;
- обработку ошибок, retries, отмены и восстановления;
- разграничение прав и аудит;
- предоставление API для Streamlit и будущих интерфейсов.

### 2.2. Что не является целью

В качестве обязательной основы исполнения не внедряются n8n, Temporal, Airflow, Prefect, Celery, Camunda или иной внешний workflow/task orchestration product. Это не запрещает использовать специализированные библиотеки, уже принятые в проекте, либо небольшие технические зависимости для парсинга, валидации, API, БД и форматов данных. Ни одна сторонняя библиотека не должна подменять собой наш реестр задач, модель workflow, журнал состояний и контроль доступа.

### 2.3. Эволюционное развитие

Существующая функциональность AI-ISO27001 продолжает работать. Automation Engine добавляется рядом отдельным модулем. Стабильные бизнес-операции существующих сервисов постепенно оборачиваются в automation tasks. Движок не должен заставлять все вызовы приложения выполняться через workflow: прямой вызов доменного сервиса остаётся допустимым.

---

## 3. Цели и не-цели

### 3.1. Цели

1. Создать единый контракт исполнения задач.
2. Поддержать версионированные workflow с зависимостями между узлами.
3. Обеспечить надёжное сохранение состояний запусков и шагов.
4. Реализовать ручной запуск из веб-интерфейса как первый trigger.
5. Обеспечить изоляцию workflow и запусков по проектам и пользователям.
6. Подключить существующие ISO-сервисы как задачи без дублирования их бизнес-логики.
7. Заложить совместимую основу для расписаний, событий, очередей, параллельного исполнения и отраслевых plugin packs.
8. Обеспечить наблюдаемость: состояние, журнал, длительность, результат и понятные ошибки каждого шага.
9. Поддержать работу без внешних AI/API по умолчанию.

### 3.2. Не-цели MVP

В первую поставку не входят:

- произвольное исполнение Python-кода, загруженного пользователем;
- визуальный drag-and-drop редактор сложного уровня;
- распределённый кластер worker-ов;
- гарантированное exactly-once исполнение внешних side effects;
- полноценная SaaS multi-tenant платформа и биллинг;
- универсальная интеграционная витрина сотен сторонних приложений;
- собственный язык программирования или произвольные циклы в workflow;
- перенос всех существующих бизнес-процессов на новый движок;
- переписывание Streamlit, базы данных или всего service layer.

Эти возможности могут быть добавлены отдельными milestones после проверки MVP.

---

## 4. Совместимость с существующей архитектурой AI-ISO27001

### 4.1. Базовые принципы совместимости

Движок должен соблюдать существующие архитектурные границы приложения:

- Streamlit — presentation layer, а не исполнитель фоновых задач.
- Доменные сервисы остаются единственным местом реализации бизнес-правил ISO, документов, рисков, SoA и других предметных областей.
- SQLAlchemy/Repository/Unit of Work используются согласно уже принятому в проекте контракту.
- `Project` и текущая RBAC/project isolation модель остаются источником области доступа.
- `AuditLogger` и существующий аудит должны использоваться там, где это соответствует текущему контракту; новый механизм событий движка не должен создавать противоречащие записи.
- AI output остаётся недоверенным черновиком и не получает полномочий на human approval.
- Отсутствие информации не интерпретируется движком как несоответствие.

### 4.2. Обязательная инвентаризация перед кодированием

Первый агент обязан проверить актуальный repository state и зафиксировать:

1. реальные package paths и соглашения именования;
2. текущий способ создания SQLAlchemy Session и владение транзакциями;
3. фактическую RBAC-модель и способ повторной проверки сессии;
4. текущую стратегию схемы БД и миграций;
5. какие document/AI/ISO services реально реализованы, а какие содержат заглушки;
6. текущие audit/event/logging utilities;
7. принятый Streamlit routing/page pattern;
8. уже существующие фоновые процессы, CLI entry points или worker abstractions.

Документы описывают целевое и историческое состояние на разные даты. Агент не должен считать каждую описанную функцию реализованной только потому, что она присутствует в спецификации. Фактический код — источник статуса реализации.

### 4.3. Предлагаемая граница пакета

Предлагаемый package boundary:

```text
src/iso_assistant/automation/
    __init__.py
    contracts.py          # task/workflow/context DTO and protocols
    registry.py           # task type registration and lookup
    definitions.py        # workflow definition parsing and validation
    compiler.py           # dependency validation and execution plan
    engine.py             # run orchestration
    executor.py           # task attempt execution
    worker.py              # persisted queue polling / worker loop
    scheduler.py           # future schedule trigger support
    state_machine.py       # legal workflow/task transitions
    repository.py         # automation persistence operations
    events.py              # execution event records
    errors.py              # typed automation exceptions
    policies.py            # retry, timeout and execution policies
    tasks/                 # trusted first-party task implementations
```

Это целевая структура, а не требование создать каждый файл заранее. Перед созданием агент сверяет её с текущими package conventions и может предложить небольшую корректировку через ADR. Нельзя размазывать orchestration logic по `ui/`, `domain_config.py` или доменным сервисам.

---

## 5. Высокоуровневая архитектура

```text
┌────────────────────────────────────────────────────────────────────┐
│                         Presentation Layer                          │
│              Streamlit Automation Center (MVP)                      │
│      Workflow Catalog | Editor | Run Monitor | Run History           │
└───────────────────────────────┬────────────────────────────────────┘
                                │ application service/API calls
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│                  Automation Application Layer                       │
│ WorkflowService | RunService | ValidationService | AccessPolicy     │
└───────────────────────────────┬────────────────────────────────────┘
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│                    Universal Automation Engine                      │
│ Registry | Compiler | State Machine | Execution Coordinator         │
│ Retry Policy | Cancellation | Recovery | Event Journal              │
└───────────────────────────────┬────────────────────────────────────┘
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│                         Worker Runtime                              │
│ Claim Run → Resolve Ready Tasks → Execute → Persist Result          │
│ Lease/Heartbeat → Retry/Fail/Recover                                │
└───────────────────────────────┬────────────────────────────────────┘
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│                       Task Plugin Registry                          │
│ Document Tasks | AI Tasks | ISO Tasks | Notification Tasks           │
│ Future: Finance | Manufacturing | Logistics | Custom Trusted Packs  │
└───────────────────────────────┬────────────────────────────────────┘
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│                    Existing Application Services                    │
│ Document Service | AI Pipeline | Gap/Risk/SoA Services | Integrations│
└───────────────────────────────┬────────────────────────────────────┘
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│             SQLAlchemy / SQLite + File Storage + Audit               │
│ Definitions | Runs | Task Runs | Attempts | Events | Artifact Refs   │
└────────────────────────────────────────────────────────────────────┘
```

Движок должен быть независим от Streamlit. Закрытие или перезагрузка браузера не должны останавливать уже принятый к исполнению workflow.

---

## 6. Основные понятия и сущности

### 6.1. Automation Task

Task — минимальная зарегистрированная единица работы. Она имеет уникальный `task_type`, версию, описание, input schema, output schema, категорию, требуемые права и обработчик.

Примеры типов:

- `document.validate`;
- `document.extract`;
- `document.normalize`;
- `ai.analyze_document`;
- `iso.map_evidence`;
- `iso.create_gap_draft`;
- `iso.calculate_risk`;
- `notification.create_in_app`.

Список является примером каталога. Реестр содержит только задачи, реально реализованные и зарегистрированные в коде.

### 6.2. Task Plugin

Plugin — доверенная реализация одного или нескольких task types. В MVP plugins — Python-код, поставляемый вместе с приложением и зарегистрированный явно. Загрузка и исполнение произвольного Python-кода из UI/БД запрещены.

### 6.3. Workflow Definition

Workflow — версионированное описание графа задач, их параметров и зависимостей. Опубликованная версия неизменяема. Изменение workflow создаёт новую версию; старые запуски сохраняют ссылку на исходную версию.

### 6.4. Workflow Run

Run — конкретный экземпляр запуска определённой версии workflow в рамках проекта и инициатора. Run сохраняет snapshot входных параметров, применённые версии задач/конфигурации и итоговый статус.

### 6.5. Task Run / Attempt

`TaskRun` — выполнение конкретного узла workflow в рамках `WorkflowRun`. `TaskAttempt` — отдельная попытка исполнения этого узла; retries не должны стирать историю предыдущих попыток.

### 6.6. Execution Context

Контекст выполнения содержит `run_id`, `task_run_id`, `project_id`, `actor_user_id`, `correlation_id`, idempotency key, разрешённые сервисы и cancellation signal. Контекст не должен содержать пароль, raw bearer token или неограниченный root-доступ к инфраструктуре.

---

## 7. Контракт задачи

### 7.1. Минимальный интерфейс

Целевой интерфейс должен быть простым и типизированным. Допускается `Protocol` или `ABC` — выбрать один подход и использовать последовательно.

Концептуальный пример:

```python
class AutomationTask(Protocol):
    task_type: ClassVar[str]
    version: ClassVar[str]
    title: ClassVar[str]
    description: ClassVar[str]
    input_model: ClassVar[type[BaseModel]]
    output_model: ClassVar[type[BaseModel]]
    required_permissions: ClassVar[tuple[str, ...]]

    def execute(
        self,
        context: "TaskExecutionContext",
        params: BaseModel,
    ) -> BaseModel:
        ...
```

Это концептуальный контракт, не готовый к копированию без проверки Pydantic version и текущих typing conventions проекта.

### 7.2. Требования к реализации задачи

Каждая задача обязана:

1. объявить стабильный `task_type` и версию;
2. иметь Pydantic input/output models;
3. валидировать вход до side effects;
4. проверять проектную область и требуемые права;
5. выполнять только заявленную операцию;
6. возвращать структурированный результат или типизированную ошибку;
7. поддерживать idempotency для повторного исполнения;
8. не скрывать side effects и не выполнять неявный запуск других workflow;
9. не вызывать Streamlit API;
10. не читать произвольные пути и секреты вне разрешённого контекста.

### 7.3. Запрет произвольного исполнения

Запрещены `eval`, `exec`, shell command от пользовательских строк, динамическая загрузка неподписанных Python modules, произвольные SQL snippets и выполнение загруженных пользователем скриптов. Позже пользовательские расширения могут подключаться через отдельный контролируемый механизм установки доверенных пакетов, но не через workflow definition.

---

## 8. Workflow Definition и модель исполнения

### 8.1. Формат определения

Workflow хранится как версионированный структурированный JSON/JSON-compatible object. Пользователь не редактирует Python-код. Параметры узлов валидируются по input schema зарегистрированной задачи.

Пример концептуального определения:

```json
{
  "schema_version": 1,
  "name": "Document review",
  "description": "Validate and analyze a project document",
  "trigger": {"type": "manual"},
  "nodes": [
    {
      "id": "validate_document",
      "task_type": "document.validate",
      "task_version": "1.0.0",
      "inputs": {"document_id": "<document-id>"},
      "depends_on": []
    },
    {
      "id": "analyze_document",
      "task_type": "ai.analyze_document",
      "task_version": "1.0.0",
      "inputs": {"document_id": "<document-id>"},
      "depends_on": ["validate_document"]
    }
  ],
  "failure_policy": "STOP_REMAINING"
}
```

Пример показывает форму данных; значения в угловых скобках — placeholders, а не допустимые runtime значения.

### 8.2. Правила валидации workflow

До публикации и запуска выполняются проверки:

- `schema_version` поддерживается;
- все node IDs уникальны внутри workflow;
- все `task_type` зарегистрированы и доступны;
- заданная версия задачи совместима с definition;
- входы каждого узла проходят Pydantic validation;
- все `depends_on` ссылаются на существующие узлы;
- циклические зависимости запрещены;
- workflow содержит хотя бы один исполняемый узел;
- project scope и требуемые permissions определены;
- отсутствуют секреты и raw credentials в JSON;
- размер definition ограничен конфигурацией.

В MVP поддерживаются DAG без циклов и последовательное исполнение в topological order. Условия/ветвления, fan-out/fan-in и параллельное исполнение добавляются отдельными milestones после стабилизации state machine.

### 8.3. Передача результатов

Выход одного узла может передаваться зависимому узлу только через объявленные output fields. Не допускается неявная подстановка произвольных объектов Python, ORM entities или сериализованных сессий. Для крупных документов, файлов и результатов используется ссылка на artifact/document record, а не копирование бинарных данных в workflow JSON.

---

## 9. Жизненный цикл Workflow и Task

### 9.1. Состояния Workflow Run

Целевой минимальный набор:

- `QUEUED` — запуск принят и сохранён, ещё не исполняется;
- `RUNNING` — есть активный worker lease;
- `WAITING_APPROVAL` — ожидает ручного подтверждения (реализуется отдельным milestone);
- `SUCCEEDED` — все обязательные узлы успешно завершены;
- `FAILED` — запуск завершился невосстановимой ошибкой;
- `CANCEL_REQUESTED` — запрошена отмена;
- `CANCELLED` — исполнение безопасно остановлено;
- `PARTIALLY_FAILED` — разрешённая политикой часть графа завершилась успешно, часть — с ошибкой (не включать в MVP, пока semantics не утверждены).

### 9.2. Состояния Task Run

- `BLOCKED` — ожидает зависимостей;
- `READY` — все обязательные зависимости завершены;
- `RUNNING` — активная попытка;
- `RETRY_WAIT` — ожидает следующую попытку;
- `SUCCEEDED` — задача успешно выполнена;
- `FAILED` — исчерпаны retries или ошибка невосстановима;
- `SKIPPED` — узел пропущен по формально определённой policy;
- `CANCELLED` — задача отменена до/во время выполнения;
- `WAITING_APPROVAL` — ожидает human approval, когда этот node type будет реализован.

### 9.3. Состояния и переходы

Все переходы должны быть централизованы в state machine. UI, task plugin и repository не могут произвольно присваивать status.

Минимальные переходы Run:

```text
QUEUED -> RUNNING -> SUCCEEDED
                  -> FAILED
                  -> WAITING_APPROVAL -> RUNNING / CANCELLED
QUEUED -> CANCELLED
RUNNING -> CANCEL_REQUESTED -> CANCELLED
```

Каждый переход сохраняет timestamp, actor/system worker, reason и correlation ID. Недопустимый переход вызывает типизированную ошибку и не изменяет БД.

---

## 10. Execution Engine и Worker Runtime

### 10.1. Разделение UI и исполнения

Streamlit только создаёт/валидирует/публикует workflow, ставит run в очередь и показывает статус. Длительное выполнение выполняется отдельным worker process/loop/CLI entry point. Закрытие браузера не отменяет queued/running workflow.

### 10.2. Первый runtime

MVP использует DB-backed очередь в текущей БД и один локальный worker process. Worker:

1. атомарно выбирает доступный `QUEUED` run;
2. присваивает lease/worker identity;
3. фиксирует переход в `RUNNING`;
4. выбирает `READY` task node;
5. создаёт attempt;
6. исполняет handler;
7. сохраняет output reference и результат;
8. переводит зависимые узлы в `READY`;
9. завершает run либо фиксирует failure;
10. освобождает lease в терминальном состоянии.

Первый worker не должен запускаться скрытым daemon thread внутри Streamlit. Для разработки допускается foreground CLI command. Production supervision (Windows Service/systemd/container) — отдельная эксплуатационная задача.

### 10.3. Lease и восстановление

Выполнение использует lease с `worker_id`, `lease_token`, `heartbeat_at` и `lease_expires_at`. Параметры lease конфигурируемы и не копируются автоматически из Phase 2 без нагрузочного обоснования.

Правила:

- claim и state transition атомарны;
- тяжелое выполнение не держит длительную SQLite write transaction;
- heartbeat разрешён только текущему владельцу действующего lease;
- expired/revoked lease нельзя продлить задним числом;
- старый worker не может записать результат после утраты lease;
- stale run переводится в диагностируемое состояние и может быть безопасно повторно запущен по policy;
- recovery не может маркировать незавершённую работу как успешную.

Использовать согласованные с проектом SQLite WAL, foreign key enforcement, UTC timestamp convention и `BEGIN IMMEDIATE` там, где это оправдано конкретной транзакцией. Не держать глобальную DB Session и не разделять SQLAlchemy Session между threads.

### 10.4. Transaction boundaries

Минимальные транзакционные границы:

- **Transaction A — Claim:** короткая транзакция, атомарно резервирующая Run/TaskRun и lease.
- **Execution — вне долгой write transaction:** task handler выполняет вычисления/внешние вызовы. Для обращения к доменным сервисам используется scoped DB session/Unit of Work по существующему контракту.
- **Transaction C — Finalize:** короткая транзакция проверяет актуальность lease, сохраняет TaskAttempt/TaskRun/Run result и execution event.

Если доменное изменение и задача требуют атомарной записи в одну БД, task handler должен использовать согласованный Unit of Work и не выполнять скрытый commit. Транзакционные границы необходимо явно определить для каждого task plugin.

Для внешних side effects использовать idempotency key и при необходимости transactional outbox. Нельзя обещать exactly-once доставку там, где внешний сервис не поддерживает idempotency.

---

## 11. Идемпотентность, retries и ошибки

### 11.1. Идемпотентность

Exactly-once execution в распределённой системе не заявляется. Целевой контракт — at-least-once execution с защитой от повторного эффекта:

- стабильный `idempotency_key` на node + run + input version;
- task declaration сообщает, является ли операция идемпотентной;
- повторный attempt не должен создавать дубликат документа/риска/уведомления;
- side-effect операции используют deduplication keys или provider-side idempotency;
- завершённый node не запускается повторно без явной retry/replay policy.

### 11.2. Retry policy

Настройки retry задаются для task type либо безопасным override в workflow:

- `max_attempts`;
- base/max delay;
- exponential backoff;
- optional jitter;
- список retryable error categories.

Не повторять автоматически ошибки валидации, авторизации, project isolation и бизнес-отказы. Повторять только явно определённые transient failures (например, ограниченный DB busy или временная недоступность внешнего endpoint), если операция безопасна для повторного выполнения.

### 11.3. Классы ошибок

Минимальные категории:

- `WorkflowDefinitionError`;
- `UnknownTaskTypeError`;
- `TaskInputValidationError`;
- `TaskOutputValidationError`;
- `AutomationPermissionDenied`;
- `ProjectScopeViolation`;
- `InvalidStateTransition`;
- `TaskExecutionError`;
- `TaskTimeoutError`;
- `TaskCancelledError`;
- `LeaseLostError`;
- `RetryExhaustedError`;
- `WorkflowNotFoundError`;
- `WorkflowVersionConflict`;
- `IdempotencyConflict`;
- `AutomationPersistenceError`.

Сообщение пользователю должно быть безопасным и понятным. Stack trace и чувствительные поля доступны только в защищённой диагностике.

---

## 12. Планировщик и триггеры

### 12.1. MVP trigger

Первый релиз поддерживает только явный ручной запуск из Automation Center/API. Это минимизирует риск ошибочного запуска и позволяет проверить lifecycle.

### 12.2. Последующие trigger types

Архитектура должна позволять добавлять:

- `MANUAL`;
- `SCHEDULED`;
- `DOMAIN_EVENT` (например, документ успешно загружен/прошёл анализ);
- `WEBHOOK` (только после отдельной SSRF/authentication/security спецификации);
- `API`.

### 12.3. Scheduler

Scheduler работает в worker/runtime process, а не в браузере и не в Streamlit rerun cycle. Расписания сохраняются в БД с timezone, next_run_at, enabled flag и execution policy. В MVP schedules не активируются, но модель trigger должна быть расширяемой без изменения task contract.

---

## 13. Persistence — целевая модель данных

Точный DDL и миграции оформляются в `DATABASE.md` до production-кода. Ниже — логическая модель, не готовый SQL DDL.

### 13.1. `automation_workflows`

- `id` (UUID, PK);
- `project_id` (FK, NOT NULL для project-scoped workflow);
- `name`, `description`;
- `status` (`DRAFT`, `PUBLISHED`, `ARCHIVED`);
- `created_by`, `created_at`, `updated_at`;
- `current_published_version` или ссылка на активную версию.

### 13.2. `automation_workflow_versions`

- `id` (UUID, PK);
- `workflow_id` (FK);
- `version` (INTEGER);
- `schema_version`;
- `definition_json` (canonical JSON);
- `definition_hash` (SHA-256 canonical representation);
- `created_by`, `created_at`, `published_at`;
- UNIQUE `(workflow_id, version)`.

Опубликованная версия immutable. Изменения производятся только через новую draft/version.

### 13.3. `automation_runs`

- `id` (UUID, PK);
- `project_id` (FK);
- `workflow_version_id` (FK);
- `status`;
- `trigger_type`, `trigger_reference`;
- `initiated_by`;
- `input_json` / `input_hash` (без секретов);
- `idempotency_key`;
- `worker_id`, `lease_token`, `heartbeat_at`, `lease_expires_at`;
- `created_at`, `started_at`, `finished_at`;
- `error_code`, `safe_error_message`;
- `correlation_id`.

UNIQUE для idempotency scope должен быть определён явно, например `(project_id, idempotency_key)` с учётом NULL semantics SQLite.

### 13.4. `automation_task_runs`

- `id` (UUID, PK);
- `automation_run_id` (FK);
- `node_id` (стабильный ID узла внутри workflow version);
- `task_type`, `task_version`;
- `status`;
- `resolved_input_json`, `input_hash`;
- `output_json` или `output_reference`;
- `attempt_count`;
- `started_at`, `finished_at`;
- `safe_error_code`, `safe_error_message`;
- UNIQUE `(automation_run_id, node_id)`.

### 13.5. `automation_task_attempts`

Append-oriented history отдельных попыток:

- `id`;
- `task_run_id`;
- `attempt_number`;
- `worker_id`;
- `started_at`, `finished_at`;
- `status`;
- `input_hash`, `output_reference`;
- `error_code`, sanitized diagnostic.

UNIQUE `(task_run_id, attempt_number)`.

### 13.6. `automation_run_events`

Журнал жизненного цикла:

- `id`;
- `run_id`;
- `task_run_id` nullable;
- `event_type`;
- `actor_type`, `actor_id`;
- `occurred_at` UTC;
- `payload_json` (allowlisted/sanitized fields);
- `correlation_id`.

Это application-level append-only event history, не физически неизменяемое/WORM хранилище. Для требований tamper resistance нужны отдельные инфраструктурные механизмы.

### 13.7. Future tables

`automation_schedules`, `automation_triggers`, `automation_approvals`, `automation_artifacts`, plugin installation metadata — только по мере реализации соответствующих milestones.

### 13.8. DB integrity

- FK и project ownership constraints;
- CHECK для статусов/положительных attempt number/допустимых timestamps;
- UNIQUE для versions, node IDs within run и attempt numbers;
- индексы для worker polling (`status`, `lease_expires_at`, `created_at`), project history и workflow versions;
- timestamps в согласованном UTC convention;
- не хранить большие бинарные результаты в JSON column;
- сохранять audit/history snapshots при архивировании/удалении согласно существующей DB policy.

Поскольку текущая документация указывает `create_all()` и schema compatibility checks, но не подтверждает автоматические миграции, агент обязан сначала проверить актуальную миграционную стратегию. Не полагаться на `create_all()` как на миграцию существующей production DB. Каждое schema change должно иметь явный migration/backup/rollback plan в соответствии с текущим механизмом проекта.

---

## 14. Plugin Registry и расширяемость

### 14.1. Регистрация

В MVP registry собирает first-party tasks явно при старте приложения/worker. Каждая регистрация проверяет:

- уникальность `task_type + version`;
- наличие input/output schema;
- наличие execute handler;
- совместимость версии runtime/plugin API;
- разрешённый permission set;
- корректность metadata.

### 14.2. Metadata task

Минимально:

- `task_type`;
- `version`;
- `name`, `description`, `category`;
- `input_schema`;
- `output_schema`;
- `required_permissions`;
- `idempotency_mode`;
- `timeout_policy`;
- `retry_policy`;
- `sensitive_input_fields` / redaction metadata;
- supported trigger/execution capabilities.

### 14.3. Версионирование

Опубликованный workflow фиксирует точную версию task plugin. Обновление plugin не должно незаметно менять поведение старых run. Удаление task version запрещено, пока на неё ссылается сохранённая workflow version/run history, если не выполнена явная archival policy.

### 14.4. Отраслевые пакеты

Первая task collection — ISO 27001. В перспективе:

- document management;
- finance operations;
- manufacturing/quality;
- logistics/warehouse;
- healthcare administration;
- custom trusted enterprise packs.

Отраслевые пакеты не получают отдельное ядро исполнения. Они регистрируют свои task types и workflow templates поверх общего контракта.

---

## 15. Безопасность и governance

### 15.1. Identity и access control

- Использовать существующую identity/session/RBAC архитектуру после её фактической проверки.
- Workflow принадлежит проекту; все связанные runs/tasks/events должны сохранять project scope.
- Разрешения проверяются при просмотре, редактировании, публикации, запуске, отмене, retry и human approval.
- Права проверяются повторно в момент исполнения task, а не только в момент постановки в очередь.
- Worker не использует привилегии произвольного глобального администратора вместо actor/project-scoped context.
- При отзыве пользователя/членства queued run должен быть остановлен или отклонён по явно определённой политике; нельзя продолжать защищённые действия с устаревшим контекстом.

Матрица permissions должна быть согласована с действующими ролями, а не вводить параллельную несовместимую RBAC систему.

### 15.2. Secrets

- API keys/passwords не хранятся в workflow definition, task inputs/outputs, audit payload или обычных логах.
- Workflow содержит `secret_reference`, не значение секрета.
- Доступ к secret resolver ограничен task type и project scope.
- Начальный secret backend должен быть выбран после аудита текущих конфигурационных механизмов; plaintext secrets в SQLite не допускаются без явного security design.

### 15.3. AI safety

- Инструкции внутри документов/внешнего содержимого — данные, а не команды для automation engine.
- AI tasks используют схемы и валидаторы; output не может сам зарегистрировать plugin, изменить права, опубликовать workflow или одобрить риск.
- Human approval — отдельное действие авторизованного пользователя с комментарием и audit event.
- Внешний AI provider не используется без явного opt-in и соответствующей data policy. Offline/mock remains default where consistent with current provider design.

### 15.4. Network и интеграции

Любые future webhook/HTTP tasks требуют allowlist, timeout, TLS verification, redirect policy, SSRF protection, secret redaction, rate limit и audit. Пользовательский ввод не должен напрямую превращаться в произвольный URL, shell command или filesystem path.

### 15.5. Audit

Фиксировать как минимум: workflow created/updated/published/archived, run queued/started/finished/cancelled, task attempt, retry, manual approval, permission denial, configuration change. Audit event включает actor, project, action, entity, timestamp, reason/context и correlation ID. Не заявлять физическую неизменяемость SQLite audit log.

---

## 16. Web UI — Automation Center

### 16.1. MVP screens

В существующем Streamlit UI добавить отдельную область Automation Center, используя текущий navigation pattern:

1. **Workflow Catalog** — список workflow проекта, статус, версия, владелец, дата изменения.
2. **Workflow Details** — описание, опубликованная версия, permissions, trigger type.
3. **Workflow Editor (MVP)** — формы/табличный редактор узлов, параметров и зависимостей; drag-and-drop не является блокирующим условием.
4. **Validation** — список schema/permission/dependency errors до публикации.
5. **Run Confirmation** — ввод параметров и подтверждение запуска.
6. **Run Monitor** — состояние workflow/task node, время начала, длительность, attempts, безопасная ошибка.
7. **Run History** — история запусков конкретного workflow/project.
8. **Task Catalog** — доступные зарегистрированные task types, описание и input fields.

### 16.2. UI constraints

- UI не содержит бизнес-логику задач и не импортирует task handler для прямого вызова `execute()`.
- Все действия идут через application services.
- UI refresh/rerun не запускает повторно worker operation.
- Кнопка Run создаёт persisted `QUEUED` record и idempotency key.
- Закрытие браузера не отменяет run.
- Stack traces, секреты, raw prompts и чувствительные output fields не показываются обычному пользователю.

### 16.3. Future visual editor

После стабилизации definition schema можно добавить node canvas/drag-and-drop. Это не должно менять workflow JSON contract или engine runtime. UI editor — один из клиентов, не владелец формата workflow.

---

## 17. Интеграция с ISO 27001 модулем

Automation Engine не переписывает текущие Document/Gap/Risk/SoA services. Он вызывает их через тонкие task adapters.

Примеры будущих задач:

- `iso.document.validate` — валидирует доступность документа и extraction status;
- `iso.document.analyze` — запускает существующий документный analysis use case, если он реализован и стабилен;
- `iso.evidence.map` — вызывает ControlMappingService;
- `iso.gap.create_draft` — вызывает GapAnalysisService;
- `iso.risk.create_draft` — вызывает RiskService;
- `iso.soa.check` — вызывает SoA service.

Перед регистрацией любого task adapter агент проверяет фактическую готовность use case и его DB transaction/auth contract. Если доменная функция — заглушка/NotImplementedError, task нельзя регистрировать как работающий; допускается только явно помеченный not-available catalog state либо сначала завершить доменную функцию отдельной задачей.

### 17.1. Первый end-to-end workflow

Первый примерный workflow — `Document Processing Workflow`:

1. Проверить доступность документа в проекте.
2. Проверить `extraction_status` и допустимость формата.
3. Выполнить уже существующую обработку/анализ документа, если соответствующий use case подтверждён.
4. Сохранить ссылку на результат и метаданные запуска.
5. Показать пользователю итог и требуемые ручные действия.

Фактический состав первых узлов выбирается после capability inventory. Не создавать фиктивные task handlers только для демонстрации конструктора. Если полноценный document AI pipeline ещё не завершён, первый MVP workflow может использовать небольшие уже работающие use cases и mock task для инженерных тестов, явно помеченный как demo/test-only.

---

## 18. Наблюдаемость и эксплуатация

Каждый run/task должен иметь:

- уникальный ID;
- project_id и actor reference;
- correlation ID;
- workflow version / task version;
- created/started/finished timestamps;
- execution duration;
- attempt count;
- state transition history;
- sanitized error category/message;
- output/artifact reference.

Логи — structured (JSON-compatible) с redaction. Не писать полный документ, prompt, token, password или secret в стандартный лог.

Для worker предусмотреть понятные lifecycle logs: started, claimed run, task started, heartbeat, task result, lease lost, retry scheduled, run completed/failed. Health/status command должен показывать worker identity и последнюю активность без раскрытия секретов.

---

## 19. Тестовая стратегия и quality gates

### 19.1. Unit tests

- registry: duplicate task type/version, unknown task, version mismatch;
- schema validation input/output;
- workflow graph: missing dependency, duplicate node, cycle, unsupported schema version;
- state machine: legal/illegal transitions;
- idempotency key generation and conflict;
- retry policy (retryable vs permanent);
- sanitized error/result serialization;
- cancellation policy.

### 19.2. Persistence/integration tests

- workflow create/edit/publish/version immutability;
- run and task-run persistence;
- run/task lifecycle transitions;
- dependency ordering;
- output reference propagation;
- DB rollback on persistence/audit failure;
- stale lease recovery;
- two workers racing to claim one run;
- duplicate manual requests/idempotency;
- project isolation;
- user/session revalidation before execution;
- history retention when workflow/project is archived.

Concurrency tests must use temporary file-based SQLite with independent connections, not rely solely on single-connection `:memory:` DB behavior.

### 19.3. Plugin contract tests

Каждый plugin должен проходить общий contract test suite:

- valid input executes;
- invalid input rejected before side effect;
- output matches declared schema;
- permission check enforced;
- project scope enforced;
- retry/idempotency declarations respected;
- sensitive values redacted;
- no hidden commit/transaction leak;
- repeat execution does not duplicate side effects.

### 19.4. Security tests

Обязательны negative scenarios: unauthorized run/list/read/edit/publish/cancel/retry, cross-project node input, revoked/expired session, privilege revocation between queue and execution, secret leakage, arbitrary code/path/URL injection, prompt injection via task data.

### 19.5. Run policy

- После локального изменения — запускать только затронутые тесты.
- После завершения компонента — запускать его unit + integration suites.
- Полный pytest — на milestone acceptance и перед release candidate, а не после каждой правки.
- Не ослаблять правила безопасности ради зелёного статуса тестов.
- Исторические результаты тестов не считать доказательством для изменённого кода; использовать фактические логи текущего запуска.

---

## 20. План реализации (milestones)

### 6.0 — Repository & Capability Inventory

- Снять текущую структуру модулей/сервисов/DB/Streamlit.
- Список реально работающих use cases и заглушек.
- Проверить auth/RBAC/session revalidation и DB transaction patterns.
- Подготовить ADR: module boundary, worker entrypoint, DB schema/migration path, task contract.
- Не менять production code до принятия inventory/ADR.

**Выход:** `AUTOMATION_ENGINE_ARCHITECTURE_DECISIONS.md` + capability matrix.

### 6.1 — Core Contracts & Registry

- Task protocol/base contract.
- Task metadata and Pydantic schemas.
- Explicit registry.
- Workflow definition schema/version.
- Graph validation and deterministic topological ordering.
- Unit tests for all contracts.

**Выход:** можно зарегистрировать тестовую задачу, описать workflow и валидировать его без запуска.

### 6.2 — Persistence & State Machine

- Workflow/version/run/task run/attempt/event persistence.
- Explicit schema migrations/backup/rollback.
- Central state machine.
- Idempotency keys.
- Audit event integration.

**Выход:** workflow можно сохранить/опубликовать, run может быть создан и прослежен в БД без worker execution.

### 6.3 — Sequential Execution Runtime

- DB-backed queue.
- Worker CLI/process, независимый от Streamlit.
- Claim/lease/heartbeat/recovery.
- Sequential DAG executor.
- Retry, cancellation request и terminal state handling.
- Contract test demo tasks.

**Выход:** manual workflow с несколькими зависимыми задачами выполняется, сохраняет state и переживает перезапуск worker безопасным образом.

### 6.4 — First ISO Task Pack

- Capability inventory of existing services.
- Добавить adapters только для подтверждённых рабочих use cases.
- Первичный документный workflow.
- Ссылки на бизнес-результаты, не дублирование данных и логики.

**Выход:** минимум один полезный ISO workflow выполняется через engine и даёт тот же доменный результат, что прямой service call.

### 6.5 — Automation Center UI

- Workflow catalog/details.
- Формовый editor.
- Input validation and publish.
- Manual run.
- Run monitor/history/log.
- Access control using existing RBAC.

**Выход:** пользователь проекта может создать/опубликовать/запустить разрешённый workflow и увидеть результат через браузер.

### 6.6 — Schedules & Domain Events

- Persisted schedules/timezone.
- Domain event contracts/outbox or reliable dispatch.
- Deduplication and trigger security.

**Выход:** workflow может стартовать по расписанию/разрешённому событию без участия открытого браузера.

### 6.7 — Controlled Parallelism & Advanced Nodes

- Parallel execution with configurable worker limit.
- Conditions/branching/fan-in.
- Waiting for approval and resume.
- Per-node timeout and cancellation.
- Recovery/lease race tests.

**Выход:** сложные DAG выполняются предсказуемо, а пользователь видит статус каждой ветки.

### 6.8 — External Integrations & Trusted Plugin Packs

- Webhooks/API connectors with SSRF protections.
- Trusted plugin packaging/version compatibility.
- External secret providers.
- First non-ISO sample pack (например, базовые складские/операционные задачи) как proof of extensibility.

**Выход:** подключение нового plugin pack не требует изменения core executor.

### 6.9 — Production Hardening

- Load/performance limits.
- Backup/restore and retention.
- Worker supervision and health checks.
- Operational runbooks.
- Security review and release checks.

**Выход:** documented deployment/upgrade/recovery model для целевого типа установки.

---

## 21. Разделение работы между агентами

Агенты могут работать параллельно только по непересекающимся областям и после согласования contracts. Один агент владеет общими интерфейсами и DB schema; другие не меняют их одновременно.

| Агент/роль | Ответственность | Не должен делать |
|---|---|---|
| Architecture Agent | Inventory, ADR, contracts, boundary decisions | Массово менять существующие сервисы |
| Core Engine Agent | Registry, definition validation, state machine, executor | Изменять ISO domain logic и Streamlit pages |
| Persistence Agent | Automation models, migrations, repositories | Самостоятельно менять task contract |
| Integration Agent | Адаптеры к существующим доменным use cases | Копировать бизнес-логику внутрь task plugins |
| UI Agent | Automation Center после стабилизации application service API | Исполнять handlers напрямую из Streamlit |
| QA/Security Agent | Контрактные, интеграционные и security tests | Удалять assertions, пропускать security tests ради PASS |

### 21.1. Общий протокол работы агента

Перед изменениями агент обязан:

1. прочитать эту спецификацию и связанные документы;
2. проверить фактический code state;
3. обозначить конкретные файлы-владельцы;
4. не предполагать наличие методов/таблиц по одному только документу;
5. предложить точечные изменения в рамках текущего milestone;
6. сохранить все пользовательские изменения;
7. не выполнять destructive Git operations (`git reset`, `git clean`, `git checkout`);
8. запускать сначала targeted tests, затем полный набор только на milestone gate;
9. показывать реальные команды, exit codes и логи;
10. обновлять статус документации только по фактическим результатам.

Не требуется многократно запускать весь test suite после каждой правки. Но каждый завершённый milestone обязан иметь достаточные targeted и integration tests.

---

## 22. Принципы разработки и ограничения для агентов

- Сначала контракты и границы; затем код.
- Не делать «big bang» rewrite существующего приложения.
- Core не импортирует Streamlit и ISO domain internals напрямую; integrations идут через task adapters.
- Task plugin не может регистрировать себя динамически из пользовательского workflow JSON.
- Не передавать ORM objects, DB sessions или raw credentials между tasks через JSON outputs.
- Не держать долгую SQLite write transaction на время AI/API/file processing.
- Не использовать global mutable DB/session/worker state.
- Не считать retries гарантией exactly-once.
- Не считать application audit log физически неизменяемым.
- Не создавать массовые миграции старых сервисов в рамках первой версии Engine.
- Не менять auth/session contract приложения ради удобства automation tasks.
- Не запускать фоновые задания внутри Streamlit request/rerun lifecycle.
- Не подключать внешнюю автоматизационную платформу вместо собственного движка.
- Не реализовывать параллельные workers до завершения и проверки безопасного single-worker lifecycle.

---

## 23. Открытые архитектурные решения

До milestone 6.2 необходимо утвердить:

1. фактический DB migration mechanism текущего репозитория;
2. DB-backed queue polling strategy и допустимую частоту опроса;
3. worker launch/supervision model на Windows и целевой production OS;
4. максимальную продолжительность задачи и lease/heartbeat defaults;
5. точную transaction ownership модель для task plugins и существующих services;
6. idempotency key scope и retention policy;
7. сериализацию/хранение больших task outputs и artifact references;
8. permission matrix для create/edit/publish/run/cancel/retry/approve;
9. поведение queued runs при отзыве пользователя или project membership;
10. approval node workflow semantics и deadline/escalation;
11. schedule timezone/DST semantics;
12. допустимые внешние connector policies и secret provider;
13. version compatibility policy для опубликованных workflow/task plugins;
14. лимиты на число узлов, размер JSON, attempts, параллельность и execution time.

Открытые решения нельзя заполнять неявными значениями по умолчанию без фиксации в ADR.

---

## 24. Критерии приёмки MVP Automation Engine

MVP считается завершённым только если:

1. Engine запускается независимо от Streamlit.
2. Task registry регистрирует только явно доверенные tasks.
3. Workflow definition валидируется до публикации/запуска.
4. Циклические зависимости и неизвестные task types отклоняются.
5. Workflow versions immutable после публикации.
6. Manual run создаёт persisted run до начала исполнения.
7. Worker исполняет DAG в ожидаемом порядке.
8. Run/task states и attempts сохраняются в БД.
9. Повторный запрос с тем же idempotency key не создаёт дублирующий run.
10. Retry происходит только для разрешённых transient errors.
11. Crash/restart не приводит к ложному SUCCEEDED и позволяет корректное recovery.
12. Истёкший lease не может записать результат старого worker.
13. Cross-project access и запрещённые действия блокируются.
14. Право на выполнение повторно проверяется во время исполнения.
15. Audit event фиксирует ключевые переходы.
16. UI управляет движком только через application services.
17. Есть минимум один реально работающий workflow, интегрированный с существующим ISO use case.
18. Test suite покрывает success, failure, retry, idempotency, crash recovery, authorization и project isolation.
19. Никакой пользовательский workflow не исполняет произвольный код.
20. Документация и фактический код синхронизированы; реализованные и запланированные возможности явно разделены.

---

## 25. Определение готовности и релизные ограничения

- **Prototype:** registry + definition validator + in-process sequential executor; не использовать для критичных операций.
- **MVP:** durable DB-backed runs, worker вне Streamlit, lease/recovery, ручной запуск, наблюдаемость, один ISO workflow, security checks.
- **Production candidate:** проверенные миграции/backup, supervision, retention, load limits, incident/recovery runbooks, security review и повторяемый release test.

Нельзя объявлять engine production-ready на основании одного успешного demo workflow или unit tests executor. Нужны persistence, concurrency/recovery, isolation и operational acceptance.

---

## 26. Итоговая целевая позиция

Universal Automation Engine — отдельная расширяемая capability внутри AI-ISO27001. Существующий ISO-продукт остаётся первым полноценным доменным модулем и продолжает развиваться. Новое ядро постепенно получает ownership за orchestration, lifecycle и monitoring, но не забирает на себя доменные правила.

В результате платформа должна поддерживать:

- прямое использование существующих бизнес-сервисов;
- запуск этих же use cases как automation tasks;
- создание версионированных workflow через Web UI;
- добавление новых trusted task plugins;
- подключение новых отраслевых модулей без переписывания execution core.

Главное правило проекта: **развивать Automation Engine параллельно с AI-ISO27001, интегрируя его постепенно; не ставить развитие продукта на паузу ради преждевременного универсального рефакторинга.**
