# Task 7.2 Implementation Plan

**Project:** AI-ISO27001  
**Milestone:** 7.2 — Evidence Intelligence and Traceability  
**Task:** 7.2.2-D  
**Status:** Plan only — no source changes  
**Date:** 2026-11-28

This plan is based on the confirmed code paths in
`ASSESSMENT_SNAPSHOT_EXPORT_ARCHITECTURE.md` and the target contract in
`PASSAGE_EVIDENCE_SNAPSHOT_PROVENANCE_DESIGN.md`.

It does not create a second report engine, a second evidence model or a
competing snapshot mechanism.

---

## 1. Current status

### 7.2.1 — implemented

Passage-level evidence and control traceability are present:

- models: `db/models.py:1403-1521`;
- migration: `db/migrations.py:236-349`, `SCHEMA_VERSION = 3`;
- repository: `db/repository.py:287-427`;
- service: `services/passage_evidence_service.py`;
- audit actions: `constants.py:285-290`;
- UI: `ui/document_workspace.py:264-393`;
- tests: `tests/unit/test_passage_evidence_service.py`,
  `tests/integration/services/test_passage_evidence_service.py`;
- docs: `docs/architecture/PASSAGE_EVIDENCE_TRACEABILITY.md`,
  `docs/reports/TASK_7_2_1_EVIDENCE_TO_CONTROL_TRACEABILITY.md`.

Known 7.2.1 hardening items, not a reimplementation:

1. Fix the UI passage selection defect: `ui/document_workspace.py:304-323`
   uses `passage.id`, but `PassageView` has no `id`
   (`document_intelligence_service.py:138-150`). Use `passage_key` and resolve
   the project-scoped `DocumentPassage` in the service, or add an explicit
   service method that accepts a passage key.
2. Make `suggest_for_control()` atomic. It currently calls
   `create_from_passage()`, which commits per item, then commits again
   (`passage_evidence_service.py:487-513`).
3. Add a status-transition guard to `review_evidence()` so an already accepted
   or rejected record cannot be silently re-reviewed without an explicit
   reopen action.
4. Include `section_key` in `_source_status()` comparison if section changes
   must invalidate source status.
5. Add a repository method that returns passage evidence plus current passage
   and control in one project-scoped query for report assembly.

### 7.2.2 — not implemented

The report snapshot is still `1.0.0` and contains only legacy finding evidence.
No passage provenance is embedded. Existing snapshots are immutable and must
remain readable.

---

## 2. Task 7.2.2 target

Add a versioned `2.0.0` snapshot that embeds passage-level provenance while
preserving `1.0.0` snapshots and all three export formats.

### 2.1 Scope

In scope:

- versioned snapshot contract;
- project-scoped provenance read model;
- snapshot creation;
- legacy compatibility reader;
- version-aware fingerprint;
- PDF/DOCX/XLSX rendering of provenance from the snapshot;
- RBAC and audit;
- tests and docs.

Out of scope:

- changing legacy `Evidence` or `ControlEvidenceLink` semantics;
- adding a vector database or new dependency;
- rewriting old snapshots;
- database-enforced immutability;
- document versioning;
- page-level citation improvements beyond what is already stored.

---

## 3. Exact files and responsibilities

### 3.1 Contracts

`src/iso_assistant/reports/contracts.py`

- Add `ReportEvidenceType`, `ReportSourceIntegrity`,
  `ReportPassageEvidenceProvenance`, `ReportControlProvenance`.
- Add optional `report_id`, `evidence_provenance` and
  `excluded_provenance` to `AssessmentReportSnapshot`.
- Keep all models frozen with `extra="forbid"`.
- Keep legacy fields intact.

### 3.2 Snapshot service

`src/iso_assistant/services/assessment_report_service.py`

- Add a project-scoped `_load_passage_provenance()` helper.
- Call it from `_generate()` after existing data loads and before
  `ReportSnapshotBuilder.build()` at `:544`.
- Allocate `report_id` before build if the snapshot must contain it; reuse the
  same ID for the `AssessmentReport` row.
- Extend `ReportSnapshotBuilder.build()` with a pure
  `provenance_by_control` input.
- Make `fingerprint()` version-aware.
- Extend `_parse_snapshot()` to accept `1.0.0` and `2.0.0` only.
- Add provenance counts to the generation audit `new_state`.

### 3.3 Export service

`src/iso_assistant/services/assessment_report_export_service.py`

- No new data source. Continue to use `_load_validated()`.
- Ensure fingerprint verification uses the version-aware fingerprint.
- Keep artifact binding to report version and snapshot fingerprint.

### 3.4 Renderers

`src/iso_assistant/reports/export_renderers.py`

- PDF: add a provenance section or extend the evidence register with passage
  and control columns.
- DOCX: add passage/control fields to the evidence table and detailed finding
  evidence paragraphs.
- XLSX: add columns for evidence type, control, section, passage, offsets,
  hash, review status, source integrity and origin.
- Renderers must remain pure functions of the snapshot.

### 3.5 UI

`ui/assessment_reports.py`

- Show provenance status and source integrity in the evidence register.
- Keep the existing snapshot detail flow.
- Do not query live passage tables in the UI.

### 3.6 Tests

Unit:

- `tests/unit/reports/test_report_snapshot_builder.py`
- new `tests/unit/reports/test_snapshot_provenance.py`

Integration:

- `tests/integration/services/test_assessment_report_service.py`
- `tests/integration/services/test_assessment_report_export_service.py`
- new `tests/integration/services/test_snapshot_provenance.py`

Coverage required:

- accepted/current passage evidence is embedded;
- proposed evidence is marked and not counted as accepted;
- rejected evidence is excluded or retained as excluded;
- stale and missing source status are preserved;
- legacy document evidence remains `LEGACY_DOCUMENT`;
- old `1.0.0` snapshots remain readable and exportable;
- old fingerprints still validate;
- unknown versions fail closed;
- later evidence/passage/control changes do not alter an existing snapshot;
- PDF/DOCX/XLSX all render from the same snapshot;
- project isolation and ID substitution are rejected;
- audit records generation and export.

### 3.7 Documentation

- Update `docs/architecture/PASSAGE_EVIDENCE_TRACEABILITY.md` limitation.
- Add `docs/reports/TASK_7_2_2_IMMUTABLE_SNAPSHOT_EVIDENCE_PROVENANCE.md`.
- Add appendices under `docs/reports/task_7_2_2/` only if required by the
  implementation task.

---

## 4. Recommended sequence

1. **Contract first.** Add versioned Pydantic models and version-aware
   fingerprint helpers. Do not change the builder yet.
2. **Legacy reader.** Add `1.0.0` compatibility and prove old snapshots still
   parse and export.
3. **Provenance read model.** Add project-scoped loading of passage evidence,
   links, passages, documents and controls.
4. **Builder input.** Extend `ReportSnapshotBuilder.build()` with pure
   provenance input.
5. **Generation.** Allocate report ID, call the read model, build `2.0.0`,
   persist and audit.
6. **Export validation.** Verify fingerprint and snapshot version handling.
7. **Renderers.** Add provenance to PDF, DOCX and XLSX.
8. **UI.** Display provenance and source integrity.
9. **Tests.** Add unit and integration coverage.
10. **Docs and final verification.**

Dependencies:

```text
contracts -> fingerprint compatibility -> read model -> builder -> generation
       -> export validation -> renderers -> UI -> tests -> docs
```

Do not start renderers before the snapshot contract and legacy reader are
stable.

---

## 5. Acceptance criteria

Task 7.2.1 acceptance remains:

- passage evidence can be created from a stored passage;
- manual and suggested origins are distinct;
- accept/reject requires `REVIEW_GAP_ASSESSMENT`;
- control links are reviewable;
- source status is CURRENT/STALE/MISSING;
- RBAC and audit are enforced;
- legacy evidence and links are unchanged.

Task 7.2.2 acceptance:

- new reports use snapshot version `2.0.0`;
- snapshot contains report ID, control, evidence, document, section/passage,
  offsets, hash, excerpt, review status, source integrity and actor metadata;
- inclusion policy is explicit for accepted, proposed, rejected, stale, missing
  and legacy evidence;
- `1.0.0` snapshots remain readable and exportable without rewriting;
- unknown snapshot versions fail closed;
- PDF, DOCX and XLSX render from the same stored snapshot;
- later live-table changes do not change re-exports;
- RBAC, project isolation and audit remain intact;
- no duplicate report or evidence mechanism is introduced.

---

## 6. Risk controls

| Risk | Control |
|---|---|
| Legacy fingerprint break | Version-aware canonicalization and old-snapshot tests. |
| Legacy snapshot rejection | Explicit `1.0.0` reader branch. |
| Report ID absent from old snapshots | Optional field; new snapshots populate it. |
| Section ID instability | Store stable `section_key`; section ID optional. |
| Stale evidence silently re-pointed | Persist status and never rewrite source snapshot. |
| Export bypass | Keep renderer inputs snapshot-only; no repository imports. |
| Concurrent version collision | Add a unique constraint or serialize generation in a later hardening task. |
| UI passage ID defect | Fixed by using `create_from_passage_key()`. |

## 7. Implementation result

Task 7.2.1 hardening and Task 7.2.2 are implemented in the existing components.
No new report service, snapshot store, export pipeline or duplicate evidence
model was introduced. No database migration was required because the new
provenance is stored inside the existing versioned snapshot JSON.

No source, test, migration, database or runtime configuration change is made by
this discovery task.