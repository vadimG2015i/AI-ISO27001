# AI-ISO27001 — Security Architecture & Safeguards

> **Document Status:** Security Reference Architecture  
> **Repository:** `C:\projects\AI-ISO27001`  
> **Last Updated:** 2026-11-08  
> **Current Baseline:** Phase 1 ingestion controls present in the supplied source snapshot; production hardening gaps are listed below.

---

## 1. Security Objectives

As an information security compliance tool, **AI-ISO27001** must adhere to the very principles it evaluates:
1. **Confidentiality**: Customer compliance documents must never leak to third-party endpoints or untrusted networks without explicit operator configuration.
2. **Integrity**: Files, extracted texts, analysis records, and audit logs must be protected against tampering, accidental overwrites, and race conditions.
3. **Availability & Isolation**: Processing untrusted files must not compromise the host system (preventing Path Traversal, Zip Bomb/Decompression attacks, and Arbitrary Code Execution).
4. **Veracity of Evidence**: Preventing compliance hallucinations by distinguishing between design intentions, unsubstantiated claims, and verified operational artifacts.

---

## 2. Ingestion Security Controls (Implemented in Phase 1)

Phase 1 provides defense-in-depth across multiple inspection layers in `src/iso_assistant/security/file_validator.py` and `src/iso_assistant/services/document_service.py`:

```
Uploaded Raw Stream
       │
       ▼
[ Layer 1: Extension Whitelist ] ──> Allowed: .pdf, .docx, .xlsx only
       │
       ▼
[ Layer 2: Size Limit Enforcer ] ──> Hard ceiling: 25 MB max (Configurable)
       │
       ▼
[ Layer 3: Magic Byte Sniffer ]  ──> Strict binary header inspection
       │                             (PDF: %PDF, DOCX/XLSX: PK\x03\x04 + zip entry validation)
       ▼
[ Layer 4: Filename Sanitizer ]  ──> Strip directory separators, null bytes, dangerous chars
       │
       ▼
[ Layer 5: Path Traversal Gate ] ──> resolve() + is_relative_to(upload_dir) check
       │
       ▼
[ Layer 6: Safe Storage 'xb' ]   ──> Exclusive create; prevents overwrite (not cross-resource atomic)
       │
       ▼
[ Layer 7: Hash Deduplication ]  ──> SHA-256 computed on bytes, checked against project scope
```

### 2.1 Path Traversal & Symlink Defense
- **Path Resolution**: Target paths are constructed using UUIDs and resolved with `.resolve()`:
  ```python
  target_path = (project_dir / unique_filename).resolve()
  if not target_path.is_relative_to(settings.upload_dir.resolve()):
      raise SecurityException("Path traversal attempt detected")
  ```
- **Symlink Boundary Checks**:
  - File deletion checks if `stored_path` is a symlink.
  - If a symlink points outside `upload_dir`, deletion is rejected.
  - If a symlink points inside `upload_dir`, `stored_path.unlink(missing_ok=True)` deletes the symlink itself without touching or traversing into the referenced target.
- **Exclusive Creation**:
  - Stored files are opened with mode `xb` (exclusive binary creation), so an existing target is not overwritten. This does not make file creation and database persistence one atomic transaction.
  - If a file collision occurs, `FileExistsError` is raised rather than overwriting existing data.

---

## 3. Archive Safety: ZIP Bomb & Malicious Archive Defenses (Planned for Phase 2)

DOCX and XLSX files are ZIP container archives containing XML payloads and media files. An attacker could craft a ZIP bomb (e.g., highly compressed recursive streams, endless nested entries, or quadratic expansion) designed to exhaust server disk or memory.

> [!NOTE] Implementation Status
> Phase 1 validates the outer archive size (<= 25 MB) and standard PK signature. The advanced decompressor limits below are **planned enhancements** to be implemented in `src/iso_assistant/security/file_validator.py` during Milestone 2.1 / 2.2.

### Planned Archive Security Parameters:
1. **Total Uncompressed Size Ceiling**:
   - The total uncompressed size across all archive members must not exceed **100 MB** (configurable via `MAX_UNCOMPRESSED_SIZE_BYTES`).
2. **Maximum Element Count**:
   - An archive must not contain more than **1,000 individual entries/files** (`MAX_ARCHIVE_ENTRIES = 1000`).
3. **Maximum Single Member Size**:
   - No single compressed file (e.g. `word/document.xml` or `xl/worksheets/sheet1.xml`) may decompress to more than **50 MB** (`MAX_SINGLE_ENTRY_BYTES = 50_000_000`).
4. **Compression Ratio Ceiling**:
   - The ratio of uncompressed size to compressed size must not exceed **100:1** (`MAX_COMPRESSION_RATIO = 100.0`). Entries exceeding this ratio trigger `ArchiveSecurityError("Suspicious compression ratio detected (potential Zip Bomb)")`.
5. **Path Traversal & Relative Names in Archives**:
   - Archive entries with names containing `..`, absolute paths (leading `/` or drive letters `C:`), or null bytes (`\x00`) are immediately rejected.
6. **Encrypted & Corrupted Archives**:
   - Password-protected or encrypted ZIP entries are rejected with `UnsupportedFileError("Encrypted archives are not supported")`.
   - Truncated or malformed central directories trigger graceful extraction failures without crashing the service.
7. **Resource Limits & Memory Protection**:
   - Streaming decompression: parsing is executed in chunks of 64 KB with running byte counters to abort early if ceilings are crossed.
   - Execution timeout: individual archive parsing is bound by a timeout (e.g. 30 seconds).
8. **Safe XML Decompression & DefusedXML**:
   - All internal XML parsing (DOCX document structure, XLSX shared strings) must employ `defusedxml` to block Billion Laughs entity expansion, external DTD retrieval, and quadratic XML blowup attacks.

---

## 4. Evidence Veracity & Anti-Hallucination Safeguards (Phase 2 Design)

A primary risk in AI compliance tools is **false assurance** — an AI mistaking a written policy requirement for proof that the control is functioning.

### 4.1 Strict Separation of Mandates vs. Evidence
- **Rule 1: Mandates are not Operations.**
  - A statement such as *"All endpoints shall run antivirus software"* in `Policy.pdf` is strictly classified as `EVIDENCE_OF_DESIGN` with veracity `UNVERIFIED_OPERATION`.
  - It **cannot** be used to mark ISO 27001 Control A.8.7 (Protection against malware) as fully implemented.
- **Rule 2: Machine Records are Verifiable Artifacts.**
  - A CSV export from CrowdStrike or Defender showing 100% agent check-in is classified as `EVIDENCE_OF_OPERATION` with veracity `EXTRACTED_FROM_ARTIFACT`.
- **Rule 3: Explicit Deficiencies vs Silence.**
  - If an audit report explicitly notes *"Penetration test failed to execute in 2025"*, this is recorded as `EXPLICIT_DEFICIENCY` with `EVIDENCE_OF_CLAIM`. It cannot be promoted to `EVIDENCE_OF_NON_COMPLIANCE` without human auditor verification (`HUMAN_VERIFIED`).
  - If a control is simply never mentioned in any ingested document, it is marked by the non-action rule (no finding created in Phase 2).

---

## 5. Data Privacy & Local Execution Policy

1. **Default Offline Configuration**:
   - The application defaults to `LLM_PROVIDER="mock"`.
   - In this mode, no external HTTP requests are made. No prompts or company data leave the host.
2. **Opt-In Cloud Providers**:
   - External providers (OpenAI, Anthropic, Gemini) require explicit user opt-in via `.env` or Settings UI.
   - All external calls must adhere to strict structured JSON outputs, avoiding open chat leakage.
3. **Append-Only Audit Log (Application-Level)**:
   - All key state transitions (document ingestion, analysis creation, auditor approvals, deletions) are recorded in the `audit_logs` table.
   - **Accurate Architectural Classification**: The SQLite audit log is an **application-level append-only audit log**. Because SQLite operates in local user space, true mathematical immutability and non-repudiation against root/host administrators cannot be achieved solely via SQLite.
   - **Future Enterprise Enhancements (Post-Phase 2 Roadmap)**:
     - Cryptographic SHA-256 hash chaining between consecutive log entries (`prev_log_hash`);
     - Periodic external cryptographic timestamping / digital signing of audit head digests;
     - Streaming logs to an external, write-once-read-many (WORM) storage or remote SIEM;
     - Role-based OS-level access control restricting direct file modification to `data/app.db`.

---

## 6. Automation & Workflow Security (Implemented, Phase 6 / TASK 6.1.8–6.1.14)

- **Authorization is enforced in the Service Layer, never in the generic Core.** The Automation Core
  (`src/iso_assistant/automation/**`) has no access to identity, RBAC or the DB session. All checks —
  trusted context revalidation, `VIEW_PROJECT`, project access, and the union of each task's
  `required_permissions` — happen in `services/automation_service.py` **before** any handler runs.
- **Fail-closed identity mapping.** Verified identifiers are mapped onto the generic
  `ExecutionContext`; a non-UUID identifier raises `InvalidExecutionContextError` rather than
  executing.
- **Project isolation for history/recovery.** `WorkflowHistoryService` and `WorkflowRecoveryService`
  scope every query by `project_id`; a run id from another project is reported as not found.
- **Audit of automation lifecycle.** `DatabasePersistenceObserver` records `WORKFLOW_STARTED`,
  `WORKFLOW_COMPLETED`, `WORKFLOW_FAILED`, and (on recovery) `WORKFLOW_RECOVERED` in `audit_logs`,
  committed in the same transaction as the business change.
- **No secret/input leakage.** History/recovery DTOs never expose `external_inputs`, raw node output,
  `stored_path`, hashes or tokens; only availability/truncation indicators are returned.
- **Recovery does not weaken status integrity.** `recovery_state` is a persistence-level
  classification and never rewrites the core `status`; recovery never re-executes handlers.
