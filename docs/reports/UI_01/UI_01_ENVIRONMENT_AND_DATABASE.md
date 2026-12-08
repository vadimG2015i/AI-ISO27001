# TASK 7.10.UI-01 Environment and Database

**Branch:** `feature/milestone-7-10`  
**HEAD:** `0e659b6`  
**Date:** 2026-12-08

## Runtime Environment

| Component | Value |
|---|---|
| OS | Windows 11 (win32) |
| Shell | PowerShell 5.1 |
| Virtual environment | `C:\projects\backup\0312\AI-ISO27001\.venv\` |
| Python | 3.13.14 (venv) |
| Streamlit | 1.67.0 (venv) |
| pytest | 9.2.0 (venv) |
| Playwright | Installed; Chromium browser available and functional |
| SQLAlchemy | 2.1.8 (venv) |
| pydantic | 2.14.3 (venv) |
| cryptography | 50.0.2 (venv) |

**Missing packages (installed during task for testing):**
- `argon2-cffi` 25.1.0 — was missing, required by `password_hasher.py`

## Application Launch

**Working directory:** `C:\projects\backup\0312\AI-ISO27001`

**Command:**
```
cmd /c "set PYTHONPATH=src;C:\projects\backup\0312\AI-ISO27001 & set DATABASE_URL=sqlite:///C:\Users\home\AppData\Local\Temp\ui_01_temp_db\app_ui01.db & C:\projects\backup\0312\AI-ISO27001\.venv\Scripts\streamlit.exe run ui/app.py --server.port 8501 --server.headless true --browser.gatherUsageStats false"
```

**Server:** Uvicorn on `:::8501`  
**Local URL:** `http://localhost:8501`

**Environment variables required:**
- `PYTHONPATH=src;C:\projects\backup\0312\AI-ISO27001` (must include project root for `ui` module)
- `DATABASE_URL=sqlite:///<temp_db_path>` (to avoid production database)

## Database Configuration

**Production database:** `data/app.db`  
**SHA-256 (before task):** `D4E4A85A51A816FCEDC8E9DF4BF4BCD99F30E4472781EA5F6D4E738361F734BC`  
**SHA-256 (after task):** `D4E4A85A51A816FCEDC8E9DF4BF4BCD99F30E4472781EA5F6D4E738361F734BC`  
**Modified:** No

**Temporary database:** `%TEMP%\ui_01_temp_db\app_ui01.db`  
**Path:** `C:\Users\home\AppData\Local\Temp\ui_01_temp_db\app_ui01.db`  
**Migrations applied:** 1–17 (target=17, SCHEMA_VERSION in code=18)  
**Migration integrity:** OK (PRAGMA integrity_check and foreign_key_check passed)

## Migration Summary

| Migration | Name |
|---|---|
| 1 | baseline |
| 2 | document_intelligence |
| 3 | passage_evidence |
| 4 | assessment_snapshots |
| 5 | assessment_preliminary_status |
| 6 | criterion_provenance |
| 7 | soa_lifecycle |
| 8 | control_implementation |
| 9 | risk_treatment_effectiveness |
| 10 | risk_review_workflow |
| 11 | risk_governance |
| 12 | asset_inventory |
| 13 | journey_orchestration |
| 14 | project_uniqueness |
| 15 | project_index_dedup |
| 16 | isms_objectives_and_measurements |
| 17 | isms_governance_operations |

Migration 18 exists in code but was NOT applied (per task requirement to apply 1–17 only).

## Test Account

| Field | Value |
|---|---|
| Username | `ui01_admin` |
| Initial password | `Ui01AdminPass123!` |
| Changed password | `Ui01AdminPass456!` |
| Role | ADMINISTRATOR |

## Project (auto-created)

| Field | Value |
|---|---|
| Name | Default ISO 27001 Workspace |
| Organization | Enterprise Organization |
| Scope | Primary Information Security Management System (ISMS) scope. |
| ISO controls (baseline) | 118 |
