# ARCH-01 Second-Domain Independence Test (conceptual)

Hypothetical neutral domain "X" (no industry selected). Verdicts: PASS / PARTIAL (manual edits/workarounds) / FAIL (must modify Core/ISO modules) / UNKNOWN.

| # | Check | Verdict | Evidence & missing mechanism |
|---|---|---|---|
| 1 | Register without editing ISO modules | **FAIL** | Registration hard-coded: `register_iso27001_tasks` (`composition.py:112`), `create_iso27001_runtime:132`, `create_default_registry` (bootstrap). No DomainSolution/Manifest registry. |
| 2 | Declare own entities/metadata | **FAIL** | Single `db/models.py` (75 tables), single migration chain v1–v19. New domain tables = edit shared schema files. |
| 3 | Register own workflows/tasks | **PARTIAL** | Generic TaskRegistry/compiler exist; pattern copyable, but composition/bootstrap edits required to register X handlers. |
| 4 | Own permissions/authorization | **PARTIAL** | `AuthorizationExtension` protocol exists (`platform/contracts.py:80`) + adapter pattern; X needs new adapter class and wiring edit; transitional default + ISO vocab in shared modules. |
| 5 | Own UI pages/navigation | **FAIL** | `ui/` is hard-coded ISO pages importing concrete services/db; no navigation contribution or shell DTO mechanism. |
| 6 | Use Core auth/audit/persistence/execution/provider infra | **PARTIAL** | Execution/task contracts reusable (PASS-grade); auth mechanics reusable but ISO-vocab coupled; audit is ISO-enum concrete; persistence = edit shared schema; provider = edit hard-coded switch (`composition.py:221`). |
| 7 | Own validation/business rules | **PARTIAL** | New domain service package can be added freely (Python), but execution/authorization wiring still needs composition edits (#1/#4). |
| 8 | Independent tests & versioning | **PARTIAL** | Tests for X can be added independently; no versioning/compatibility rules or manifest versioning exist. |
| 9 | Coexist with ISO without leakage | **FAIL** | One schema, one permission vocabulary (`constants.py`), one audit enum; project isolation ≠ domain isolation. |
| 10 | Remove/upgrade X without breaking Core/ISO | **FAIL** | Removal today = surgical edits across composition, constants consumers, UI, schema chain; no pack boundary to excise. |

**Result: 0 PASS · 5 PARTIAL (#3,4,6,7,8) · 5 FAIL (#1,2,5,9,10).** The blocking mechanisms are exactly: registration/manifest (P8-02), persistence ownership (P8-03), shell composition (P8-06), and shared-vocabulary de-ISO-ing (P8-01). Until those land, a second domain is a monolith fork, not a pack.
