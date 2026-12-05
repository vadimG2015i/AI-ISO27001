# TASK 7.10.0 — Product Architecture Assessment

- **Task:** 7.10.0 (read-only architecture assessment)
- **Branch:** `feature/document-ingestion`
- **HEAD:** `66c94f8d1721abc62bd17c7ed06cdea723ffe7ad`
- **Mode:** read-only (no commit / push / reset / clean / checkout / restore; no app or production DB modification; no doc `.md`/`.txt` install)
- **Verdict:** **PASS**

---

## 1. Executive Summary

AI-ISO27001 is a Streamlit-based, single-process ISMS (ISO/IEC 27001) assistant
with a layered architecture: **UI (Streamlit pages) → Service layer → ORM/SQLAlchemy
→ SQLite (migrations 1–17)**. The product is feature-complete through Milestone 7.9:
41 services, 21 UI pages, 7 automation tasks, 73 ORM models / 73 tables, and a
17-step migration chain ending at `isms_governance_operations`.

The full regression suite is green and matches the 7.9 baseline exactly
(**2520 passed, 23 skipped, 0 failed, 0 errors**, 983 s). A dedicated
data-preservation probe (migrations 15 → 17 with seeded control records) passes:
control rows survive, `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = []`.

No blocking architectural defects were found. The dominant themes for the next
milestone are **consolidation and hardening of the ISMS governance surface**,
**reduction of UI→service coupling via the navigation registry**, and
**formalization of the AI/document-intelligence pipeline contract**.

---

## 2. Scope & Method

- Static, read-only inspection of source, migrations, ORM, services, UI, tests.
- Runtime probes executed against **throwaway in-memory SQLite** engines only
  (`sqlite:///:memory:`); production DB untouched.
- Full pytest run in an isolated basetemp; git state re-checked before/after
  (branch, HEAD, 84-line status unchanged).
- Evidence captured as file sizes + SHA-256 (see §21).

Out of scope: TASK 7.10.1 implementation, any code change, any commit/push.

---

## 3. Repository Topology

```
src/iso_assistant/        # package: db, services, automation, ai, constants, cli
ui/                       # Streamlit pages + navigation + auth (top-level package)
tests/unit/               # ~128 files
tests/integration/        # ~71 files
docs/reports/             # task reports (this file)
```

- Entrypoint: `iso-assistant = "iso_assistant.cli:main"` (`pyproject.toml [project.scripts]`).
- `src/iso_assistant/cli.py` present; `ui/app.py` present; no `__main__.py`.
- `PYTHONPATH=src` required for imports (tests and probes set it).

---

## 4. Entrypoints & Runtime Flow

1. `iso_assistant.cli:main` parses argv, resolves config, opens/creates the SQLite
   database, applies pending migrations, then hands control to the Streamlit UI.
2. `ui/app.py` boots the Streamlit page shell.
3. `ui/auth.py::run_app` (≈L784) is the dispatch root: it resolves the trusted
   session, resolves the selected page through `resolve_renderer(selection,
   MAIN_PAGE_TARGETS)`, and executes it via `execute_page(...)`.
4. Page renderers call into the service layer; services own transactions and ORM
   access; the DB layer owns schema/migrations.

The dispatch is fully registry-driven (no hard-coded per-page renderer calls remain
in `run_app`), which is verified by `test_run_app_dispatches_every_page_through_execute_page`.

---

## 5. Domain Model (ORM)

- `src/iso_assistant/db/models.py` — **3136 lines**, **73 models**, 73 tables.
- `configure_mappers()` succeeds (mapper configuration has no errors).
- Representative aggregate roots: `Project` (L33–88), `RiskTreatment` (L1113–1138),
  plus ISMS governance models added by v16/v17 (objectives, measurements,
  governance operations — 19 governance tables total after v17).
- All models inherit `Base`; relationships are configured and consistent.

---

## 6. Database Schema & Migrations

- `src/iso_assistant/db/migrations.py` — **2055 lines**.
- `SCHEMA_VERSION = 17`, `COUNT = 17`; registry `MIGRATIONS` at ≈L1817 as a tuple of
  `Migration(version, name, func)`.
- Chain: 1 baseline → 2 document_intelligence → 3 passage_evidence →
  4 assessment_snapshots → 5 assessment_preliminary_status → 6 criterion_provenance →
  7 soa_lifecycle → 8 control_implementation → 9 risk_treatment_effectiveness →
  10 risk_review_workflow → 11 risk_governance → 12 asset_inventory →
  13 journey_orchestration → 14 project_uniqueness →
  15 project_index_dedup (`_remove_redundant_project_index`, L1475) →
  16 isms_objectives_and_measurements (L1510) →
  17 isms_governance_operations (L1626).
- All migrations use `CREATE TABLE/INDEX IF NOT EXISTS` → idempotent.
- `apply_migrations` is transactional per migration, records `schema_migrations`
  (version, name, applied_at, checksum), supports `target`, `dry_run`, and rejects
  downgrades/duplicates.
- `verify_integrity` runs read-only `PRAGMA integrity_check` / `foreign_key_check`.

**Runtime proof (isolated):** fresh engine → applied 1–17, `schema=17`,
`integrity_check=['ok']`, `foreign_key_check=[]`; re-apply → `applied=()`, `skipped=17`.

---

## 7. Service Layer

- `src/iso_assistant/services/` — **41 service modules** (excluding `__init__.py`).
- `services/__init__.py` re-exports the governance services (5 imports + 5 `__all__`
  entries added during 7.9 integration).
- Services own business logic and transactions; the UI never touches the ORM directly.
- Governance services: `isms_governance_service.py` (35 853 B) plus extended modules.

---

## 8. UI Layer & Navigation

- `ui/` — **21 page modules** (excluding `__init__.py`).
- `ui/navigation.py` (4 424 B):
  - `NavigationTargetError` (L12)
  - `PROJECT_SCOPED_STATE_KEYS` (L19) — keys reset on project switch
  - `NAV_PAGE_TARGETS` (L64) — 5 cross-project pages: ISO Controls, Gap Analysis,
    Risk Register, Reports, ISMS Governance
  - `MAIN_PAGE_TARGETS` (L75) — 15 project-scoped pages
  - `resolve_renderer` (L90) — lazy import + attribute resolution; raises
    `NavigationTargetError` for unknown label / missing module / missing attr /
    non-callable.
- Every `MAIN_PAGE_TARGETS` entry resolves to an existing `(module, func)`; no
  `Placeholder` targets remain.

---

## 9. Auth & Authorization

- `ui/auth.py` (32 314 B): `TrustedSession` (L87) … `run_app` (L784).
- `src/iso_assistant/constants.py`: `UserRole` (L79), `Permission` (L88).
- Session token (`auth_session_token`) and auth UI flags are **preserved** across
  project switches (not in `PROJECT_SCOPED_STATE_KEYS`).
- Dispatch is centralized; per-page authorization is enforced in the service layer.

---

## 10. Automation Engine

- `src/iso_assistant/automation/tasks/` — **7 task modules**.
- Task definitions are immutable Pydantic models (`definition.copy(update=...)` is
  the only deprecation warning in the suite — Pydantic v2 `model_copy` migration).
- Runs are tracked (`automation_selected_run_id` is project-scoped) and surfaced in
  the Automation Center page.

---

## 11. AI / Document Intelligence Pipeline

- Migration 2 (`document_intelligence`) + 3 (`passage_evidence`) establish the
  ingestion/evidence schema.
- Pipeline stages: ingest → chunk (with overlap validation) → passage/evidence
  extraction → control mapping. Chunk-overlap invariants are covered by integration
  tests (`test_full_iso_workflow_invalid_chunk_overlap`).
- The pipeline contract is implicit (no single versioned interface); see §18.

---

## 12. Configuration & Constants

- `src/iso_assistant/constants.py` (18 496 B) centralizes roles, permissions, and
  domain enums.
- `src/iso_assistant/cli.py` (28 438 B) owns config resolution and DB bootstrap.

---

## 13. End-to-End Workflows (12)

| # | Workflow | Path | Status |
|---|----------|------|--------|
| 1 | Login → trusted session | `ui/auth.py` → `TrustedSession` | OK |
| 2 | Project create/select | `ui/app.py` → project state | OK |
| 3 | Document ingest → chunk → evidence | migration 2/3 + AI pipeline | OK |
| 4 | Control monitoring | `ui/control_monitoring` | OK |
| 5 | Gap analysis | `ui/document_workspace` | OK |
| 6 | Risk register + treatment | `ui/risk_register` + risk services | OK |
| 7 | Assessment report generation | `ui/assessment_reports` | OK |
| 8 | ISMS objectives & measurements | v16 + governance service | OK |
| 9 | ISMS governance operations/reviews | v17 + governance service | OK |
| 10 | Automation center run | `ui/automation_center` + tasks | OK |
| 11 | Backup & restore | `ui/backup_restore` | OK |
| 12 | Data integrity check | `ui/data_integrity` + `verify_integrity` | OK |

All 12 are reachable through the registry dispatch and covered by unit/integration tests.

---

## 14. Test Architecture

- ~199 test files (unit ~128, integration ~71).
- Unit tests are Streamlit-free where possible (e.g. navigation tests import
  `ui.navigation` only).
- Migration tests use in-memory SQLite; isolation uses forward-slash `sqlite:///`.
- Full suite: **2520 passed, 23 skipped, 0 failed, 0 errors** (983 s).

---

## 15. Data Preservation & Integrity

- Probe (15 → 17) on in-memory SQLite: seeded `preservation_probe` rows
  `[(1,'control-A'),(2,'control-B')]` survive v16 and v17; `schema=17`;
  `integrity_check=['ok']`; `foreign_key_check=[]`; **PRESERVATION_OK=True**.
- Confirms v16/v17 are additive (`IF NOT EXISTS`) and non-destructive.

---

## 16. Security Posture

- Centralized auth with trusted-session token; role/permission enums centralized.
- No secrets in code paths reviewed; DB access is parameterized via SQLAlchemy.
- Read-only assessment introduced no new exposure.

---

## 17. Technical Debt

1. **Pydantic v2 deprecation** — `definition.copy(...)` in automation
   (`tests/integration/automation/test_iso_workflow.py:223`); migrate to `model_copy`.
2. **Implicit AI pipeline contract** — no single versioned interface for
   ingest/chunk/evidence stages.
3. **UI→service coupling** — pages import service modules directly; the navigation
   registry centralizes dispatch but not service resolution.
4. **Governance surface sprawl** — governance logic split across
   `isms_governance_service.py` + extended modules + two UI pages.
5. **Migration test style** — 15 pre-existing Ruff style findings (non-blocking).

---

## 18. Architecture Gaps

- **G1:** No explicit, versioned document-intelligence pipeline interface.
- **G2:** No formal service-resolution seam between UI and services (only page dispatch).
- **G3:** ISMS governance split across service + extended + 2 UI modules without a
  single facade.
- **G4:** No end-to-end contract test that exercises all 12 workflows through the
  registry in one pass.
- **G5:** Automation task definitions still use deprecated Pydantic `copy`.

---

## 19. Milestone 7.10 Candidates

- **C1 — ISMS Governance Facade:** unify governance service + extended + UI behind a
  single facade and service-resolution seam (addresses G2, G3).
- **C2 — Versioned AI Pipeline Contract:** define a versioned
  ingest→chunk→evidence interface with contract tests (addresses G1).
- **C3 — E2E Workflow Contract Suite:** one parameterized test driving all 12
  workflows through `resolve_renderer`/`execute_page` (addresses G4).
- **C4 — Pydantic v2 Cleanup:** replace `definition.copy` with `model_copy` and clear
  the deprecation (addresses G5, debt #1).
- **C5 — Governance Schema Consolidation:** collapse the 19 governance tables /
  sprawl where redundant (addresses debt #4; higher risk).

---

## 20. Candidate Comparison & Priority

| Cand | Impact | Risk | Effort | Addresses | Priority |
|------|--------|------|--------|-----------|----------|
| C1 Facade | High | Med | Med | G2,G3 | **P1** |
| C2 AI contract | High | Med | High | G1 | **P1** |
| C3 E2E suite | Med | Low | Med | G4 | **P2** |
| C4 Pydantic | Low | Low | Low | G5 | **P2** |
| C5 Schema | High | High | High | debt#4 | P3 |

**Recommendation:** start with **C1 + C2** (highest architectural leverage, contained
risk), then **C3/C4** as low-risk hardening; defer **C5** until a migration-safety
plan exists.

---

## 21. Artifact Inventory & Verdict

| File | Bytes | SHA-256 |
|------|-------|---------|
| src/iso_assistant/db/models.py | 142120 | 647b205687ce598a17bf301e58ebbbc58de7964a4f34bac6b428bf1ad7b90849 |
| src/iso_assistant/db/migrations.py | 92921 | 4a25840a9fb0424dfd930f0d0e4f819ddad02692b8c1166bc556f43e621ecb3b |
| src/iso_assistant/services/__init__.py | 3305 | 404280ff79ea4ba84c609456631b8abd178c55d02344733492c2948b1def723b |
| src/iso_assistant/services/isms_governance_service.py | 35853 | 74290d45bcbcf782ec7aebf85dcdd65353d2511b30c1b786ac916cb90c93b8f5 |
| ui/navigation.py | 4424 | 8ea9cacb46b503924bb5536f0e8f739e361415297281b682b368679062fb7772 |
| ui/auth.py | 32314 | 3c7c55ef13e8140a0b8c4242f0feb0fc863f1331d88764bd8a2b8734c941eb85 |
| ui/isms_governance.py | 18071 | fc8e997e032464f076ab8291b756f64b5bcaa6223d493c132ae6d663f07db20a |
| ui/isms_governance_extended.py | 26166 | 6eaa062fdf3692cdd3d226c055b10a4c42c5668fdc50df0df7b7e27b5a5f775b |
| src/iso_assistant/constants.py | 18496 | 17ad80184766592282bbe16b2bf68173f47a4479903d1620d7fea9422dec8a91 |
| src/iso_assistant/cli.py | 28438 | fb7c19b78ad08dd30403605e204dd387c24dd42b92a0347e98d6c00cc763271e |
| tests/unit/test_migrations.py | 5638 | b35247a19e429a5b43c7edda207543b7340aac9aa28fe725986b8ee1e155d5eb |
| tests/unit/ui/test_navigation_targets.py | 5039 | b790cd326fc23765528560b87e4143adc6604666eaf6075543d5acaaf4f474c6 |

**Verification summary**
- Regression: 2520 passed / 23 skipped / 0 failed / 0 errors (983 s).
- Migrations: 1–17 applied on isolated DB; schema 17; integrity ok.
- Preservation 15→17: control rows intact, integrity ok, FK check empty.
- Git: branch `feature/document-ingestion`, HEAD `66c94f8…`, 84-line status unchanged.

**Verdict: PASS** — architecture is coherent, layered, and test-covered; no blocking
defects. Recommended next step: Milestone 7.10 candidates **C1 + C2** (this assessment
does not authorize implementation).