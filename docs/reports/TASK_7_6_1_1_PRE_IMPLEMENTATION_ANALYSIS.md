# TASK 7.6.1.1 — Pre-Implementation Analysis

## 1. Confirmed findings (verified against current repository)

### F1 — Business criticality not validated (Section 4) — CONFIRMED
`AssetInventoryService.create_asset` / `update_asset` accept arbitrary
`business_criticality` strings. `AssetCriticality` enum exists in
`constants.py:269` but is not imported or enforced in the service
(`asset_inventory_service.py` imports `AssetCategory`, `AssetLifecycleStatus`,
`AssetRelationshipType`, `AssetRiskRelationType`, `InformationClassification`,
but not `AssetCriticality`). UI uses a free-text `st.text_input` for criticality.

### F2 — Owner/custodian cannot be cleared (Section 5) — CONFIRMED
`update_asset` uses `None` as "not provided". Lines 295–298 only assign when the
value is not `None`, so an existing owner/custodian can never be set back to NULL.
`_MATERIAL_FIELDS` includes `owner_user_id` but not `custodian_user_id`.

### F3 — UI queries Risk ORM directly (Section 6) — CONFIRMED
`ui/asset_inventory.py::_render_link_risk` does `from iso_assistant.db.models import Risk`
and `db.query(Risk)...`. This bypasses the service layer for a read.

### F4 — Control link semantics ambiguous (Section 3) — CONFIRMED (design gap)
`link_control`/`unlink_control` link to `ISOControl` (catalog). The read-model
`AssetControlLinkView` exposes only catalog id/title/purpose/provenance; it does
not distinguish catalog association from implementation status or SoA
applicability. No cross-project leak (control id is global catalog, validated by
existence), but the semantic distinction is not explicit in the read model.

### F5 — Risk link integrity (Section 7) — MOSTLY SOUND, minor gaps
`link_risk` is idempotent (raises on duplicate), `unlink_risk` removes only the
given asset from `affected_assets_json`, multiple assets per risk stay in sync,
triggers are created only for the specific risk. No double-link inconsistency
found. Gap: sync logic is inline and not centrally testable; no service read to
enumerate linkable risks (see F3).

## 2. Findings that cannot be reproduced
- Cross-tenant asset access: already blocked by `_get_scoped` (project filter) — not reproducible.
- Automatic conformity from asset/control link: not implemented anywhere — not reproducible.
- Duplicate control implementation creation: service never writes `ControlImplementation` — not reproducible.

## 3. Existing architecture that must be preserved
- `RiskAssessmentService` (no second risk engine); `_record_trigger` reuse.
- `ControlImplementation`, `ISOControl`, SoA service — not duplicated.
- `PassageEvidence` — not duplicated.
- RBAC via `Permission`, `require_trusted_context`, project-scoped queries.
- `AuditLogger.log_action` (no commit; caller owns transaction).
- Immutable snapshots + fingerprint pruning by version.
- Migration additive/idempotent strategy.

## 4. Files requiring modification
- `src/iso_assistant/services/asset_inventory_service.py` (criticality validation,
  owner/custodian clearing, linkable-risk read, control read-model enrichment,
  centralized affected-assets sync).
- `src/iso_assistant/asset/contracts.py` (add `implementation_status` to control
  view; add `LinkableRisk` view if needed).
- `ui/asset_inventory.py` (controlled criticality selector; remove direct Risk ORM;
  owner/custodian clear controls).
- `tests/integration/services/test_asset_inventory_service.py` (expand).
- New: `tests/integration/services/test_asset_remediation_service.py`.

## 5. Proposed implementation strategy
1. Criticality: `_CRITICALITIES` set; validate create/update (allow empty for legacy);
   UI selectbox with canonical values.
2. Owner/custodian: add `clear_owner: bool=False`, `clear_custodian: bool=False`
   to `update_asset`; explicit NULL when set; keep membership validation for
   non-null; add `custodian_user_id` to material fields; audit reflects change.
3. UI: add `AssetInventoryService.list_linkable_risks`; UI calls it; drop ORM import.
4. Control: keep catalog semantics (documented); enrich read-model with best-effort
   `implementation_status` from `ControlImplementation` (read-only, service-side).
5. Risk link: extract `_sync_affected_assets`; add integrity tests.
6. Tests for every remediated area; run targeted + regression.

## 6. Backward-compatibility risks
- New `clear_*` flags default False → existing callers unchanged.
- Criticality validation allows empty string → legacy records/imports unaffected.
- `implementation_status` added as optional field with default → old read code fine.
- No schema change → no migration; existing DBs/snapshots unaffected.
- Snapshot schema unchanged (no retroactive edits).