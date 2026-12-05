# TASK 6.4.4 — Data Integrity & Lifecycle Management

**Project:** AI-ISO27001
**Milestone:** 6.4.4
**Status:** IMPLEMENTED — PASS WITH LIMITATIONS
**Date:** 2026-11-28
**Scope:** Read-only data-integrity inventory, integrity verification, lifecycle map, dependency analysis, controlled deletion, safe reconciliation, administrative dashboard, RBAC, trusted UserContext, project isolation, AuditLogger.

> Note on the specification source: the stored specification message for Milestone 6.4.4 is
> truncated in the session store at §3.2 (“существование родительских объектов”). The
> sub-stage split 6.4.4.1–6.4.4.5 used below was reconstructed from the eight deliverables
> enumerated in the continuation task and from §3.1–§3.2 of the recoverable specification.
> No architectural scope was invented beyond those deliverables.

---

## 1. Executive summary

A complete, fail-closed Data Integrity subsystem was added to the Service Layer and exposed
to administrators through a dedicated Streamlit page.

* A **read-only** inventory service scans the real DB↔filesystem links and verifies existence,
  size, SHA-256, path safety and reference consistency.
* A **lifecycle service** declares the persistent-entity lifecycle map, computes dependency
  reports, plans and executes **controlled deletion** behind an exact typed confirmation, and
  performs **safe reconciliation** that can only *quarantine* orphan files (move, never delete)
  after a fresh re-verification.
* A **fail-closed application facade** is the only entry point used by the UI. Every call
  revalidates a trusted administrator `UserContext` and requires `ADMIN_CONFIG`.
* The UI never touches SQLite or the filesystem directly and never persists a typed
  confirmation across reruns.

No existing Backup & Restore, Automation Core, RBAC or AuditLogger implementation was
rewritten. Two new `AuditAction` members and one new configuration path were added.

---

## 2. Discovery (actual state, verified against source)

### 2.1 File-bearing persistent entities

| Entity | Table | File field | Storage root | Notes |
|---|---|---|---|---|
| Document | `documents` | `stored_path` (absolute path) | `settings.upload_dir` | `file_hash` = SHA-256, `file_size_bytes` |
| AssessmentReportExport | `assessment_report_exports` | `storage_path` | `settings.export_dir` | `sha256`, `size_bytes`, immutable artifact |

`Document.stored_path` is written as an absolute path by `DocumentService.ingest_document`
(`src/iso_assistant/services/document_service.py:234`). Export paths are absolute
server-side references. The inventory therefore accepts absolute paths **only** when they
resolve strictly inside the configured root, and relative paths resolved against that root.

### 2.2 Reference edges (verified against `db/models.py`)

* `evidence.document_id` → `documents.id` (FK, `SET NULL`)
* `evidence_source_locations.document_id` → `documents.id` (FK, `SET NULL`)
* `findings.document_id` → `documents.id` (FK, `SET NULL`)
* `control_evidence_links.evidence_id` → `documents.id` (FK, `CASCADE`; historical name)
* `semantic_analysis_runs.document_id` → `documents.id` (FK, `SET NULL`)
* `assessment_reports.document_ids_json` → JSON array of document ids (no FK; snapshot)
* `assessment_report_exports.report_id` → `assessment_reports.id` (FK, `CASCADE`)

Because the relational FKs are enforced, a *dangling* document reference cannot normally be
inserted; the realistic broken-reference vector is the JSON snapshot field
`assessment_reports.document_ids_json`, which the inventory verifies explicitly.

### 2.3 Existing services reused (not duplicated)

* `security/audit_logger.py` — `AuditLogger.log_action` (caller owns the transaction).
* `domain_config.py` — `require_admin_permission`, `require_trusted_context`, `UserContext`.
* `services/document_service.py` — `DocumentService.delete_document` for controlled document deletion.
* `services/backup_set_service.py` — safe path helpers (`_lstat_regular_file`,
  `_path_is_symlink_or_reparse`, `_sha256_file`, `_is_temp_name`).
* `ui/auth.py` — `TrustedSession`, `_open_db`, admin sidebar/dispatch.

### 2.4 Baseline of known issues

The previously reported issues were re-checked before any change:

* `tests/unit/test_security.py` → **5 passed**.
* `tests/unit/automation/bootstrap/test_bootstrap.py` (PDF fixtures) → **5 passed**.
* Full unit baseline → **1471 passed, 11 skipped in 131.95s**.

They did **not** reproduce in this environment and are recorded as the baseline, not as
regressions of this stage.

---

## 3. Sub-stage plan (6.4.4.1–6.4.4.5)

| Sub-stage | Deliverable | Where |
|---|---|---|
| 6.4.4.1 | Read-only inventory + integrity verification | `data_integrity_service.py` |
| 6.4.4.2 | Lifecycle map + dependency analysis | `data_lifecycle_service.py` (`lifecycle_map`, `dependency_report`) |
| 6.4.4.3 | Controlled deletion (plan + confirm + re-check) | `data_lifecycle_service.py` (`plan_deletion`, `execute_deletion`) |
| 6.4.4.4 | Safe reconciliation (preview + re-verify + quarantine) | `data_lifecycle_service.py` (`plan_reconciliation`, `execute_reconciliation`) |
| 6.4.4.5 | Admin dashboard, RBAC facade, audit, tests, docs | `data_integrity_app_service.py`, `ui/data_integrity.py`, tests, this report |

---

## 4. Implemented functions

### 4.1 `DataIntegrityService` (read-only)

`inventory(db, user_context, project_id=None) -> IntegrityInventory`

Detects the specification’s problem codes:

| Code | Detection |
|---|---|
| `MISSING_FILE` | referenced path is not a regular non-symlink file |
| `ORPHAN_FILE` | regular file under a root with no DB reference |
| `HASH_MISMATCH` | recomputed SHA-256 ≠ stored hash |
| `SIZE_MISMATCH` | `stat().st_size` ≠ stored size |
| `BROKEN_REFERENCE` | JSON snapshot / export report id points at a missing row |
| `INVALID_PATH` | path escapes root, is absolute-outside, or traverses a symlink/reparse point |
| `DUPLICATE_REFERENCE` | >1 record resolves to the same relative file |
| `INCONSISTENT_STATE` | reserved; currently surfaced via `BROKEN_REFERENCE`/`UNKNOWN` |
| `UNKNOWN` | file could not be inspected/hashed safely |

Guarantees: read-only (no DB writes, no commit), structured result with `run_id`,
`checked_at`, counters, per-code counts and safe relative paths only.

### 4.2 `DataLifecycleService`

* `lifecycle_map()` — static descriptors for document, export, report, finding, evidence,
  workflow_run with declared dependents and `blocking` flags.
* `dependency_report(...)` — counts dependents per edge; `safe_to_delete` is true only when
  the entity exists and there are zero **blocking** dependents.
* `plan_deletion(...)` — preview of `DELETE_ROW` / `DELETE_FILE` actions; `safe` flag.
* `execute_deletion(...)` — requires exact `DELETE <entity_type> <entity_id>`; re-runs the
  dependency report and refuses if not safe; delegates document deletion to
  `DocumentService`; deletes export row + file with `DATA_LIFECYCLE_DELETION` audit.
* `plan_reconciliation(inventory)` — `QUARANTINE_ORPHAN_FILE` for orphans, `REPORT_ONLY` for
  everything else.
* `execute_reconciliation(...)` — requires exact `RECONCILE <run_id>`; re-runs the inventory
  and only quarantines files that are still orphans; moves (never deletes) into
  `settings.data_integrity_quarantine_dir`; audits `DATA_FILE_QUARANTINED`.

### 4.3 `data_integrity_app_service` (fail-closed facade)

`inventory`, `get_lifecycle_map`, `dependency_report`, `plan_deletion`, `execute_deletion`,
`plan_reconciliation`, `execute_reconciliation`, plus confirmation-phrase helpers.
Every function calls `require_admin_permission(..., ADMIN_CONFIG, db=db)` and revalidates the
session against the database.

### 4.4 UI

`ui/data_integrity.py` renders four tabs (Inventory, Lifecycle & Dependencies, Controlled
Deletion, Reconciliation). It is presentation-only, uses `_open_db()` solely to hand a session
to the facade, displays safe errors and never shows tracebacks, secrets or document content.
`ui/auth.py` registers the admin-only “Data Integrity” page and dispatch.

---

## 5. Files created / modified

### Created

* `src/iso_assistant/services/data_integrity_service.py`
* `src/iso_assistant/services/data_lifecycle_service.py`
* `src/iso_assistant/services/data_integrity_app_service.py`
* `ui/data_integrity.py`
* `tests/unit/test_data_integrity_service.py`
* `tests/unit/test_data_lifecycle_service.py`
* `tests/unit/test_data_integrity_app_service.py`
* `tests/integration/test_data_integrity_ui.py`
* `tests/integration/test_data_integrity_workspace.py`

### Modified

* `src/iso_assistant/config.py` — added `data_integrity_quarantine_dir`.
* `src/iso_assistant/constants.py` — added `AuditAction.DATA_LIFECYCLE_DELETION`,
  `AuditAction.DATA_FILE_QUARANTINED`.
* `src/iso_assistant/services/__init__.py` — exported the new services/DTOs.
* `ui/auth.py` — admin sidebar entry + dispatch for “Data Integrity”.

No Backup & Restore, Automation Core, RBAC or ISO handler logic was changed.

---

## 6. Security / RBAC analysis

| Scenario | Expected | Implementation |
|---|---|---|
| No UserContext | deny | `require_admin_permission` → `require_user_context` |
| Untrusted context | deny | session revalidation via `SessionContext.revalidate` |
| Non-administrator | deny | role check + `ADMIN_CONFIG` |
| Revoked session | deny | DB revalidation |
| Cross-project access | deny | `require_project_access` when `project_id` supplied |
| Forged path / symlink escape | deny | `_resolve_under_root` + `_path_is_symlink_or_reparse` |
| Wrong deletion confirmation | deny | exact-match check before any mutation |
| Unsafe deletion (blocking deps) | deny | fresh dependency report at execution time |
| Reconciliation of non-orphan | skip | fresh inventory re-verification |
| Automatic destructive action | none | reconciliation only moves to quarantine |

Audit rows are written only for state-changing operations (deletion, quarantine) using the
existing project-scoped `AuditLogger`; the inventory itself is read-only and writes no audit
row (documented limitation).

---

## 7. Test commands and actual results

Environment: `.venv` Python, `pytest`, `ruff 0.17.4`, `mypy 2.4.1`.

### 7.1 New focused tests

Command:
`python -m pytest -q tests/unit/test_data_integrity_service.py tests/unit/test_data_lifecycle_service.py tests/unit/test_data_integrity_app_service.py tests/integration/test_data_integrity_ui.py tests/integration/test_data_integrity_workspace.py`

Result: **30 passed** (10 + 11 + 4 + 3 + 2), exit 0.

### 7.2 New + related regression

Command:
`python -m pytest -q tests/unit/test_data_integrity_service.py tests/unit/test_data_lifecycle_service.py tests/unit/test_data_integrity_app_service.py tests/integration/test_data_integrity_ui.py tests/integration/test_data_integrity_workspace.py tests/unit/test_config.py tests/unit/test_config_safety.py tests/unit/test_security.py tests/unit/test_security_regression.py tests/integration/test_backup_restore_ui.py tests/integration/test_ui_rbac.py tests/unit/test_automation_service.py`

Result: **129 passed**, exit 0.

### 7.3 Full unit regression

Command: `python -m pytest -q tests/unit`
Result: **1496 passed, 11 skipped in 79.10s**, exit 0 (baseline 1471 passed, 11 skipped).

### 7.4 Integration regression (excluding browser/live)

Command: `python -m pytest -q tests/integration --ignore=tests/integration/browser --ignore=tests/integration/llm_live`
Result: **296 passed, 2 skipped in 179.95s**, exit 0.

### 7.5 Static checks

* `ruff check` on all changed files → **All checks passed**.
* `mypy` on the three new service modules → **0 errors in the new modules**. The run reports
  653 pre-existing errors in unrelated modules (`gap_analysis.py`, `automation_service.py`,
  `automation_center_service.py`, …); this is the existing project baseline and was not
  introduced or modified here.

### 7.6 Baseline vs new failures

* Baseline: 0 failures (unit 1471 passed / 11 skipped; security and PDF bootstrap tests passed).
* New: 0 failures. No previously existing error is reported as a regression of this stage.

---

## 8. Known limitations

1. The stored 6.4.4 specification is truncated at §3.2; sub-stage numbering was reconstructed
   from the continuation task. If the full specification defines additional mandatory checks,
   they are not implemented here.
2. `INCONSISTENT_STATE` is reserved and currently surfaced through `BROKEN_REFERENCE`/`UNKNOWN`.
3. The inventory is read-only and therefore writes no audit row; only deletion/quarantine are
   audited.
4. Reconciliation can only quarantine orphan files. Missing files, hash/size mismatches and
   broken references are report-only and require manual action.
5. Controlled deletion is limited to `document` and `assessment_report_export`.
6. Orphan files are attributed to `project_id=None` (files are not project-tagged on disk).
7. No browser E2E was added; UI tests use the existing fake-Streamlit harness.
8. `mypy` is not clean project-wide (pre-existing, unrelated).

---

## 9. Appendices (full source)

* `docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_1_SOURCE.md` — config, constants,
  services `__init__`, the three new service modules.
* `docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_2_UI.md` — `ui/data_integrity.py`,
  `ui/auth.py`.
* `docs/reports/task_6_4_4/TASK_6_4_4_FULL_SOURCES_PART_3_TESTS.md` — all five new test files.

---

## 10. Final git status

`git status --short` before: **162 entries**. After: **171 entries**. The 9 new entries are
exactly the new source/test/UI files listed in §5. Modified files (`config.py`,
`constants.py`, `services/__init__.py`, `ui/auth.py`) were already tracked as modified before
this stage and remain so. No commit, push, reset, checkout, clean, restore or stash was
performed; all pre-existing uncommitted user work is preserved.

Final `git status --short` (new entries only, relative to the pre-stage snapshot):

```
?? src/iso_assistant/services/data_integrity_app_service.py
?? src/iso_assistant/services/data_integrity_service.py
?? src/iso_assistant/services/data_lifecycle_service.py
?? tests/integration/test_data_integrity_ui.py
?? tests/integration/test_data_integrity_workspace.py
?? tests/unit/test_data_integrity_app_service.py
?? tests/unit/test_data_integrity_service.py
?? tests/unit/test_data_lifecycle_service.py
?? ui/data_integrity.py
```

**Overall status: PASS WITH LIMITATIONS.**