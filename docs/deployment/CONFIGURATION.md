# Configuration Guide

Operator-facing configuration contract for the AI ISO 27001 Compliance Assistant. This guide reflects the current Pydantic Settings implementation, `.env.example`, runtime consumers, and verified startup behavior.

## 1. Prerequisites

- Python `>=3.11` as declared in `pyproject.toml`.
- Use the project virtual environment at `.venv`.
- Dependencies are declared in `pyproject.toml`; no additional packages are required for configuration or startup.
- SQLite is the implemented database path.
- Do not install or upgrade packages as part of configuration changes.

## 2. Environment setup

From the repository root in PowerShell:

```powershell
Copy-Item .env.example .env
```

Rules:

- `.env` is read from the repository root as UTF-8.
- Environment variables take precedence over `.env`.
- Unknown environment entries are ignored.
- Never commit `.env`, passwords, API keys, tokens, or database credentials.
- `.env.example` contains non-secret defaults and placeholders only.
- Complex list values such as extensions and MIME types must be valid JSON.

## 3. Configuration contract

### 3.1 Loading model

- Configuration uses Pydantic Settings v2 (`pydantic-settings`).
- `BASE_DIR` is the repository root derived from `src/iso_assistant/config.py`.
- Field names and aliases are accepted (`populate_by_name=True`).
- A single global `settings` object is created at import time.
- Importing `iso_assistant.config` has no filesystem side effects.
- Importing `iso_assistant.db.connection` creates the configured database parent directory and engine; it does not connect or migrate.

### 3.2 Inventory

All settings have defaults and are optional at startup. Ollama URL/model become conditionally required when `AI_PROVIDER=ollama`.

| Category | Setting | Default / Requirement | Operational status |
|---|---|---|---|
| General | `APP_NAME` | `AI ISO 27001 Compliance Assistant` | Active |
| General | `DEBUG` | `False` | Active |
| General | `LOG_LEVEL` | `INFO`; unknown levels fall back to `INFO` | Active |
| Storage | `DATABASE_URL` | `sqlite:///{BASE_DIR}/data/app.db`; non-empty | Active; treat as sensitive |
| Storage | `UPLOAD_DIR` | `{BASE_DIR}/data/uploads` | Active; created by service |
| Storage | `EXPORT_DIR` | `{BASE_DIR}/data/exports` | Active; created by export service |
| Storage | `STANDARDS_DIR` | `{BASE_DIR}/data/standards` | Active; used by standards export |
| Upload | `MAX_FILE_SIZE_BYTES` | `26214400`; `> 0` | Active |
| Upload | `ALLOWED_EXTENSIONS` | `(".pdf", ".docx", ".xlsx")` | Active |
| Upload | `ALLOWED_MIME_TYPES` | PDF/DOCX/XLSX MIME tuple | Active |
| AI provider | `AI_PROVIDER` | `mock`; aliases `LLM_PROVIDER`, field name | Active; `mock` or `ollama` |
| AI model | `OLLAMA_MODEL` | `mock-audit-v1`; aliases `LLM_MODEL`, field name | Conditionally required for Ollama |
| AI tuning | `LLM_TEMPERATURE` | `0.1`; `>= 0.0` | Active |
| AI legacy | `LLM_REQUEST_TIMEOUT` | `60`; `> 0` | Declared; no active consumer found |
| Ollama | `OLLAMA_BASE_URL` | `None`; required for Ollama | Conditionally required |
| Ollama | `OLLAMA_CONNECT_TIMEOUT` | `10.0`; `> 0` | Active for Ollama |
| Ollama | `OLLAMA_READ_TIMEOUT` | `180.0`; `> 0` | Active for Ollama |
| Auth | `AUTH_PASSWORD_MIN_LENGTH` | `12`; `>= 8` | Active |
| Auth | `AUTH_PASSWORD_MAX_LENGTH` | `128`; `>= 1` and `>= min` | Active |
| Auth | `AUTH_MAX_FAILED_LOGINS` | `5`; `>= 1` | Active |
| Auth | `AUTH_LOCKOUT_MINUTES` | `15`; `>= 1` | Active |
| Auth | `AUTH_SESSION_TTL_MINUTES` | `720`; `>= 1` | Active |
| Auth | `AUTH_ARGON2_TIME_COST` | `3`; `>= 1` | Active |
| Auth | `AUTH_ARGON2_MEMORY_COST_KIB` | `65536`; `>= 8` | Active |
| Auth | `AUTH_ARGON2_PARALLELISM` | `2`; `>= 1` | Active |
| Auth | `AUTH_ARGON2_HASH_LEN` | `32`; `>= 16` | Active |
| Auth | `AUTH_ARGON2_SALT_LEN` | `16`; `>= 8` | Active |
| Secret | `OPENAI_API_KEY` | `None` | Declared; unsupported provider; not operational |
| Secret | `GEMINI_API_KEY` | `None` | Declared; unsupported provider; not operational |
| Secret | `ANTHROPIC_API_KEY` | `None` | Declared; unsupported provider; not operational |
| Secret | `AZURE_OPENAI_API_KEY` | `None` | Declared; unsupported provider; not operational |
| Unsupported | `AZURE_OPENAI_ENDPOINT` | `None` | Declared; not operational |
| Legacy | `STANDARDS_FILE` | Not part of contract | Ignored as unknown key |

### 3.3 Alias precedence

- `AI_PROVIDER` takes precedence over `LLM_PROVIDER`.
- `OLLAMA_MODEL` takes precedence over `LLM_MODEL`.
- `OLLAMA_BASE_URL`, `OLLAMA_CONNECT_TIMEOUT`, and `OLLAMA_READ_TIMEOUT` take precedence over field-name forms.
- Lower-precedence aliases are for backward compatibility only.

### 3.4 Path behavior

- Default paths are anchored to `BASE_DIR`.
- Explicit relative paths remain relative and resolve against the process working directory.
- The default `DATABASE_URL` is absolute because `BASE_DIR` is absolute.
- Upload and export directories are created by their services when used.
- The standards directory is created only when exporting standards JSON.
- Relative-path semantics are unchanged.

### 3.5 Provider behavior

| Provider | Configuration | Behavior |
|---|---|---|
| `mock` | `AI_PROVIDER=mock` | UI and legacy mock paths start; real semantic analysis rejects mock. |
| `ollama` | `AI_PROVIDER=ollama`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Semantic composition can be constructed; endpoint must be reachable and model explicit. |
| `openai`, `gemini`, `anthropic`, `azure` | Respective declared fields | Unsupported; fail closed. |
| Unknown or empty | Any other value | Fail closed. |

There is no silent fallback to mock.

## 4. First startup

Run from the repository root:

```powershell
.\.venv\Scripts\python.exe -m streamlit run ui\app.py
```

`ui/app.py` adds `src/` to `sys.path`, so no manual `PYTHONPATH` edit is required.

First-start behavior:

- Startup initializes the configured SQLite schema.
- The baseline control catalog is seeded only when empty.
- With no active administrator, the UI shows the initial administrator bootstrap form.
- After first login, the existing mandatory password-change flow remains in effect.
- `AI_PROVIDER=mock` allows the UI to open, but mock is not a real semantic-analysis provider.
- The UI does not display database URIs, tokens, password hashes, or provider credentials.

## 5. CLI

`pyproject.toml` declares:

```toml
[project.scripts]
iso-assistant = "iso_assistant.cli:main"
```

The console executable is not installed in the current local virtual environment. Use the source entry point for verification:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -c "from iso_assistant.cli import main; raise SystemExit(main())" --help
```

CLI behavior:

- `--help` lists local administration commands without opening the database.
- Administrative commands open the configured database and require interactive authentication.
- Invalid arguments and missing required arguments exit with argparse usage errors.
- Passwords and tokens are not accepted as command-line arguments.
- Invalid database configuration exits with a generic configuration error and does not print the URL.

## 6. Troubleshooting

### Invalid `DATABASE_URL`

Verified behavior: an invalid URL is converted to:

```text
Error: Database configuration error. Check DATABASE_URL and local directory permissions.
```

The original SQLAlchemy cause is retained internally as the exception cause. The URL and credentials are not printed. The application does not fall back to another database.

### Missing Ollama URL or model

Verified behavior:

- `OLLAMA_BASE_URL is required when llm_provider is 'ollama'.`
- `OLLAMA_MODEL is required when llm_provider is 'ollama'.`

### Unsupported provider

Verified behavior: explicit fail-closed errors from `AIClient` and semantic composition. No fallback to mock.

### Unavailable Ollama endpoint

Expected behavior: Ollama HTTP connection errors are surfaced by the provider without falling back to mock. Live endpoint behavior was not verified in this stage.

### Directory or permission failures

Expected behavior: database initialization fails with a configuration error rather than switching databases. Permission-specific behavior was not exhaustively verified in this stage.

## 7. Operational limitations

- SQLite is the current implemented database path.
- No separate development, staging, or production configuration profiles exist.
- Relative paths depend on the process working directory.
- Additional LLM providers are not implemented.
- Live Ollama connectivity and model quality are not confirmed.
- This guide covers local startup only; a full production deployment guide belongs to TASK 6.4.6.

## 8. Related files

- `src/iso_assistant/config.py`
- `.env.example`
- `src/iso_assistant/db/connection.py`
- `src/iso_assistant/cli.py`
- `src/iso_assistant/ai/client.py`
- `src/iso_assistant/runtime/composition.py`
- `ui/app.py`
- `ui/auth.py`
- `tests/unit/test_config.py`
- `tests/unit/test_config_safety.py`
- `tests/unit/test_cli_startup.py`
- `tests/unit/runtime/test_default_analyzer.py`
- `tests/integration/test_task_05_6a_streamlit_shell.py`