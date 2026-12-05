# TASK 6.4.1 — Stage 3 Runtime Configuration & Startup Verification

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Baseline: current uncommitted working tree after TASK 6.4.1 Stage 2  
Stage: 3 runtime integration verification. No deployment implementation or architectural redesign.

## 1. Краткий итог

Stage 3 completed runtime verification of the configuration contract at the real application entry points.

- Streamlit UI started successfully with an isolated temporary SQLite database, no `.env`, and `AI_PROVIDER=mock`.
- The UI displayed the expected initial-administrator bootstrap flow and rendered without Streamlit exceptions.
- CLI help, invalid-argument, and missing-required-argument scenarios behaved as expected.
- Runtime composition matched the documented provider matrix: mock is rejected for semantic analysis, Ollama composition succeeds with URL and model, missing Ollama values fail explicitly, and unsupported/invalid providers fail closed.
- No hidden fallback to mock was found.
- No secret values appeared in the tested startup errors.
- Full regression passed: `1497 passed, 7 skipped, 1 warning`.
- No production code change was required in Stage 3. Tests and documentation were extended only where coverage was missing.

## 2. Проверенные entry points

- Streamlit UI: `ui/app.py` → `ui.auth.run_app()`.
- CLI: `iso-assistant = "iso_assistant.cli:main"` in `pyproject.toml`.
- Runtime composition: `iso_assistant.runtime.composition.create_default_analyzer()`.
- Legacy AI client composition: `iso_assistant.ai.client.AIClient`.
- Configuration source: `iso_assistant.config.settings`.
- Database startup: `iso_assistant.db.connection.engine`, `SessionLocal`, `init_db()`.

The installed `iso-assistant.exe` console script was not present in the local virtual environment. CLI smoke therefore invoked the same `iso_assistant.cli:main` function through the module entry point.

## 3. Фактический порядок startup инициализации

1. Python imports `iso_assistant.config`; Pydantic Settings loads environment variables and optional `.env`.
2. Importing `iso_assistant.db.connection` creates the configured SQLite parent directory and the SQLAlchemy engine. It does not connect or migrate at import time.
3. `streamlit run ui/app.py` adds `src/` to `sys.path` and calls `ui.auth.run_app()`.
4. `run_app()` calls `_ensure_app_initialized()`.
5. `_ensure_app_initialized()` calls `init_db()`, creates missing tables, applies additive compatibility checks, and seeds the baseline standards catalog only when the control count is zero.
6. `run_app()` resolves any existing trusted session. If none exists, it renders login or the initial-administrator bootstrap screen.
7. CLI `main()` parses arguments first. Administrative commands call `_open_session()`, which invokes `init_db()` before opening a session.
8. Semantic composition reads `settings.llm_provider`, `settings.ollama_base_url`, `settings.llm_model`, timeouts, and temperature when `create_default_analyzer()` is called.

## 4. Результаты Streamlit smoke

Environment:

- Isolated temporary database: `C:\Users\home\AppData\Local\Temp\kilo\task_6_4_1_stage3\ui\app.db`.
- Temporary upload/export/standards directories under the same test root.
- `AI_PROVIDER=mock`.
- No `.env` file present in the repository.
- Headless Streamlit on port `8599`.

Actual commands:

```powershell
$env:DATABASE_URL='sqlite:///C:/Users/home/AppData/Local/Temp/kilo/task_6_4_1_stage3/ui/app.db'
$env:UPLOAD_DIR='C:\Users\home\AppData\Local\Temp\kilo\task_6_4_1_stage3\ui\uploads'
$env:EXPORT_DIR='C:\Users\home\AppData\Local\Temp\kilo\task_6_4_1_stage3\ui\exports'
$env:STANDARDS_DIR='C:\Users\home\AppData\Local\Temp\kilo\task_6_4_1_stage3\ui\standards'
$env:AI_PROVIDER='mock'
.\.venv\Scripts\python.exe -m streamlit run ui/app.py --server.headless true --server.port 8599 --browser.gatherUsageStats false
```

Results:

- HTTP root request returned status `200`.
- Headless Chromium loaded the app with title `AI ISO 27001 Compliance Assistant`.
- Rendered text included `Sign in with your local account`, `No active administrator account was found. Complete initial administrator setup.`, and the administrator bootstrap form.
- Streamlit exception count was `0`.
- Streamlit log showed successful baseline seeding of `118` controls into the temporary database.
- The temporary database was created under the isolated test root; the working database was not touched.
- The Streamlit process was stopped after verification.

Existing integration coverage also confirms that bootstrap, login, mandatory password change, logout, and project isolation still work with temporary databases (`tests/integration/test_task_05_6a_streamlit_shell.py`).

## 5. Результаты CLI smoke

The installed console executable was unavailable, so the same `main()` entry point was invoked directly:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -c "from iso_assistant.cli import main; raise SystemExit(main())" --help
```

Results:

| Scenario | Actual result |
|---|---|
| `--help` | Exit `0`; usage and all local administration commands displayed. |
| Invalid argument `--definitely-invalid` | Exit `2`; argparse usage error displayed. |
| Missing required argument (`show-user`) | Exit `2`; `--username` required error displayed. |
| Invalid database URL syntax | Exit `1`; SQLAlchemy import-time traceback displayed before CLI error handling. |
| Unsupported provider via CLI | Not applicable; CLI commands do not select an AI provider. Provider rejection is covered by runtime composition. |
| Secret disclosure in tested CLI errors | No secret values observed. |

The invalid-database-URL traceback is recorded as a startup-diagnostics limitation. It does not include the database URL in the final SQLAlchemy parse message, but it is not a concise operator-facing error.

## 6. Результаты runtime provider matrix

No real Ollama server or model was called. Composition construction only.

| Configuration | Actual semantic composition | Actual `AIClient` result |
|---|---|---|
| `AI_PROVIDER=mock` | `SemanticAnalysisConfigurationError`: real LLM provider required; mock rejected. | `OK:mock` (legacy mock client only). |
| `AI_PROVIDER=ollama`, valid URL and model | `OK:SemanticDocumentAnalyzer`. | `OK:ollama`. |
| `AI_PROVIDER=ollama`, no URL | `SemanticAnalysisConfigurationError`: `OLLAMA_BASE_URL` required. | `AIConfigurationError`: `OLLAMA_BASE_URL` required. |
| `AI_PROVIDER=ollama`, blank model | `SemanticAnalysisConfigurationError`: `OLLAMA_MODEL` required. | `AIConfigurationError`: `OLLAMA_MODEL` required. |
| `AI_PROVIDER=openai` | `SemanticAnalysisConfigurationError`: unsupported provider. | `UnsupportedProviderError`. |
| `AI_PROVIDER=not-a-provider` | `SemanticAnalysisConfigurationError`: unsupported provider. | `UnsupportedProviderError`: unknown provider. |

There was no fallback to mock in any semantic-analysis failure case.

## 7. Результаты проверки секретов в startup errors

- Unsupported-provider startup error was run with `OPENAI_API_KEY=sk-stage3-canary-secret`; the canary did not appear in output.
- Missing Ollama URL/model errors contain setting names only.
- Schema compatibility errors from Stage 2 use generic recovery guidance and do not include `DATABASE_URL`.
- The invalid database URL traceback did not expose the URL in the final parse message.
- No `.env`, token, password hash, or provider credential was printed by the tested startup paths.

## 8. Обнаруженные дефекты и исправления

No Stage 3 production-code defect required a fix.

Two limitations were confirmed and documented:

1. The local virtual environment does not contain the installed `iso-assistant.exe` console script. The documented entry point exists in `pyproject.toml`; source verification used `iso_assistant.cli:main` directly.
2. Invalid `DATABASE_URL` syntax raises a SQLAlchemy import-time traceback before CLI error handling. This is a known startup-diagnostics limitation, not a secret-disclosure defect.

No code was changed to restructure import-time database engine creation because that would exceed the Stage 3 minimal-change scope.

## 9. Команды и результаты тестирования

### Focused tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit\test_cli_startup.py tests\unit\runtime\test_default_analyzer.py tests\unit\test_ai_provider_selection.py tests\unit\test_ollama_provider.py tests\unit\test_config.py tests\unit\test_config_safety.py tests\integration\test_task_05_6a_streamlit_shell.py -q
```

Result: `67 passed in 14.16s`.

### Full regression

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Result: `1497 passed, 7 skipped, 1 warning in 278.44s`.

### Ruff

```powershell
.\.venv\Scripts\ruff.exe check src\iso_assistant\config.py src\iso_assistant\db\connection.py tests\unit\test_cli_startup.py tests\unit\runtime\test_default_analyzer.py tests\unit\test_config_safety.py
.\.venv\Scripts\ruff.exe format --check src\iso_assistant\config.py tests\unit\test_cli_startup.py tests\unit\runtime\test_default_analyzer.py tests\unit\test_config_safety.py
```

Result: `All checks passed!` and `4 files already formatted`.

`src/iso_assistant/db/connection.py` was not format-checked because it has pre-existing repository-wide formatting drift and was not modified in Stage 3.

### Runtime smoke

- Streamlit: actual headless server started, HTTP `200`, Chromium render succeeded, bootstrap screen visible, `0` Streamlit exceptions, server stopped.
- CLI: actual `main()` help and error scenarios executed with exit codes `0`, `2`, `2`, and `1` as documented above.
- Runtime matrix: all six provider cases executed without external Ollama access.

## 10. Известные ограничения

1. Live Ollama connectivity and model quality were not tested.
2. The installed console script was unavailable in the local environment; source entry point was used.
3. Invalid database URL syntax produces an import-time traceback rather than a concise CLI error.
4. Relative path behavior remains process-working-directory dependent and was not changed.
5. Unsupported provider credential fields remain declared but non-operational.
6. `LLM_REQUEST_TIMEOUT` remains declared without an active consumer.
7. The actual Streamlit smoke used a temporary database and did not create a real administrator in the working database.

## 11. Список изменённых файлов

- `tests/unit/test_cli_startup.py` — new CLI startup tests.
- `tests/unit/runtime/test_default_analyzer.py` — added missing-model and invalid-provider composition tests.
- `docs/deployment/CONFIGURATION.md` — documented verified startup commands, conditions, and failure scenarios.
- `docs/reports/TASK_6_4_1_STAGE_3_RUNTIME_CONFIGURATION_STARTUP_VERIFICATION.md` — this report.

No production Python file was changed in Stage 3.

## 12. Подтверждение сохранности незакоммиченных изменений

- No `git reset`, `git checkout`, `git clean`, `git restore`, or `git stash`.
- No commit or push.
- No package installation or dependency version change.
- No database schema or migration change.
- No RBAC, authentication-flow, Automation Core, or workflow-execution change.
- No real user database or working administrator account was used.
- The temporary Streamlit server was stopped.
- All pre-existing uncommitted changes remain in the working tree.