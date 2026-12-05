# TASK 6.4.1 — Stage 1 Configuration Reconciliation

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline: current uncommitted working tree after TASK 6.4.1 Stage 0  
Stage: 1 controlled configuration reconciliation. No architectural redesign.

## 1. Scope

Stage 1 reconciled `.env.example`, configuration documentation, and the actual Pydantic Settings contract. It added focused configuration tests and a deployment-facing configuration guide.

No production business logic, Automation Core, RBAC, workflow execution, dependency version, database schema, or real user data was changed.

## 2. Files inspected

- `src/iso_assistant/config.py`
- `.env.example`
- `src/iso_assistant/db/connection.py`
- `src/iso_assistant/ai/client.py`
- `src/iso_assistant/runtime/composition.py`
- `src/iso_assistant/services/document_service.py`
- `src/iso_assistant/services/assessment_report_export_service.py`
- `src/iso_assistant/security/authentication.py`
- `src/iso_assistant/security/password_hasher.py`
- `src/iso_assistant/security/file_validator.py`
- `src/iso_assistant/utils/logger.py`
- `src/iso_assistant/db/standards_loader.py`
- `ui/auth.py`
- `pyproject.toml`
- `README.md`
- `docs/DOCUMENTATION_INDEX.md`
- Existing configuration/provider tests under `tests/unit/`

## 3. Files changed

- `.env.example` — reconciled with the actual supported settings.
- `docs/deployment/CONFIGURATION.md` — new configuration guide.
- `docs/DOCUMENTATION_INDEX.md` — added the configuration guide link.
- `README.md` — corrected the environment-copy command and mock/Ollama note only.
- `tests/unit/test_config.py` — new focused configuration tests.
- `docs/reports/TASK_6_4_1_STAGE_1_CONFIGURATION_RECONCILIATION.md` — this report.

The README already contained unrelated uncommitted edits from the baseline. Only the environment setup lines were changed in this stage.

## 4. Final configuration inventory

All settings have defaults and are optional at startup. Ollama endpoint/model values are conditionally required when `AI_PROVIDER=ollama`.

| Setting | Environment variable | Aliases and precedence | Default | Secret | Actual consumer | Support / validation |
|---|---|---|---|---|---|---|
| `app_name` | `APP_NAME` | none | `AI ISO 27001 Compliance Assistant` | No | Streamlit shell | Display name |
| `debug` | `DEBUG` | none | `False` | No | Logger, engine echo | Boolean parsing |
| `log_level` | `LOG_LEVEL` | none | `INFO` | No | Logger | Unknown level falls back to `INFO` |
| `database_url` | `DATABASE_URL` | none | `sqlite:///{BASE_DIR}/data/app.db` | Treat as sensitive | SQLAlchemy engine | SQLite is the implemented path |
| `upload_dir` | `UPLOAD_DIR` | none | `{BASE_DIR}/data/uploads` | No | Document ingestion | Resolved/created by service |
| `export_dir` | `EXPORT_DIR` | none | `{BASE_DIR}/data/exports` | No | Report export service | Resolved/created by service |
| `standards_dir` | `STANDARDS_DIR` | none | `{BASE_DIR}/data/standards` | No | Standards JSON export | Used by export helper |
| `max_file_size_bytes` | `MAX_FILE_SIZE_BYTES` | none | `26214400` | No | File validator, extraction handler | Positive integer |
| `allowed_extensions` | `ALLOWED_EXTENSIONS` | none | `(".pdf", ".docx", ".xlsx")` | No | File validator | JSON tuple/list |
| `allowed_mime_types` | `ALLOWED_MIME_TYPES` | none | PDF/DOCX/XLSX MIME tuple | No | File validator | JSON tuple/list |
| `llm_provider` | `AI_PROVIDER` | `LLM_PROVIDER`, then field name | `mock` | No | `AIClient`, semantic composition | `mock` or `ollama`; others fail closed |
| `llm_model` | `OLLAMA_MODEL` | `LLM_MODEL`, then field name | `mock-audit-v1` | No | `AIClient`, semantic composition | Required non-empty for Ollama |
| `llm_temperature` | `LLM_TEMPERATURE` | none | `0.1` | No | `AIClient`, semantic composition | Floating-point value |
| `llm_request_timeout` | `LLM_REQUEST_TIMEOUT` | none | `60` | No | None found; legacy compatibility | Retained but not actively consumed |
| `auth_password_min_length` | `AUTH_PASSWORD_MIN_LENGTH` | none | `12` | No | Password hasher | `>= 8` |
| `auth_password_max_length` | `AUTH_PASSWORD_MAX_LENGTH` | none | `128` | No | Password hasher | `>= 1` |
| `auth_max_failed_logins` | `AUTH_MAX_FAILED_LOGINS` | none | `5` | No | Authentication service | `>= 1` |
| `auth_lockout_minutes` | `AUTH_LOCKOUT_MINUTES` | none | `15` | No | Authentication service | `>= 1` |
| `auth_session_ttl_minutes` | `AUTH_SESSION_TTL_MINUTES` | none | `720` | No | Authentication service | `>= 1` |
| `auth_argon2_time_cost` | `AUTH_ARGON2_TIME_COST` | none | `3` | No | Password hasher | `>= 1` |
| `auth_argon2_memory_cost_kib` | `AUTH_ARGON2_MEMORY_COST_KIB` | none | `65536` | No | Password hasher | `>= 8` |
| `auth_argon2_parallelism` | `AUTH_ARGON2_PARALLELISM` | none | `2` | No | Password hasher | `>= 1` |
| `auth_argon2_hash_len` | `AUTH_ARGON2_HASH_LEN` | none | `32` | No | Password hasher | `>= 16` |
| `auth_argon2_salt_len` | `AUTH_ARGON2_SALT_LEN` | none | `16` | No | Password hasher | `>= 8` |
| `openai_api_key` | `OPENAI_API_KEY` | none | `None` | Yes | None; unsupported provider field | Not operational |
| `gemini_api_key` | `GEMINI_API_KEY` | none | `None` | Yes | None; unsupported provider field | Not operational |
| `anthropic_api_key` | `ANTHROPIC_API_KEY` | none | `None` | Yes | None; unsupported provider field | Not operational |
| `ollama_base_url` | `OLLAMA_BASE_URL` | field name | `None` | No | `AIClient`, semantic composition | Required for Ollama |
| `ollama_connect_timeout` | `OLLAMA_CONNECT_TIMEOUT` | field name | `10.0` | No | Ollama providers | `> 0` |
| `ollama_read_timeout` | `OLLAMA_READ_TIMEOUT` | field name | `180.0` | No | Ollama providers | `> 0` |
| `azure_openai_endpoint` | `AZURE_OPENAI_ENDPOINT` | none | `None` | No | None; unsupported provider field | Not operational |
| `azure_openai_api_key` | `AZURE_OPENAI_API_KEY` | none | `None` | Yes | None; unsupported provider field | Not operational |

`STANDARDS_FILE` is not part of the contract and is ignored because unknown environment keys are ignored.

## 5. `.env.example` changes

- Removed `STANDARDS_FILE`.
- Added `EXPORT_DIR` and `STANDARDS_DIR`.
- Added upload size, extension, and MIME settings.
- Documented `AI_PROVIDER` as the primary provider setting.
- Documented `OLLAMA_MODEL` as the primary model setting.
- Kept `LLM_PROVIDER` and `LLM_MODEL` only as commented lower-precedence aliases.
- Added authentication settings.
- Clearly separated mock mode from real Ollama-backed semantic analysis.
- Removed unsupported provider credential placeholders from the active example.
- Added a note that relative paths resolve against the process working directory.
- Contains no real passwords, API keys, or tokens.

The example was parsed with the real `Settings` implementation and produced `AI_PROVIDER=mock`, `OLLAMA_MODEL` default `mock-audit-v1`, and relative `data/...` paths as expected.

## 6. Provider support matrix

| Provider | Configuration | Support |
|---|---|---|
| `mock` | `AI_PROVIDER=mock` | Application starts and legacy mock AI paths work. Real semantic analysis explicitly rejects mock. |
| `ollama` | `AI_PROVIDER=ollama`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Supported real provider for semantic analysis. Endpoint must be reachable and model explicit. |
| `openai` | `OPENAI_API_KEY` | Unsupported; rejected fail-closed. |
| `gemini` | `GEMINI_API_KEY` | Unsupported; rejected fail-closed. |
| `anthropic` | `ANTHROPIC_API_KEY` | Unsupported; rejected fail-closed. |
| `azure` | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY` | Unsupported; rejected fail-closed. |
| Unknown | Any other value | Rejected fail-closed. |

There is no silent fallback to mock.

## 7. Path behavior

- Default paths are anchored to `BASE_DIR`.
- Explicit relative paths remain relative `Path` values.
- `DATABASE_URL`, `UPLOAD_DIR`, `EXPORT_DIR`, and `STANDARDS_DIR` resolve against the process working directory when configured as relative values.
- The default `DATABASE_URL` is absolute because `BASE_DIR` is absolute.
- The database parent directory is created at engine import time.
- Upload and export directories are created by their services when used.
- The standards directory is created only when exporting standards JSON.
- No path semantics were changed in this stage.

## 8. Tests and validation

### Focused configuration tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit\test_config.py -q
```

Result: `11 passed in 1.24s`.

### Existing provider/configuration regression

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit\test_ai_provider_selection.py tests\unit\test_ollama_provider.py tests\unit\runtime\test_default_analyzer.py tests\unit\test_config.py -q
```

Result: `37 passed in 1.35s`.

### Full regression

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Result: `1472 passed, 7 skipped, 1 warning in 290.41s`.

### Ruff

```powershell
.\.venv\Scripts\ruff.exe check tests\unit\test_config.py
.\.venv\Scripts\ruff.exe format --check tests\unit\test_config.py
```

Result: `All checks passed!` and `1 file already formatted`.

### Example parse check

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -c "from iso_assistant.config import Settings; s=Settings(_env_file='.env.example'); print(s.llm_provider, s.llm_model, s.upload_dir, s.export_dir, s.standards_dir)"
```

Result: `mock mock-audit-v1 data\uploads data\exports data\standards`.

## 9. Remaining configuration risks

1. Relative paths remain process-working-directory dependent. This is documented; changing it requires a separate backward-compatibility proposal.
2. There is no separate development/test/production configuration layer.
3. `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `AZURE_OPENAI_ENDPOINT`, and `AZURE_OPENAI_API_KEY` are declared for compatibility but are not operational.
4. `LLM_REQUEST_TIMEOUT` is retained but no active consumer was found.
5. Live Ollama connectivity and model quality are not verified.
6. `.env` must never be committed; only `.env.example` is versioned.
7. Broader stale documentation in README, implementation status, and roadmap remains for a later documentation-reconciliation task.

## 10. Deliberately deferred

- Changing relative path semantics to `BASE_DIR`-relative resolution.
- Adding development/staging/production configuration profiles.
- Implementing OpenAI, Gemini, Anthropic, or Azure adapters.
- Removing declared unsupported credential fields from `Settings`.
- Removing or wiring `LLM_REQUEST_TIMEOUT`.
- Broad README/roadmap rewrite.
- Dependency, schema, or migration changes.

## 11. Preservation confirmation

- No package installation or upgrade.
- No database migration, backup, restore, or real database change.
- No destructive Git operation.
- No commit or push.
- No production business logic, Automation Core, RBAC, or workflow execution change.
- No secret values added to `.env.example`, documentation, tests, or this report.