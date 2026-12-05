# TASK 6.4.1 — Stage 0 Configuration, Environment, and Deployment Discovery

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline: current uncommitted working tree after TASK 6.3.8 Stage 3  
Stage: 0 discovery only. No production code, configuration, dependencies, or Git state changed.

## 1. Scope and method

This report records the available Stage 0 discovery for configuration management, environment management, and locally verified deployment readiness.

The supplied TASK 6.4.1 text ends during Stage 0 after “Identify outdated, contradictory or unverified instructions.” Later stage requirements were not available and are not inferred here.

Discovery was read-only. No Streamlit server, CLI command, test suite, package install, database migration, backup/restore, or Git mutation was performed. The only runtime command was a version check against the existing repository virtualenv.

## 2. Entry points and startup

### 2.1 Streamlit entry point

- `ui/app.py:12-19` adds `src/` to `sys.path` and calls `ui.auth.run_app()`.
- `ui/auth.py:682-692` sets the Streamlit page, runs idempotent initialization, resolves the trusted session, and renders login when no valid session exists.
- `ui/auth.py:121-143` calls `init_db()` on every protected app start and seeds the baseline control catalog only when the control count is zero.
- `ui/auth.py:368-423` renders the initial administrator bootstrap form when no active administrator exists.
- `ui/auth.py:694-706` blocks protected navigation while a password change is mandatory.
- `ui/auth.py:725-779` performs project selection and page dispatch.

There is no `.streamlit/config.toml` and no repository-level Streamlit configuration file.

### 2.2 CLI entry point

- `pyproject.toml` declares `iso-assistant = "iso_assistant.cli:main"`.
- `src/iso_assistant/cli.py:396-515` defines local administration commands:
  - `bootstrap-admin`
  - `create-user`
  - `list-users`
  - `show-user`
  - `deactivate-user`
  - `activate-user`
  - `change-password`
  - `reset-user-password`
  - `grant-project`
  - `revoke-project`
  - `list-memberships`
- `src/iso_assistant/cli.py:126-128` calls `init_db()` before opening a session.
- `src/iso_assistant/cli.py:166-192` performs interactive administrator bootstrap with `getpass`; passwords are not accepted as command-line arguments.
- `src/iso_assistant/security/bootstrap.py:1-14` states that bootstrap is explicit, never automatic, and SQLite-only.
- `src/iso_assistant/security/bootstrap.py:79-84` refuses non-SQLite databases for concurrent bootstrap.

### 2.3 Actual local runtime observed

- Repository virtualenv: `.venv\Scripts\python.exe`
- Python: `3.13.14`
- Streamlit: `1.67.0`
- SQLAlchemy: `2.1.8`
- Pydantic: `2.14.3`

No local server was started, so browser-level deployment is not verified by this stage.

## 3. Configuration model

Configuration is implemented with Pydantic Settings in `src/iso_assistant/config.py`.

- `BASE_DIR` is the repository root: `src/iso_assistant/config.py:12`.
- `.env` is loaded from `BASE_DIR / ".env"` with UTF-8 encoding: `config.py:18-23`.
- Unknown environment entries are ignored (`extra="ignore"`): `config.py:21`.
- `populate_by_name=True` allows field-name and alias loading: `config.py:22`.
- A single global `settings = Settings()` instance is created at import time: `config.py:144`.
- There is no separate development/staging/production configuration layer and no environment-specific config directory.

### 3.1 Settings fields and defaults

| Field | Default | Purpose / source |
|---|---|---|
| `app_name` | `AI ISO 27001 Compliance Assistant` | Display name |
| `debug` | `False` | Debug mode and verbose logging |
| `log_level` | `INFO` | Logging level |
| `database_url` | `sqlite:///{BASE_DIR}/data/app.db` | SQLAlchemy URL |
| `upload_dir` | `{BASE_DIR}/data/uploads` | Upload storage |
| `export_dir` | `{BASE_DIR}/data/exports` | Report export storage |
| `standards_dir` | `{BASE_DIR}/data/standards` | Standards reference directory |
| `max_file_size_bytes` | `25 * 1024 * 1024` | Upload size limit |
| `allowed_extensions` | `(".pdf", ".docx", ".xlsx")` | Upload extension allowlist |
| `allowed_mime_types` | PDF/DOCX/XLSX MIME types | Upload MIME allowlist |
| `llm_provider` | `mock` | Provider selection; aliases `AI_PROVIDER`, `LLM_PROVIDER` |
| `llm_model` | `mock-audit-v1` | Model selection; aliases `OLLAMA_MODEL`, `LLM_MODEL` |
| `llm_temperature` | `0.1` | Sampling temperature |
| `llm_request_timeout` | `60` | Legacy timeout, retained for compatibility |
| `auth_password_min_length` | `12` | Password policy |
| `auth_password_max_length` | `128` | Password policy |
| `auth_max_failed_logins` | `5` | Lockout threshold |
| `auth_lockout_minutes` | `15` | Lockout duration |
| `auth_session_ttl_minutes` | `720` | Server-side session lifetime |
| `auth_argon2_time_cost` | `3` | Argon2id cost |
| `auth_argon2_memory_cost_kib` | `65536` | Argon2id memory |
| `auth_argon2_parallelism` | `2` | Argon2id lanes |
| `auth_argon2_hash_len` | `32` | Argon2id output length |
| `auth_argon2_salt_len` | `16` | Argon2id salt length |
| `openai_api_key` | `None` | Present but unsupported provider field |
| `gemini_api_key` | `None` | Present but unsupported provider field |
| `anthropic_api_key` | `None` | Present but unsupported provider field |
| `ollama_base_url` | `None` | Ollama endpoint; alias `OLLAMA_BASE_URL` |
| `ollama_connect_timeout` | `10.0` | Ollama connect timeout |
| `ollama_read_timeout` | `180.0` | Ollama read/write timeout |
| `azure_openai_endpoint` | `None` | Present but unsupported provider field |
| `azure_openai_api_key` | `None` | Present but unsupported provider field |

### 3.2 Environment variables actually consumed

Pydantic field names are case-insensitive by default. The effective application environment variables are:

- General: `APP_NAME`, `DEBUG`, `LOG_LEVEL`
- Storage: `DATABASE_URL`, `UPLOAD_DIR`, `EXPORT_DIR`, `STANDARDS_DIR`
- Upload limits: `MAX_FILE_SIZE_BYTES`, `ALLOWED_EXTENSIONS`, `ALLOWED_MIME_TYPES`
- LLM: `AI_PROVIDER` or `LLM_PROVIDER`, `OLLAMA_MODEL` or `LLM_MODEL`, `LLM_TEMPERATURE`, `LLM_REQUEST_TIMEOUT`
- Ollama: `OLLAMA_BASE_URL`, `OLLAMA_CONNECT_TIMEOUT`, `OLLAMA_READ_TIMEOUT`
- Auth: `AUTH_PASSWORD_MIN_LENGTH`, `AUTH_PASSWORD_MAX_LENGTH`, `AUTH_MAX_FAILED_LOGINS`, `AUTH_LOCKOUT_MINUTES`, `AUTH_SESSION_TTL_MINUTES`, `AUTH_ARGON2_TIME_COST`, `AUTH_ARGON2_MEMORY_COST_KIB`, `AUTH_ARGON2_PARALLELISM`, `AUTH_ARGON2_HASH_LEN`, `AUTH_ARGON2_SALT_LEN`
- Credential-shaped fields read into settings but not used by supported providers: `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`

Alias precedence is defined by `AliasChoices`: `AI_PROVIDER` precedes `LLM_PROVIDER`; `OLLAMA_MODEL` precedes `LLM_MODEL`; `OLLAMA_BASE_URL`, `OLLAMA_CONNECT_TIMEOUT`, and `OLLAMA_READ_TIMEOUT` precede their field-name forms.

### 3.3 `.env.example` discrepancies

`.env.example` is not a complete or exact inventory of current settings:

- `STANDARDS_FILE` is present in `.env.example:9` but no `Settings` field reads it. The actual field is `STANDARDS_DIR`.
- `EXPORT_DIR` is absent from `.env.example` although `Settings.export_dir` consumes it.
- `STANDARDS_DIR` is absent from `.env.example`.
- `LLM_PROVIDER` and `LLM_MODEL` are retained as lower-precedence aliases, not the primary names.
- The example uses relative paths (`data/app.db`, `data/uploads`). Relative paths are resolved against the process working directory, not `BASE_DIR`, except for the default settings values.

## 4. Filesystem and storage behavior

### 4.1 Database directory

- `src/iso_assistant/db/connection.py:31-33` derives `db_path` by replacing `sqlite:///` in `settings.database_url` and creates its parent directory at import time.
- The default URL is absolute and anchored at `BASE_DIR`.
- A relative `DATABASE_URL` is process-working-directory dependent.

### 4.2 Upload directory

- `src/iso_assistant/services/document_service.py:139-146` resolves the configured upload directory and creates it before storage.
- `document_service.py:141-144` rejects upload directories located inside source code directories.
- `document_service.py:345-347` and `document_service.py:427-444` enforce upload-directory containment for reads and deletion.
- Relative `UPLOAD_DIR` values are resolved against the process working directory.

### 4.3 Export directory

- `src/iso_assistant/services/assessment_report_export_service.py:94-103` resolves `settings.export_dir`, creates it, and builds export paths under it.
- Relative `EXPORT_DIR` values are process-working-directory dependent.

### 4.4 Standards directory

- `src/iso_assistant/db/standards_loader.py:326-333` writes the structural JSON export under `settings.standards_dir`.
- `standards_loader.py:336-356` seeds controls from an in-code dataset; it does not require the JSON file.
- No startup code reads `STANDARDS_FILE`.

### 4.5 Temporary/runtime directories

- No application-managed temporary directory was found.
- No log file directory is configured; logging goes to stdout.
- Browser-test harnesses create isolated temporary DB/upload/export directories, but those are test tooling, not application configuration.

## 5. Database and schema lifecycle

- Engine creation: `src/iso_assistant/db/connection.py:35-41`.
- SQLite PRAGMAs on connect: foreign keys on, WAL journal mode, 5-second busy timeout: `connection.py:20-28`.
- `check_same_thread=False` is set for Streamlit thread usage: `connection.py:37`.
- `init_db()` imports all models, runs `Base.metadata.create_all()`, then checks schema compatibility: `connection.py:402-413`.
- Additive compatibility helpers add nullable/default-safe columns and create newer tables with `checkfirst=True`: `connection.py:50-192`.
- There is no Alembic or versioned migration framework.
- Existing legacy audit foreign keys are diagnosed read-only; no destructive auto-repair is performed: `connection.py:391-399`.
- `DatabaseSchemaError` is raised when required model columns are missing and cannot be added safely: `connection.py:380-389`.
- The UI calls `init_db()` and seeds controls only if the catalog is empty: `ui/auth.py:129-138`.
- The CLI calls `init_db()` but does not seed the control catalog: `src/iso_assistant/cli.py:126-128`, `166-176`.
- Bootstrap creates the default project, first administrator, membership, and audit event atomically: `src/iso_assistant/security/bootstrap.py:64-127`.

Deployment implication: schema initialization is automatic on first UI/CLI use, but there is no formal migration/rollback/backup procedure in the repository. This must be treated as a discovery gap for later stages.

## 6. Authentication and session management

- Local password authentication uses Argon2id and DB-backed `AuthSession` rows: `src/iso_assistant/security/authentication.py`.
- Session TTL defaults to 720 minutes: `config.py:104-108`.
- The raw bearer token is kept in Streamlit `session_state`; only its hash is persisted: `ui/auth.py:5`, `src/iso_assistant/db/models.py:1096-1122`.
- Sessions are revalidated against the database on protected renders and actions: `ui/auth.py:187-216`, `346-365`.
- Project access is derived from active memberships and revalidated server-side: `ui/auth.py:329-343`.
- Initial administrator bootstrap is explicit and refuses to create a second active administrator: `bootstrap.py:155-180`.
- No default account, default password, or automatic bootstrap exists.

## 7. LLM/provider configuration

Two provider paths exist:

1. Legacy/general `AIClient` path:
   - Supports `mock` and `ollama`: `src/iso_assistant/ai/client.py:25-26`, `149-184`.
   - Rejects OpenAI/Gemini/Anthropic/Azure and unknown providers without fallback: `client.py:176-184`.
   - Requires `OLLAMA_BASE_URL` and `OLLAMA_MODEL` for Ollama: `client.py:161-174`.

2. Semantic-analysis composition path:
   - `create_default_analyzer()` supports only `ollama`: `src/iso_assistant/runtime/composition.py:182-239`.
   - `mock` is explicitly rejected for real semantic analysis: `composition.py:230-234`.
   - Unsupported providers fail closed: `composition.py:236-239`.

Deployment implication: the application can start in mock mode, but real document analysis requires a reachable Ollama service and an explicit model. Mock mode must not be represented as real AI analysis.

## 8. Logging

- `src/iso_assistant/utils/logger.py:9-25` configures a stdout `StreamHandler`.
- `DEBUG=True` forces debug-level logging; otherwise `LOG_LEVEL` is used.
- No file sink, rotation, remote log shipping, or structured JSON logging is configured.
- Provider errors are fail-closed and no secrets are intentionally logged by the configuration path.

## 9. Existing documentation review

### 9.1 Documentation that is stale or contradicted by current code/reports

1. `README.md:3` and `README.md:16` say the Phase 2 semantic-analysis pipeline remains design-only. Current code includes `src/iso_assistant/analysis/*`, `SemanticAnalysisRun`, workspace services, and TASK 6.2.x/6.3.x reports.
2. `README.md:367-386` marks Phase 2/3 as specified but not implemented. This conflicts with the implemented ingestion, semantic analysis, findings, risk, report, and workspace code in the current tree.
3. `docs/IMPLEMENTATION_STATUS.md:39` marks the Phase 2 semantic pipeline as `PLANNED`; `IMPLEMENTATION_STATUS.md:77` and `:123-129` repeat stale Phase 4/5 and test-failure claims. Later reports record a green full regression, but this report does not independently rerun it.
4. `docs/DOCUMENTATION_INDEX.md:20` labels Phase 2 as planned.
5. `docs/MASTER_ROADMAP.md:78` labels Phase 2 as planned.
6. `README.md:99` recommends Python 3.12/3.13, while `pyproject.toml` requires `>=3.11` and Ruff targets `py312`. The observed repository virtualenv is Python `3.13.14`.
7. `README.md:441` refers to `LLM_PROVIDER="mock"` as the default. The primary alias is `AI_PROVIDER`; semantic analysis rejects mock mode.
8. `README.md:439` uses `cp .env.example .env`, which is not PowerShell syntax. The documented Windows setup should use `Copy-Item` or equivalent.
9. `README.md:186-192` describes a `ui/pages/` structure that does not match the current `ui/*.py` modules.
10. `.env.example:9` documents `STANDARDS_FILE`, which is not consumed. `EXPORT_DIR` and `STANDARDS_DIR` are consumed but absent from the example.
11. No `docs/deployment/` directory or deployment runbook exists. `docs/MASTER_ROADMAP.md:77` and `:99` place backup/restore, supervision, runbooks, and release checks in planned milestone 6.9.
12. `tasks/TASK_6.4.1_REPORT.md` is an unrelated prior Automation Engine task-handler report. It is not configuration or deployment guidance for the current TASK 6.4.1.

### 9.2 Documentation that is consistent with code

- `README.md:443-450` correctly describes the protected Streamlit shell, explicit bootstrap, server-side session token handling, mandatory password change, and project selection.
- `README.md:462-469` correctly identifies `streamlit run ui/app.py` as the launch command and warns against running tests against real data.
- `docs/architecture/PHASE1_SPECIFICATION.md` correctly documents ingestion limitations and the absence of encryption-at-rest, antivirus, retention, and formal backup/restore.
- `docs/architecture/AUTOMATION_ENGINE_SPECIFICATION.md` correctly states that production supervision and worker deployment are separate future work.

## 10. Deployment readiness findings

### 10.1 Supported by current code

- Local Python virtualenv installation.
- SQLite file database with WAL and foreign-key enforcement.
- Streamlit UI launched from repository root.
- Explicit local administrator bootstrap.
- Local upload and export directories.
- Ollama HTTP provider configuration.
- Additive, non-destructive SQLite schema compatibility checks.

### 10.2 Not established

- Windows Server or Linux production deployment.
- Docker, Podman, Kubernetes, systemd, Windows Service, or reverse-proxy deployment.
- Formal backup/restore, retention, migration rollback, or disaster-recovery procedure.
- Log aggregation, rotation, or file-based audit durability.
- Live Ollama or live OpenAI verification.
- Browser-level deployment verification in this Stage 0 pass.
- Worker/queue supervision; the current workflow execution is synchronous in the service layer.
- Environment separation for development, test, and production.
- Dependency pinning by lockfile; only version ranges are present.

### 10.3 Open questions for the next stage

1. What is the intended target operating system and supervision model?
2. Is the deployment expected to be a single local Streamlit process, a network service, or a containerized service?
3. Which backup/restore and migration acceptance procedure is required?
4. Should `.env.example` be corrected to match actual settings, and should relative paths be made explicitly `BASE_DIR`-relative?
5. Should stale README/implementation-status/roadmap statements be reconciled before deployment instructions are written?
6. Is Ollama the only supported real provider for the deployment, and what are its availability and security requirements?
7. What retention and cleanup policy applies to `data/uploads`, `data/exports`, and `data/app.db`?

## 11. Constraints and preservation

- No production source, UI, configuration, dependency, or test file was modified.
- No package was installed.
- No database was created, migrated, backed up, or restored.
- No Streamlit server or CLI command was run.
- No Git commit, push, reset, checkout, clean, stash, or restore was performed.
- The only new file is this report.
- The pre-existing uncommitted working tree was left intact.

## 12. Stage 0 conclusion

Stage 0 discovery is complete for the available instruction text. The current application is a local Python/Streamlit/SQLite deployment with Pydantic Settings, explicit bootstrap, DB-backed sessions, local storage directories, and fail-closed Ollama configuration. It is not yet a verified production deployment: no target OS, supervision model, migration/rollback procedure, backup/restore runbook, environment separation, or live provider verification exists in the repository.