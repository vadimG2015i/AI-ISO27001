# Operational Diagnostics

## Purpose

`iso-assistant diagnostics` is a local, read-only administrator tool for checking the current application configuration, database, workflow persistence, and AI provider configuration. It is not a monitoring platform, health API, or background worker.

The command never initializes the database, runs migrations, executes workflows, performs recovery writes, sends prompts to an AI provider, or changes application records.

## Checks

| Check ID | What it verifies |
| --- | --- |
| `config.settings` | Required application settings are present and loaded. |
| `config.ai_provider` | The configured AI provider is recognized and has the required local settings. |
| `database.connection` | The existing read-only database diagnostics can connect and run integrity checks. |
| `workflow.runs` | Existing workflow recovery classification is aggregated when an authenticated project context is supplied programmatically. |
| `ai.connectivity` | Optional explicit Ollama availability probe. |

## Configuration vs Connectivity

- **Configuration check** runs by default. It performs no network request.
- **Connectivity check** runs only with `--check-ai-connectivity`. It calls the existing `OllamaAdapter.is_available()` mechanism with the configured bounded timeout. It sends no prompts or documents and generates no text.

A `mock` provider is reported as a development/test configuration, not as a production AI backend. Unsupported providers are reported as unsupported by the runtime integration.

## Commands

```text
iso-assistant diagnostics
iso-assistant diagnostics --check-ai-connectivity
```

## Output and Exit Codes

- `PASS`: all checks passed.
- `WARNING`: a non-fatal configuration or workflow condition needs attention.
- `FAIL`: at least one check failed.

Exit codes:

- `0`: overall `PASS` or `WARNING`.
- `1`: overall `FAIL`.
- `2`: command-line usage error.

`WARNING` is intentionally documented as a zero exit code so it does not conflict with argument-parser usage errors.

## Workflow Diagnostics Scope

The CLI does not authenticate or create sessions because authentication would write session state. Therefore the default CLI run reports that workflow diagnostics require an authenticated project context and does not access workflow records.

Programmatic callers that already hold a trusted `UserContext` and `project_id` can collect workflow aggregates through `OperationalDiagnosticsService`. That path uses the existing `WorkflowRecoveryService` authorization and project scoping and never performs reconciliation writes.

Workflow status statistics use an exact database-side `GROUP BY` count filtered by `project_id`. They are not based on a limited page of records, so `total_runs` is the actual total for the authorized project.

## Database Value Safety

The database check uses the existing `get_database_diagnostics()` helper. Its issue values are converted to stable safe codes before being returned or printed. Arbitrary exception text, SQLite messages, database paths, DSNs, and connection parameters are not included. Integrity results are reduced to fixed outcomes such as `ok` or `integrity_check_failed`.

## Runtime Isolation

Runtime smoke tests use a temporary SQLite database and never the project working database. The diagnostic command itself does not create schema or records; the smoke test verifies that an empty temporary database remains empty after the command.

## Safety and Limitations

- No database schema or migration changes.
- No dependency changes.
- No RBAC or project-scoping bypass.
- No secrets, full connection strings, document contents, prompts, or node outputs are printed.
- Sensitive-looking detail keys are redacted by the CLI.
- Live Ollama connectivity is not tested by the automated suite; tests use mocked transports and fake adapters.
- Diagnostics are a point-in-time local snapshot, not continuous monitoring.