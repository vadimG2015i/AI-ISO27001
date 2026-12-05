# TASK 6.4.5 — Security Hardening & Access Review

**Project:** AI-ISO27001
**Milestone:** 6.4.5
**Status:** PASS WITH LIMITATIONS
**Date:** 2026-11-28
**Scope:** Application, Service Layer, file operations, Automation Core, LLM integration, audit/error handling, configuration/secrets, RBAC and project isolation.

> No Critical or High severity defect was confirmed. Three real but lower-severity
> hardening gaps were reproduced and fixed with local, backward-compatible changes.
> No authentication/RBAC/audit framework was rewritten and no dependency was added.

---

## 1. Executive summary

A full security-boundary review was performed against the real code (not only tests).
The existing design is already strongly fail-closed: Argon2id passwords, opaque
256-bit session tokens stored as SHA-256, DB-derived `UserContext`, RBAC with
`ADMIN_CONFIG` for administrative facades, project-scoped service queries, safe
path resolution, and a project-scoped `AuditLogger`.

Confirmed and fixed:

| ID | Severity | Defect | Fix |
|---|---|---|---|
| SEC-6.4.5-1 | Medium | Prompt-injection delimiter escape: document text containing `DOCUMENT_TEXT>>>` / `<<<DOCUMENT_TEXT` could break the untrusted framing in the semantic-analysis prompt. | Neutralize delimiter tokens inside untrusted text/filename/context (`analysis/engine.py`). |
| SEC-6.4.5-2 | Low | Export download read `artifact.storage_path` without re-proving it stays inside the export root (defense-in-depth). | Resolve and validate containment before reading (`assessment_report_export_service.py`). |
| SEC-6.4.5-3 | Low | Unknown-username login returned before the Argon2 verification cost, enabling username-enumeration timing differences. | Verify against a fixed dummy Argon2id hash on the unknown-user/non-local paths (`security/authentication.py`). |

No Critical/High defect required a BLOCKED status.

---

## 2. Security boundary map (verified against source)

| # | Zone | Current mechanism | Entry points | Trust boundary | Potential bypass reviewed | Tests | Confirmed defect | Risk |
|---|---|---|---|---|---|---|---|---|
| 1 | Authentication / passwords | Argon2id (`password_hasher.py`), generic errors, lockout, `SecurityEvent` | `AuthenticationService.authenticate` | untrusted caller → DB | user enumeration (timing) | `test_authentication.py` | SEC-6.4.5-3 (Low) | Low |
| 2 | Sessions | 256-bit token, SHA-256 stored, expiry, revoke, logout | `validate_session`, `logout`, `revoke_all_user_sessions` | token → DB-derived context | forged/revoked/expired token | `test_authentication.py` | none | Low |
| 3 | UserContext | built only from `LocalUser`/`AuthSession`/`ProjectMembership` | `validate_session` | request data never trusted | role/user_id injection | `test_domain_config.py`, `test_ui_rbac.py` | none | Low |
| 4 | RBAC | `ROLE_PERMISSIONS`, `require_permission` (fail-closed) | every service | service layer | UI-only hiding | `test_ui_rbac.py`, service tests | none | Low |
| 5 | Project isolation | `require_project_access` + `project_id` filters | services | cross-project IDOR | missing filter | `test_document_service.py`, `test_findings_service.py`, `test_risk_*` | none | Low |
| 6 | Service Layer facade | UI → service only; admin facades revalidate | `data_integrity_app_service`, `backup_restore_app_service` | UI → service | direct DB/file access | `test_data_integrity_*`, `test_backup_restore_*` | none | Low |
| 7 | DocumentService / files | extension/MIME/size checks, filename sanitization, resolve + root containment, safe delete | `ingest_document`, `read_document_bytes`, `delete_document` | upload root | traversal, symlink escape | `test_document_service.py` | none (TOCTOU residual) | Low |
| 8 | Backup/Restore/Data Integrity | admin gate + exact confirmation + fresh re-check; journal/operations log | `backup_restore_app_service`, `data_integrity_app_service` | admin → destructive ops | unconfirmed deletion | `test_backup_*`, `test_restore_*`, `test_data_integrity_*` | none | Low |
| 9 | Automation Core | `ExecutionContext` built from trusted ids; permissions enforced before handlers; tasks get no rights | `AutomationService.execute_workflow` | app → core | context/privilege injection via inputs | `test_automation_service.py`, `test_automation_center_service.py` | none | Low |
| 10 | LLM / AI | provider adapters timeout-bounded, no secrets in errors, malformed responses fail closed; document framed untrusted; offsets/quotes validated; requirement refs filtered | `SemanticAnalysisEngine`, `openai_adapter`, `ollama_adapter` | provider/document → engine | prompt injection, secret leakage | `test_engine.py`, `test_llm_*`, `test_task_05_4_ai_integrity.py` | SEC-6.4.5-1 (Medium) | Medium |
| 11 | Audit / errors | project-scoped `AuditLogger` on mutations; UI generic messages; no traceback | services + `ui/auth._safe_user_message` | service → audit | actor spoofing, secret leak | `test_audit_logger.py`, UI tests | none | Low |
| 12 | Config / secrets | no hardcoded secrets, `.env.example` clean, safe defaults, diagnostics redact | `config.py`, `diagnostics_service.py` | env → app | secret disclosure | `test_config*.py`, `test_diagnostics_service.py` | none | Low |

---

## 3. Confirmed defects, evidence and fixes

### SEC-6.4.5-1 (Medium) — Prompt-injection delimiter escape

**Evidence.** `SemanticAnalysisEngine._build_user_prompt` embedded `chunk.text`,
`document_context` and `filename` verbatim between the framing tokens
`<<<DOCUMENT_TEXT` / `DOCUMENT_TEXT>>>`. A document containing the closing token
could attempt to end the untrusted block early and have the remainder interpreted
as instructions. Reproduced by constructing a chunk whose text contains
`DOCUMENT_TEXT>>>`.

**Fix.** Added `_neutralize_untrusted()` which replaces any case-insensitive
occurrence of either delimiter with `[[redacted-delimiter]]` inside untrusted
values only. The engine's own wrapper delimiters are added after neutralization, so
the framing stays unambiguous. The payload remains present as data.

**Regression test.** `tests/unit/analysis/test_engine.py::test_document_delimiters_cannot_break_untrusted_framing`.

### SEC-6.4.5-2 (Low) — Export download path containment

**Evidence.** `get_export_download` read `Path(artifact.storage_path)` directly.
`storage_path` is server-generated, so this is defense-in-depth, not a confirmed
exploit; still, a tampered DB row could point outside the export root.

**Fix.** Added `_resolve_download_path()` which resolves the path and rejects
anything not strictly inside `settings.export_dir` (including `..` traversal),
raising `ExportStorageError`.

**Regression tests.** `tests/unit/test_export_download_path.py` (inside root, absolute escape, `..` traversal).

### SEC-6.4.5-3 (Low) — Username-enumeration timing

**Evidence.** `authenticate` returned for an unknown username before running
Argon2, while an existing user paid the verification cost — a timing side channel
despite the generic message.

**Fix.** The unknown-user and non-local-identity paths now verify the candidate
against a fixed, non-secret dummy Argon2id hash before failing, equalizing cost.

**Regression test.** `tests/unit/test_authentication.py::test_unknown_user_uses_dummy_verification`.

### Incidental lint

`ruff --fix` on `security/authentication.py` removed one redundant `pass` and
sorted the import block (2 pre-existing findings in a file already being modified).
No logic change.

---

## 4. RBAC / project-isolation matrix (representative, actual results)

| Role | Operation | Expected | Actual |
|---|---|---|---|
| Analyst | `DataIntegrityService.inventory` | deny | deny (`UnauthorizedActionError`) |
| Analyst | `AssessmentReportExportService.export_report` | deny (no `RUN_ANALYSIS`) | deny |
| Viewer | `DocumentService.read_document_bytes` | allow own project | allow |
| Viewer | read document of another project | deny | deny (project access) |
| Analyst | `AutomationService.execute_workflow` with task perm | allow member project | allow |
| Analyst | execute workflow in non-member project | deny | deny |
| Auditor | `FindingsService.transition_status` | deny (no review perm) | deny |
| Administrator | `RetentionService.execute` | require `ADMIN_CONFIG` + confirmation | require |
| Administrator | `DataLifecycleService.execute_deletion` | require exact confirmation + fresh check | require |
| Any | forge `UserContext(role=ADMINISTRATOR)` | deny | deny (DB revalidation) |
| Any | revoked session | deny | deny |
| Untrusted/None context | any service | deny | deny |

UI hiding is never treated as authorization; every row above is enforced in the
Service Layer.

---

## 5. Residual risks (not confirmed exploitable)

1. **TOCTOU on file operations** — path is resolved then opened; a concurrent
   symlink swap is theoretically possible. Existing code rejects symlinks and
   reparse points; a fully race-free open would require platform-specific
   `O_NOFOLLOW`/`CreateFile` flags (not adopted to avoid scope creep).
2. **Timing for inactive/locked accounts** — still distinguishable from
   unknown-user; messages remain generic.
3. **No MFA / no session rotation on role change** — out of scope for local app.
4. **`AutomationCenterService.list_available_workflows` / `get_workflow_definition`**
   trust the passed context without DB revalidation; they only read a static
   catalogue and `execute_workflow` revalidates. Low.
5. **Legacy `report_service.py`** is unused by the UI and has no service guard;
   left untouched to avoid unrelated changes.
6. **Project-wide mypy** is not clean (pre-existing SQLAlchemy `Column[...]` typing);
   the new/changed lines follow the existing pattern.

---

## 6. Test commands and results

Environment: `.venv`, `pytest`, `ruff 0.17.4`, `mypy 2.4.1`.

| Command | Result |
|---|---|
| `pytest -q tests/unit/analysis/test_engine.py tests/unit/test_authentication.py tests/unit/test_export_download_path.py` | **72 passed** |
| `pytest -q tests/unit` | **1501 passed, 11 skipped** (baseline 1496/11) |
| `pytest -q tests/integration --ignore=tests/integration/browser --ignore=tests/integration/llm_live` | **296 passed, 2 skipped** (unchanged) |
| `ruff check` changed files | **All checks passed** |
| `mypy` changed source files | 0 new errors; only pre-existing `Column[...]` pattern |

### Baseline vs new failures

* Baseline (pre-change): unit 1496 passed / 11 skipped; integration 296 passed / 2 skipped; security and PDF bootstrap tests passed.
* New: 0 failures. No pre-existing failure is reported as a regression.
* Browser E2E and live LLM suites were intentionally not run (require external services); not claimed as PASS.

---

## 7. Changed files

### Created
* `tests/unit/test_export_download_path.py`

### Modified
* `src/iso_assistant/analysis/engine.py`
* `src/iso_assistant/services/assessment_report_export_service.py`
* `src/iso_assistant/security/authentication.py`
* `tests/unit/analysis/test_engine.py`
* `tests/unit/test_authentication.py`

No Backup & Restore, Data Integrity, Automation Core, RBAC or AuditLogger logic was
rewritten. No dependency was added. No commit/push/reset/checkout/clean/restore/stash
was performed; all pre-existing uncommitted user work is preserved.

---

## 8. Appendices (full source)

* `docs/reports/task_6_4_5/TASK_6_4_5_FULL_SOURCES_PART_1_SOURCE.md` — the three modified source files.
* `docs/reports/task_6_4_5/TASK_6_4_5_FULL_SOURCES_PART_2_TESTS.md` — the new/updated test files.

---

## 9. Final git status

`git status --short` before: **171 entries**. After: **172 entries**. The single new
entry is `tests/unit/test_export_download_path.py`; the four modified files were
already tracked as modified before this stage. New entry:

```
?? tests/unit/test_export_download_path.py
```

**Overall status: PASS WITH LIMITATIONS.** No confirmed Critical/High vulnerability
remains open.