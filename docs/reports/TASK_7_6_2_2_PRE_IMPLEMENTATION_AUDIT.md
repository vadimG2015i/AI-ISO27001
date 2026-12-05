# TASK 7.6.2.2 — Pre-Implementation Audit

**Auditor:** implementation agent
**Scope:** actual repository inspection before writing Journey Orchestration code.
Repository is authoritative; the 7.6.2.1 contracts are proposals and were reconciled
against real code below.

---

## 1. Existing files & classes
- ORM: `src/iso_assistant/db/models.py` (declarative `Base` from `db/connection.py`).
  Latest model block = Asset Inventory (`InformationAsset` etc., line ~2292). PKs are
  `String(36)` UUIDs via `generate_uuid`. Project FK pattern:
  `ForeignKey("projects.id", ondelete="CASCADE")`. JSON stored as `Text` columns.
- Migrations: `src/iso_assistant/db/migrations.py`. `SCHEMA_VERSION = 12`; `MIGRATIONS`
  tuple ends at `Migration(version=12, name="asset_inventory", func=_asset_inventory)`.
  Each migration is `func(conn)` using `CREATE TABLE IF NOT EXISTS` / `CREATE INDEX IF
  NOT EXISTS`; additive only; no data destruction. `apply_migrations` does NOT call
  `create_all` (fresh DBs get tables from metadata elsewhere); per-migration txn.
- Services: `src/iso_assistant/services/*.py`, all `@staticmethod`, no `commit()`.
- Contracts: Pydantic v2, `ConfigDict(frozen=True, extra="forbid")` (see
  `asset/contracts.py`).
- Tests: `tests/conftest.py` provides `in_memory_db`, `sample_project`,
  `_make_user_context`/`make_user_context`. Migration tests use `SCHEMA_VERSION`/
  `MIGRATIONS` dynamically (no hardcoded 12).

## 2. Actual method signatures used
- `DocumentService.get_document(cls, db, document_id, user_context=None) -> Document | None`
  (no project param → orchestrator must check `doc.project_id`).
- `DocumentWorkspaceService.get_workspace(db, user_context, project_id, document_id)
  -> DocumentWorkspace` (has `.workflow: DocumentWorkflowProgress` with `current_stage`,
  `stages[].status` in {COMPLETE,CURRENT,PENDING}).
- `DocumentIntelligenceService.get_classification(db, document_id, user_context)
  -> ClassificationView | None` (`.status`).
- `ComplianceAssessmentService.get_criterion_set(db, criterion_set_id, user_context)
  -> CriterionSetView` (`.verified_by`, `.source_verification_status`, `.project_id`).
- `PassageEvidenceService.list_for_document(db, project_id, document_id, user_context,
  *, include_reviewed=True) -> list[PassageEvidenceView]`.
- `FindingsService.list_findings(db, user_context, project_id, *, status=None, ...)`.
- `RiskAssessmentService.list_risks(...)`, `get_risk(...)`.
- `AssessmentReportService.get_report(db, user_context, project_id, report_id)`,
  `list_reports(db, user_context, project_id, ...)`.
- `AuditLogger.log_action(db, project_id, action, entity_type, entity_id, performed_by,
  previous_state=None, new_state=None, comment=None)` — adds row, never commits.
- `require_trusted_context(user_context, db=db) -> UserContext` (revalidates session,
  returns fresh context). `UserContext.require_permission`, `.require_project_access`.

## 3. Transaction boundaries
Domain services (asset/risk/etc.) DO NOT commit; the caller owns commit/rollback and the
AuditLog row shares that transaction. `AuditLogger.log_action` never commits. Therefore
the Journey service will also NOT commit — it mutates in the caller's transaction and
writes AuditLog rows atomically. This lets stage completion + operation record + audit
commit together.

## 4. RBAC & audit conventions
`require_trusted_context` → `require_permission(Permission.X)` → `require_project_access`.
Cross-project id → domain-specific NotFound (no existence leak). Audit via `AuditLogger`
with a new `AuditAction` set. No second audit mechanism.

## 5. Migration state before implementation
`SCHEMA_VERSION = 12`, last migration `asset_inventory`. Next = **13**. Migration tests
are version-agnostic.

## 6. Integration risks
- **R1 stage truth duplication:** mitigated by reading `DocumentWorkspaceService` /
  domain services for validation, storing only ids + stage status.
- **R2 crash window:** orchestrator does not create domain rows; retries only re-verify
  persisted domain state. Operation records + unique `(journey_id, operation_key)` guard
  re-execution and concurrent claims.
- **R3 concurrency:** SQLite → optimistic `revision` guard via conditional UPDATE;
  document that row-level locks are not used; no long locks held during domain calls.
- **R4 J1 not executable:** J1 excluded from persisted executable stages (context only).
- **R5 optional J9:** skippable via explicit `skip_stage` with business rule.
- **R6 human gates:** orchestrator never approves; only `WAITING_FOR_USER` + delegates.
- **R7 get_document returns ORM:** used only for existence/project check, never returned.

## 7. Final implementation decisions / deviations
- Add TWO tables: `assessment_jobs` (journey) + `assessment_job_operations`
  (idempotency/concurrency). Deviates from single-table suggestion in 7.6.2.1 D3 to meet
  §6 crash-window + §10 concurrency requirements; still minimal, no event sourcing.
- Active-journey uniqueness enforced at **service level** (query active statuses), not a
  DB constraint, to allow unlimited historical journeys. Active statuses documented:
  {READY, RUNNING, WAITING_FOR_USER, PAUSED, RECOVERY_REQUIRED}. DRAFT/FAILED excluded
  from the "active" guard? FAILED is retryable → excluded so a new start can proceed;
  documented.
- `state_version` starts at 1; `revision` monotonic, incremented on every accepted
  mutation, checked with conditional UPDATE.
- Stage completion is verification-based; the orchestrator performs no domain mutation,
  so "duplicate domain record" is structurally impossible; operation records still
  recorded for audit/idempotency and future stages.
- New `AuditAction` values appended (JOURNEY_*). No new `Permission` (reuse existing).
- No commit in service; tests commit explicitly where needed.