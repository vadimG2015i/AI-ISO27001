# TASK 6.2.3 — Human Review & Findings Review UI — Implementation Report

Status: **IMPLEMENTED (offline tests green; no live LLM run)**
Date: 2026-11-26
Scope: script/source implementation and tests only.

## 1. Architecture

Human Review is a thin, authorized layer on top of the TASK 6.2.2 domain model.
It introduces **no** parallel findings/evidence/audit/RBAC system:

```
Automation Center (Streamlit)
  -> ui.findings_review.render_findings_review   (presentation only)
  -> FindingsService (Service Layer: RBAC + project scoping + audit)
       -> Finding / Evidence / SemanticAnalysisRun
       -> AuditLog (human decisions)
```

The UI never touches the DB directly for business logic; it opens a session and
calls `FindingsService`, exactly like the existing Automation Center calls its
service. All filtering/sorting/pagination and lifecycle rules live in the
Service Layer.

## 2. Files created

| File | Purpose |
|---|---|
| `ui/findings_review.py` | Findings Review UI (list, details, actions) + pure `*_rows` helpers |
| `tests/integration/test_findings_review_ui.py` | UI tests with a fake Streamlit recorder |

## 3. Files modified

| File | Change |
|---|---|
| `src/iso_assistant/analysis/findings.py` | Added `ReviewHistoryEntry` DTO |
| `src/iso_assistant/services/findings_service.py` | Extended `list_findings` (requirement filter, sort, pagination); added `allowed_transitions`, `review_history`; graceful concurrent-persist handling (`IntegrityError`) |
| `ui/automation_center.py` | Added "Findings Review" view routing to `render_findings_review` |
| `tests/unit/services/test_findings_service.py` | Added filtering/pagination/allowed-transitions/history/concurrency tests |
| `tests/integration/services/test_findings_persistence.py` | Added findings-failure/rollback isolation test |

## 4. Available operations

`FindingsService` (all project-scoped, all revalidate the trusted context):

* `list_findings(...)` — filters: `status`, `category`, `document_id`,
  `requirement`; `sort_by` (`created_at`/`updated_at`), `sort_desc`,
  `limit`/`offset`.
* `get_finding(...)` — full `FindingView` with evidence.
* `list_evidence(...)` — evidence for a finding.
* `allowed_transitions(...)` — transitions the current user may perform.
* `transition_status(...)` — status change with permission check + audit.
* `review_history(...)` — human decisions from the Audit Log.

Existing methods (`persist_from_analysis`, `persist_records`) are reused
unchanged.

## 5. Status transitions

`STATUS_TRANSITIONS` (unchanged) governs allowed moves. The UI shows only
`allowed_transitions(...)` (permission-filtered), but the Service Layer always
re-validates, so a forged UI cannot bypass RBAC or the transition graph.
`ACCEPTED` requires `APPROVE_GAP_ASSESSMENT`; all other transitions require
`REVIEW_GAP_ASSESSMENT`.

## 6. RBAC

* Read (`list_findings`, `get_finding`, `list_evidence`, `allowed_transitions`,
  `review_history`): `VIEW_PROJECT` + project access.
* Persist: `RUN_ANALYSIS`.
* Review transitions: `REVIEW_GAP_ASSESSMENT`; accept: `APPROVE_GAP_ASSESSMENT`.
* Cross-project access (including forged finding IDs) raises
  `UnauthorizedActionError` because every query is scoped by `project_id`.
* No new roles or parallel authorization.

## 7. Audit

Every human decision writes an `AuditLog` row (`ASSESSMENT_HUMAN_APPROVED`,
`ASSESSMENT_HUMAN_REJECTED`, or `ASSESSMENT_HUMAN_REVISED`) with
`previous_state`/`new_state` status, actor, optional reviewer comment, and
timestamp. `review_history` reads these rows (project-scoped) and the UI shows
them in the details view. A failed transaction is rolled back, so no success
audit row is written.

## 8. UI

Three integrated views inside the existing Automation Center:

* **List** — table (title, category, status, document, requirements, confidence,
  created, updated) with filters (document, category, status, ISO requirement),
  sort, and pagination; "View details" navigation.
* **Details** — description, justification, category, status, requirements,
  standard/edition, confidence, source document, evidence table, review history.
  Evidence shows the exact quote, chunk id, absolute offsets, and page/section
  **only when genuinely available**; otherwise it states "fragment only" (no
  fabricated coordinates).
* **Actions** — only permitted transitions, a reviewer comment field, and a
  confirmation checkbox. Success is shown only after the Service Layer confirms;
  errors (expired session, insufficient rights, invalid transition, save error)
  are shown as safe messages.

No new UI page or architecture; the section is a new radio view in the existing
Automation Center.

## 9. Concurrency & persistence risks (section 8)

1. **Concurrent `persist_from_analysis` (same project+analysis_id):** the unique
   constraint `(project_id, analysis_id)` rejects duplicates. The service now
   catches `IntegrityError`, rolls back, re-queries, and returns the winner's
   result with `created=False` (no duplicate, no corruption). Covered by
   `test_concurrent_persist_no_duplicate`.
2. **Rollback must not damage workflow records:** findings persistence runs after
   the persistence observer has committed the `WorkflowRun` per event, so the
   `db.rollback()` on findings failure only discards the findings transaction.
   Covered by `test_findings_failure_does_not_remove_workflow` (workflow run
   remains, error surfaced as `ObserverError`).

## 10. Testing

New/updated tests: service filtering/pagination/transitions/history/concurrency,
end-to-end persistence + rollback isolation, and 3 UI tests using a fake Streamlit
recorder covering list rendering, details with source coordinates, and applying a
decision.

Command:
`pytest tests/unit/services/test_findings_service.py tests/integration/services/test_findings_persistence.py tests/integration/test_findings_review_ui.py`
-> all passed.

Regression (analysis, services, runtime, E2E workflow, UI): 307 passed. Static
checks: `ruff check` clean on new/changed files; `py_compile` OK.

## 11. Known limitations

* Evidence coordinates are resolved from TASK 6.2.4 source locations
  (`EvidenceSourceLocation`); when provenance is absent the UI honestly shows
  "fragment only".
* Reviewer comments are persisted via the Audit Log `comment` field (no separate
  comments table).
* No bulk actions, no finding editing, no severity derivation (out of scope).
* Live LLM quality unverified (no live run).

## 12. Readiness for next stage

The Human Review flow, RBAC, audit trail and concurrency hardening are complete.
TASK 6.2.4+ can add reporting/export and richer evidence navigation on top of
`FindingsService` and the `Finding`/`Evidence` rows without schema changes.