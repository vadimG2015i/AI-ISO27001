# TASK 7.9.1 — ISMS Objectives & Measurement Foundation

**Project:** AI-ISO27001
**Milestone:** 7.9 — ISMS Governance & Continual Improvement
**Task status:** IMPLEMENTED AND TARGETED-TESTED ON SUPPLIED SOURCE SNAPSHOT — LIVE CHECKOUT VERIFICATION PENDING
**Date:** 2026-12-04
**Schema version:** 16
**Commit / push:** Not performed

---

## 1. Executive summary

Implemented the first functional slice of Milestone 7.9: project-scoped ISMS objectives, immutable objective content revisions, KPI/metric definitions, append-only measurements, independent approval/verification, links to existing ISMS records, performance evaluation and a Streamlit workspace.

The implementation is based on the user-provided `docs(3).zip` project snapshot (15,457,104 bytes). That archive contains source, tests, UI and documentation but no `.git` metadata. Therefore, this report does **not** claim that the source archive is byte-identical to the current Windows working tree or that the patch has already been applied there.

The implementation intentionally does not attempt to deliver the entire Milestone 7.9. Internal audits, nonconformities/corrective actions, management reviews and the cross-domain continual-improvement overview remain subsequent tasks.

## 2. Delivered capabilities

### 2.1 Objectives

- Project-unique objective codes, title, description, intended outcome and scope.
- Active project-member owner validation.
- Priority and explicit lifecycle (`DRAFT`, `ACTIVE`, `ON_HOLD`, `ACHIEVED`, `CANCELLED`).
- Start and due dates with validation.
- Immutable revision snapshots; initial revision 1 and incremented content revisions.
- No-op edits rejected; closed objectives cannot be edited.
- Approval requires an owner, due date and at least one active metric.
- Approver must differ from both creator and owner.

### 2.2 Metrics and measurements

- Metric definitions with unit, optional baseline, target, target operator, frequency and aggregation.
- Supported target operators: `AT_LEAST`, `AT_MOST`, `EQUALS`.
- Supported aggregation: `LATEST`, `AVERAGE`, `SUM`, `MIN`, `MAX` over retained independently verified measurements.
- Append-only measurement history with declared reporting period, source, notes and optional evidence document IDs.
- Evidence documents must belong to the same project.
- Observation date must fall within the declared measurement period.
- Non-finite values are rejected.

### 2.3 Review and evaluation

- Objective approval and measurement verification use a separate reviewer permission.
- A measurement recorder cannot verify their own measurement, including when the recorder is an administrator.
- Unverified measurements remain visible but are excluded from performance and dashboard calculations.
- An objective cannot be marked `ACHIEVED` unless every active metric has verified on-target data.
- Objective reopen is explicit and audited.
- Dashboard distinguishes no verified data from off-target performance; missing values are never silently treated as zero.

### 2.4 Traceability and UI

- Objectives can link to project-scoped assets, risks, gap assessments, SoA items and documents, or global ISO controls.
- All writes create `AuditLog` events in the caller's transaction.
- Added an `ISMS Governance` workspace to existing navigation and dispatch.
- UI includes objective creation, reviewer approval, metric definition, measurement recording, independent verification, revision history, measurement history and record linking.

## 3. Persistence

Added schema migration **16 — `isms_objectives_and_measurements`**. It creates five additive tables:

1. `isms_objectives`
2. `isms_objective_revisions`
3. `isms_objective_metrics`
4. `isms_objective_measurements`
5. `isms_objective_links`

The migration is idempotent and non-destructive. It adds foreign keys, uniqueness constraints, check constraints and project-scoped indexes. No existing records are rewritten.

## 4. Security and transaction boundaries

- Every service operation revalidates the trusted session.
- Reads require `VIEW_PROJECT`; writes require `MANAGE_ISMS_GOVERNANCE`; approval/verification require `REVIEW_ISMS_GOVERNANCE`.
- Analyst receives the management permission; Auditor receives the review permission; Administrator retains all permissions.
- Project ID is included in all objective/metric/measurement queries.
- Nested IDs are validated against the requested project.
- Service methods flush but do not commit. The caller owns the transaction, so business records and audit events commit or roll back together.
- No new runtime dependency was introduced.

## 5. Files changed

### New application files

- `src/iso_assistant/governance/__init__.py`
- `src/iso_assistant/governance/contracts.py`
- `src/iso_assistant/governance/errors.py`
- `src/iso_assistant/services/isms_governance_service.py`
- `ui/isms_governance.py`
- `tests/unit/governance/__init__.py`
- `tests/unit/governance/test_isms_governance_service.py`

### Modified application files

- `src/iso_assistant/db/models.py`
- `src/iso_assistant/db/migrations.py`
- `src/iso_assistant/constants.py`
- `src/iso_assistant/services/__init__.py`
- `ui/navigation.py`
- `ui/auth.py`
- `tests/unit/test_migrations.py`
- `tests/unit/ui/test_navigation_targets.py`

### New / updated documentation

- `docs/architecture/MILESTONE_7_9_ISMS_GOVERNANCE_ARCHITECTURE.md`
- `docs/architecture/TASK_7_9_1_OBJECTIVES_MEASUREMENT_IMPLEMENTATION.md`
- `docs/MILESTONE_7_9_PRODUCT_ROADMAP.md`
- `docs/reports/TASK_7_9_0_ARCHITECTURE_ROADMAP.md`
- `docs/reports/TASK_7_9_1_COMPLETION_REPORT.md`
- `docs/reports/TASK_7_9_1_TEST_EVIDENCE.md`
- `docs/reports/TASK_7_9_1_SHA256SUMS.txt`
- `docs/reports/TASK_7_9_1_SHA256SUMS.txt`
- `docs/DOCUMENTATION_INDEX.md`

The delivery ZIP also contains full copies of every created or modified Python source/test file as audit appendices, and the exact patch contains the complete additions and modifications.

## 6. Verification results

**Targeted regression command:**

```bash
PYTHONPATH=/mnt/data/m79_test_stubs:src pytest -q tests/unit/test_authentication.py tests/unit/services/test_project_service.py tests/unit/governance/test_isms_governance_service.py tests/unit/test_migrations.py tests/unit/ui/test_navigation_targets.py --disable-warnings --maxfail=1
```

**Result:** 108 passed, exit code 0 (20.88 seconds on the final run before documentation-only report generation; 108 tests collected).

Covered:

- authentication and project service regression;
- objective creation, validation, duplicate codes and project isolation;
- revision history and no-op revision rejection;
- approval preconditions and four-eyes separation;
- metric target rules and aggregation;
- evidence project isolation and link validation;
- measurement period validation, independent verification and self-verification rejection;
- achievement gating and reopening;
- dashboard exclusion of unverified measurements;
- migration 16 on fresh schema and upgrade from schema 15;
- navigation mapping and project-scoped state keys.

**Syntax check:** `python -m compileall -q ...` — PASS on all new/modified Python modules. Runtime: Python 3.13.5.

### Environment limitations

- The execution container does not have the OpenAI SDK installed. A temporary, external test stub was placed outside the repository solely to satisfy the existing eager `services` package import. No OpenAI provider behavior was tested or changed.
- Streamlit and Ruff are not installed in the execution container. UI source passed Python compilation and navigation mapping tests, but no Streamlit runtime/browser test was performed. Ruff was not run.
- Full pytest was not run.
- The source archive has no Git metadata; live branch/HEAD, live working-tree preservation and `git apply --check` against the user's Windows checkout remain to be verified after delivery.

## 7. Known limitations and follow-up

- Metric-definition revisioning is not yet implemented; objective content revisions are implemented.
- Aggregation is across all retained verified measurements for a metric, not a configurable rolling/reporting window.
- Metric update/deactivation workflow and objective deletion are intentionally not provided in this slice.
- Evidence is linked by existing project document IDs; this task does not add evidence upload or passage-evidence creation.
- No automated schedule/reminder or external measurement connector is included.
- TASK 7.9.2–7.9.5 remain planned: internal audit, corrective action, management review and continual-improvement overview.
- Milestone 7.8 residual actions remain governed by its own residual-action register and are not closed by this task.

## 8. Git and delivery disposition

No commit, push, reset, clean, checkout, stash, rebase or branch switch was performed during patch preparation. No dependency was installed or updated. The patch is intended for manual application only after the user verifies its applicability in the live working tree.

## 9. Final disposition

**TASK 7.9.1: IMPLEMENTED AND TARGETED-TESTED ON THE SUPPLIED SOURCE SNAPSHOT.**

**Live application acceptance: PENDING.** The user should run `git apply --check` in the current Windows checkout, review `git status --short`, then apply the patch only if the check passes. Do not commit or push until the live application and acceptance checks have been reviewed.
