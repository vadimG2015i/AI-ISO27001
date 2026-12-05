# Milestone 7 — Data and Traceability Model

**Project:** AI-ISO27001
**Milestone:** 7.0
**Task:** 7.0.0
**Status:** Planning only — no source changes
**Date:** 2026-11-28

This document designs the end-to-end traceability chain and identifies which
links already exist, which are weak, and which are missing. It proposes additive
data changes only.

---

## 1. Required chain

```
Source Document → Source Passage → Evidence → Control → Finding →
Review Decision → Risk → Treatment → Assessment Report
```

A report must be able to explain **why** a finding exists and show the supporting
evidence. A text citation alone is not sufficient provenance.

---

## 2. As-is state (actual models)

| Link | Implemented by | Strength | Notes |
|---|---|---|---|
| Source Document | `Document` (`db/models.py:72`) | Strong | SHA-256 dedup per project (`:79`), immutable stored file, `raw_text`, `extracted_metadata` |
| Document version | — | **Missing** | No version column/table; re-upload is a new document |
| Source Passage | `EvidenceSourceLocation` (`:529`) + `Evidence.start/end_offset` (`:516`) | Strong | Raw + prepared offsets, page/paragraph/sheet/cell/table coordinates; quote validated before persistence |
| Evidence | `Evidence` (`:486`) | Strong | Finding-scoped, `source_quote`, offsets, `chunk_id`, optional page/section |
| Evidence verification | — | **Missing** | No verification state/actor; only quote validation at write time |
| Control | `ISOControl` (`:100`) | Strong | Structural catalog, `standard_version` |
| Evidence → Control | `ControlEvidenceLink` (`:122`) | **Weak** | `evidence_id` is FK to `documents.id` (`:141`), i.e. document-level, not passage-level |
| Finding | `Finding` (`:422`) | Strong | `analysis_id`, `finding_key`, category, justification, nullable severity |
| Finding → Control | `Finding.requirement_refs` JSON (`:472`) | **Weak** | No FK/link table; refs filtered against catalog |
| Review Decision | `Finding.status` + `AuditLog` (`:304`); `GapAssessment.human_*` (`:204`) | Partial | No first-class decision entity; history reconstructed from audit |
| Risk | `Risk` (`:667`) | Strong | `source_finding_ids_json` (`:690`) |
| Finding → Risk | JSON id array | **Weak** | No FK; referential integrity not enforced |
| Treatment | `RiskTreatment` (`:748`), actions/reviews | Strong | Full lifecycle |
| Assessment Report | `AssessmentReport` (`:570`) + `AssessmentReportExport` (`:625`) | Strong | Immutable, versioned, fingerprinted; snapshot includes findings, evidence, source locations, review history, risk overview (`assessment_report_service.py:104-412`) |
| Assessment snapshot (control status) | — | **Partial** | Control status lives in mutable `GapAssessment`; only report-level snapshots exist |

**Conclusion:** document→passage→evidence and report snapshots are strong. The
weak links are **evidence→control**, **finding→control**, **finding→risk**, and
**document versioning / reassessment**.

---

## 3. Target logical model (additive)

### 3.1 Document versioning

```
Document (1) ──< DocumentVersion (N)
DocumentVersion: id, document_id, version_no, file_hash, stored_path,
                 extracted_metadata, created_at, created_by
```

* `Document` remains the logical document; `DocumentVersion` is immutable.
* Current upload creates version 1; re-upload of a changed hash creates a new
  version instead of a duplicate document.
* Evidence/findings reference `document_version_id` (nullable for legacy rows).

### 3.2 Passage-level control link

```
ControlEvidenceLink (existing, document-level)
        + evidence_row_id  (nullable FK -> evidence.id)
```

* Backfill: for links created from a finding, set `evidence_row_id`.
* New mappings default to passage-level when evidence exists.
* `mapping_source` already supports `AUTOMATED_RULE`, `AI_RECOMMENDED`,
  `MANUAL_AUDITOR` (`db/models.py:143`).

### 3.3 Finding ↔ Control link

```
FindingControl (new)
  id, project_id, finding_id, control_id, link_source, confidence,
  review_status, created_at
  UNIQUE(project_id, finding_id, control_id)
```

* Replaces reliance on `requirement_refs` JSON for traversal.
* `requirement_refs` remains as the AI-declared hint; `FindingControl` is the
  reviewed link.

### 3.4 Review decision

Reuse `AuditLog` as the append-only decision ledger and add a thin read model:

```
ReviewDecision (read model / optional table)
  id, project_id, entity_type, entity_id, decision, actor_user_id,
  reason, correlation_id, created_at
```

* `entity_type` ∈ {finding, control_assessment, evidence, mapping}.
* `decision` ∈ {accept, reject, needs_more_evidence, reopen}.
* AI never writes decisions; only `APPROVE_GAP_ASSESSMENT` /
  `REVIEW_GAP_ASSESSMENT` holders.

### 3.5 Risk link

```
RiskFinding (new)
  id, project_id, risk_id, finding_id, link_source, created_at
  UNIQUE(project_id, risk_id, finding_id)
```

* `Risk.source_finding_ids_json` remains for backward compatibility and export.
* The link table gives referential integrity and traversal.

### 3.6 Assessment snapshot

```
AssessmentSnapshot (new, or reuse AssessmentReport)
  id, project_id, snapshot_version, fingerprint, scope_json,
  control_status_json, finding_ids_json, evidence_ids_json,
  supersedes_snapshot_id, created_at, created_by
```

* Control-level status snapshot, complementing the document/report snapshot.
* Immutable; a reassessment creates a new snapshot.

---

## 4. Invariants

1. Every `Evidence` has at least one `EvidenceSourceLocation` with a verbatim
   quote and offsets (already enforced at write time).
2. Every material `Finding` has ≥1 evidence row (report builder flags
   otherwise).
3. `ControlEvidenceLink` must reference either a document or an evidence row;
   passage-level preferred.
4. AI can create `AI Draft` / `PROPOSED` rows only; human approval is a separate
   audited step.
5. Missing evidence maps to `INFORMATION_ABSENT` / `INSUFFICIENT_EVIDENCE`, never
   `NON_COMPLIANT`.
6. Reports/snapshots are immutable; corrections are new versions.
7. Deleting a document does not rewrite snapshots; `document_id` is SET NULL and
   snapshots keep identifiers.

---

## 5. Example (target)

```json
{
  "document": {"id": "doc-1", "version": 2, "hash": "sha256:..."},
  "passage": {"document_version_id": "dv-2", "start": 1200, "end": 1500,
              "page": 3, "section": "5.1"},
  "evidence": {"id": "ev-1", "finding_id": "f-1", "quote": "...",
               "verification": "VERIFIED", "verified_by": "auditor-1"},
  "control": {"id": "A.5.15", "standard_version": "ISO/IEC 27001:2022"},
  "link": {"evidence_row_id": "ev-1", "control_id": "A.5.15",
           "source": "AI_RECOMMENDED", "review_status": "ACCEPTED"},
  "finding": {"id": "f-1", "category": "POTENTIAL_GAP", "status": "ACCEPTED"},
  "decision": {"entity": "finding:f-1", "decision": "accept",
               "actor": "auditor-1"},
  "risk": {"id": "r-1", "source_finding_ids": ["f-1"]},
  "treatment": {"risk_id": "r-1", "strategy": "Mitigate", "status": "IN_PROGRESS"},
  "snapshot": {"id": "as-1", "fingerprint": "sha256:...",
               "supersedes": null}
}
```

---

## 6. Migration plan (all additive)

| Change | Type | Backfill | Risk |
|---|---|---|---|
| `document_versions` | New table | Create v1 from existing documents | Low |
| `document_version_id` on evidence/findings | New nullable column | Derive from document | Low |
| `control_evidence_links.evidence_row_id` | New nullable column | Derive from finding evidence | Low |
| `finding_controls` | New table | Derive from validated `requirement_refs` | Medium (dedup) |
| `risk_findings` | New table | Derive from `source_finding_ids_json` | Low |
| `assessment_snapshots` | New table | Optional; start empty | Low |
| `semantic_analysis_runs.prompt_version/strategy_version` | New columns | Default `unknown` | Low |

No destructive change; no rewrite of existing rows.

---

## 7. Traceability acceptance criteria

* Given a report finding, the UI can show document, version, page/section,
  quote, evidence id, control id, review decision and risk id.
* Given a control, the UI can list all evidence passages and findings.
* Given a risk, the UI can list source findings and their evidence.
* Deleting a document leaves snapshots readable with explicit limitations.
* A reassessment produces a new snapshot and marks the old one superseded.
---

## 8. Task 7.3.1 assessment snapshot model

`assessment_snapshots` is additive (migration 4) and immutable at the ORM level.
Key fields: project/control, `snapshot_version`, `schema_version`,
`algorithm_version`, status, rationale, evidence fingerprint/provenance,
finding ids, criteria provenance, approval state and `supersedes_snapshot_id`.

Unique constraint: `(project_id, control_id, snapshot_version)`.
Reassessment and approval allocate the next version; old rows remain readable.

Fingerprint inputs: passage evidence id/content hash/status, control-link status,
source integrity, legacy links separately, finding ids/status, algorithm and
criteria version. The fingerprint is deterministic and excludes timestamps.

## 9. Task 7.3.2 criterion and preliminary-status fields

Migration 5 adds nullable `assessment_snapshots.preliminary_status`; existing rows
remain valid and read back as their current status. `criteria_json` stores the
criterion id, description, source/version, `normative`, `applicable`, criterion
status (`SUPPORTED`, `NOT_SUPPORTED`, `CONTRADICTED`), supporting/contradicting
evidence ids and rationale.

The evidence/criteria fingerprint includes the evaluated criteria, so changing a
criterion definition or its evidence associations makes an approval stale.
Report snapshot v4 adds `preliminary_status` and `criteria` to each embedded
assessment; v1–v3 snapshots remain readable with safe defaults.

## 10. Task 7.3.3 criterion provenance and completeness model

Migration 6 adds:

* `assessment_criterion_sets`: project/control/scope, set version, source
  type/title/document/version/location, criteria JSON and fingerprint,
  completeness status, source verification status, normative basis, reviewer and
  review timestamp.
* `assessment_criterion_evidence_links`: project/control/set/criterion/evidence,
  relation (`SUPPORTS` or `CONTRADICTS`), review status, rationale, reviewer and
  review timestamp.
* `assessment_snapshots` columns: `criterion_set_id`,
  `criterion_set_version`, `criterion_set_fingerprint`,
  `completeness_status`, `source_verification_status`, `conflicts_json`.

The assessment fingerprint includes the criterion-set metadata, evaluated
criteria, reviewed evidence associations, passage evidence and findings. Any
change to source, criteria, completeness, association or evidence makes an
approval stale.

Report snapshot v5 adds the same provenance/completeness/conflict fields to each
embedded assessment. v1–v4 snapshots remain readable; v4 fingerprints ignore the
new fields.

## 11. Task 7.4.1 SoA lifecycle model

Migration 7 adds:

- `soa_versions`: project, version number, catalog version, workflow status,
  fingerprint, creator/submitter/approver, approval rationale and timestamps.
- `soa_version_items`: control applicability, justification, implementation
  status, responsible role, target date, explicit risk/treatment/evidence ids,
  optional assessment snapshot id and review status.
- `assessment_snapshots` columns: `soa_version_id`, `soa_fingerprint`,
  `soa_workflow_status`.

`StatementOfApplicabilityItem` remains the current projection synchronized on
approval. Approved versions and items are history and are never edited in place.
The assessment fingerprint includes the approved SoA version fingerprint, so a
new SoA approval invalidates dependent assessment approvals.

Report snapshot v6 adds SoA provenance to each embedded assessment. v1–v5
snapshots remain readable; v5 fingerprints ignore the new fields.
