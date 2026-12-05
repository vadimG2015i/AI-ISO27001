# Passage Evidence Snapshot Provenance Design

**Project:** AI-ISO27001  
**Milestone:** 7.2  
**Task:** 7.2.2-D  
**Status:** Design only — no source changes  
**Date:** 2026-11-28

This document proposes an additive, versioned provenance contract for
Assessment Report snapshots. It does not change the existing finding-scoped
`Evidence` model or legacy document-level `ControlEvidenceLink` rows.

---

## 1. Confirmed current state

### 1.1 Passage evidence source of truth

`PassageEvidence` (`src/iso_assistant/db/models.py:1403-1471`) stores:

- identity: `id`, `project_id`, `document_id`, `passage_id`, `finding_id`;
- immutable source snapshot: `passage_key`, `section_key`, `source_quote`,
  `start_offset`, `end_offset`, `content_hash`;
- review state: `origin`, `status`, `review_notes`;
- actor metadata: `created_by`, `created_at`, `reviewed_by`, `reviewed_at`;
- `updated_at`.

`passage_id` is a convenience FK with `ON DELETE SET NULL`
(`db/models.py:1439-1443`, migration at `db/migrations.py:267-270`). The source
snapshot is not rewritten when the derived passage is replaced.

### 1.2 Control association source of truth

`PassageEvidenceControlLink`
(`src/iso_assistant/db/models.py:1474-1521`) stores:

- `project_id`, `passage_evidence_id`, `control_id`;
- `mapping_source`, `mapping_reason`, `confidence_score`;
- `review_status`, `reviewed_by`, `reviewed_at`, `review_notes`;
- `created_by`, `created_at`, `updated_at`.

Unique constraint: `(passage_evidence_id, control_id)`
(`db/models.py:1483-1488`).

### 1.3 Passage and section source of truth

`DocumentPassage` (`db/models.py:1363-1400`) stores `section_key`,
`passage_key`, `text`, offsets, `page_number`, `content_hash` and
`segmentation_version`.

`DocumentSection` (`db/models.py:1325-1360`) stores `id`, `section_key`,
`title`, `level`, `parent_key`, offsets and `page_number`.

**Gap:** `PassageEvidence` stores `section_key` but no `section_id`. A snapshot
can include a section ID only by resolving the current section row at report
generation time. The stable historical reference is `section_key`.

### 1.4 Current source status logic

`PassageEvidenceService._source_status()` at
`src/iso_assistant/services/passage_evidence_service.py:188-201` returns:

- `MISSING` when the passage row is absent.
- `STALE` when passage key, content hash, offsets or text differ.
- `CURRENT` otherwise.

It does not compare `section_key`. A section re-parenting or retitling that
leaves the passage text and offsets unchanged is still reported as `CURRENT`.

### 1.5 Legacy evidence

Legacy `Evidence` (`db/models.py:486-526`) is finding-scoped:
`finding_id` is non-null. Legacy `ControlEvidenceLink`
(`db/models.py:122-164`) is document-level: `evidence_id` is a FK to
`documents.id`, not `evidence.id`.

The report snapshot currently represents only legacy finding evidence through
`ReportEvidence` (`reports/contracts.py:54-71`). It has no passage-level
provenance and no representation for evidence with a null finding.

---

## 2. Target chain

The snapshot must preserve this chain without requiring live lookups at export
time:

```text
AssessmentReportSnapshot
  -> ReportControlProvenance
     -> control_id / control_title
     -> ReportPassageEvidenceProvenance
        -> evidence_id / evidence_type
        -> document_id / document_filename
        -> section_id? / section_key
        -> passage_id? / passage_key
        -> start_offset / end_offset / content_hash
        -> excerpt / source_quote
        -> evidence review status
        -> source integrity status
        -> creator / reviewer metadata
        -> link review status and mapping provenance
```

For legacy document-level evidence, the same record is emitted with
`evidence_type = "LEGACY_DOCUMENT"`, no passage ID/key and a legacy source
status. No passage reference is fabricated.

---

## 3. Proposed versioned contract

### 3.1 Versioning

- New snapshot version: `2.0.0`.
- Existing snapshots remain `1.0.0`.
- Unknown versions fail closed.
- `1.0.0` is read through a legacy adapter that leaves the stored JSON
  unchanged.
- `2.0.0` is the first version containing passage provenance.

### 3.2 Pydantic shape

The following is a design contract, not implemented code:

```python
class ReportEvidenceType(StrEnum):
    PASSAGE = "PASSAGE"
    LEGACY_DOCUMENT = "LEGACY_DOCUMENT"


class ReportSourceIntegrity(StrEnum):
    CURRENT = "CURRENT"
    STALE = "STALE"
    MISSING = "MISSING"
    LEGACY = "LEGACY"


class ReportEvidenceReviewStatus(StrEnum):
    PROPOSED = "PROPOSED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class ReportPassageEvidenceProvenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    provenance_id: str
    evidence_id: str
    evidence_type: ReportEvidenceType

    control_id: str
    control_title: str | None

    document_id: str | None
    document_filename: str | None
    section_id: str | None
    section_key: str | None
    passage_id: str | None
    passage_key: str | None

    start_offset: int | None
    end_offset: int | None
    content_hash: str | None
    excerpt: str | None
    source_quote: str | None

    evidence_status: ReportEvidenceReviewStatus
    source_integrity: ReportSourceIntegrity
    origin: str | None

    created_by: str | None
    created_at: datetime | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_notes: str | None

    link_id: str | None
    mapping_source: str | None
    mapping_reason: str | None
    confidence_score: float | None
    link_review_status: ReportEvidenceReviewStatus | None
    link_reviewed_by: str | None
    link_reviewed_at: datetime | None
    link_created_by: str | None
    link_created_at: datetime | None


class ReportControlProvenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    control_id: str
    control_title: str | None
    evidence: list[ReportPassageEvidenceProvenance] = Field(default_factory=list)


class AssessmentReportSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_version: str
    report_id: str | None = None
    # existing fields unchanged...
    evidence_provenance: list[ReportControlProvenance] = Field(default_factory=list)
    excluded_provenance: list[ReportPassageEvidenceProvenance] = Field(
        default_factory=list
    )
```

`report_id` is optional only for legacy `1.0.0` compatibility. New `2.0.0`
snapshots should set it. To do so, the report ID must be allocated before
`ReportSnapshotBuilder.build()` and reused for the `AssessmentReport` row.

### 3.3 Required fields by evidence type

| Field | Passage evidence | Legacy document evidence |
|---|---|---|
| `evidence_id` | `PassageEvidence.id` | legacy `Evidence.id` |
| `evidence_type` | `PASSAGE` | `LEGACY_DOCUMENT` |
| `control_id` | linked control | legacy linked control |
| `document_id` | stored document ID | stored document ID |
| `section_key` | stored section key | legacy `Evidence.section` if present |
| `passage_id` / `passage_key` | stored values | `None` |
| offsets / hash | stored snapshot values | legacy offsets; hash may be `None` |
| excerpt | stored `source_quote` or bounded excerpt | stored `source_quote` |
| review status | `PassageEvidence.status` | legacy review status if available |
| source integrity | computed at snapshot time | `LEGACY` |
| creator/reviewer | stored metadata | legacy metadata if available |
| link metadata | `PassageEvidenceControlLink` | legacy `ControlEvidenceLink` |

### 3.4 Source integrity at snapshot time

The snapshot must store the status computed during generation, not at export:

- `CURRENT`: passage exists and key, hash, offsets and text match.
- `STALE`: passage exists but any compared field differs.
- `MISSING`: passage row is absent.
- `LEGACY`: legacy document-level evidence.

The snapshot must not silently re-point a stale or missing evidence record to a
replacement passage.

---

## 4. Inclusion policy

The report must distinguish accepted, proposed, rejected, stale, missing and
legacy evidence. The recommended default is:

| Evidence/link state | Default report treatment |
|---|---|
| `ACCEPTED` + `CURRENT` | Included as accepted current provenance. |
| `PROPOSED` | Included but clearly marked proposed; not counted as accepted evidence. |
| `REJECTED` | Excluded from the evidence register; retained in `excluded_provenance` with reason/status. |
| `STALE` | Included with `source_integrity = STALE`; not treated as current. |
| `MISSING` | Included with `source_integrity = MISSING`; historical quote/hash remain visible. |
| Legacy document-level | Included as `LEGACY_DOCUMENT` with `source_integrity = LEGACY`. |

This policy preserves auditability without turning a proposal or a stale source
into a confirmed compliance claim. The report UI and renderers should display
the status rather than hiding it.

A report-level `inclusion_policy` summary may be added as a small versioned
object, but the per-record statuses are mandatory.

---

## 5. Compatibility strategy

### 5.1 Legacy snapshots

Existing `1.0.0` snapshots must remain readable and unchanged.

Required reader behavior:

- Accept `snapshot_version == "1.0.0"` with `report_id = None`,
  `evidence_provenance = []`, `excluded_provenance = []`.
- Render legacy snapshots through the existing legacy evidence register.
- Do not recompute a legacy fingerprint using fields that did not exist in
  `1.0.0`.

### 5.2 Fingerprint compatibility

The current fingerprint is a canonical JSON dump of the whole snapshot except
`generated_at` and `content_fingerprint`
(`assessment_report_service.py:414-420`).

Adding fields to the Pydantic model changes `model_dump()` output for old
snapshots. The implementation must use a version-aware fingerprint:

- `1.0.0`: canonicalize only the legacy field set.
- `2.0.0`: canonicalize the new field set.

Without this, existing exports will fail `_load_validated()` because the
recomputed fingerprint will no longer match the stored fingerprint.

### 5.3 Unknown versions

`_parse_snapshot()` must accept exactly the supported legacy and current
versions and reject all others. The existing tests for unknown versions must
continue to pass.

### 5.4 No snapshot rewrite

No migration may rewrite `snapshot_json`. New reports use `2.0.0`; old reports
remain `1.0.0`.

---

## 6. Immutability guarantees

The snapshot must be immutable at three levels:

1. **Model:** frozen Pydantic models with `extra="forbid"`.
2. **Service:** no update path for `snapshot_json`; corrections create a new
   report version.
3. **Export:** renderers receive only the stored snapshot and never query live
   evidence/passage/control tables.

The database cannot currently enforce snapshot immutability. A future hardening
option is a database trigger or a separate immutable snapshot table, but that is
not required for 7.2.2 and would be a new migration.

Later changes to passage evidence review status, control links, passage rows or
document metadata must not alter an existing snapshot. They may affect a newly
generated report version only.

---

## 7. Security boundaries

### 7.1 Generation

Snapshot provenance assembly must run inside
`AssessmentReportService._generate()` after the existing trusted-context and
project-access checks (`assessment_report_service.py:441-444`, `:490`).

All passage evidence, passage, document and control lookups must be
project-scoped. Caller-supplied evidence/passage/control IDs must not be
trusted for snapshot construction.

### 7.2 Export

Export remains unchanged at the boundary:

- trusted context;
- `VIEW_PROJECT` and `RUN_ANALYSIS`;
- project access;
- stored snapshot only;
- fingerprint verification.

No new permission is required for reading provenance that is already part of a
report the caller can read.

### 7.3 Audit

Report generation already writes `ASSESSMENT_REPORT_GENERATED`. The audit
`new_state` should include provenance counts and the snapshot version, but not
full document text.

Passage evidence mutations already have dedicated audit actions
(`constants.py:285-290`).

### 7.4 Input substitution

The snapshot builder must use identifiers from project-scoped database rows,
not from request data. A control ID from a link row is safe only after the link
row has been loaded through a project-scoped query.

---

## 8. Open design decisions

1. Whether `report_id` is added to the snapshot or kept only on the row. The
   requirement asks for report ID in the payload; adding it requires allocating
   the ID before build.
2. Whether `section_id` is captured by a live lookup at generation time or
   omitted in favor of the stable `section_key`.
3. Whether rejected evidence is retained in `excluded_provenance` or omitted
   entirely. Retention is recommended for auditability.
4. Whether the legacy evidence register remains the only rendered source for
   `1.0.0` snapshots. This is recommended.

These decisions do not change the confirmed architecture: provenance must be
captured in the service before the pure snapshot builder runs, and all exports
must continue to render only the stored snapshot.