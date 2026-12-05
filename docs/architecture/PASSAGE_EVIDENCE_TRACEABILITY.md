# Passage Evidence and Control Traceability

**Project:** AI-ISO27001
**Milestone:** 7.2
**Task:** 7.2.1
**Status:** Implemented and integrated with report snapshots
**Date:** 2026-11-28

## 1. Purpose

Connect the passage layer introduced in Task 7.1.2 to ISO 27001 controls while
preserving the existing finding-scoped Evidence model and legacy
document-level `ControlEvidenceLink` rows.

Traceability chain:

```
Project → Document → Section → Passage → PassageEvidence → ISO Control
```

## 2. Discovery summary

| Existing component | Current responsibility | Change in 7.2.1 |
|---|---|---|
| `Document` | Uploaded source document and `raw_text` | Reused unchanged |
| `DocumentSection` / `DocumentPassage` | Derived, traceable source passages | Used as the source anchor |
| `Evidence` | Finding-scoped evidence with non-null `finding_id` | Reused unchanged; not modified |
| `ControlEvidenceLink` | Legacy document-level control mapping | Reused unchanged; legacy rows remain readable |
| `ISOControl` | ISO control catalog | Reused unchanged |
| `FindingsService` | Finding/evidence lifecycle | Preserved; no duplicate finding service |
| `ControlMappingService` | Legacy document mapping and keyword rules | Reused for control keywords; legacy APIs preserved |
| `DocumentIntelligenceService` | Classification and lexical passage retrieval | Reused for deterministic suggestions |
| `AssessmentReportService` | Immutable report snapshots | Preserved; snapshots remain immutable |
| `AuditLogger` / `AuditAction` | Atomic audit trail | Extended with passage evidence actions |
| Migration framework | Versioned additive migrations | `SCHEMA_VERSION = 3` |

### Why a separate passage-evidence table

The existing `Evidence` table is intentionally finding-scoped:
`finding_id` is `NOT NULL`. Making it nullable would require a destructive
table rebuild, which Task 7.2.1 forbids. The implementation therefore adds a
passage-level extension table, `passage_evidence`, while leaving the original
`Evidence` table and all finding/report consumers untouched. This is an
extension of the evidence model, not a replacement for it.

## 3. Data model

Migration `3` (`passage_evidence`) adds:

### `passage_evidence`

| Field | Purpose |
|---|---|
| `id` | Evidence UUID |
| `project_id`, `document_id` | Project/document ownership |
| `passage_id` | Convenience link to the current derived passage; `SET NULL` on reprocessing |
| `finding_id` | Optional finding link; nullable |
| `passage_key`, `section_key` | Stable passage identity |
| `source_quote` | Immutable snapshot of the exact passage text |
| `start_offset`, `end_offset` | Immutable source offsets |
| `content_hash` | Immutable source hash |
| `origin` | `MANUAL` or `SUGGESTED` |
| `status` | `PROPOSED`, `ACCEPTED`, `REJECTED` |
| `created_by`, `created_at` | Creator identity/time |
| `reviewed_by`, `reviewed_at`, `review_notes` | Review decision |
| `updated_at` | Last update |

Unique identity: `(project_id, passage_key, content_hash, origin)`. This makes
repeated manual creation or deterministic suggestion idempotent without merging
different origins or reviewer decisions.

### `passage_evidence_control_links`

| Field | Purpose |
|---|---|
| `id` | Link UUID |
| `project_id`, `passage_evidence_id`, `control_id` | Relationship |
| `mapping_source` | `MANUAL_AUDITOR`, `AUTOMATED_RULE`, `AI_RECOMMENDED` |
| `mapping_reason`, `confidence_score` | Provenance |
| `review_status` | `PROPOSED`, `ACCEPTED`, `REJECTED` |
| `reviewed_by`, `reviewed_at`, `review_notes` | Review decision |
| `created_by`, `created_at`, `updated_at` | Audit metadata |

Unique constraint: `(passage_evidence_id, control_id)`.

## 4. Provenance and stale evidence

Creation never accepts caller-supplied offsets or hashes. The service loads the
passage through a project-scoped query and derives document/project/source
fields from persisted data.

Source status is computed on read:

* `CURRENT` — passage exists and key, hash, offsets and text match the snapshot.
* `STALE` — passage exists but any snapshot field differs.
* `MISSING` — passage row no longer exists.

The snapshot is never rewritten. Reprocessing a document replaces derived
passages; accepted evidence remains historically traceable through
`source_quote`, `content_hash`, offsets and `passage_key`, and is reported as
stale/missing rather than silently re-pointed.

## 5. Lifecycle

* New evidence is always `PROPOSED`.
* Only `REVIEW_GAP_ASSESSMENT` can accept or reject.
* Rejection retains the row and its source snapshot.
* Acceptance records reviewer identity and timestamp.
* Manual control associations are created `ACCEPTED`; rule/suggested
  associations are `PROPOSED`.
* Reprocessing never erases accepted evidence.

## 6. Suggestions

`suggest_for_control()` uses deterministic lexical retrieval over stored
passages with control keywords from `CONTROL_KEYWORD_RULES` plus the control
title. Results must resolve to real persisted passages. Suggestions are marked
`SUGGESTED` / `PROPOSED` and never create a compliance decision. No vector
database, embedding, external AI service or new dependency is used.

## 7. RBAC and audit

| Operation | Permission |
|---|---|
| View evidence and links | `VIEW_PROJECT` |
| Create evidence from passage | `RUN_ANALYSIS` |
| Suggest evidence | `RUN_ANALYSIS` |
| Accept/reject evidence | `REVIEW_GAP_ASSESSMENT` |
| Review/remove control link | `REVIEW_GAP_ASSESSMENT` |

Audit actions: `EVIDENCE_CREATED_FROM_PASSAGE`, `EVIDENCE_SUGGESTED`,
`EVIDENCE_ACCEPTED`, `EVIDENCE_REJECTED`, `EVIDENCE_CONTROL_ASSOCIATED`,
`EVIDENCE_CONTROL_REMOVED`. Audit rows contain identifiers and state
transitions, never full document text.

## 8. Legacy compatibility

Legacy `ControlEvidenceLink` rows are not modified. They remain readable through
`ControlMappingService`. Passage evidence is shown separately in the UI and is
never labelled as legacy document-level evidence. No passage reference is
fabricated for old evidence.

## 9. UI

The Document Workspace now shows passage-backed evidence, source status,
associated controls, manual creation from a selected passage, deterministic
suggestions for a selected control, and accept/reject actions for authorized
reviewers. All data is read through `PassageEvidenceService`; the UI issues no
SQL.

## 10. Reports

Passage evidence is embedded in new Assessment Report snapshots as versioned
provenance (`snapshot_version = "2.0.0"`). Existing `1.0.0` snapshots remain
readable and are not rewritten. PDF, DOCX and XLSX render the stored provenance;
they never query live passage tables. Evidence association is traceability, not
a compliance decision.

## 11. Hardening in 7.2.1/7.2.2

* `create_from_passage_key()` resolves a project-scoped document/passage key and
  avoids trusting a UI-supplied `DocumentPassage.id`.
* `suggest_for_control()` creates all suggestions in one transaction.
* Source status now includes `section_key` changes.
* `PassageEvidenceRepository` exposes project-scoped bulk reads for report
  assembly.
* The Document Workspace uses the passage key, not a non-existent
  `PassageView.id`.

## 12. Limitations

* Lexical suggestions only; no semantic ranking.
* Page-level citation remains unavailable until extraction persists page
  metadata.
* Stale evidence is reported, not automatically re-linked.
* Full document versioning is out of scope.
* The passage-level evidence table is an extension of the evidence model; the
  original finding-scoped `Evidence` table remains unchanged.
* Snapshot provenance is captured at report generation time; historical
  snapshots are never backfilled.