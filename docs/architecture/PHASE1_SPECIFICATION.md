# Phase 1 — Secure Document Ingestion

**Status:** implemented baseline, based on the source snapshot supplied with this review  
**Scope:** secure intake, validation, local storage, text/table extraction, metadata persistence, duplicate detection and upload audit event.  
**Package:** `src/iso_assistant/`  
**Primary implementation:** `services/document_service.py`

> This document describes the implementation visible in the supplied source archive. It is not a claim that every production-hardening feature has been implemented. Where the code has a limitation or an unimplemented extension point, it is called out explicitly.

## 1. Purpose and boundaries

Phase 1 converts an uploaded compliance artifact into a persisted `Document` record and an extracted text representation that later phases can consume. It establishes a trusted intake boundary before AI analysis, gap assessment, risk analysis or evidence interpretation.

### In scope

- Accept PDF, Microsoft Word OpenXML (`.docx`) and Excel OpenXML (`.xlsx`) files.
- Validate filename, size, extension, file signature and OpenXML ZIP integrity.
- Compute SHA-256 over the original uploaded bytes.
- Reject identical content already registered in the same project.
- Store the original file under a generated name in the configured upload directory.
- Extract text, tables and available document metadata.
- Persist the document record and extraction outcome in SQLite through SQLAlchemy.
- Record a `DOCUMENT_UPLOAD` audit event.
- Expose repository/service operations to retrieve, list and delete document records.

### Out of scope for Phase 1

- OCR for scanned/image-only PDFs.
- Semantic chunking, embeddings, vector search or retrieval-augmented generation.
- `AnalysisRun`, `DocumentChunk`, `ContentFinding` and `EvidenceReference` persistence (Phase 2 design).
- Automatic ISO control mapping or a conclusion that a document proves compliance.
- Malware scanning by a full antivirus engine; the current scanner is a small heuristic hook.
- Immutable/WORM storage, external object storage, tenant isolation or a complete user/role authorization system.
- Automatic database migrations.

## 2. Component map

| Component | Responsibility |
|---|---|
| `config.py` | Pydantic Settings; database URL, upload path, size limit, allowed extensions, LLM settings |
| `security/file_validator.py` | Filename sanitization, size/extension/signature checks, OpenXML ZIP integrity, SHA-256, heuristic scan hook |
| `extractors/base.py` | `AbstractBaseExtractor`, `ExtractedDocument`, `DocumentExtractionError` |
| `extractors/factory.py` | Dispatches by filename extension |
| `extractors/pdf_extractor.py` | PDF text and table extraction; `pypdf` fallback for text |
| `extractors/docx_extractor.py` | DOCX paragraphs, heading/list markers, tables and core properties |
| `extractors/xlsx_extractor.py` | XLSX worksheets, non-empty rows, cached formula values and workbook properties |
| `services/document_service.py` | Orchestrates validation, duplicate check, file write, extraction, DB persistence and audit |
| `db/models.py` | SQLAlchemy `Project`, `Document` and related domain models |
| `db/repository.py` | Project/document CRUD and hash lookup |
| `db/connection.py` | SQLite engine, sessions, foreign-key pragma, WAL and schema initialization |
| `security/audit_logger.py` | Audit event creation |
| `utils/logger.py` | Application logging |

## 3. End-to-end ingestion lifecycle

`DocumentService.ingest_document(db, project_id, filename, content, uploaded_by=..., upload_dir=None, raise_on_extraction_error=False)` is the orchestration entry point.

1. **Validate input.** `FileValidator.validate_file()` sanitizes the name and checks bytes, size, extension, signature and (for DOCX/XLSX) ZIP integrity. A failed result raises `DocumentValidationError`; no document record is created.
2. **Calculate identity.** SHA-256 is calculated from the original bytes. The repository checks `(project_id, file_hash)` for an existing document. A match raises `DuplicateDocumentError`.
3. **Resolve storage directory.** The configured `settings.upload_dir` is used unless an override is passed. The path is resolved and rejected if it is inside the Python source package directory.
4. **Generate storage name.** The storage name is based on the first 16 hex characters of SHA-256, a truncated sanitized stem (up to 40 characters) and the normalized extension.
5. **Create file exclusively.** The file is opened with mode `xb`, so an existing target is not overwritten. The resolved destination is checked to remain under the resolved upload directory.
6. **Extract content.** `ExtractorFactory` chooses a parser based on the sanitized extension. The result supplies text, tables, counts, metadata and warnings.
7. **Build database entity.** A `Document` row records project, sanitized filename, stored path, type/extension, hash, byte size, extraction status, extracted text, JSON metadata and processing error.
8. **Persist.** `DocumentRepository.save_document()` adds, commits and refreshes the entity. If DB persistence fails, the service attempts to remove the file created by this operation and raises `DocumentValidationError`.
9. **Audit.** The service calls `AuditLogger.log_action()` with `AuditAction.DOCUMENT_UPLOAD`, entity type `Document`, actor, new-state summary and a human-readable comment.
10. **Return.** The persisted ORM entity is returned.

### Important transaction boundary

The file write and database transaction are not one atomic transaction. The implementation uses compensating cleanup for the common case where DB persistence fails after the file has been created. A process crash between file creation and DB commit can still leave an orphan file. Likewise, the document row is committed by the repository before the audit call; the source does not demonstrate a single encompassing transaction that guarantees document and audit row atomicity. A future hardening task should define reconciliation for orphaned files and ensure audit persistence failure is handled explicitly.

## 4. Input validation and security controls

### 4.1 Supported formats and defaults

The default configuration permits `.pdf`, `.docx` and `.xlsx`, with a maximum upload size of **25 MiB** (`25 * 1024 * 1024` bytes). These are configuration defaults and can be overridden through Pydantic Settings/environment configuration.

| Extension | Expected MIME | Signature check |
|---|---|---|
| `.pdf` | `application/pdf` | `%PDF-` |
| `.docx` | Word OpenXML MIME | ZIP local-file signature `PK\\x03\\x04` |
| `.xlsx` | Excel OpenXML MIME | ZIP local-file signature `PK\\x03\\x04` |

The code validates the extension and signature itself; it does not trust a browser-provided MIME header. The `allowed_mime_types` setting exists, but the shown validator uses its own extension-to-MIME mapping and signature registry.

### 4.2 Filename sanitization

`sanitize_filename()`:

- removes NUL bytes;
- takes a basename and strips `/`, `\\` and `..` sequences;
- replaces characters outside the allowed word/space/dot/dash set with `_`;
- collapses whitespace/underscore runs;
- supplies an `upload_...` fallback for empty or dot-prefixed names.

The sanitized filename is stored as the document's display filename. The physical storage name is separately generated from the digest and sanitized stem.

### 4.3 Content checks

- Empty files are rejected.
- Files larger than `max_file_size_bytes` are rejected.
- Unsupported extensions are rejected.
- A header/signature mismatch is rejected.
- DOCX/XLSX ZIP containers are opened and `testzip()` is run; malformed ZIP structures or corrupted members are rejected.
- `_scan_for_malware()` rejects a small list of byte patterns (embedded PE marker, shell script marker and a PowerShell encoded-command string).

**Security limitation:** `_scan_for_malware()` is a heuristic deny-list, not antivirus, sandboxing, macro analysis or comprehensive malware detection. The ZIP integrity check does not by itself establish protection against ZIP bombs; no explicit expanded-size, entry-count or compression-ratio limits are visible in this validator. Do not describe these capabilities as implemented.

### 4.4 Storage path safeguards

- The destination directory is resolved.
- A destination inside the source package directory is rejected.
- The generated target is resolved and checked with `is_relative_to(target_dir)`.
- Exclusive creation (`xb`) prevents accidental overwrite.
- On an extraction failure with `raise_on_extraction_error=True`, the service attempts to remove the file created by the current operation.
- On DB persistence failure, the service also attempts to remove that file.

The code does not show encryption-at-rest, filesystem ACL management, antivirus quarantine, retention policy or secure deletion. Those must be addressed by deployment controls or later implementation.

## 5. Duplicate detection and document identity

The identity digest is SHA-256 of the complete original byte stream. Duplicate lookup is scoped to a project:

`(project_id, file_hash)`

The `documents` table declares `UniqueConstraint("project_id", "file_hash", name="uq_document_project_hash")`, providing a database-level race-condition guard in addition to the service's pre-insert lookup.

Consequences:

- Identical bytes in the same project are treated as a duplicate.
- Identical bytes in different projects may be ingested independently.
- A changed byte stream produces a different digest even if the extracted text is equivalent.
- The implementation does not perform fuzzy, semantic or filename-based deduplication.

A concurrent insert can still reach the database uniqueness constraint after both requests pass the initial lookup. The service catches persistence exceptions generically and reports a persistence error; it does not visibly translate that specific integrity error back into `DuplicateDocumentError`.

## 6. Extractor contract

All extractors implement the shared base interface and return an `ExtractedDocument` data object.

### 6.1 Common result structure

`ExtractedDocument` contains:

- `filename`;
- `raw_text`;
- `file_type`;
- `page_count`;
- `sheet_count`;
- `tables` as a list of tables, each containing rows and string cells;
- `metadata` dictionary;
- `warnings` list;
- `extraction_status` (`SUCCESS`, `EMPTY`, `PARTIAL` are documented by the data structure; the service also records `FAILED` when an exception escapes extraction);
- optional `error_message`.

The common contract also exposes convenience properties for extracted text and counts (see `base.py`). Metadata is JSON-serialized by the ingestion service before it is saved to `Document.extracted_metadata`.

### 6.2 PDF

Implementation: `PdfExtractor`.

- Opens bytes using `pdfplumber`.
- Reads page count and available PDF metadata.
- Extracts text page by page; non-empty pages are prefixed with `--- Page N ---`.
- Attempts table extraction per page and converts cells to stripped strings (null cells become empty strings).
- A table extraction error of the handled types is recorded as a warning; text extraction continues.
- If pdfplumber parsing raises the handled parser/IO errors, it falls back to `pypdf` for page text and metadata.
- If both parsers fail, `DocumentExtractionError` is raised.
- If no text is extracted, status is `EMPTY` and a warning explains that the file may be scanned or contain empty pages.

**Limitations:** no OCR is performed. The `pypdf` fallback path extracts text but does not reproduce the pdfplumber table extraction path. PDF page coordinates/layout fidelity are not represented in the common result.

### 6.3 DOCX

Implementation: `DocxExtractor`.

- Opens the document with `python-docx`.
- Extracts selected core properties: author, title, subject, comments, created and modified.
- Walks `doc.paragraphs`, skipping empty paragraphs.
- Adds Markdown-like markers for recognized Heading 1/2/3 styles and `- ` for recognized list/bullet styles.
- Extracts tables separately and appends a textual `[Table N]` representation with cells separated by ` | `.
- Returns `EMPTY` with a warning when no textual content was collected.
- `page_count` is a heuristic based on paragraph count (`max(1, len(paragraphs) // 30)`), not a true Word pagination count.

**Limitations:** the implementation iterates paragraphs and tables in separate passes; it does not demonstrate a fully interleaved body-order traversal of paragraphs and tables. Complex Word layout, headers/footers, text boxes, tracked changes, embedded objects and exact pagination are not represented by this extractor.

### 6.4 XLSX

Implementation: `XlsxExtractor`.

- Opens workbook bytes with `openpyxl` in `read_only=True`, `data_only=True` mode.
- Records sheet names/count and selected workbook properties.
- Iterates worksheets and reads values row by row.
- Completely empty rows are skipped; non-empty cells are converted to stripped strings, with null cells represented as empty strings.
- Each non-empty worksheet is represented as a table and a text block prefixed with `--- Worksheet: name ---`.
- Workbook is closed after processing.
- Returns `EMPTY` with a warning when no readable tabular content exists.

**Limitations:** `data_only=True` reads cached formula results, not formula expressions; a workbook without cached results may not yield the expected calculated value. Formatting, charts, comments, macros and formulas as executable logic are not interpreted. This parser is for `.xlsx`, not legacy `.xls` or macro-enabled `.xlsm`.

## 7. Extraction outcomes and error policy

The service distinguishes a parser result from an exception:

| Situation | Stored outcome |
|---|---|
| Parser returns non-empty extracted text | `SUCCESS` |
| Parser successfully processes a file but finds no text | `EMPTY` |
| Parser returns a partial result (if a parser uses that status) | Parser-provided status is persisted |
| Parser raises `DocumentExtractionError`, default mode | Document row is persisted with `FAILED`, `raw_text=NULL`, and `processing_error` |
| Unexpected parser exception, default mode | Document row is persisted with `FAILED`, `raw_text=NULL`, and an explanatory `processing_error` |
| Parser exception with `raise_on_extraction_error=True` | Stored file is cleaned up when possible and exception is propagated/wrapped; no document row is persisted by this flow |
| Validation or duplicate rejection | Request is rejected before storage/record creation |
| DB persistence exception | Created file is removed when possible; service raises `DocumentValidationError` |

`FAILED` means extraction did not complete; it does not mean the source document itself is invalid or malicious. `EMPTY` means extraction completed but produced no usable text. These states must not be conflated by later analysis phases.

## 8. Persistence model

### 8.1 `Project`

A project is the workspace/engagement boundary. A document belongs to exactly one project through `documents.project_id` with a foreign key to `projects.id` and `ON DELETE CASCADE`.

### 8.2 `Document`

The current SQLAlchemy model contains:

| Field | Meaning |
|---|---|
| `id` | UUID string primary key |
| `project_id` | Owning project; required FK |
| `filename` | Sanitized display filename |
| `stored_path` | Local path to stored original file; nullable in schema |
| `file_type` | Normalized type label (`PDF`, `DOCX`, `XLSX`) |
| `file_extension` | Extension such as `.pdf` |
| `file_hash` | SHA-256 hex digest; indexed and required |
| `file_size_bytes` | Original byte length |
| `extraction_status` | Extraction outcome; default `SUCCESS` |
| `raw_text` | Extracted text; nullable |
| `extracted_metadata` | JSON-serialized metadata stored as text |
| `processing_error` | Extraction/persistence failure description; nullable |
| `uploaded_at` | Timestamp with UTC-aware Python default |

A unique constraint enforces per-project hash uniqueness. The model does not define a separate chunk table in this phase.

### 8.3 Repository operations

`DocumentRepository` provides:

- `find_by_hash(db, project_id, file_hash)`;
- `find_by_id(db, document_id)`;
- `save_document(db, document)` (add/commit/refresh);
- `list_project_documents(db, project_id)`;
- `delete_document(db, document_id)` (ORM delete/commit).

`ProjectRepository.get_or_create_default_project()` returns the first project if present; otherwise it creates a default workspace. This is a convenience bootstrap operation, not a multi-tenant authorization mechanism.

### 8.4 Database initialization

`db/connection.py` configures SQLite connections with `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL`. The engine uses `check_same_thread=False` for the Streamlit application context. `init_db()` imports models and invokes `Base.metadata.create_all()`.

A limited compatibility check inspects the `documents` table for columns expected by the current `Document` model. If columns are missing, `DatabaseSchemaError` is raised with a manual-recreation instruction. This is not a migration framework and does not compare every table, column type, index or constraint.

## 9. Audit event

After document persistence, `DocumentService` calls `AuditLogger.log_action()` with:

- project ID;
- action `DOCUMENT_UPLOAD`;
- entity type `Document`;
- persisted document ID;
- actor string (`uploaded_by`, default `Compliance Officer`);
- new-state summary containing filename, hash, size and extraction status;
- comment describing the ingested file and type.

`AuditLog` stores action, entity type/ID, actor, optional previous/new JSON state, comment and timestamp. The code provides an application-level audit record. It does **not** establish cryptographic chaining, tamper-proof storage, database triggers preventing update/delete, or independent immutable retention. Avoid calling it physically immutable or guaranteed tamper-proof without additional controls.

## 10. Configuration and runtime behavior

Relevant settings in `config.py`:

| Setting | Default |
|---|---|
| `database_url` | SQLite file `data/app.db` under project base directory |
| `upload_dir` | `data/uploads` |
| `standards_dir` | `data/standards` |
| `max_file_size_bytes` | 25 MiB |
| `allowed_extensions` | `.pdf`, `.docx`, `.xlsx` |
| `debug` | `False` |
| `log_level` | `INFO` |

Settings are loaded through `pydantic-settings`, with `.env` configured relative to the project base directory and unknown environment keys ignored. Do not commit real API keys or secrets; `.env.example` is a template, not a secret store.

## 11. User-facing flow and integration

The Streamlit UI includes a document upload page (`ui/pages/1_...Document_Upload.py`) and shared application/session-state modules. The UI is the presentation layer; validation, storage and extraction are delegated to `DocumentService` rather than being treated as independent parsing implementations.

The Phase 1 output is a `Document` record and extracted text/metadata. Later services may consume it for gap assessment, risk work or Phase 2 content analysis. Ingestion success alone is not evidence of ISO conformity and must not automatically change an assessment to compliant.

## 12. Failure modes and operational handling

| Failure | Expected handling in current code | Operational note |
|---|---|---|
| Empty/oversized/unsupported file | `DocumentValidationError` | Show safe user-facing validation message |
| Signature mismatch | `DocumentValidationError` | Do not retry with a different extension blindly |
| Corrupt DOCX/XLSX ZIP | `DocumentValidationError` | Reject before parser invocation |
| Duplicate in same project | `DuplicateDocumentError` | Offer existing document record rather than creating another |
| Parser cannot open document | Persist `FAILED` by default | Preserve error for troubleshooting; no extracted text |
| No extractable text | Persist `EMPTY` | OCR/manual transcription is a separate capability |
| Storage collision | `DocumentValidationError` | Do not overwrite existing file |
| DB save fails after file write | Best-effort removal of newly created file | Orphan reconciliation is still needed for crash scenarios |
| Audit logging fails | No explicit compensating transaction is shown | Treat as a consistency risk and harden before production |
| Existing DB schema lacks Document columns | `DatabaseSchemaError` | Backup and use a controlled migration/recreation procedure |

## 13. Test strategy and traceability

The supplied test tree contains unit tests for database behavior, document pipeline, extractors, migration/safety and security, plus an integration pipeline test:

- `tests/unit/test_security.py`
- `tests/unit/test_extractors.py`
- `tests/unit/test_document_pipeline.py`
- `tests/unit/test_db.py`
- `tests/unit/test_migration_and_safety.py`
- `tests/integration/test_pipeline.py`

The test suite should verify at least:

1. Accepted PDF/DOCX/XLSX fixtures and unsupported extension rejection.
2. Empty and over-limit content rejection.
3. Filename traversal/control-character sanitization.
4. Signature mismatch and malformed OpenXML archive rejection.
5. SHA-256 stability and duplicate scope per project.
6. Exclusive file creation and no overwrite on collision.
7. Correct extractor dispatch.
8. PDF fallback behavior and empty/scanned-document behavior.
9. DOCX headings, paragraphs, tables and metadata extraction.
10. XLSX sheet boundaries, blank-row filtering and cell conversion.
11. `SUCCESS`, `EMPTY` and `FAILED` persistence semantics.
12. File cleanup when extraction is configured to raise or DB persistence fails.
13. Audit event fields and project/document relationships.
14. SQLite foreign-key and unique-constraint behavior.

This specification lists expected test concerns; it does not assert that each scenario is covered unless the corresponding test is inspected and run. Test results must be reported separately with the exact command and output.

## 14. Known gaps and recommended hardening

Priority items before describing Phase 1 as production-hardened:

- Replace the heuristic malware hook with an approved scanning integration or explicitly accept the residual risk.
- Add ZIP bomb defenses for DOCX/XLSX (maximum entries, expanded bytes, per-entry size and compression ratio) before parsing.
- Define a file/DB consistency strategy: temporary write + atomic rename, durable ingestion state, startup reconciliation and orphan cleanup.
- Make document persistence and audit event atomic where possible, or provide an explicit outbox/reconciliation strategy.
- Handle unique-constraint races as a duplicate outcome instead of a generic persistence failure.
- Add storage access controls, encryption-at-rest requirements, retention/deletion policy and backup/restore procedures.
- Define authorization for project access and upload/delete operations; `uploaded_by` is currently a caller-supplied string, not authenticated identity proof.
- Add OCR only as a separately governed capability with confidence/provenance metadata.
- Consider parser resource limits/timeouts for hostile or unusually complex files.
- Expand schema compatibility/migration handling beyond the `documents` missing-column check.
- Clarify whether deletion of a document row should also delete its stored file. The repository method shown deletes the DB entity; a corresponding physical-file deletion is not visible there.

## 15. Definition of done for Phase 1

Phase 1 is complete for a deployment when:

- supported formats and configured limits are documented and tested;
- invalid files are rejected before persistence;
- accepted originals are stored without overwriting other files;
- per-project duplicate detection is enforced both in service logic and database constraints;
- extractor results are normalized into the common result contract;
- `SUCCESS`, `EMPTY` and `FAILED` remain distinguishable;
- document metadata and audit event are persisted and operationally reconcilable;
- tests cover security, extraction, persistence and failure cleanup;
- deployment controls cover secrets, filesystem permissions, backup, retention and malware scanning.

---

## Appendix A — Source-of-truth files

- `src/iso_assistant/config.py`
- `src/iso_assistant/security/file_validator.py`
- `src/iso_assistant/extractors/base.py`
- `src/iso_assistant/extractors/factory.py`
- `src/iso_assistant/extractors/pdf_extractor.py`
- `src/iso_assistant/extractors/docx_extractor.py`
- `src/iso_assistant/extractors/xlsx_extractor.py`
- `src/iso_assistant/services/document_service.py`
- `src/iso_assistant/db/models.py`
- `src/iso_assistant/db/repository.py`
- `src/iso_assistant/db/connection.py`
- `src/iso_assistant/security/audit_logger.py`
- `tests/unit/` and `tests/integration/`
