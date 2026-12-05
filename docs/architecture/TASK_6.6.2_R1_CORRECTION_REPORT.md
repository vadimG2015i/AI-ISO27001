# TASK 6.6.2-R1 — External Input Design Corrections Report

**Target:** `docs/architecture/TASK_6.6.2_EXTERNAL_INPUT_DESIGN.md`  
**Task:** TASK 6.6.2-R1 — External Input Design Corrections  
**Scope:** Documentation only — no production code, tests, configuration, dependencies, or Git state changed.  
**Date:** 2026-11-24

---

## 1. Summary of Changes

| # | Requirement | Section | Status |
|---|---|---|---|
| 1 | Correct Section 4.3 — distinguish current vs future conversion capability | Section 4.3 | Done |
| 2 | Replace Section 6.1 diagram with valid fenced Mermaid flowchart distinguishing current/future | Section 6.1 | Done |
| 3 | Clarify MIME and extension validation (explicit mapping, no invented values) | Section 4.2 | Done |
| 4 | Clarify size and Base64 semantics | Sections 4.2, 9 | Done |
| 5 | Preserve architecture decisions (Option C, Option B rejection, etc.) | All sections | Preserved |

Only `docs/architecture/TASK_6.6.2_EXTERNAL_INPUT_DESIGN.md` was modified. No production source, tests, configuration, dependencies, or Git state were changed.

---

## 2. Section 4.3 — Conversion to Extraction Input (Current vs Future)

**Before:** Implied the application could already pass `DocumentExtractionInput` to the extraction handler via a simple field-mapping code block, suggesting current executor support for input injection.

**After:** Rewritten into two explicit subsections:

**Current capability (no Core Engine change):**
- Validate `ExternalDocumentInput` at the application boundary.
- Retain the validated input at the application boundary.
- Prepare the field values required by the extraction task.
- Explicitly states: constructing a `DocumentExtractionInput` model is **only** a local field mapping; it does **not** provide a way to execute `extract_document_handler` through the current workflow engine.
- Documents that the current Core Engine has no supported mechanism to inject external document data at execution time (no `execute()` external-input parameter, no `InputResolver` external source, `WorkflowDefinition` must not contain Base64).

**Future capability (after separately approved Core Engine external-input implementation):**
- Map the validated external input into the extraction node's `DocumentExtractionInput` (field mapping code block).
- States the exact injection mechanism must be defined in the Core Engine implementation task.
- No extraction logic duplicated; conversion remains field mapping only.

---

## 3. Section 6.1 — Mermaid Diagram

**Before:** Textual diagram that could visually imply external document content currently reaches the extraction handler via a `CONVERT` → `INJECT` arrow.

**After:** Valid fenced Mermaid `flowchart LR` block with:

- **Application Layer subgraph** (proposed, `#f9f` dashed styling): `Application caller`, `ExternalDocumentInput` (proposed contract), `Application-boundary validation` (proposed capability).
- **Core Engine subgraph** (implemented, solid styling): `WorkflowDefinition`, `WorkflowCompiler.compile()`, `CompiledPlan`, `SequentialWorkflowExecutor.execute(plan, context)`, `InputResolver`, `Document extraction handler`.
- **Future Core Engine task subgraph** (not implemented, `#f9f` dashed styling): `External invocation input injection`, `External input reference resolution`.
- Dashed arrows from validation to injection and from injection to reference resolution, explicitly marked as future/not implemented.
- Explicit diagram notes stating external document content does **not** currently reach the extraction handler through the workflow engine.

All code fences properly matched: opening ```mermaid at line 317, closing ``` at line 355.

---

## 4. Section 4.2 — MIME and Extension Validation

**Updated validation table** now includes:

- **Allowed extension:** filename suffix (lowercased, including leading dot) present in `settings.allowed_extensions`.
- **Allowed MIME type:** `content_type` (if provided) present in `settings.allowed_mime_types`.
- **Extension-to-MIME consistency:** if `content_type` is supplied, it must match the extension implied by `filename`.
- **Content type omitted:** extension validation remains mandatory.

**Extension-to-MIME mapping limitation explicitly documented:** The project settings expose `allowed_extensions` and `allowed_mime_types` as two independent tuples with no explicit extension-to-MIME mapping defined in settings. The application boundary must define the correspondence itself based on positional alignment, and this mapping is not enforced by settings. No MIME values invented — only values from `src/iso_assistant/config.py` are used.

---

## 5. Sections 4.2 and 9 — Size and Base64 Semantics

**Section 4.2** now explicitly states:

- `size_bytes` represents the decoded document byte count, not the Base64-encoded string length.
- The Base64 pre-decode length check is an early rejection guard.
- The exact decoded byte count must still be checked against `settings.max_file_size_bytes` after decoding.
- Base64 validity checked using strict validation (`base64.b64decode(content_b64, validate=True)`).
- The existing extraction handler retains its own validation as a second enforcement boundary.
- The application boundary and extraction handler do **not** share decoded bytes or avoid duplicate decoding unless a future implementation explicitly supports that claim.

**Section 9** updated with corresponding rows: `size_bytes` semantics, Base64 validity, pre-decode guard, post-decode check, duplicate decoding, second enforcement boundary, and max file size at boundary.

---

## 6. Architecture Decisions Preserved

The following were **not** changed:

- Recommendation of Option C.
- Rejection of Option B (embedding Base64 as `LiteralInput` in `WorkflowDefinition` violates binding constraint 3).
- Separate approval requirement for Core Engine changes.
- Sequential execution architecture.
- Existing task contracts (unchanged).
- Existing runtime composition (`create_iso27001_runtime`, `ISO27001Runtime`, `register_iso27001_tasks`).
- Global analyzer limitation documented in TASK 6.6.1.

---

## 7. Acceptance Criteria Status

| Criterion | Status |
|---|---|
| Section 4.3 no longer implies currently supported input injection | Complete — explicitly states current executor cannot inject external input |
| Section 6.1 contains a valid fenced Mermaid flowchart | Complete — ```mermaid block at line 317, closed at line 355 |
| Diagram distinguishes current and future capabilities | Complete — solid (implemented) vs dashed/#f9f (proposed/future) styling |
| MIME and extension validation clearly specified | Complete — table rows + mapping limitation documented |
| No MIME values invented | Complete — only values from `src/iso_assistant/config.py` used |
| `size_bytes` semantics unambiguous | Complete — decoded document byte count |
| Base64 validation and size enforcement described accurately | Complete — strict validation, pre-decode guard, post-decode exact check |
| Option C remains the recommendation | Complete — unchanged |
| No production source, tests, configuration, dependencies, or Git state changed | Confirmed |

---

## 8. Modified Files

| File | Action |
|---|---|
| `docs/architecture/TASK_6.6.2_EXTERNAL_INPUT_DESIGN.md` | Modified (corrections applied) |

No other files were created, modified, or deleted.

---

## 9. Confirmation

TASK 6.6.2-R1 is complete. All four corrections are applied to `docs/architecture/TASK_6.6.2_EXTERNAL_INPUT_DESIGN.md`. The document remains a design/architecture analysis only — no implementation, no production code changes, no Core Engine modifications, no new runtime infrastructure, and no Git operations. Waiting for independent review and approval before any implementation begins.
