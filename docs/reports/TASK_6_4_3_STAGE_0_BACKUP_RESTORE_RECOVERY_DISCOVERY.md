# TASK 6.4.3 Stage 0 — Backup, Restore & Recovery Discovery

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Stage: 0 discovery only. No production code, tests, configuration, dependencies, database schema, or Git state changed.

## 1. Executive Summary

The repository contains two low-level SQLite helpers:

- `backup_sqlite_database()` — uses the SQLite online backup API.
- `restore_sqlite_database_backup()` — copies a backup file over a destination and removes destination WAL/SHM sidecars.

They are exported from `iso_assistant.db` but are not called by the UI, CLI, services, or any production workflow. Existing automated coverage is limited to basic preservation and input-validation tests in `tests/unit/test_task_05_5_db_integrity.py`.

There is no application-level backup service, manifest, checksum, retention policy, file-storage backup, restore validation, RBAC, audit trail, CLI command, or recovery runbook. A database-only backup is not sufficient for full application recovery because original documents and report exports live on the filesystem while their metadata and extracted text live in SQLite.

The current helpers are useful building blocks, but they are not a safe production backup/restore mechanism. The main risks are partial files after interruption, no destination integrity verification, no active-connection protection during restore, no schema compatibility check, and no protection of sensitive backup contents.

## 2. Inventory of Existing Code

| Mechanism | File / function | Callers | Inputs / outputs | Error behavior | Guarantees / limits | Tests |
| --- | --- | --- | --- | --- | --- | --- |
| SQLite online backup | `src/iso_assistant/db/connection.py:291` `backup_sqlite_database(destination, eng=None, *, overwrite=False)` | Exported by `src/iso_assistant/db/__init__.py`; called only by tests. No UI/CLI/service caller. | Destination path, optional SQLAlchemy engine, overwrite flag. Returns resolved destination `Path`. | `ValueError` for in-memory DB or same path; `FileExistsError` for existing destination without overwrite; SQLite/OS errors propagate. | Uses `sqlite3.Connection.backup()` (WAL-aware). Source opened read-only. No temp file, atomic rename, checksum, metadata, fsync, integrity verification, audit, or RBAC. | `tests/unit/test_task_05_5_db_integrity.py::TestSQLiteBackupRestore` |
| Controlled file restore | `src/iso_assistant/db/connection.py:323` `restore_sqlite_database_backup(backup_path, destination, *, overwrite=False)` | Exported by `src/iso_assistant/db/__init__.py`; called only by tests. No UI/CLI/service caller. | Backup path, destination path, overwrite flag. Returns resolved destination `Path`. | `FileNotFoundError`, `ValueError` for same path, `FileExistsError` without overwrite, OS errors propagate. | Deletes destination `-wal`/`-shm`, then `shutil.copy2`. No backup validation, schema check, active-connection check, safety copy, atomic swap, fsync, audit, or RBAC. | Same test class |
| Read-only DB diagnostics | `src/iso_assistant/db/connection.py:231` `get_database_diagnostics(eng)` | `services/diagnostics_service.py`; tests. | Engine. Returns dict with dialect, URL, integrity check, FK check, PRAGMAs, tables, audit FK action, issues. | Most sections catch exceptions and append fixed issue codes; `eng.url` access occurs before the try block. | Read-only data checks. Returns full `database_url` with password redaction and arbitrary integrity text; the diagnostics service sanitizes both. | `test_task_05_5_db_integrity.py`, diagnostics tests |
| Audit FK diagnostic | `src/iso_assistant/db/connection.py:206` `get_audit_logs_fk_ondelete(eng)` | `get_database_diagnostics`, schema compatibility check, tests. | Engine. Returns FK action string or `None`. | Returns `None` on failure. | Read-only. | `test_task_05_5_db_integrity.py` |
| Schema initialization | `src/iso_assistant/db/connection.py:405` `init_db()` | CLI startup/bootstrap paths and tests. | None. Creates tables and applies additive compatibility checks. | Raises `DatabaseSchemaError` for unsupported schema. | Not a backup/restore mechanism. Must not be used as recovery. | `test_identity_models.py`, CLI tests |
| WAL configuration | `src/iso_assistant/db/connection.py:23` `set_sqlite_pragma` | Every SQLite connection via SQLAlchemy event. | DBAPI connection. | Executes `PRAGMA journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`. | WAL is enabled process-wide for SQLite. No explicit checkpoint/backup policy. | Indirectly covered by DB tests |
| Document file storage | `src/iso_assistant/services/document_service.py:74` `DocumentService.ingest_document()` | UI upload paths and tests. | File bytes, project, user context. Stores original under `settings.upload_dir`; stores path, hash, extracted text, metadata in DB. | Validation/persistence errors; orphan file cleanup on write/persistence failure. | DB and file are written in separate phases. No backup or file/DB reconciliation. | `test_document_pipeline.py`, E2E tests |
| Export artifact storage | `src/iso_assistant/services/assessment_report_export_service.py:109` `_write_atomic()` | Export service. | Rendered bytes and target path. Writes `.part`, fsyncs, `os.replace`. | `ExportStorageError`; orphan `.part` cleanup. | Atomic per-file write and SHA-256 in DB. No backup of export directory. | `test_assessment_report_export_service.py` |
| Audit trail | `src/iso_assistant/security/audit_logger.py:31` `AuditLogger.log_action()` | Business services. | Adds `AuditLog` to caller transaction; never commits. | Invalid action/project/actor raises. | No `BACKUP`/`RESTORE` actions in `constants.py`; backup/restore are not audited. | Security/audit tests |
| CLI | `src/iso_assistant/cli.py` | Console entry point `iso-assistant`. | Commands: bootstrap, users, memberships, diagnostics. | No backup/restore command. | No administrative backup interface. | `test_cli_startup.py` |
| Manual evidence snapshot | `docs/reports/evidence_05_6b_e2e_stabilization/sqlite_evidence.py:15` `sqlite_snapshot_copy()` | Evidence scripts only. | Copies DB + `-wal`/`-shm` to temp, then online-backups to snapshot. | Propagates errors. | Not production code and not an automated test. | None |

## 3. Backup Implementation Analysis

`backup_sqlite_database()` resolves the source path from the SQLAlchemy engine, rejects in-memory databases and same-path destinations, creates the destination parent, opens the source with `file:...?mode=ro`, opens the destination normally, and calls `src_conn.backup(dst_conn)`.

What is actually guaranteed:

- The source is not written by the helper.
- The SQLite online backup API is used, so the copy is WAL-aware and can be consistent with concurrent activity.
- The destination must differ from the source.
- Existing destinations are protected unless `overwrite=True`.

What is not guaranteed:

- No temporary destination file and no atomic rename. A crash can leave a partial backup at the final path.
- No `PRAGMA integrity_check` on the created copy.
- No checksum, manifest, schema version, record counts, or WAL metadata.
- No `fsync` of the destination file or directory.
- No explicit handling of a read-only source where WAL/SHM access is restricted.
- No RBAC, audit event, retention, rotation, or access protection.
- `overwrite=True` writes directly over an existing file.

Caller status: no production caller. The only callers are tests and the package export.

## 4. Restore Implementation Analysis

`restore_sqlite_database_backup()` resolves both paths, rejects a missing backup, rejects identical paths, protects an existing destination unless `overwrite=True`, deletes destination `-wal` and `-shm` files, then uses `shutil.copy2()`.

What is actually guaranteed:

- The backup file must exist.
- The source and destination must differ.
- An existing destination is not overwritten unless explicitly requested.
- Destination WAL/SHM sidecars are removed before the copy.

What is not guaranteed:

- No validation that the backup is a readable SQLite database.
- No `integrity_check`, schema compatibility, or application-version check.
- No check for active SQLAlchemy/SQLite connections to the destination.
- No safety copy of the current destination before replacement.
- No temporary file or atomic swap. A failed copy can leave a partial destination, and sidecars have already been deleted.
- No WAL/SHM handling after the copy beyond deletion.
- No post-restore integrity check or smoke test.
- No audit record, RBAC, or operator confirmation.
- No file-storage restore.

Caller status: no production caller. The helper is a manual building block only.

## 5. SQLite / WAL Safety Analysis

WAL is enabled by `set_sqlite_pragma()` on SQLite connections. The backup helper uses the online backup API, which is the correct primitive for a WAL-aware copy. However, the helper does not define an operational quiesce policy: it does not stop writers, does not checkpoint explicitly, and does not verify the result.

The restore helper is not WAL-safe as a controlled replacement operation. It deletes destination sidecars before copying and does not ensure the destination is closed. If the application or another process holds the destination, deletion/copy can fail or produce an inconsistent state. If the copy is interrupted, the destination can be partial and the previous sidecars are already gone.

The diagnostics helper is read-only with respect to application data but opens a normal SQLite connection and executes PRAGMAs. It is not a substitute for a backup integrity check.

## 6. File Storage Analysis

Data is split between SQLite and the filesystem:

- SQLite: document metadata, `stored_path`, SHA-256, size, extraction status, `raw_text`, extracted metadata, audit logs, workflow state, report snapshots, export metadata.
- Filesystem: original uploaded documents under `settings.upload_dir`; generated report exports under `settings.export_dir`; static standards under `settings.standards_dir`.
- `Document.stored_path` and `AssessmentReportExport.storage_path` are absolute server-side references.
- Export writes use a temporary `.part` file, `fsync`, and `os.replace`; each export row stores a SHA-256.
- There is no manifest linking DB rows to files, no file-inventory hash, no consolidated DB+file backup, and no reconciliation for missing/orphaned files.

A DB-only backup loses originals and exports. A file-only backup loses metadata, extracted text, audit history, and workflow state. Neither is sufficient alone.

## 7. Recovery Scenario Matrix

| Scenario | Current capability | Operator action | Not supported | Data-loss risk |
| --- | --- | --- | --- | --- |
| SQLite file corruption | `get_database_diagnostics()` can report integrity failure. | Stop app, preserve files, restore a known-good backup manually. | Automatic repair, backup validation, clean restore. | High without backup. |
| Loss of working DB | App can create a new empty schema via `init_db()`. | Restore DB manually; restore files separately. | Automatic restore, file/DB consistency check. | High; files become orphaned. |
| Restore from previous backup | `restore_sqlite_database_backup()` file copy. | Stop app, verify backup manually, copy, verify integrity. | Backup verification, schema check, atomic replacement, audit. | High if copy fails or backup is bad. |
| Interrupted backup | None. | Delete partial file and retry manually. | Temp file, atomic rename, cleanup. | Medium; partial file may be mistaken for valid. |
| Insufficient free space | OS/SQLite errors. | Free space and retry manually. | Pre-flight space check, partial cleanup. | Medium. |
| Corrupted backup | None. | Detect manually, use another backup. | Pre-restore integrity check. | High. |
| Loss of document directory with DB intact | DB rows remain; reads fail. | Restore files manually from external copy. | File backup, reconciliation. | High for originals. |
| DB/file reference inconsistency | None. | Manual comparison. | Manifest/reconciliation. | Medium/high. |
| App or OS crash | SQLite WAL recovery on next open. | Restart app; verify diagnostics. | Automatic backup/restore. | Low for committed DB data; file writes may be orphaned. |

## 8. Existing Tests and Coverage Gaps

Existing tests in `tests/unit/test_task_05_5_db_integrity.py::TestSQLiteBackupRestore` cover:

- Backup followed by restore preserves project and audit rows.
- Restored DB passes `integrity_check`.
- Backup rejects in-memory DB, same path, and existing destination.
- Restore rejects missing backup, existing destination, and same path.

Coverage gaps:

- Backup with active WAL and open connections.
- Backup destination integrity/checksum verification.
- Interrupted backup and partial destination cleanup.
- Insufficient disk space.
- Corrupted backup detection.
- Restore with active destination connections.
- Preservation of the original DB when restore fails.
- File-storage backup and document restoration.
- DB/file consistency and orphan reconciliation.
- Path/secret leakage in backup/restore errors and logs.
- RBAC and audit coverage for backup/restore.
- CLI/runtime backup behavior.

No tests were changed and no restore was executed during this Stage 0.

## 9. Security and Audit Assessment

- Backup files contain `raw_text`, document metadata, audit history, and workflow data; they are sensitive and require the same protection as the live DB.
- No backup/restore audit actions exist in `AuditAction`.
- No RBAC or trusted-context checks exist in either helper.
- Error messages include resolved source/destination paths (`FileExistsError`, `FileNotFoundError`), which can leak internal paths if surfaced.
- No checksum or manifest exists to detect tampering or partial files.
- No encryption, access-control, retention, or secure-deletion policy is implemented.
- The CLI exposes no backup/restore command, which limits accidental use but also leaves operators without a governed procedure.

## 10. Data-Loss Risks

1. A partial backup is treated as valid because there is no checksum or integrity gate.
2. A restore overwrites a working DB without a safety copy and can leave it partial.
3. Restoring only SQLite loses original documents and exports.
4. Restoring only files loses extracted text, audit history, and workflow state.
5. No retention/rotation means the newest backup may be the only copy.
6. No backup audit means recovery actions are not traceable.
7. No restore drill means backup validity is unproven.

## 11. Recommended Architecture

Separate the following components:

- **Database Backup**: online SQLite backup to a temporary file, integrity check, fsync, atomic rename, manifest entry.
- **File Storage Backup**: copy `upload_dir` and `export_dir` with relative paths and per-file SHA-256; include `standards_dir` only if it is part of the recovery contract.
- **Backup Manifest / Metadata**: version, timestamp, DB hash, schema version, file inventory hashes, counts, WAL mode, operator, checksum.
- **Integrity Verification**: verify DB `integrity_check`, manifest checksum, and file hashes before restore.
- **Restore Validation**: schema compatibility, backup integrity, target not active, sufficient space.
- **Controlled Restore**: stop/quiesce target, safety-copy current DB/files, restore into temp, verify, then atomic swap; keep the safety copy until smoke test passes.
- **Retention Policy**: max age, count, rotation, minimum free space; values are open questions.
- **Audit Trail**: add backup/restore actions and record operator, source, destination, result, and error type only.
- **Recovery Runbook**: exact commands, stop conditions, verification, rollback, and manual steps.

Python Service Layer should own backup creation, verification, manifest handling, retention, and controlled restore. CLI should expose only explicit commands such as `backup create`, `backup verify`, `backup list`, and `restore` with confirmation and RBAC. No ISO 27001 business logic belongs in the backup mechanism.

## 12. Proposed Next Stages for TASK 6.4.3

1. Stage 1: define backup/restore contracts, manifest schema, retention parameters, audit actions, and RBAC requirements.
2. Stage 2: implement database backup with temp file, integrity check, checksum, manifest, and tests.
3. Stage 3: implement file-storage backup and manifest inventory with hashes.
4. Stage 4: implement restore validation and controlled restore with safety copy and atomic swap.
5. Stage 5: add CLI commands, RBAC, audit, retention/rotation, and operator documentation.
6. Stage 6: recovery drills, full regression, and closure report.

Do not start Stage 1 without review.

## 13. Not Implemented / Not Verified

Not implemented:

- Backup service or manifest.
- Checksums or integrity verification of backups.
- Retention, rotation, or scheduling.
- File-storage backup.
- Restore validation or controlled atomic restore.
- Backup/restore RBAC or audit actions.
- CLI backup/restore commands.
- Recovery runbook or drills.
- RPO/RTO definitions.

Not verified:

- Backup under active WAL/open connections.
- Restore with active destination connections.
- Corrupted/partial backup behavior.
- Disk-full behavior.
- File/DB consistency recovery.
- Live production recovery.
- PostgreSQL or any non-SQLite target; only SQLite helpers exist.

## 14. Git and Safety Confirmation

`git status --short` before work:

```text
 M .env.example
 M README.md
 D docs/AI_PIPELINE.md
 D docs/ARCHITECTURE.md
 D docs/AUTOMATION_ENGINE_SPECIFICATION.md
 D docs/DATABASE.md
 D docs/PHASE1_SPECIFICATION.md
 D docs/PHASE2_SPECIFICATION.md
 D docs/PHASE3_SPECIFICATION.md
 D docs/SECURITY.md
 D docs/TESTING.md
 M pyproject.toml
 M src/iso_assistant/cli.py
 M src/iso_assistant/config.py
 M src/iso_assistant/constants.py
 M src/iso_assistant/db/__init__.py
 M src/iso_assistant/db/connection.py
 M src/iso_assistant/db/models.py
 M src/iso_assistant/extractors/base.py
 M src/iso_assistant/extractors/docx_extractor.py
 M src/iso_assistant/extractors/pdf_extractor.py
 M src/iso_assistant/extractors/xlsx_extractor.py
 M src/iso_assistant/security/authentication.py
 M src/iso_assistant/services/__init__.py
 M src/iso_assistant/services/document_service.py
 M src/iso_assistant/utils/logger.py
 M tests/conftest.py
 M tests/unit/test_document_pipeline.py
 M tests/unit/test_migration_and_safety.py
 M tests/unit/test_risk_service.py
 M tests/unit/test_security.py
 M ui/app.py
 M ui/auth.py
 M ui/evidence.py
?? .kilo/
?? TASK_6.1.7.3_EXECUTION_STATE_OBSERVER_DESIGN.md
?? TASK_6.6.1_SOURCE_DELIVERY.md
?? TASK_6.6.3_SOURCE_PRODUCTION.md
?? _evidence_05_6a_final/
?? _evidence_06_2_7/
?? data/exports/
?? docs.zip
?? docs/DOCUMENTATION_INDEX.md
?? docs/IMPLEMENTATION_STATUS.md
?? docs/MASTER_ROADMAP.md
?? docs/REQUIREMENTS_TRACEABILITY.md
?? docs/architecture/
?? docs/deployment/
?? docs/guides/
?? docs/reports/
?? isolation_test.py
?? src/iso_assistant/analysis/
?? src/iso_assistant/automation/
?? src/iso_assistant/db/workflow_repository.py
?? src/iso_assistant/llm/
?? src/iso_assistant/reports/
?? src/iso_assistant/risk/
?? src/iso_assistant/runtime/
?? src/iso_assistant/services/assessment_report_export_service.py
?? src/iso_assistant/services/assessment_report_service.py
?? src/iso_assistant/services/automation_center_service.py
?? src/iso_assistant/services/automation_service.py
?? src/iso_assistant/services/diagnostics_service.py
?? src/iso_assistant/services/document_workspace_service.py
?? src/iso_assistant/services/findings_service.py
?? src/iso_assistant/services/risk_assessment_service.py
?? src/iso_assistant/services/workflow_history_service.py
?? src/iso_assistant/services/workflow_persistence_observer.py
?? src/iso_assistant/services/workflow_recovery_service.py
?? src/iso_assistant/utils/correlation.py
?? tasks/
?? tests/fixtures/
?? tests/integration/analysis/
?? tests/integration/automation/
?? tests/integration/browser/
?? tests/integration/llm/
?? tests/integration/llm_live/
?? tests/integration/services/
?? tests/integration/test_assessment_reports_ui.py
?? tests/integration/test_e2e_assessment_pipeline.py
?? tests/integration/test_findings_review_ui.py
?? tests/integration/test_risk_e2e_journey.py
?? tests/integration/test_risk_register_ui.py
?? tests/integration/test_task_05_6a_streamlit_shell.py
?? tests/integration/test_task_05_6b_e2e_08c2_valid_pdf.py
?? tests/integration/test_task_05_6b_evidence_ui.py
?? tests/integration/test_task_6_3_8_operator_journey.py
?? tests/integration/test_ui_rbac.py
?? tests/unit/analysis/
?? tests/unit/automation/
?? tests/unit/llm/
?? tests/unit/reports/
?? tests/unit/risk/
?? tests/unit/runtime/
?? tests/unit/services/
?? tests/unit/test_ai_provider_selection.py
?? tests/unit/test_ai_schema_migration.py
?? tests/unit/test_authentication.py
?? tests/unit/test_automation_center_service.py
?? tests/unit/test_automation_service.py
?? tests/unit/test_bootstrap.py
?? tests/unit/test_cli_startup.py
?? tests/unit/test_config.py
?? tests/unit/test_config_safety.py
?? tests/unit/test_control_mapping.py
?? tests/unit/test_correlation.py
?? tests/unit/test_diagnostics_cli.py
?? tests/unit/test_diagnostics_runtime_smoke.py
?? tests/unit/test_diagnostics_service.py
?? tests/unit/test_domain_config.py
?? tests/unit/test_e2e08_cleanup_helpers.py
?? tests/unit/test_e2e08_runtime_context.py
?? tests/unit/test_e2e08_smoke.py
?? tests/unit/test_e2e_harness_integrity.py
?? tests/unit/test_gap_analysis_service.py
?? tests/unit/test_helpers.py
?? tests/unit/test_identity_models.py
?? tests/unit/test_logging.py
?? tests/unit/test_ollama_provider.py
?? tests/unit/test_provenance_extraction.py
?? tests/unit/test_security_regression.py
?? tests/unit/test_task_05_4_ai_integrity.py
?? tests/unit/test_task_05_5_db_integrity.py
?? tests/unit/test_task_05_6b_e2e_34_session_revocation.py
?? tests/unit/test_user_context_factory.py
?? tests/unit/test_user_management.py
?? tests/unit/test_user_management_cli.py
?? tests/unit/test_workflow_correlation.py
?? tests/unit/test_workflow_history_and_concurrency.py
?? tests/unit/test_workflow_persistence.py
?? tests/unit/test_workflow_recovery_service.py
?? ui/assessment_reports.py
?? ui/automation_center.py
?? ui/document_workspace.py
?? ui/findings_review.py
?? ui/risk_register.py
```

Files read: `src/iso_assistant/db/connection.py`, `src/iso_assistant/db/__init__.py`, `src/iso_assistant/db/models.py`, `src/iso_assistant/config.py`, `src/iso_assistant/cli.py`, `src/iso_assistant/constants.py`, `src/iso_assistant/services/document_service.py`, `src/iso_assistant/services/assessment_report_export_service.py`, `src/iso_assistant/security/audit_logger.py`, `tests/unit/test_task_05_5_db_integrity.py`, `docs/reports/evidence_05_6b_e2e_stabilization/sqlite_evidence.py`, and relevant search results.

`git status --short` after work was identical to the before list above. The only new files are this report and its appendix under the already-untracked `docs/reports/` directory; no tracked file changed.

Files created: this report and its appendix only. No source or test file was changed.

No backup, restore, overwrite, delete, migration, or database write was performed. No restore operation was executed. No commit or push was performed. No destructive Git command was used.

## Appendix

Full key function and test excerpts are in `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_0_BACKUP_RESTORE_FULL_SOURCES.md`.