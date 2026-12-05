# Milestone 7.10 — Architecture Consolidation & Contract Hardening

**Project:** AI-ISO27001
**Baseline:** Milestone 7.9, schema version 17
**Architecture assessment:** `reports/TASK_7_10_0_PRODUCT_ARCHITECTURE_ASSESSMENT.md`
**Status:** Implementation prepared against the reconstructed 7.9 source snapshot; live-checkout compatibility remains to be confirmed.

## 1. Purpose

Milestone 7.10 strengthens the existing product architecture without replacing working business logic or changing the database schema. It addresses the five findings recorded by TASK 7.10.0:

- G1 — no explicit, versioned document-intelligence pipeline interface;
- G2 — no stable UI-to-governance service-resolution seam;
- G3 — governance operations are split across several domain services and UI modules;
- G4 — no consolidated, evidence-backed contract inventory for the twelve principal workflows;
- G5 — one Pydantic v2 deprecated `BaseModel.copy(update=...)` call remains in the automation workflow test.

## 2. Delivery slices

| Task | Outcome | Persistence impact | Verification |
|---|---|---|---|
| 7.10.1 Governance Facade | Immutable, explicit facade over existing governance domain services; UI uses one supported import seam | None | Facade identity/API tests, existing governance suite, UI compile |
| 7.10.2 AI Pipeline Contract | Version `1.0` request/result contracts and adapters for ingestion, indexing and passage-backed evidence/control association | None | Contract validation, success/partial/failure and delegation tests |
| 7.10.3 Workflow Contracts | Twelve workflow boundary records map to concrete service symbols and real page modules; optional renderer resolution where Streamlit is installed | None | Parameterized boundary tests and existing navigation dispatch tests |
| 7.10.4 Pydantic Cleanup | Replace the identified deprecated Pydantic v2 API with `model_copy` | None | Model-copy semantics test and automation workflow integration test |

## 3. Architectural decisions

1. The governance facade composes existing services; it does not duplicate their logic or absorb their transactions.
2. SQLAlchemy sessions and trusted `UserContext` remain explicit caller-owned inputs.
3. The document pipeline adapter is synchronous and in-process, matching the existing architecture.
4. Pipeline stages preserve existing service transaction boundaries. Ingestion may be committed before indexing; the result therefore explicitly reports partial completion and a document identifier that can be used to resume indexing.
5. Evidence creation and control association remain an explicit operation. No automatic acceptance or compliance verdict is introduced.
6. Contract versioning is independent of package version and database schema version.
7. Workflow tests distinguish service/page boundary coverage from browser-level end-to-end acceptance. A resolved callable is not proof of a complete user journey.
8. No new database tables, migrations, runtime dependencies, external services, queues or workers are introduced.

## 4. Execution order

The work is logically ordered: 7.10.1 → 7.10.2 → 7.10.3 → 7.10.4. The implementation package contains all four slices, but acceptance remains task-specific. A failed or skipped renderer test must not be represented as browser acceptance.

## 5. Exit criteria

- Existing governance behavior, authorization, project isolation and audit logging are preserved.
- Governance UI imports the facade rather than internal governance modules.
- Document pipeline contracts identify version, stage, status and safe structured errors.
- Partial ingestion/indexing outcomes preserve the document identifier for recovery.
- All twelve workflow boundaries have a concrete service symbol and page-module reference.
- The Pydantic v2 deprecated call is removed from the identified scope.
- No schema, migration, production database or dependency change is introduced.
- Focused tests pass; unavailable environment checks are explicitly listed as NOT RUN or SKIPPED.

## 6. Known verification boundary

The source package available for this work is a reconstructed Milestone 7.9 snapshot assembled from the Library source archive and the complete 7.9 source appendices. It is not a byte-for-byte export of the user's current Windows checkout. The patch is generated against this reconstructed baseline. Before application to the live checkout, run `git apply --check` and preserve any existing local changes. Streamlit renderer-resolution tests and Ruff were unavailable in the preparation environment; browser acceptance and full-suite regression are not claimed by this package.
