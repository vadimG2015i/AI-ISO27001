# Task 7.2.1 — Evidence-to-Control Traceability

**Project:** AI-ISO27001
**Milestone:** 7.2 — Evidence Intelligence & Traceability
**Task:** 7.2.1
**Status:** Complete with documented limitations
**Date:** 2026-11-28
**Recommendation:** PASS WITH LIMITATIONS

## 1. Initial architecture discovery

The implementation is based on the actual source inspected before coding.

| Existing component | Actual current responsibility | Planned/actual change |
|---|---|---|
| `Document` (`db/models.py:72`) | Uploaded source, `raw_text`, SHA-256 dedup | Reused unchanged |
| `DocumentSection` / `DocumentPassage` (`:1325`, `:1363`) | Derived section/passage with stable keys, offsets and content hash | Used as source anchor |
| `Evidence` (`:486`) | Finding-scoped evidence; `finding_id` is `NOT NULL`; quote validated against source chunk | Reused unchanged; not modified |
| `EvidenceSourceLocation` (`:529`) | Original-document coordinates for finding evidence | Reused unchanged |
| `ControlEvidenceLink` (`:122`) | Legacy document-level link; `evidence_id` is a **document** FK; unique `(project_id, control_id, evidence_id)` | Reused unchanged; legacy rows preserved |
| `ISOControl` (`:100`) | ISO 27001 control catalog | Reused unchanged |
| `FindingsService` (`services/findings_service.py`) | Finding/evidence persistence and review | Preserved; no duplicate finding service |
| `ControlMappingService` (`services/control_mapping.py`) | Legacy document mapping, keyword rules, review | Reused for control keywords and legacy reads |
| `DocumentIntelligenceService` (`services/document_intelligence_service.py`) | Classification, sections/passages, lexical retrieval | Reused for deterministic suggestions |
| `AssessmentReportService` (`services/assessment_report_service.py`) | Immutable report snapshots over findings/evidence | Preserved; snapshots not rewritten |
| `AuditLogger` / `AuditAction` | Atomic audit trail | Extended with passage evidence actions |
| Migration framework (`db/migrations.py`) | Versioned, additive, idempotent migrations | `SCHEMA_VERSION = 3` |

### Key discovery that shaped the design

The existing `Evidence` model cannot be reused for passage evidence without a
schema change: `evidence.finding_id` is `NOT NULL` and all finding/report
consumers depend on it. Making it nullable would require a destructive table
rebuild, which this task forbids. The implementation therefore adds a
passage-level extension table (`passage_evidence`) and leaves the original
`Evidence` table untouched. This avoids a second finding/evidence workflow and
preserves every existing consumer.

Legacy `ControlEvidenceLink.evidence_id` is a document FK, not an `Evidence` FK.
Changing it would break legacy rows and the existing unique constraint. A
separate `passage_evidence_control_links` table is therefore used for
passage-level associations; legacy links remain readable through the existing
`ControlMappingService`.

## 2. Files created and modified

### Created

* `src/iso_assistant/services/passage_evidence_service.py`
* `tests/unit/test_passage_evidence_service.py`
* `tests/integration/services/test_passage_evidence_service.py`
* `docs/architecture/PASSAGE_EVIDENCE_TRACEABILITY.md`
* `docs/reports/TASK_7_2_1_EVIDENCE_TO_CONTROL_TRACEABILITY.md`
* `docs/reports/task_7_2_1/*` (full source/test appendices)

### Modified

* `src/iso_assistant/db/models.py` — added `PassageEvidence`,
  `PassageEvidenceControlLink`.
* `src/iso_assistant/db/migrations.py` — `SCHEMA_VERSION = 3`; additive
  `passage_evidence` migration.
* `src/iso_assistant/db/repository.py` — added
  `PassageEvidenceRepository`.
* `src/iso_assistant/constants.py` — added six audit actions.
* `src/iso_assistant/db/__init__.py` — exported new models.
* `ui/document_workspace.py` — passage evidence creation, suggestions, review,
  source status and control association UI.

No existing finding, evidence, report, risk or legacy mapping behavior was
rewritten.

## 3. Database schema and migration

`SCHEMA_VERSION` moves from `2` to `3`. Migration `3` is additive and
idempotent (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`).

New tables:

* `passage_evidence`
* `passage_evidence_control_links`

New indexes include project/status, document, passage, review, control and the
unique identity/association constraints. No existing table is dropped or
rewritten. `PRAGMA integrity_check` and `foreign_key_check` pass through the
existing migration verification.

## 4. Provenance model and stale-evidence strategy

`PassageEvidence` stores an immutable source snapshot:

* `passage_key`
* `section_key`
* `source_quote`
* `start_offset`, `end_offset`
* `content_hash`

`passage_id` is a convenience FK with `ON DELETE SET NULL`. Reprocessing a
document replaces derived passages; the evidence snapshot remains. Source status
is computed on read:

* `CURRENT` — passage exists and all snapshot fields match.
* `STALE` — passage exists but key/hash/offsets/text differ.
* `MISSING` — passage row is gone.

The service never accepts caller-supplied offsets or hashes and never silently
substitutes a different passage.

## 5. Service-layer architecture

`PassageEvidenceService` owns:

* `create_from_passage()` — project-scoped passage load, derived provenance,
  idempotent evidence creation, optional control association, atomic audit/commit.
* `suggest_for_control()` — deterministic lexical suggestions over real passages,
  always `SUGGESTED` / `PROPOSED`.
* `review_evidence()` — accept/reject with reviewer identity and timestamp.
* `review_link()` / `remove_link()` — association review/removal.
* `get()`, `list_for_document()`, `list_for_control()` — RBAC-safe reads with
  computed source status.

The service uses `PassageEvidenceRepository`, `DocumentIntelligenceService`,
`ControlMappingService` keyword rules, `AuditLogger`, and the existing
`require_trusted_context()` boundary. The UI performs no SQL or ORM writes.

## 6. RBAC and audit matrix

| Operation | Permission | Audit action |
|---|---|---|
| View evidence/links | `VIEW_PROJECT` | — |
| Create evidence from passage | `RUN_ANALYSIS` | `EVIDENCE_CREATED_FROM_PASSAGE` |
| Suggest evidence | `RUN_ANALYSIS` | `EVIDENCE_SUGGESTED` |
| Accept evidence | `REVIEW_GAP_ASSESSMENT` | `EVIDENCE_ACCEPTED` |
| Reject evidence | `REVIEW_GAP_ASSESSMENT` | `EVIDENCE_REJECTED` |
| Associate control | `RUN_ANALYSIS` (manual) | `EVIDENCE_CONTROL_ASSOCIATED` |
| Review/remove association | `REVIEW_GAP_ASSESSMENT` | `EVIDENCE_CONTROL_ASSOCIATED` / `EVIDENCE_CONTROL_REMOVED` |

Audit rows contain identifiers and state transitions, not full document text.
All audit writes share the business transaction.

## 7. UI behavior

Document Workspace now provides:

* passage-backed evidence table with origin, status, source status and controls;
* creation of evidence from a selected stored passage;
* optional control association at creation;
* deterministic suggestions for a selected control;
* accept/reject actions for authorized reviewers;
* explicit separation from legacy document-level links.

All reads/writes go through `PassageEvidenceService`.

## 8. Legacy compatibility

* Legacy `ControlEvidenceLink` rows are untouched and remain readable through
  `ControlMappingService`.
* No passage reference is fabricated for old evidence.
* Passage evidence is displayed separately and is not labelled as
  passage-verified legacy evidence.
* Existing report snapshots remain immutable and are not rewritten.

## 9. Exact test commands and results

Environment: Windows, project `.venv`, `PYTHONPATH=src;.`.

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest tests\unit\test_passage_evidence_service.py -q` | 7 passed |
| `.\.venv\Scripts\python.exe -m pytest tests\integration\services\test_passage_evidence_service.py -q` | 2 passed |
| `.\.venv\Scripts\python.exe -m pytest tests\unit -q` | **1541 passed, 11 skipped** |
| `.\.venv\Scripts\python.exe -m pytest tests\integration\services -q` | **87 passed** |
| `.\.venv\Scripts\python.exe -m pytest tests\integration -q` | **332 passed, 6 skipped** |
| `.\.venv\Scripts\python.exe -m ruff check <changed files>` | All checks passed |

No live LLM, network, production database or external service was used.

## 10. Known limitations

* Passage evidence is not yet embedded in the legacy assessment report
  snapshot contract; existing snapshots remain immutable. A future snapshot
  version can add passage provenance.
* Suggestions are lexical only; no embeddings or semantic ranking.
* Stale evidence is reported, not automatically re-linked.
* Page-level citation remains unavailable until extraction persists page
  metadata.
* Full document versioning is out of scope.
* The passage-level evidence table is an extension of the evidence model; the
  original finding-scoped `Evidence` table remains unchanged.

## 11. Git status

No commit, push, reset, checkout, clean, restore or stash was performed.
Pre-existing uncommitted changes were preserved.

`git status --porcelain` entry count: **193 before → 195 after**. The increase
reflects the new service, tests, architecture document, report and appendix
directory.

## 12. Full source appendix index

All appendices are complete files, not snippets.

* `task_7_2_1/SOURCE_01_MODELS.py` — `src/iso_assistant/db/models.py`
* `task_7_2_1/SOURCE_02_MIGRATIONS.py` — `src/iso_assistant/db/migrations.py`
* `task_7_2_1/SOURCE_03_REPOSITORY.py` — `src/iso_assistant/db/repository.py`
* `task_7_2_1/SOURCE_04_CONSTANTS.py` — `src/iso_assistant/constants.py`
* `task_7_2_1/SOURCE_05_DB_INIT.py` — `src/iso_assistant/db/__init__.py`
* `task_7_2_1/SOURCE_06_PASSAGE_EVIDENCE_SERVICE.py` — `src/iso_assistant/services/passage_evidence_service.py`
* `task_7_2_1/SOURCE_07_DOCUMENT_WORKSPACE_UI.py` — `ui/document_workspace.py`
* `task_7_2_1/TEST_01_PASSAGE_EVIDENCE_UNIT.py` — `tests/unit/test_passage_evidence_service.py`
* `task_7_2_1/TEST_02_PASSAGE_EVIDENCE_INTEGRATION.py` — `tests/integration/services/test_passage_evidence_service.py`
* `task_7_2_1/DOC_01_ARCHITECTURE.md` — `docs/architecture/PASSAGE_EVIDENCE_TRACEABILITY.md`

## 13. Recommendation

**PASS WITH LIMITATIONS** — passage-backed evidence, control associations,
review lifecycle, stale-source detection, RBAC/audit, UI integration and legacy
compatibility are implemented and tested. The documented limitation is that
passage provenance is not yet part of assessment report snapshots.