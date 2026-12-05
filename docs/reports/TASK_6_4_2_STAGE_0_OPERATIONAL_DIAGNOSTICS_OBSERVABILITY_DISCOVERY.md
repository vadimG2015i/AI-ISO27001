# TASK 6.4.2 — Stage 0 Operational Diagnostics, Logging, Audit, and Observability Discovery

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline: current uncommitted working tree after TASK 6.4.1 Stage 4  
Stage: 0 discovery only. No production code, tests, configuration, dependencies, database schema, or Git state changed.

## 1. Scope and method

This report records read-only discovery for operational diagnostics, logging, audit, workflow observability, health/readiness, correlation, and security/privacy gaps.

The supplied TASK 6.4.2 text is truncated after section 6. Later stage requirements and an exact report path were not available and are not inferred here.

Discovery was limited to source inspection and existing test inspection. No application server, CLI command, test suite, package install, migration, backup/restore, or Git mutation was performed.

## 2. Executive summary

The repository has a working but minimal operational observability baseline:

- Operational logging is standard-library text logging to stdout.
- Audit logging is database-backed and transaction-owned by the caller.
- Security events are stored separately from project-scoped audit records.
- Workflow runs and node runs are persisted with lifecycle, error, lease, heartbeat, and recovery metadata.
- Workflow recovery diagnostics and reconciliation exist as services.
- Database integrity diagnostics exist as a read-only helper.
- AI provider request IDs and optional workflow correlation IDs exist.
- There is no application health/readiness endpoint, no production caller for database diagnostics, no production caller for provider availability checks, and no end-to-end request correlation across UI/CLI, logs, workflow, and AI layers.
- No background worker or separate API server was found; workflow execution is synchronous.

The main Stage 1 candidates are therefore: central logging configuration, correlation propagation, read-only health/readiness surfacing, provider/database diagnostic surfacing, and safer workflow error persistence/display.

## 3. Capability inventory

### 3.1 Operational logging

| Capability | Current state | Evidence |
|---|---|---|
| Logging library | Python standard `logging` | `src/iso_assistant/utils/logger.py:3-25` |
| Output | `StreamHandler(sys.stdout)` | `logger.py:13-20` |
| Format | Plain text: timestamp, level, logger/function/line, message | `logger.py:15-18` |
| Level control | `DEBUG=True` forces `DEBUG`; otherwise `LOG_LEVEL`, unknown values fall back to `INFO` | `logger.py:22-23`, `src/iso_assistant/config.py:34-39` |
| File sink | None | `logger.py:13-20` |
| Rotation/size limit | None | `logger.py:13-20` |
| Structured/JSON logs | None; module docstring says “Structured logging setup” but implementation is text | `logger.py:1`, `logger.py:15-18` |
| Central logger configuration | No; each module calls `get_logger(__name__)` and receives its own handler if none exists | `logger.py:9-24` |
| Log correlation fields | No request/correlation field in formatter | `logger.py:15-18` |

Operational logging call sites are concentrated in:

- Database lifecycle/schema: `src/iso_assistant/db/connection.py`.
- Authentication: `src/iso_assistant/security/authentication.py`.
- Document ingestion: `src/iso_assistant/services/document_service.py`.
- AI/risk/gap analysis: `src/iso_assistant/ai/ollama_provider.py`, `src/iso_assistant/services/risk_service.py`, `src/iso_assistant/services/gap_analysis.py`, `src/iso_assistant/analysis/engine.py`.
- Reports/exports: `src/iso_assistant/services/assessment_report_service.py`, `src/iso_assistant/services/assessment_report_export_service.py`.
- Workflow persistence: `src/iso_assistant/services/automation_service.py`.

### 3.2 Audit trail

| Capability | Current state | Evidence |
|---|---|---|
| Audit storage | SQLAlchemy `AuditLog` table | `src/iso_assistant/db/models.py:304-320` |
| Audit actions | `AuditAction` enum includes document, assessment, report, risk, SoA, and workflow actions | `src/iso_assistant/constants.py:233-278` |
| Write API | `AuditLogger.log_action(...)` adds a row to the caller transaction and never commits | `src/iso_assistant/security/audit_logger.py:30-68` |
| Transaction ownership | Caller must commit business change and audit row atomically | `audit_logger.py:10-14`, `audit_logger.py:42-46` |
| Read API | `get_entity_history(...)` authorizes, flushes, and returns project-scoped history | `audit_logger.py:70-101` |
| Project isolation | `project_id` is non-null and history is scoped to it | `models.py:310`, `audit_logger.py:92-100` |
| Audit durability | `audit_logs.project_id` FK is `ON DELETE RESTRICT` in the ORM | `models.py:310` |
| Legacy schema risk | Read-only detection of legacy `ON DELETE CASCADE`; no destructive auto-repair | `db/connection.py:199-228`, `394-402` |

Representative audit writers:

- Document upload: `src/iso_assistant/services/document_service.py:245-264`.
- Workflow start/finish: `src/iso_assistant/services/workflow_persistence_observer.py:175-184`, `325-339`.
- Workflow recovery: `src/iso_assistant/services/workflow_recovery_service.py:299-310`.
- Report export/download/failure: `src/iso_assistant/services/assessment_report_export_service.py:176-190`, `295-309`, `358-382`.
- AI risk draft generation: `src/iso_assistant/services/risk_service.py:411-440`.

### 3.3 Security events

Security events are deliberately separate from project-scoped `AuditLog`:

- `SecurityEvent` model: `src/iso_assistant/db/models.py:1130-1165`.
- Event types: `src/iso_assistant/constants.py:149-164`.
- Authentication writes login success/failure, lockout, logout, and password-change events in the same transaction as the identity mutation: `src/iso_assistant/security/authentication.py:151-190`, `250-294`, `377-387`, `489-496`.
- User management and bootstrap write user/membership/role events: `src/iso_assistant/security/user_management.py`, `src/iso_assistant/security/bootstrap.py`.
- Tests verify passwords, hashes, and tokens are absent from security events and logs: `tests/unit/test_authentication.py:681-707`.

### 3.4 Workflow persistence, history, and recovery

| Capability | Current state | Evidence |
|---|---|---|
| Run persistence | `WorkflowRun` records lifecycle, status, timing, error, owner, heartbeat, lease, recovery state | `src/iso_assistant/db/models.py:1168+`, `workflow_persistence_observer.py:151-186` |
| Node persistence | `WorkflowNodeRun` records node status, timing, task IDs, output availability/truncation, error type/message | `workflow_persistence_observer.py:188-296` |
| Transaction strategy | One short transaction per observer callback; rollback and re-raise on error | `workflow_persistence_observer.py:120-127` |
| Observer error isolation | Executor captures observer exceptions as `ObserverError`; workflow status is unchanged | `src/iso_assistant/automation/execution/sequential_executor.py:237-264` |
| Runtime error capture | Handler exceptions become structured `ExecutionErrorInfo`; not re-raised | `sequential_executor.py:188-216`, `289-299` |
| History API | Authorized, project-scoped DTOs; no raw node output content | `src/iso_assistant/services/workflow_history_service.py:198-306` |
| Recovery diagnostics | Read-only classification: `none`/`active`/`interrupted`/`unknown` | `src/iso_assistant/services/workflow_recovery_service.py:89-174`, `207-247` |
| Reconciliation | Conditional, idempotent update with audit record | `workflow_recovery_service.py:268-385` |
| Production recovery caller | No startup, background, or UI caller found outside service delegation | `src/iso_assistant/services/automation_center_service.py:407-444`; no recovery UI in `ui/automation_center.py` |
| Background workers | None found; UI states execution is synchronous and no scheduling exists | `ui/automation_center.py:8-9`, `437-443` |

### 3.5 Database diagnostics and lifecycle

| Capability | Current state | Evidence |
|---|---|---|
| Engine creation | At import time; parent directory created; invalid URL wrapped as `DatabaseConfigurationError` | `src/iso_assistant/db/connection.py:31-43` |
| SQLite PRAGMAs | Foreign keys on, WAL, 5-second busy timeout | `connection.py:20-28` |
| Schema init | `init_db()` creates tables and runs compatibility checks | `connection.py:405-416` |
| Additive migration | Nullable/default-safe columns and `checkfirst=True` tables only | `connection.py:54-196` |
| Strict schema failure | `DatabaseSchemaError` with generic recovery guidance | `connection.py:348-392` |
| Read-only diagnostics | `get_database_diagnostics()` reports integrity, FK check, PRAGMAs, tables, audit FK action, issues | `connection.py:231-278` |
| Production diagnostics caller | None found; only tests call it | `tests/unit/test_task_05_5_db_integrity.py:29-72` |
| Backup/restore helpers | SQLite online backup and controlled file restore helpers exist | `connection.py:291-344` |
| Engine disposal | No application shutdown hook found; tests dispose engines explicitly | tests only |

### 3.6 AI/provider diagnostics

| Capability | Current state | Evidence |
|---|---|---|
| Provider selection | `AIClient` supports explicit `mock` and `ollama`; unsupported providers fail closed | `src/iso_assistant/ai/client.py:25-26`, `149-184` |
| Semantic analyzer | Supports only `ollama`; `mock` is rejected for real analysis | `src/iso_assistant/runtime/composition.py:182-239` |
| Ollama request logging | Start/success/failure logs include provider, operation, request ID, status, duration | `src/iso_assistant/ai/ollama_provider.py:206-316` |
| Ollama error safety | HTTP error detail truncated; no prompt/body logged; exceptions generic | `ollama_provider.py:33-49`, `216-301` |
| Availability check | `is_available()` exists on provider/adapter | `ollama_provider.py:154-166`, `src/iso_assistant/llm/ollama_adapter.py:111-121` |
| Production availability caller | None found; only tests call it | `tests/unit/test_ollama_provider.py:148-169` |
| AI provenance | Request ID, duration, schema/model version stored on AI runs/assessments | `src/iso_assistant/db/models.py:323-353`, `risk_service.py:385-410` |
| Adapter logging | `llm/ollama_adapter.py` defines a logger but has no logging calls in the inspected path | `llm/ollama_adapter.py:25-27` |

### 3.7 Health/readiness

No application health, readiness, or liveness endpoint was found.

- No HTTP API server or route definitions were found.
- Streamlit startup performs `init_db()` and optional baseline seeding: `ui/auth.py:121-143`.
- CLI startup calls `init_db()` before opening a session: `src/iso_assistant/cli.py:126-135`.
- `get_database_diagnostics()` is not wired to startup or UI.
- Provider `is_available()` is not wired to startup or UI.
- No startup check distinguishes “configuration valid” from “database reachable” and “AI provider reachable”.

## 4. Correlation and request tracing assessment

Current identifiers:

| Identifier | Scope | Evidence |
|---|---|---|
| `WorkflowRun.run_id` | One workflow execution | `workflow_persistence_observer.py:151-167` |
| `WorkflowNodeRun.task_run_id` | One node execution | `workflow_persistence_observer.py:188-205` |
| `WorkflowRun.correlation_id` | Optional caller-supplied workflow correlation | `automation_service.py:163-200`, `workflow_persistence_observer.py:91-100` |
| AI `request_id` | One provider generation call | `ollama_provider.py:206-212`, `310-316` |
| `project_id`, `document_id`, `user_id` | Domain isolation and traceability | models/services |

Assessment:

- Workflow correlation is partial but real: the Automation Center UI accepts an optional UUID and history can filter by it (`ui/automation_center.py:212-247`, `293-361`).
- AI request IDs are generated per provider call and persisted as provenance, but they are not propagated from the UI request into workflow logs.
- Operational logs have no request/correlation field.
- There is no end-to-end correlation from UI/CLI action → workflow run → node → AI request → log line.
- Session tokens and credentials are not used as correlation identifiers.

## 5. Error handling and user-facing diagnostics

### 5.1 UI

- Configuration error boundary is generic and does not print the database URL: `ui/app.py:17-24`.
- Authentication/session errors map to generic messages: `ui/auth.py:98-118`.
- Automation Center maps authorization/load/run failures to generic messages and displays workflow error type/message plus observer event/type: `ui/automation_center.py:29-31`, `141-147`, `254-284`.
- UI modules use broad `except Exception` handlers to avoid exposing internals; no UI logger integration was found.

### 5.2 CLI

- Database configuration errors are caught before security imports and printed generically: `src/iso_assistant/cli.py:23-29`.
- Authentication failures are mapped to generic invalid username/password messages: `cli.py:148-156`.
- Database errors in bootstrap are generic: `cli.py:191-196`.

### 5.3 Workflow errors

- Handler exceptions are converted to `ExecutionErrorInfo(exception_type, message, node_id)` and persisted in node/run `error_message`: `sequential_executor.py:289-299`, `workflow_persistence_observer.py:285-288`, `321-323`.
- Observer failures are surfaced as `ObserverError(event_name, node_id, exception_type, message)` without changing workflow status: `observer.py:28-49`, `sequential_executor.py:237-264`.
- The Automation Center displays workflow error type/message and observer event/type, but not observer message: `ui/automation_center.py:269-284`.
- The history API exposes `error_type` and `error_message` in DTOs: `workflow_history_service.py:67-108`.

Privacy implication: workflow error messages are stored and displayed with limited sanitization. If a task handler raises an exception whose message contains document content, a path, or provider detail, that text can reach `WorkflowRun.error_message`, `WorkflowNodeRun.error_message`, or UI history. No central redaction layer was found.

## 6. Security and privacy assessment

### 6.1 Controls observed

- No real secrets found in the inspected code paths.
- Authentication logs contain `user_id`, not passwords, tokens, or hashes: `authentication.py:290`, `384`, `398`, `496`.
- Ollama provider logs do not include prompts or raw response bodies; HTTP error detail is truncated: `ollama_provider.py:33-49`, `206-316`.
- Document persistence failures log error type, not SQL or content: `document_service.py:265-279`.
- Database schema errors use generic guidance without the database URL: `connection.py:370-392`.
- Report export failures log error type and export IDs, not report content: `assessment_report_export_service.py:358-382`.
- UI/CLI authentication and configuration errors are generic.
- Tests cover secret non-disclosure for authentication, configuration, document persistence, and Ollama errors.

### 6.2 Residual risks

1. **Workflow error text persistence**: `str(exc)` is stored in workflow run/node error fields and returned by history DTOs. No allowlist/redaction exists.
2. **Observer error text**: `ObserverError.message` is `str(exc)`; it is not persisted by the observer but is available in the execution result and could be logged by a future caller.
3. **Export cleanup logging**: `assessment_report_export_service.py:198-200` logs the written path on orphan cleanup failure.
4. **Schema/migration exception logging**: `connection.py` uses `logger.exception(...)` for additive table failures; exception text may include database/path details.
5. **No central log redaction**: safety depends on each call site.
6. **No log retention/access policy**: stdout-only logs have no rotation, retention, or access control in the application.

## 7. Existing test coverage

Relevant tests found:

- Authentication secret non-disclosure: `tests/unit/test_authentication.py:681-707`.
- Configuration/schema secret non-disclosure: `tests/unit/test_config_safety.py:118-192`.
- Document DB failure redaction and rollback: `tests/unit/test_document_pipeline.py:502-552`.
- Ollama error non-disclosure: `tests/unit/test_ollama_provider.py:171-188`.
- Workflow persistence success/failure/resolution errors: `tests/unit/test_workflow_persistence.py`.
- Workflow recovery classification/reconciliation/authorization: `tests/unit/test_workflow_recovery_service.py`.
- Database diagnostics: `tests/unit/test_task_05_5_db_integrity.py:29-72`.

Coverage gaps:

- No tests for logging format, level parsing, rotation, or central configuration.
- No tests for end-to-end correlation propagation.
- No tests for health/readiness behavior.
- No tests that `get_database_diagnostics()` is surfaced to an operator.
- No tests that provider availability is surfaced.
- No tests for workflow error-message redaction.
- No live Ollama test in this stage.

## 8. Minimal improvement plan for later stages

Prioritized, minimal, and non-destructive:

1. **Central logging configuration**
   - Keep stdout as the default.
   - Add optional file sink with rotation/size limit.
   - Use a consistent formatter and validate `LOG_LEVEL`.
   - Add a structured/JSON option without changing the audit trail.
   - Add central redaction tests.

2. **Correlation propagation**
   - Reuse the existing optional workflow `correlation_id`.
   - Generate a request ID at the UI/CLI boundary when absent.
   - Include it in operational log records and workflow/AI diagnostics.
   - Do not use session tokens or credentials.

3. **Read-only health/readiness surfacing**
   - Add an operator-visible startup diagnostic that reports database schema/integrity status using `get_database_diagnostics()`.
   - Add a provider readiness check using `is_available()` with explicit configuration/unavailable/model distinctions.
   - Do not add a new API server or background worker in this task.

4. **Workflow error sanitization**
   - Persist/display stable error types and sanitized messages.
   - Keep raw exception details server-side only if needed.
   - Add tests with canary content in handler exceptions.

5. **Operator diagnostics entry point**
   - Expose database and provider diagnostics through an existing CLI/operator path or a minimal read-only command.
   - Do not auto-repair schema or silently fall back to mock.

6. **Regression tests**
   - Add focused tests for logging, correlation, diagnostics surfacing, and error redaction.
   - Run focused and full regression after implementation.

## 9. Constraints and limitations

- TASK 6.4.2 prompt is truncated after section 6; later requirements are unknown.
- No code was changed in Stage 0.
- No tests were run in Stage 0.
- Live Ollama connectivity/model behavior remains unverified.
- No separate API server or background worker exists in the current architecture.
- SQLite is the only implemented database path.
- Permission-specific filesystem failures remain unverified.
- Earlier TASK 6.3.7/6.3.8 closure work remains deferred and outside this task.

## 10. Change confirmation

- No `git reset`, `git checkout`, `git clean`, `git restore`, or `git stash`.
- No commit or push.
- No package installation or dependency version change.
- No database schema or migration change.
- No RBAC, authentication-flow, Automation Core, or workflow-execution change.
- No new health endpoint, correlation mechanism, monitoring tool, or logging implementation.
- All pre-existing uncommitted changes remain in the working tree.