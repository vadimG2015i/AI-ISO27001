# TASK 7.10.UI-01 Page Acceptance Matrix

**Branch:** `feature/milestone-7-10`  
**HEAD:** `0e659b6`  
**Application:** Streamlit (`ui/app.py`) on port 8501  
**Database:** Temporary SQLite at `%TEMP%\ui_01_temp_db\app_ui01.db` (migrations 1-17 applied)

## Primary Pages (15)

| # | Page | Status | Rendered | Crash/Traceback | Auth Boundary | Notes |
|---|---|---|---|---|---|---|
| 1 | Dashboard | PASS | Yes | No | N/A (global) | Empty state renders correctly |
| 2 | Compliance Workspace | PASS | Yes | No | Project-scoped | Empty workspace renders |
| 3 | Evidence | PASS | Yes | No | Project-scoped | Empty evidence list renders |
| 4 | Document Workspace | PASS | Yes | No | Project-scoped | Empty document list renders |
| 5 | Control Monitoring | PASS | Yes | No | Project-scoped | Empty control list renders |
| 6 | Asset Inventory | PASS | Yes | No | Project-scoped | Empty asset list renders |
| 7 | Automation Center | PASS | Yes | No | Project-scoped | Empty automation list renders |
| 8 | ISMS Governance | PASS | Yes | No | Project-scoped | Empty governance view renders |
| 9 | ISO Controls | SKIP | N/A | N/A | N/A | `sidebar=False` in PAGE_REGISTRY; duplicates `ui.control_monitoring.render_control_monitoring`; not accessible via sidebar nav |
| 10 | Gap Analysis | SKIP | N/A | N/A | N/A | `sidebar=False` in PAGE_REGISTRY; duplicates `ui.document_workspace.render_document_workspace`; not accessible via sidebar nav |
| 11 | Risk Register | PASS | Yes | No | Project-scoped | Empty risk register renders |
| 12 | Reports | PASS | Yes | No | Project-scoped | Empty reports view renders |
| 13 | Backup & Restore | PASS | Yes | No | Administrator-only | Renders without crash |
| 14 | Data Integrity | PASS | Yes | No | Administrator-only | Renders without crash |
| 15 | Settings | PASS | Yes | No | Global (requires_project=False) | Settings page renders |

## Statement of Applicability

| Page | Status | Rendered | Notes |
|---|---|---|---|
| Statement of Applicability | PASS | Yes | Accessible via main navigation sidebar |

## Navigation Sidebar Contents

The following items appear in the sidebar navigation (in order):

1. Dashboard
2. Compliance Workspace
3. Evidence
4. Document Workspace
5. Control Monitoring
6. Asset Inventory
7. ISMS Governance
8. Automation Center
9. Backup & Restore
10. Data Integrity
11. Risk Register
12. Reports
13. Statement of Applicability
14. Settings
15. Change password
16. Log out

## Sidebar=False Pages

The following pages are registered in PAGE_REGISTRY with `sidebar=False` and do not appear in the
sidebar navigation:

| Page | Module | Function | Duplicates |
|---|---|---|---|
| ISO Controls | `ui.control_monitoring` | `render_control_monitoring` | Control Monitoring |
| Gap Analysis | `ui.document_workspace` | `render_document_workspace` | Document Workspace |
| Evidence-to-Control | `ui.evidence_to_control` | `render_evidence_to_control` | N/A (not in primary 15) |

## Legacy Pages (`ui/pages/`)

All legacy page files have been deleted from the working tree. The `ui/pages/` directory contains
only `__pycache__`. Deleted files (per `git status`):

- `1_📄_Document_Upload.py`
- `2_📊_Gap_Analysis.py`
- `3_⚠️_Risk_Register.py`
- `4_📋_Statement_of_Applicability.py`
- `5_📈_Reports_Export.py`
- `6_⚙️_Settings.py`

No legacy page conflicts with the primary router because the files no longer exist on disk. The
Statement of Applicability functionality is preserved in the main navigation registry.

## Summary

| Status | Count |
|---|---|
| PASS | 14 (13 primary + SoA) |
| SKIP | 2 (ISO Controls, Gap Analysis — sidebar=False) |
| FAIL | 0 |
| ERROR | 0 |
