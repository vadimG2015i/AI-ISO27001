# Changelog

All notable changes to the **AI-ISO27001** project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased] - Phase 2: Document Understanding & Content Analysis (Specification)

### Added (Specifications & Technical Design)
- **Technical Specification (`docs/PHASE2_SPECIFICATION.md`)**:
  - Detailed design for document chunking, semantic modality, and ISO 27001 evidence extraction.
  - Audit evidence taxonomy separating `EVIDENCE_OF_DESIGN` (mandates), `EVIDENCE_OF_CLAIM` (statements), and `EVIDENCE_OF_OPERATION` (technical artifacts/audited records).
  - Multi-dimensional modality matrix: modality type, negation polarity, temporal status, and exceptions.
  - Strict 4-level location precision (`EXACT`, `SECTION_ONLY`, `DOCUMENT_ONLY`, `UNKNOWN`) and character offset indexing.
  - Deterministic composite hashing (`SHA-256(document_content_hash + ruleset_canonical_json)`) with `rules-v1` canonical naming.
  - Race-condition mitigation: `UniqueConstraint("document_id", "run_version")` and retry backoff on `SQLITE_BUSY`.
  - History preservation on document deletion: `ForeignKey(ondelete="SET NULL")` with snapshot fields (`source_document_name`, `source_file_hash`).
  - Distinction between explicit deficiencies (`EXPLICIT_DEFICIENCY`) and unmentioned controls (`INFORMATION_ABSENT`).
- **Database Architecture Documentation (`docs/DATABASE.md`)**:
  - Documented existing Phase 1 tables (`projects`, `documents`, `iso_controls`, `audit_logs`).
  - Fully specified planned Phase 2 entities (`document_chunks`, `analysis_runs`, `evidence_findings`).
- **System Architecture (`docs/ARCHITECTURE.md`)**:
  - High-level modular overview, Phase 1 baseline vs. Phase 2 planned pipeline, and data flow.
- **AI Pipeline Specification (`docs/AI_PIPELINE.md`)**:
  - Offline-by-default architecture, MockLLMProvider design, rules pre-filter, and evidence classification matrix.
- **Security Architecture (`docs/SECURITY.md`)**:
  - Ingestion defenses, path traversal mitigations, symlink boundaries, and anti-hallucination evidence veracity rules.
- **Testing & QA Strategy (`docs/TESTING.md`)**:
  - Status of Phase 1 suite (38 passed, 2 skipped on Windows) and test specifications for Phase 2 implementation.

## [Unreleased] - Milestone 7.10 Architecture Consolidation & Contract Hardening

### Added
- Immutable ISMS governance service facade; governance UI now resolves objectives, internal audits, corrective actions, management reviews and dashboard services through one explicit boundary.
- Versioned document-intelligence pipeline contract v1.0 with typed ingestion, indexing and passage-evidence stage results, safe errors and partial-completion semantics.
- Twelve-workflow service/page boundary contract inventory and parameterized dispatch-boundary tests.
- Pydantic v2 `model_copy(update=...)` cleanup for the identified automation workflow test.
- Milestone 7.10 architecture, task specifications, completion reports and acceptance matrix.
- Missing Milestone 7.9 architecture, completion, test-evidence, acceptance and residual-action documents from the Library delivery package.

### Verification
- Focused regression: 193 passed, 11 skipped, 0 failed.
- Python compilation passed.
- Full repository regression, Ruff and browser acceptance remain unverified in the preparation environment; see `docs/reports/MILESTONE_7_10_IMPLEMENTATION_REPORT.md`.

## [Unreleased] - Milestone 7.9 ISMS Governance & Continual Improvement

### Added
- ISMS objectives and measurements, risk-based internal audit, nonconformity/corrective-action lifecycle, management review and continual-improvement dashboard documentation and implementation evidence.
- Governance architecture, task completion reports, test evidence, acceptance matrix and residual-action register.
- Additive database migration 17 and governance service/UI implementation (see the Milestone 7.9 completion and closure reports).

### Verification
- Historical final closure reports 2520 passed, 23 skipped, 0 failed after 7.9 hardening. See `docs/reports/TASK_7_9_FINAL_CLOSURE_REPORT.md`.

---

## [0.1.0] - 2026-11-06 - Phase 1: Document Ingestion & Storage Baseline

### Added
- **Secure Document Ingestion**:
  - File upload service supporting PDF, DOCX, and XLSX formats.
  - Multi-layer validation in `src/iso_assistant/security/file_validator.py` (extension check, magic bytes/signatures, max 25 MB limit).
  - Path traversal and symlink escape defenses using resolved paths and `is_relative_to()`.
  - Atomic file creation via exclusive write mode (`mode="xb"`).
  - SHA-256 file content hashing and duplicate detection per project.
- **Extraction Engine**:
  - `PDFExtractor` using `pdfplumber` for text and tabular data extraction.
  - `DOCXExtractor` using `python-docx` for paragraphs, headings, and tables.
  - `XLSXExtractor` using `openpyxl` for multi-sheet workbook parsing.
- **Persistence Foundation**:
  - SQLite database engine and session factory with WAL mode and foreign key enforcement.
  - Declarative SQLAlchemy models: `Project`, `Document`, `ISOControl`, `AuditLog`.
  - Clean initialization via `Base.metadata.create_all()` with schema compatibility check.
- **Testing Suite**:
  - 40 automated unit tests across security, parsers, and database operations (38 passed, 2 skipped on Windows).

