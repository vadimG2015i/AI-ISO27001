# TASK 6.4.3 Stage 5.2 — Backup & Restore Web Workspace

Date: 2026-11-28  
Repository: `C:\projects\backup\1511\AI-ISO27001`  
Branch: current working branch (no switch).  
Final status: **PASS WITH LIMITATIONS** (full suite passed; audit-survival limitation documented).

## 1. Executive Summary

Added an administrative **Administration → Backup & Restore** Streamlit workspace
with three areas: Backup Management, Restore Workspace, and Recovery Status. The
UI is a thin presentation layer over a new fail-closed application-service
adapter and the existing Backup Set, Restore Staging, and Restore Activation
services. The full regression suite passed (1738 passed, 17 skipped).

## 2. Initial Architecture Analysis

- UI lives in `ui/`; `ui/app.py` calls `ui.auth.run_app()`.
- Navigation is a sidebar radio (`render_sidebar`) with dispatch in `run_app`.
- `TrustedSession` carries a server-derived `UserContext`; `resolve_trusted_session()`
  revalidates the session. The UI never builds a context from input.
- RBAC uses `UserRole` / `Permission` / `ROLE_PERMISSIONS`; administrators hold all
  permissions including `RESTORE_EXECUTE`.
- `AuditLogger` is project-scoped (`project_id` FK) and transaction-bound; it is not
  suitable for global backup/restore events.
- Config is a pydantic `Settings` with `BASE_DIR`-relative paths.
- Stage 5.1 left `user_context` optional on some services (fail-open if omitted).

## 3. Implemented Functions

- Backup: create, list (read-only manifest scan), verify, safe result rendering.
- Restore: select, preflight+stage, preview, typed confirmation, activation, split
  activation/rollback/journal status.
- Recovery: read-only `inspect_recovery()` with safe recommendations.
- Double/concurrent activation guard per Backup Set.
- Fail-closed RBAC at the application-service boundary.

## 4. Changed/Created Files

- `src/iso_assistant/services/backup_restore_app_service.py` (new)
- `ui/backup_restore.py` (new)
- `ui/auth.py` (modified: admin sidebar entry + dispatch)
- `src/iso_assistant/config.py` (modified: backup/staging/safety/journal paths)
- `src/iso_assistant/domain_config.py` (modified earlier: `require_admin_permission`)
- `tests/unit/test_backup_restore_app_service.py` (new)
- `tests/integration/test_backup_restore_workspace.py` (new)
- `tests/integration/test_backup_restore_ui.py` (new)
- `docs/USER_GUIDE_BACKUP_RESTORE.md` (new)
- `docs/reports/TASK_6_4_3_STAGE_5_2_BACKUP_RESTORE_WEB_WORKSPACE.md` (this report)
- Appendices PART_1/2/3 under `docs/reports/task_6_4_3/`.

## 5. Architectural Decisions

- New narrow `backup_restore_app_service` is the only UI entry point; it enforces
  `require_admin()` (trusted + ADMINISTRATOR + RESTORE_EXECUTE) fail-closed and
  delegates all business logic to existing services.
- The UI performs no SQLite, filesystem, hashing, manifest, or journal logic.
- Service-level `user_context` remains optional for internal/CLI callers, but every
  web path passes a trusted context and the app adapter rejects `None`/fake/expired
  contexts. No web path can reach a service with `user_context=None`.
- Backup listing is a read-only adapter over existing manifests; no new persistence.

## 6. Security/RBAC Analysis

- `require_admin` rejects `None`, untrusted, non-admin, and missing-permission
  contexts (unit-tested).
- Activation re-verifies staging, Backup Set ID, confirmation phrase, and permissions
  server-side; typed confirmation is not persisted in session state.
- Double activation is blocked by a per-Backup-Set lock in the app service.
- No secrets, tokens, document contents, or tracebacks are rendered.

## 7. Backup Workflow

Create (offline confirmed) → result (ID/status/files/size) → list → verify
(manifest, DB integrity, inventory, checksums, missing/orphan, warnings). Restore
is blocked unless mandatory verification passes.

## 8. Restore Workflow

Select → preflight+stage (isolated) → preview (targets, safety, journal, warnings)
→ maintenance + exact `RESTORE <id>` confirmation → activate → split
activation/rollback/journal result.

## 9. Recovery Inspection Workflow

Read-only `inspect_recovery()`; shows state, journal status, unresolved renames,
filesystem observations, and safe next step. Never recovers, rolls back, deletes, or
modifies the journal. Ambiguous/invalid evidence shows a manual-investigation warning.

## 10. Audit Analysis

Significant operations are logged via the existing `utils.logger` and, for
activation, the external append-only recovery journal. The project-scoped
`AuditLogger` is not used for global backup/restore because it requires a
`project_id`; no guarantee is made that audit survives database replacement. This
limitation is documented rather than hidden.

## 11. Unit Test Results

```text
.\.venv\Scripts\python.exe -m pytest tests\unit\test_backup_restore_app_service.py -q
9 passed
```

## 12. Integration Test Results

```text
.\.venv\Scripts\python.exe -m pytest tests\integration\test_backup_restore_workspace.py tests\integration\test_backup_restore_ui.py -q
5 passed
```

## 13. UI Test Results

Covered in the integration run above (`test_backup_restore_ui.py`: non-admin denied,
admin workspace renders).

## 14. Browser E2E Results

Not added in this stage; the existing browser suite is unchanged and passed as part
of the full run. No new browser E2E is claimed.

## 15. Full Regression Results

```text
.\.venv\Scripts\python.exe -m pytest -q
1738 passed, 17 skipped, 1 warning in 478.41s
```

Related subset (backup/restore/security/UI RBAC): 167 passed, 6 skipped in 137.32s.

## 16. Commands and Durations

- Focused unit: 9 passed.
- Focused integration + UI: 5 passed.
- Related subset: 167 passed, 6 skipped, 137.32s.
- Full suite: 1738 passed, 17 skipped, 478.41s.
- Ruff check + format check: clean.

## 17. Defects Found and Fixed

- Fail-open risk: optional `user_context` on services could skip RBAC. Fixed by the
  fail-closed app adapter used by every web path, with tests for `None`/fake/non-admin.
- Backup destination parent missing caused create failure; the app adapter now
  creates the parent at operation time (not import time).
- Activation in tests required a real session; tests patch `_authorize` (test-only).

## 18. Known Limitations

- No write gate; maintenance confirmation is an operator assertion.
- Not globally atomic; no power-loss durability.
- No automatic crash recovery; inspection is read-only.
- Audit survival across DB replacement is not guaranteed.
- Retention/scheduling not included.
- Browser E2E not added this stage.

## 19. Manual Checks Still Needed

- Real browser click-through of the full admin journey.
- Verification that the configured backup/staging/safety roots exist in a real
  deployment (the app adapter creates parents at operation time).
- Audit retention review against organizational policy.

## 20. Appendix Index

- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_1_SOURCE.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_2_TESTS.md`
- `docs/reports/task_6_4_3/TASK_6_4_3_STAGE_5_2_FULL_SOURCES_PART_3_DOCS.md`

No commit, push, reset, checkout, clean, restore, or stash was performed. Existing
uncommitted work was preserved.