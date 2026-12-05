# TASK 6.4.3 Stage 5.1 — Administrative Backup & Restore CLI

Date: 2026-11-28  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Branch: current working branch (no switch).  
Scope: thin administrative CLI over the existing Backup Set, Restore Staging, and Restore Activation services. No UI, crash recovery, write gate, scheduler/retention, migrations, new dependencies, new Backup Set formats, or PostgreSQL.

## 1. Existing Services Used

- `BackupSetService.create()` / `BackupSetVerificationService.verify()` — backup creation and verification.
- `RestoreStagingService.stage()` — read-only preflight and isolated staging.
- `RestoreActivationService.activate()` — controlled activation with safety Backup Set, journal, and rollback.
- `inspect_recovery()` — read-only recovery-journal analysis.
- `AuthenticationService` / `require_admin_permission` — authentication and service-level RBAC.
- Existing audit/logging (`utils.logger`, activation journal) — no new audit mechanism.

## 2. RBAC and Trusted UserContext

- The CLI authenticates through the existing `_with_temp_admin_session()` wrapper, which uses `AuthenticationService.authenticate()` + `validate_session()` to build a trusted, DB-derived `UserContext` and revokes the temporary session afterward.
- The CLI never accepts a `UserContext` from arbitrary parameters.
- Service-level RBAC was added minimally: `BackupSetService.create()`, `BackupSetVerificationService.verify()`, and `RestoreStagingService.stage()` accept an optional `user_context` and call `require_admin_permission(user_context, Permission.RESTORE_EXECUTE)`. `RestoreActivationService` already enforced RBAC.
- `require_admin_permission()` (new, in `domain_config.py`) fails closed: it requires a session-bound context, administrator role, and the permission, revalidating against the DB when a session is supplied.
- Non-administrators are rejected at both the CLI and service layers.

## 3. Commands and Exit Codes

- `backup create --destination <dir> [--upload-dir] [--export-dir] --offline-confirmed`
- `backup verify --backup-set <dir>`
- `restore stage --backup-set --database-target --upload-target --export-target --staging-parent --operator-confirmed`
- `restore activate --backup-set --backup-set-id --staged-restore-path --database-target --upload-target --export-target --staging-parent --safety-backup-parent --journal-path --maintenance-confirmed --confirmation "RESTORE <backup-set-id>"`
- `restore inspect --journal-path --operation-id --backup-set-id --staging-parent --safety-backup-parent`

Exit codes: `0` success; `1` failure/unsafe input; `130` cancelled. Errors are printed without tracebacks.

## 4. Test Results

CLI unit + integration:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_backup_cli.py tests\integration\test_backup_cli.py -q
15 passed in 15.42s
```

Related services and security:

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_restore_activation_service.py tests\integration\test_restore_activation_service.py tests\unit\test_restore_staging_service.py tests\integration\test_restore_staging_service.py tests\unit\test_backup_set_service.py tests\integration\test_backup_set_service.py tests\unit\test_security.py tests\unit\test_security_regression.py tests\unit\test_authentication.py tests\unit\test_user_management.py -q
224 passed, 6 skipped in 376.65s
```

Ruff and formatting:

```text
.\.venv\Scripts\python.exe -m ruff check <changed files>
All checks passed!

.\.venv\Scripts\python.exe -m ruff format --check <changed files>
5 files already formatted
```

Full suite:

```text
.\.venv\Scripts\python.exe -m pytest -q
timed out after 600000 ms; not reported as PASS
```

## 5. Limitations and Known Risks

- No application write gate; maintenance/offline confirmation is an operator assertion.
- Activation is not cross-resource atomic and not power-loss durable.
- No automatic crash recovery; `restore inspect` is read-only and never authorizes recovery.
- On incomplete/ambiguous recovery, manual operator action is required.
- The full suite times out in this environment (pre-existing browser tests are a separate issue and were not modified).

## 6. Changed Files

- `src/iso_assistant/backup_cli.py` (new)
- `src/iso_assistant/cli.py` (modified: subcommands and error handling)
- `src/iso_assistant/domain_config.py` (modified: `require_admin_permission`)
- `src/iso_assistant/services/backup_set_service.py` (modified: optional service-level RBAC)
- `src/iso_assistant/services/restore_staging_service.py` (modified: optional service-level RBAC)
- `tests/unit/test_backup_cli.py` (new)
- `tests/integration/test_backup_cli.py` (new)
- `docs/CLI_BACKUP_RESTORE.md` (new)
- `docs/reports/TASK_6_4_3_STAGE_5_1_ADMIN_BACKUP_RESTORE_CLI.md` (this report)
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_1_SOURCE.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_2_TESTS.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_3_DOCS.md`

No commit, push, reset, checkout, clean, restore, or stash was performed. Existing uncommitted work was preserved.

## 7. Appendix Index

- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_1_SOURCE.md` — complete source files.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_2_TESTS.md` — complete test files.
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_1_FULL_SOURCES_PART_3_DOCS.md` — complete CLI documentation.