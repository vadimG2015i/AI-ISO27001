# TASK 6.4.2 — Stage 1 Operational Logging Baseline

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 1 of TASK 6.4.2  
Mode: limited implementation with tests and report. No Stage 2 work performed.

## 1. Исходное состояние

Stage 0 established that operational logging was fragmented:

- `src/iso_assistant/utils/logger.py` added a `StreamHandler(sys.stdout)` to each named logger that did not already have handlers.
- The formatter was plain text.
- `DEBUG=True` forced `DEBUG`; otherwise `LOG_LEVEL` was read.
- An unknown `LOG_LEVEL` silently fell back to `INFO`.
- There was no central handler/formatter ownership, no JSON mode, and no explicit `LOG_FORMAT` setting.
- No module configured the root logger or added handlers independently; all application modules used `get_logger(__name__)`.
- Existing tests did not depend on a specific handler count or text format. Tests using `caplog` rely on pytest's own root handler, not on the application handler count.

## 2. Выявленные проблемы

1. Each named logger could own its own stdout handler.
2. Handler and formatter configuration was duplicated by the `get_logger` call pattern.
3. Invalid `LOG_LEVEL` silently became `INFO`.
4. There was no explicit text/JSON switch.
5. The default `logging.Formatter` appends exception details, which can include sensitive exception text.
6. There was no single owner for log configuration, making handler count and format unpredictable.

## 3. Принятые архитектурные решения

- Keep the public `get_logger(name)` interface.
- Configure a single stdout handler on the root logger.
- Mark application-owned handlers with `_iso_assistant_logging_handler`.
- On reconfiguration, remove and replace only owned handlers; unrelated handlers such as pytest's capture handler remain intact.
- Named loggers receive no handlers, use `NOTSET`, and propagate to the root logger.
- `DEBUG=True` has absolute priority and selects `DEBUG`.
- Otherwise `LOG_LEVEL` selects one of `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`.
- Invalid `LOG_LEVEL` falls back to `INFO` and emits a warning; this preserves current startup compatibility while avoiding silent fallback.
- Invalid `LOG_FORMAT` falls back to `text` and emits a warning.
- Add `Settings.log_format` with default `text`; `LOG_FORMAT=json` selects JSON.
- Text and JSON formatters deliberately do not append exception bodies or tracebacks.
- No file sink, rotation, retention, remote shipping, correlation, health check, audit change, schema change, or dependency change is introduced.

## 4. Все изменённые и созданные файлы

Changed:

- `src/iso_assistant/config.py` — added `log_format` setting.
- `src/iso_assistant/utils/logger.py` — centralized logging configuration, level resolution, text/JSON formatters.
- `tests/unit/test_config.py` — isolate and assert `LOG_FORMAT`.

Created:

- `tests/unit/test_logging.py` — logging baseline tests.
- `docs/reports/TASK_6_4_2_STAGE_1_OPERATIONAL_LOGGING_BASELINE.md` — this report.
- `docs/reports/task_6_4_2/TASK_6_4_2_STAGE_1_LOGGING_FULL_SOURCES.md` — full source appendix.

Full contents of every changed source and test file are in:

- `docs/reports/task_6_4_2/TASK_6_4_2_STAGE_1_LOGGING_FULL_SOURCES.md`

The appendix contains complete copies of:

- `src/iso_assistant/config.py`
- `src/iso_assistant/utils/logger.py`
- `tests/unit/test_config.py`
- `tests/unit/test_logging.py`

## 5. Реализованные возможности

- Centralized root-logger configuration.
- Idempotent handler replacement without duplicate handlers.
- Single stdout channel.
- Unified text format by default.
- JSON format via `LOG_FORMAT=json`.
- Five standard levels plus case-insensitive parsing.
- Predictable invalid-level and invalid-format fallback with warnings.
- Exception details excluded from both text and JSON output.
- No child logger handlers; no root/child duplicate emission.
- Existing unrelated handlers preserved.

## 6. Поведение `DEBUG` и `LOG_LEVEL`

Priority:

1. If `DEBUG=True`, root level is `DEBUG`; `LOG_LEVEL` is ignored.
2. If `DEBUG=False`, `LOG_LEVEL` is trimmed and uppercased.
3. Supported values: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`.
4. Unknown or empty `LOG_LEVEL` falls back to `INFO` and logs:
   `Invalid LOG_LEVEL <value>; falling back to INFO.`

User settings are not rewritten. The fallback is runtime-only.

## 7. Поведение при повторной инициализации

- `configure_logging()` computes a configuration signature from level, format, and invalid-value markers.
- If the signature is unchanged and an owned handler exists, it returns the root logger without changes.
- If the signature changed, or `force=True`, it removes only owned handlers and installs one new owned handler.
- `get_logger(name)` calls `configure_logging()` and returns a named logger with no handlers and propagation enabled.
- Repeated `get_logger` calls do not increase handler count.
- `caplog` and other non-owned handlers are not removed by application configuration.

## 8. Используемые handlers и formatters

Handler:

- One `logging.StreamHandler(sys.stdout)` on the root logger.
- Marked with `_iso_assistant_logging_handler`.
- No `FileHandler`, `RotatingFileHandler`, directory creation, or retention policy.

Formatters:

- `TextFormatter`:
  `YYYY-MM-DD HH:MM:SS | LEVEL   | logger:function:line - message`
- `JsonFormatter`:
  one JSON object with `timestamp`, `level`, `logger`, `module`, `function`, `line`, `message`.
- Both formatters omit exception text and tracebacks.

## 9. Результаты каждого набора тестов

Focused command:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit\test_logging.py tests\unit\test_config.py tests\unit\test_config_safety.py tests\unit\test_authentication.py tests\unit\test_bootstrap.py tests\unit\test_document_pipeline.py tests\unit\test_ollama_provider.py -q
```

Result: `153 passed in 18.11s`.

New logging tests cover:

- named logger identity;
- no child handlers;
- repeated configuration;
- repeated `get_logger`;
- one record per log call across named loggers;
- stdout default;
- all supported levels and case-insensitive parsing;
- `DEBUG` priority;
- invalid level fallback and warning;
- text fields;
- JSON validity and fields;
- invalid format fallback and warning;
- exception canary non-disclosure in text and JSON modes.

## 10. Результат полного regression suite

Command:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Result: `1517 passed, 7 skipped, 1 warning in 285.36s`.

The warning is a pre-existing Pydantic deprecation in `tests/integration/automation/test_iso_workflow.py` (`BaseModel.copy`), unrelated to logging.

## 11. Результат Ruff

Commands:

```powershell
.\.venv\Scripts\ruff.exe check src\iso_assistant\utils\logger.py src\iso_assistant\config.py tests\unit\test_logging.py tests\unit\test_config.py
.\.venv\Scripts\ruff.exe format --check src\iso_assistant\utils\logger.py src\iso_assistant\config.py tests\unit\test_logging.py tests\unit\test_config.py
```

Result: `All checks passed!` and `4 files already formatted`.

## 12. Известные ограничения

- No file sink, rotation, retention, or remote log shipping.
- No correlation/request ID propagation.
- No health/readiness checks.
- No workflow error redaction.
- No CLI/UI runtime startup was performed in this stage; only tests and static checks were run.
- `.env.example` was not modified; `LOG_FORMAT` is available through `Settings` and the `LOG_FORMAT` environment variable.
- Live Ollama behavior remains unverified.
- Existing call sites still control what text they pass as the log message; Stage 1 does not add global redaction.

## 13. Что намеренно оставлено для следующих этапов

- End-to-end correlation/request ID.
- Health/readiness diagnostics.
- CLI diagnostics command.
- Workflow error redaction.
- File/remote logging and retention.
- Audit or SecurityEvent changes.
- Database schema or migration work.
- UI/CLI runtime verification.

## 14. Подтверждение отсутствия изменений БД, зависимостей и Git history

- No SQLite schema change.
- No migration.
- No dependency installation or version change.
- No `.env` change.
- No Authentication, RBAC, UserContext, Automation Core, or workflow execution change.
- No `AuditLogger`, `AuditLog`, or `SecurityEvent` change.
- No `git reset`, `git checkout`, `git clean`, `git restore`, or `git stash`.
- No commit or push.
- All pre-existing uncommitted changes remain in the working tree.