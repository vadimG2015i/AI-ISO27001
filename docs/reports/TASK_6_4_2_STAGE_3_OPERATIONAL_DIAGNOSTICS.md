# TASK 6.4.2 Stage 3 — Operational Diagnostics Service & CLI

## Status

PASS

## 1. Initial Architecture

The application already had:

- `Settings` in `src/iso_assistant/config.py` with validated provider and database settings.
- `get_database_diagnostics()` in `src/iso_assistant/db/connection.py` for read-only SQLite integrity and schema inspection.
- `WorkflowRecoveryService` in `src/iso_assistant/services/workflow_recovery_service.py` for authorized, project-scoped, read-only recovery classification.
- `WorkflowRunRepository` for project-scoped workflow run queries.
- `OllamaAdapter.is_available()` for a bounded, lightweight Ollama availability request.
- A local `argparse` CLI in `src/iso_assistant/cli.py`.
- Correlation-aware logging from Stage 1–2.

## 2. Reused Mechanisms

- `get_database_diagnostics(engine)` is reused directly; no second database check was created.
- `WorkflowRecoveryService.find_unfinished_runs()` is reused for authorization, project scoping, and recovery classification.
- `WorkflowRunRepository.list_runs()` is reused for aggregate status counts.
- `OllamaAdapter.is_available()` is reused for explicit connectivity checks.
- Existing `Settings` validation is reused; diagnostics only inspect already-loaded values.
- Existing CLI parser and error handling are extended, not replaced.
- Existing logging and correlation context are used for safe diagnostic warnings.

## 3. New Components

- `src/iso_assistant/services/diagnostics_service.py`
  - `DiagnosticCheckResult`
  - `DiagnosticReport`
  - `OperationalDiagnosticsService`
- `iso-assistant diagnostics` CLI command with `--check-ai-connectivity`.
- Focused diagnostics service and CLI tests.
- Operational documentation and this report.

## 4. Files Changed or Created

### Source

- `src/iso_assistant/services/diagnostics_service.py` — new read-only diagnostics service.
- `src/iso_assistant/cli.py` — new `diagnostics` command and safe detail printing.

### Tests

- `tests/unit/test_diagnostics_service.py` — service behavior and safety tests.
- `tests/unit/test_diagnostics_cli.py` — CLI output and exit-code tests.

### Documentation

- `docs/deployment/OPERATIONAL_DIAGNOSTICS.md`
- `docs/reports/TASK_6_4_2_STAGE_3_OPERATIONAL_DIAGNOSTICS.md`
- `docs/reports/task_6_4_2/TASK_6_4_2_STAGE_3_DIAGNOSTICS_FULL_SOURCES.md`

## 5. Check Behavior

### `config.settings`

Checks that required settings are present: `app_name`, `database_url`, `upload_dir`, `export_dir`, and `standards_dir`. Missing values produce `FAIL`. No setting values are printed.

### `config.ai_provider`

- `mock` → `WARNING` with `mode=mock`.
- `ollama` with base URL and model → `PASS`.
- `ollama` with missing settings → `FAIL`.
- Unsupported provider → `FAIL` with `supported=false`.

### `database.connection`

Calls the existing `get_database_diagnostics(engine)`. Non-fatal issues produce `WARNING`; integrity, foreign-key, pragma, or table-inspection failures produce `FAIL`. Details include dialect, integrity result, counts, and safe issue identifiers only.

### `workflow.runs`

Without a trusted context and project id, returns `WARNING` and accesses no workflow records. With a trusted context, uses existing recovery diagnostics and repository queries to report status/recovery counts and attention totals. It never loads node outputs and never reconciles.

### `ai.connectivity`

Runs only when `--check-ai-connectivity` is supplied. Mock providers produce `WARNING`; unsupported providers produce `FAIL`; Ollama uses `is_available()` and reports only availability and safe error type.

## 6. Example CLI Output

```text
Operational diagnostics
[PASS] config.settings: Application configuration loaded successfully. (0 ms)
  required_settings_count: 5
[WARNING] config.ai_provider: Mock AI provider is configured for development or testing. (0 ms)
  provider: mock
  mode: mock
[PASS] database.connection: Database connection and read-only integrity checks passed. (12 ms)
  dialect: sqlite
  integrity_check: ['ok']
  foreign_key_check_count: 0
  tables_count: 13
  issues: []
[WARNING] workflow.runs: Workflow diagnostics require an authenticated project context; no workflow records were accessed. (0 ms)
  available: False
Overall: WARNING
```

## 7. Tests

Focused diagnostics and related tests:

- `82 passed in 6.16s` for diagnostics, CLI startup, database integrity, workflow recovery, configuration, and logging.

Final focused diagnostics/CLI run:

- `26 passed in 1.66s`.

Coverage includes structured results, aggregation, valid/mock/unsupported/missing configuration, database success/error/no-side-effects, workflow aggregation/no-change, AI configuration without network, explicit connectivity, timeout/unavailable, CLI exit codes, safe output, and no `init_db`/recovery/workflow writes.

## 8. Full Regression

`1552 passed, 7 skipped, 1 warning in 281.73s`.

The single warning is a pre-existing Pydantic deprecation in `tests/integration/automation/test_iso_workflow.py`.

## 9. Ruff

Changed Stage 3 files:

- `ruff check`: clean.
- `ruff format --check`: clean.

Repository-wide Ruff still reports pre-existing findings outside Stage 3 changed files.

## 10. Limitations

- The CLI does not authenticate because authentication writes session state; default CLI workflow diagnostics therefore report that no workflow records were accessed.
- Programmatic callers with an existing trusted context can collect workflow aggregates.
- Live Ollama connectivity is not exercised by the automated suite.
- Diagnostics are point-in-time and local, not continuous monitoring.

## 11. Safety Confirmation

- No database schema or migration changes.
- No dependency changes.
- No users, projects, workflow runs, or test data created.
- No workflow execution or recovery writes.
- No prompts or documents sent to an AI provider.
- No network check without the explicit flag.
- No RBAC or project-scoping bypass.
- No Authentication, UserContext, AuditLogger, API endpoint, or background worker changes.
- No commit, push, reset, checkout, clean, restore, or stash performed.

## Full Sources

See `docs/reports/task_6_4_2/TASK_6_4_2_STAGE_3_DIAGNOSTICS_FULL_SOURCES.md`.