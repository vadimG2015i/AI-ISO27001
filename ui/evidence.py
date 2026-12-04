"""Evidence Management UI helpers (TASK 05.6B).

Presentation layer only: uses existing DocumentService, ControlMappingService,
repositories, RBAC, trusted session/project context, and AuditLogger-backed
services. No direct SQLAlchemy mutations, no UserContext construction from UI,
no secrets/paths/tracebacks exposed.
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from typing import Any

import streamlit as st

from iso_assistant.config import settings
from iso_assistant.constants import Permission
from iso_assistant.db.connection import SessionLocal
from iso_assistant.db.repository import ControlRepository
from iso_assistant.security.file_validator import (
    DocumentValidationError,
    DuplicateDocumentError,
)
from iso_assistant.services.control_mapping import ControlMappingService
from iso_assistant.services.document_service import (
    DocumentPersistenceError,
    DocumentPostCommitError,
    DocumentService,
)

GENERIC_LOAD_ERROR = "Evidence information could not be loaded."
GENERIC_UPLOAD_ERROR = "The document could not be uploaded."
POST_COMMIT_UPLOAD_WARNING = (
    "The document was saved, but upload confirmation could not be refreshed. "
    "Check the Evidence list before retrying."
)
GENERIC_DELETE_ERROR = "The document could not be deleted."
GENERIC_MAPPING_ERROR = "Control mapping could not be updated."
PREVIEW_CHAR_LIMIT = 8000


def _open_db():
    return SessionLocal()


def safe_message(exc: Exception, fallback: str) -> str:
    if isinstance(exc, DocumentPersistenceError):
        return fallback
    if isinstance(exc, DuplicateDocumentError):
        return "This document already exists in the selected project."
    if isinstance(exc, DocumentValidationError):
        return (
            "The selected document is invalid or exceeds the configured upload limit."
        )
    return fallback


def _fmt_dt(value: datetime | None) -> str:
    if value is None:
        return "Not available"
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return "Not available"


def _fmt_size(num: int | None) -> str:
    if not isinstance(num, int) or num < 0:
        return "Not available"
    units = ["B", "KB", "MB", "GB"]
    size = float(num)
    for unit in units:
        if size < 1024.0 or unit == "GB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{num} B"


def _parse_metadata(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}


def list_project_documents(trusted, project) -> list[Any]:
    db = _open_db()
    try:
        return DocumentService.list_documents(
            db, project.id, user_context=trusted.context
        )
    finally:
        db.close()


def get_document(trusted, document_id: str):
    db = _open_db()
    try:
        return DocumentService.get_document(
            db, document_id, user_context=trusted.context
        )
    finally:
        db.close()


def ingest_document(trusted, project, filename: str, content: bytes):
    db = _open_db()
    try:
        return DocumentService.ingest_document(
            db=db,
            project_id=project.id,
            filename=filename,
            content=content,
            raise_on_extraction_error=True,
            user_context=trusted.context,
        )
    finally:
        db.close()


def delete_document(trusted, document_id: str) -> tuple[bool, str]:
    """Returns (db_deleted, user_message).

    DB delete+audit is atomic in backend; stored-file cleanup is best-effort
    after commit and not surfaced as a boolean by the service.
    """
    db = _open_db()
    try:
        ok = DocumentService.delete_document(
            db, document_id, delete_stored_file=True, user_context=trusted.context
        )
        if ok:
            return (
                True,
                "Document record deleted and audit event recorded. Stored-file cleanup is best effort and may not have completed.",
            )
        return False, "The document could not be found or could not be deleted."
    finally:
        db.close()


def list_controls_for_evidence(
    trusted, project_id: str, evidence_id: str, include_rejected: bool = False
):
    db = _open_db()
    try:
        return ControlMappingService.get_controls_for_evidence(
            db=db,
            project_id=project_id,
            evidence_id=evidence_id,
            include_rejected=include_rejected,
            user_context=trusted.context,
        )
    finally:
        db.close()


def list_all_controls():
    db = _open_db()
    try:
        return ControlRepository.get_all_controls(db)
    finally:
        db.close()


def map_evidence_to_control(
    trusted, project_id: str, control_id: str, evidence_id: str, reason: str
):
    db = _open_db()
    try:
        return ControlMappingService.map_evidence_to_control(
            db=db,
            project_id=project_id,
            control_id=control_id,
            evidence_id=evidence_id,
            mapping_reason=reason,
            mapping_source="MANUAL_AUDITOR",
            user_context=trusted.context,
        )
    finally:
        db.close()


def filter_sort_paginate(
    docs: list[Any],
    search: str,
    status_filter: str,
    type_filter: str,
    sort_by: str,
    sort_desc: bool,
    page: int,
    page_size: int,
):
    q = (search or "").strip().lower()
    rows = []
    for d in docs:
        filename = str(getattr(d, "filename", "") or "")
        file_type = str(getattr(d, "file_type", "") or "")
        ext = str(getattr(d, "file_extension", "") or "")
        status = str(getattr(d, "extraction_status", "") or "")
        if (
            q
            and q not in filename.lower()
            and q not in file_type.lower()
            and q not in ext.lower()
        ):
            continue
        if status_filter and status_filter != "All" and status != status_filter:
            continue
        if (
            type_filter
            and type_filter != "All"
            and file_type != type_filter
            and ext.lstrip(".").upper() != type_filter
        ):
            continue
        rows.append(d)

    def sort_key(doc):
        if sort_by == "Filename":
            return str(getattr(doc, "filename", "") or "").lower()
        if sort_by == "Type":
            return str(getattr(doc, "file_type", "") or "")
        if sort_by == "Status":
            return str(getattr(doc, "extraction_status", "") or "")
        if sort_by == "Size":
            return int(getattr(doc, "file_size_bytes", 0) or 0)
        dt = getattr(doc, "uploaded_at", None)
        return dt.timestamp() if dt else 0.0

    rows.sort(key=sort_key, reverse=sort_desc)
    total = len(rows)
    pages = max(1, math.ceil(total / page_size)) if page_size > 0 else 1
    page = max(1, min(page, pages))
    start = (page - 1) * page_size
    end = start + page_size
    return rows[start:end], total, page, pages


def document_table_rows(docs_page: list[Any]) -> list[dict[str, Any]]:
    table = []
    for d in docs_page:
        table.append(
            {
                "Filename": getattr(d, "filename", "") or "Not available",
                "Type": getattr(d, "file_type", "") or "Not available",
                "Format": (getattr(d, "file_extension", "") or "").lstrip(".").upper()
                or "Not available",
                "Uploaded (UTC)": _fmt_dt(getattr(d, "uploaded_at", None)),
                "Processing status": getattr(d, "extraction_status", "")
                or "Not available",
                "Size": _fmt_size(getattr(d, "file_size_bytes", None)),
            }
        )
    return table


def render_details(trusted, project, doc) -> None:
    st.subheader("Document details")
    st.write(f"**Filename:** {getattr(doc, 'filename', 'Not available')}")
    st.write(f"**Project:** {getattr(project, 'name', 'Not available')}")
    st.write(f"**Type:** {getattr(doc, 'file_type', 'Not available')}")
    st.write(
        f"**Format:** {(getattr(doc, 'file_extension', '') or '').lstrip('.').upper() or 'Not available'}"
    )
    st.write(f"**Uploaded:** {_fmt_dt(getattr(doc, 'uploaded_at', None))}")
    st.write(
        f"**Processing status:** {getattr(doc, 'extraction_status', 'Not available')}"
    )
    st.write(f"**Size:** {_fmt_size(getattr(doc, 'file_size_bytes', None))}")

    def open_in_automation(document_id: str) -> None:
        st.session_state["evidence_selected_id"] = document_id
        st.session_state["automation_view"] = "Workflows"
        st.session_state["nav_requested"] = "Automation Center"

    def open_workspace(document_id: str) -> None:
        st.session_state["workspace_document_id"] = document_id
        st.session_state["nav_requested"] = "Document Workspace"

    st.button(
        "Open document workspace",
        key=f"open_workspace_{doc.id}",
        help="Open the document-centric processing and traceability workspace.",
        on_click=open_workspace,
        args=(doc.id,),
    )
    st.button(
        "Open in Automation Center",
        key=f"use_in_automation_{doc.id}",
        help="Use this persisted document as the trusted source for the ISO workflow.",
        on_click=open_in_automation,
        args=(doc.id,),
    )

    meta = _parse_metadata(getattr(doc, "extracted_metadata", None))
    st.markdown("**Extraction information**")
    if not meta:
        st.caption("No extraction metadata available.")
    else:
        shown = False
        for key in (
            "page_count",
            "sheet_count",
            "table_count",
            "character_count",
            "word_count",
        ):
            if key in meta:
                st.write(f"- {key}: {meta.get(key)}")
                shown = True
        warnings = meta.get("warnings")
        if isinstance(warnings, list):
            st.write(f"- warnings: {len(warnings)}")
            shown = True
        if "extraction_error" in meta or getattr(doc, "processing_error", None):
            st.write("- extraction issue: recorded (details not shown)")
            shown = True
        if not shown:
            st.caption("No additional extraction details available.")

    st.markdown("**Text preview**")
    raw_text = getattr(doc, "raw_text", None)
    status = getattr(doc, "extraction_status", None)
    if status == "FAILED":
        st.info("Text preview is not available because extraction failed.")
    elif not raw_text:
        st.caption("No extracted text is available for this document.")
    else:
        preview = str(raw_text)
        truncated = len(preview) > PREVIEW_CHAR_LIMIT
        if truncated:
            preview = preview[:PREVIEW_CHAR_LIMIT]
        st.text_area(
            "Extracted text (read-only preview)",
            value=preview,
            height=260,
            disabled=True,
            label_visibility="collapsed",
        )
        if truncated:
            st.caption("Preview truncated for display.")

    st.markdown("**Linked ISO controls**")
    try:
        mappings = list_controls_for_evidence(
            trusted, project.id, doc.id, include_rejected=False
        )
    except Exception as exc:  # noqa: BLE001
        st.warning(safe_message(exc, "Linked controls could not be loaded."))
        mappings = []

    if not mappings:
        st.caption("No active control mappings.")
    else:
        rows = []
        for m in mappings:
            rows.append(
                {
                    "Control ID": m.get("control_id", ""),
                    "Title": m.get("title", ""),
                    "Category": m.get("category", ""),
                    "Source": m.get("mapping_source", ""),
                    "Review status": m.get("review_status", ""),
                }
            )
        st.dataframe(rows, width="stretch", hide_index=True)
    st.caption(
        "Evidence mapping links documents to controls but does not change compliance status. "
        "Removing/unlinking mappings is not supported by the current backend; deleting the document removes its mappings by cascade."
    )

    if trusted.context.has_permission(Permission.REVIEW_GAP_ASSESSMENT):
        st.markdown("**Map to ISO control**")
        try:
            controls = list_all_controls()
        except Exception:  # noqa: BLE001 - safe UI boundary
            controls = []
            st.warning("ISO control catalog could not be loaded.")
        if controls:
            options = {f"{c.id} — {str(c.title)[:80]}": c.id for c in controls}
            labels = list(options.keys())
            if labels:
                choice = st.selectbox(
                    "Select control", labels, key=f"map_control_{doc.id}"
                )
                reason = st.text_input(
                    "Mapping reason (required)",
                    key=f"map_reason_{doc.id}",
                    help="Provide an evidence-based reason. Mapping does not change compliance status.",
                )
                if st.button("Add mapping", key=f"map_submit_{doc.id}"):
                    if not (reason or "").strip():
                        st.error("A mapping reason is required.")
                    else:
                        try:
                            link = map_evidence_to_control(
                                trusted,
                                project.id,
                                options[choice],
                                doc.id,
                                reason.strip(),
                            )
                            st.success(
                                f"Mapping recorded (review status: {getattr(link, 'review_status', 'recorded')})."
                            )
                            st.rerun()
                        except Exception as exc:  # noqa: BLE001
                            st.error(safe_message(exc, GENERIC_MAPPING_ERROR))
    else:
        st.caption("Control mapping actions require review permissions.")

    if trusted.context.has_permission(Permission.DELETE_DOCUMENT):
        st.markdown("**Delete document**")
        st.warning(
            "Deleting removes the document record and associated mappings in the permitted project scope. "
            "Audit history is preserved. This action requires confirmation."
        )
        confirm = st.checkbox(
            "I understand and want to delete this document.",
            key=f"del_confirm_{doc.id}",
        )
        if st.button(
            "Delete document", key=f"del_submit_{doc.id}", disabled=not confirm
        ):
            try:
                ok, msg = delete_document(trusted, doc.id)
                if ok:
                    st.success(msg)
                    st.session_state.pop("evidence_selected_id", None)
                    st.rerun()
                else:
                    st.error(msg)
            except Exception as exc:  # noqa: BLE001
                st.error(safe_message(exc, GENERIC_DELETE_ERROR))
    else:
        st.caption("Delete actions require delete permission.")


def render_evidence_page(trusted, project) -> None:
    """Render protected, project-scoped Evidence Management UI."""
    GENERIC_ACCESS_ERROR = "You do not have access to the requested project or action."
    PAGE_SIZE = 10

    st.header("Evidence management")
    st.caption(
        "Upload, review, and map evidence documents for the selected project. "
        "Evidence supports assessments but does not automatically change compliance status."
    )

    if project is None:
        st.warning("Select an accessible project to continue.")
        return

    if not trusted.context.has_permission(Permission.VIEW_PROJECT):
        st.error(GENERIC_ACCESS_ERROR)
        return

    st.subheader("Upload evidence")
    if trusted.context.has_permission(Permission.UPLOAD_DOCUMENT):
        allowed = ", ".join(
            ext.lstrip(".").upper() for ext in settings.allowed_extensions
        )
        try:
            max_mb = settings.max_file_size_bytes / (1024 * 1024)
            size_text = f"{max_mb:.0f} MB"
        except Exception:  # noqa: BLE001 - display fallback only
            size_text = "the configured limit"
        st.caption(
            f"Supported formats: {allowed}. Maximum size: {size_text}. "
            "Files are validated and processed synchronously via the existing ingestion pipeline."
        )
        with st.form("evidence_upload_form", clear_on_submit=True):
            uploaded = st.file_uploader(
                "Select document",
                max_upload_size=max(
                    1,
                    math.ceil(settings.max_file_size_bytes / (1024 * 1024)),
                ),
                accept_multiple_files=False,
            )
            submit_upload = st.form_submit_button("Upload document")
        if submit_upload:
            if uploaded is None:
                st.error("Select a file to upload.")
            elif uploaded.size > settings.max_file_size_bytes:
                st.error(
                    "The selected document exceeds the maximum allowed upload size."
                )
            else:
                try:
                    content = uploaded.getvalue()
                    if content is None:
                        st.error("The selected file could not be read.")
                    else:
                        doc = ingest_document(trusted, project, uploaded.name, content)
                        status = getattr(doc, "extraction_status", None)
                        if status not in {"SUCCESS", "EMPTY", "PARTIAL"}:
                            st.error(GENERIC_UPLOAD_ERROR)
                        else:
                            st.success(
                                f"Document uploaded and processed (status: {status})."
                            )
                            st.session_state["evidence_selected_id"] = getattr(
                                doc, "id", None
                            )
                            st.rerun()
                except DocumentPostCommitError as exc:
                    st.warning(POST_COMMIT_UPLOAD_WARNING)
                    st.session_state["evidence_selected_id"] = exc.document_id
                except Exception as exc:  # noqa: BLE001
                    st.error(safe_message(exc, GENERIC_UPLOAD_ERROR))
    else:
        st.caption("Upload is not available for your current permissions.")

    st.divider()
    st.subheader("Evidence documents")

    try:
        docs = list_project_documents(trusted, project)
    except Exception as exc:  # noqa: BLE001
        st.error(safe_message(exc, GENERIC_LOAD_ERROR))
        return

    if not docs:
        st.info("No evidence documents have been uploaded for this project.")
        return

    statuses = sorted(
        {
            str(getattr(d, "extraction_status", "") or "")
            for d in docs
            if getattr(d, "extraction_status", None)
        }
    )
    types = sorted(
        {
            str(getattr(d, "file_type", "") or "")
            for d in docs
            if getattr(d, "file_type", None)
        }
    )
    exts = sorted(
        {
            str(getattr(d, "file_extension", "") or "").lstrip(".").upper()
            for d in docs
            if getattr(d, "file_extension", None)
        }
    )
    type_options = ["All"] + sorted(set(types + exts))
    status_options = ["All"] + statuses

    f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
    with f1:
        search = st.text_input("Search (filename/type/format)", key="evidence_search")
    with f2:
        status_filter = st.selectbox("Status", status_options, key="evidence_status")
    with f3:
        type_filter = st.selectbox("Type/format", type_options, key="evidence_type")
    with f4:
        sort_by = st.selectbox(
            "Sort by",
            ["Upload date", "Filename", "Type", "Status", "Size"],
            key="evidence_sort",
        )

    c1, c2, _ = st.columns([1, 1, 2])
    with c1:
        sort_desc = st.checkbox("Descending", value=True, key="evidence_sort_desc")
    with c2:
        page = int(
            st.number_input("Page", min_value=1, value=1, step=1, key="evidence_page")
        )

    page_docs, total, page, pages = filter_sort_paginate(
        docs, search, status_filter, type_filter, sort_by, sort_desc, page, PAGE_SIZE
    )
    st.caption(
        f"Showing {len(page_docs)} of {total} document(s). Page {page} of {pages}."
    )

    st.dataframe(document_table_rows(page_docs), width="stretch", hide_index=True)

    options = {
        f"{getattr(d, 'filename', 'document')} ({str(getattr(d, 'id', ''))[:8]})": getattr(
            d, "id", None
        )
        for d in page_docs
    }
    labels = ["None"] + list(options.keys())
    default_id = st.session_state.get("evidence_selected_id")
    default_label = "None"
    for label, did in options.items():
        if did == default_id:
            default_label = label
            break
    selected_label = st.selectbox(
        "View details for",
        labels,
        index=labels.index(default_label) if default_label in labels else 0,
        key="evidence_detail_select",
    )
    selected_id = options.get(selected_label)

    if selected_id:
        st.session_state["evidence_selected_id"] = selected_id
        try:
            doc = get_document(trusted, selected_id)
        except Exception as exc:  # noqa: BLE001
            st.error(safe_message(exc, "Document details could not be loaded."))
            return
        if doc is None:
            st.warning(
                "The selected document is not available or access is not permitted."
            )
            return
        if str(getattr(doc, "project_id", "")) != str(project.id):
            st.error(GENERIC_ACCESS_ERROR)
            return
        render_details(trusted, project, doc)
