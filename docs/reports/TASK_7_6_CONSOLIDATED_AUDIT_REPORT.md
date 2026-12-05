# TASK 7.6.1.2 — Consolidated Audit Package

**Scope:** Documentation consolidation only. No application source, tests, models,
migrations or dependencies modified. No suite rerun.
**Package covers:** TASK 7.6.1 (Asset Inventory & Risk Context Foundation) and
TASK 7.6.1.1 (Architecture Audit Remediation).

---

## Part I — Executive Summary
The asset domain (catalog, ownership, criticality, control associations, risk links,
material-change triggers) is implemented and remediated. This package consolidates the
full production source, tests and migration for audit review in one place.

## Part II — Scope & Non-Goals
In scope: asset contracts, service, UI, constants, models, migration 12, report
contracts/renderers/snapshot, auth permission.
Non-goals: no new Risk Engine; no numeric thresholds invented; no snapshot mutation;
no historical data rewrite.

## Part III — Architecture
`asset/contracts.py` (closed Pydantic) → `services/asset_inventory_service.py`
(RBAC + project scope + AuditLog, no commit) → `ui/asset_inventory.py` (read-only
`implementation_status`). Material changes reuse `RiskAssessmentService._record_trigger`.
Soft-delete via INACTIVE/DISPOSED. PARENT_CHILD cycle prevention. `db.flush()` after
`db.add(link)` for autoflush-off sync.

## Part IV — Data Model (Mermaid ER)
```mermaid
erDiagram
    PROJECT ||--o{ ASSET : owns
    ASSET ||--o{ ASSET_CONTROL_LINK : has
    ASSET ||--o{ ASSET_RISK_LINK : has
    ASSET ||--o{ ASSET : "parent_of (PARENT_CHILD)"
    CONTROL ||--o{ ASSET_CONTROL_LINK : referenced_by
    RISK ||--o{ ASSET_RISK_LINK : referenced_by
    PROJECT {
        uuid id PK
    }
    ASSET {
        uuid id PK
        uuid project_id FK
        uuid parent_asset_id FK
        string criticality
        string lifecycle_status
        uuid owner_user_id
        uuid custodian_user_id
    }
```

## Part V — Source Manifest (Appendix A)
| ID | File |
|----|------|
| A1 | `src/iso_assistant/asset/__init__.py` |
| A2 | `src/iso_assistant/asset/contracts.py` |
| A3 | `src/iso_assistant/services/asset_inventory_service.py` |
| A4 | `ui/asset_inventory.py` |
| A5 | `src/iso_assistant/constants.py` |
| A6 | `src/iso_assistant/db/models.py` |
| A7 | `src/iso_assistant/reports/contracts.py` |
| A8 | `src/iso_assistant/reports/export_renderers.py` |
| A9 | `src/iso_assistant/services/assessment_report_service.py` |
| A10 | `ui/auth.py` |
| M1 | `src/iso_assistant/db/migrations.py` (SCHEMA_VERSION 12, `_asset_inventory`) |

## Part VI — Test Manifest (Appendix T)
| ID | File |
|----|------|
| T1 | `tests/integration/services/test_asset_inventory_service.py` |
| T2 | `tests/integration/services/test_asset_remediation_service.py` |
| T3 | `tests/unit/reports/test_report_snapshot_7_6_1.py` |
| T4 | `tests/unit/test_migrations.py` |
| T5 | `tests/unit/test_migration_and_safety.py` |

## Part VII — Remediation Record (7.6.1.1)
- F1 criticality validation (`_CRITICALITIES`, UI selectbox).
- F2 `clear_owner`/`clear_custodian` flags + `custodian_user_id` in `_MATERIAL_FIELDS`.
- F3 `list_linkable_risks` service method.
- F4 control catalog semantics documented + `implementation_status` in view.
- F5 `_sync_affected_assets` helper.
- `db.flush()` after `db.add(link)`.

## Part VIII — Verification Evidence (historical)
Asset 27 passed; remediation 53 passed; affected 211 passed/2 skipped; snapshot 6 passed;
migrations 23 passed/2 skipped; full regression 1812 passed/17 skipped with env-only
failures (streamlit/httpx/legacy harness).

## Part IX — Limitations
Ruff NOT VERIFIED (unavailable); UI runtime NOT VERIFIED (streamlit unavailable);
full regression not rerun after final additive changes.

## Part X — Source Consistency Check
All 16 appendix files re-hashed against current source after sync: **MATCH** (A3, A4,
A6, T3 re-copied to remove 7.6.1.1 drift).

## Part XI — Completeness Checklist
- [x] Production source (A1–A10, M1)
- [x] Tests (T1–T5)
- [x] Migration 12
- [x] Report contracts/renderers/snapshot
- [x] Remediation record
- [x] Consistency verified
- [ ] Ruff (env)
- [ ] UI runtime (env)