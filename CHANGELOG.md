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

