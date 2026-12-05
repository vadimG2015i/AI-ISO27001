# TASKS 7.9.2–7.9.6 — Test Evidence

**Date:** 2026-12-04
**Snapshot:** supplied `docs(3).zip` plus integrated TASK 7.9.1 and TASKS 7.9.2–7.9.6 changes
**Runtime:** Python 3.13
**Status:** targeted checks passed; full/UI runtime checks limited by environment

## 1. Final targeted regression

Command:

```bash
PYTHONPATH=/mnt/data/m79_test_stubs:src pytest -q tests/unit/governance tests/unit/test_migrations.py tests/unit/test_authentication.py tests/unit/services/test_project_service.py tests/unit/ui/test_navigation_targets.py --disable-warnings --maxfail=1
```

Result:

```text
122 passed in 16.90s
exit code: 0
```

The selected suite includes the TASK 7.9.1 objective/measurement tests, the integrated 7.9.2–7.9.6 governance journey, migration tests, authentication, project service and navigation mapping.

## 2. Coverage in the final targeted suite

- Objective creation, metric definitions, measurement verification, achievement gating and objective dashboard semantics.
- Risk-based audit programme create/approve and engagement create/approve/start.
- Normalized programme coverage and engagement scope links.
- Auditor assignment, owner-conflict rejection, reviewer/team separation and finding disposition.
- Criterion results, normalized project-scoped evidence links and immutable audit report snapshots.
- Source-linked NC creation from a completed audit finding; manual NC creation; correction/containment; cause analysis; one-to-many corrective actions; implementation and independent effectiveness verification.
- Failed effectiveness path, automatic NC closure only after effective actions and explicit reopening support.
- Management-review input snapshot, SHA-256 fingerprint, stale-source detection, partial completeness acknowledgement, meeting metadata, decisions and normalized source links.
- Continual-improvement dashboard counts, denominators, null rate semantics and cross-domain integration.
- Project isolation, role permissions, caller-owned transaction rollback and audit-event atomicity.
- Fresh schema migration to version 17 and upgrade from version 16, with SQLite integrity and foreign-key checks.

## 3. Syntax / compilation

Command:

```bash
python -m compileall -q src/iso_assistant/db/models.py src/iso_assistant/db/migrations.py src/iso_assistant/services ui/isms_governance.py ui/isms_governance_extended.py
```

Result: PASS, exit code 0.

## 4. Migration evidence

- Fresh database applies migrations 1–17 in ascending order.
- Migration 17 creates all 14 new governance tables and indexes.
- Upgrade from schema 16 applies only migration 17.
- `PRAGMA integrity_check` returns `ok`.
- `PRAGMA foreign_key_check` returns no violations.

The migration test file includes both fresh and version-16 upgrade tests.

## 5. Checks not completed

| Check | Result | Reason / boundary |
|---|---|---|
| Full repository unit suite | NOT VERIFIED | An exploratory run on an earlier intermediate build timed out after 300 seconds at 753 passed / about 49% progress. No failure was reported before timeout, but it is not final-build evidence. |
| Streamlit runtime/browser acceptance | NOT RUN | Streamlit and browser tooling are not installed in the preparation container. |
| Integration UI RBAC suite | BLOCKED AT COLLECTION | Import failed because `streamlit` is unavailable. |
| Ruff | NOT RUN | Ruff is not installed. |
| Live LLM provider tests | NOT RUN | OpenAI SDK is not installed; a temporary external stub only satisfied eager imports. No network/provider call was made. |
| Live Windows checkout apply check | PENDING | Source archive has no `.git`; the current live branch/HEAD/working tree were not inspected. |

## 6. Test-environment note

The temporary test stub is outside the repository at `/mnt/data/m79_test_stubs/openai.py`. It is not part of the patch or delivery ZIP. It does not emulate or validate provider behavior. No dependency installation or version change was performed.

## 7. Acceptance interpretation

The final targeted service/migration/authentication/project/navigation suite is **122/122 PASS**. The integrated service journey passes. This does not establish full repository regression, real Streamlit/browser behavior or live-checkout compatibility. Those remain explicit residual actions, not implied passes.
