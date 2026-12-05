# TASK 7.8.1 — Audit Evidence

Task: 7.8.1-AUDIT (independent technical review)
Target: TASK 7.8.1 Core Architecture & Integrity
Type: Evidence collection and technical audit
Implementation: NOT PERFORMED. No production code, test, migration, configuration,
dependency or existing report was modified.
Final status: **AUDIT READY WITH LIMITATIONS**

All source appendices are byte-identical copies of the final repository contents
(SHA-256 verified in §1.2). Full logs are in `audit_appendices/`.

---

## 1. Source evidence

### 1.1 Files provided

| Ref | Repository path | Appendix |
|-----|-----------------|----------|
| S1 | `src/iso_assistant/db/models.py` | `audit_appendices/A1_db_models.py` |
| S2 | `src/iso_assistant/db/migrations.py` | `audit_appendices/A2_db_migrations.py` |
| S3 | `src/iso_assistant/services/project_service.py` | `audit_appendices/A3_project_service.py` |
| S4 | `tests/integration/services/test_project_integrity.py` | `audit_appendices/A4_test_project_integrity.py` |
| S5 | `tests/unit/services/test_project_service.py` | `audit_appendices/A5_test_project_service.py` |
| S6 | `tests/unit/test_automation_center_service.py` | `audit_appendices/A6_test_automation_center_service.py` |
| S7 | `tests/unit/test_document_intelligence_service.py` | `audit_appendices/A7_test_document_intelligence_service.py` |
| S8 | `tests/unit/test_passage_evidence_service.py` | `audit_appendices/A8_test_passage_evidence_service.py` |
| S9 | `tests/unit/test_workflow_history_and_concurrency.py` | `audit_appendices/A9_test_workflow_history_and_concurrency.py` |
| S10 | `tests/unit/test_workflow_persistence.py` | `audit_appendices/A10_test_workflow_persistence.py` |
| S11 | `tests/unit/test_workflow_recovery_service.py` | `audit_appendices/A11_test_workflow_recovery_service.py` |
| S12 | `tests/unit/test_diagnostics_service.py` | `audit_appendices/A12_test_diagnostics_service.py` |
| S13 | `tests/unit/test_automation_service.py` | `audit_appendices/A13_test_automation_service.py` |
| S14 | `tests/integration/automation/test_iso_document_processing_workflow.py` | `audit_appendices/A14_test_iso_document_processing_workflow.py` |
| S15 | `tests/unit/test_database_backup_service.py` | `audit_appendices/A15_test_database_backup_service.py` |

S6–S15 are the complete set of fixture/test files listed as modified in
`TASK_7_8_1_COMPLETION_REPORT.md` §3.

### 1.2 Appendix integrity (SHA-256)

| Appendix | SHA-256 | Source hash equal |
|----------|---------|-------------------|
| A1_db_models.py | `D949959F0ADB8846E96A5F8D5DF6ECE153D97106CF88CEF96EC6AE40BB1B6012` | YES |
| A2_db_migrations.py | `206D070A69DA0EC2CDBF786A82CC36ADF77CA2D8FE4A658469025A1FDAEC9764` | YES |
| A3_project_service.py | `95976351A220D183BDA398D2C17CA147CDCF2DE11FB92C4DA9A5A88BD9799CA6` | YES |
| A4_test_project_integrity.py | `D9A082BECCDAB8A1F1330176AEA6BF1B7AED65F23A1339F58B393620B6ED4D5E` | YES |
| A5_test_project_service.py | `1D5DF477A4DE6C4A0344ACBA67D538264789C87664BC71AB712DE5C3D2D4345C` | YES |
| A6_test_automation_center_service.py | `1C210A8AC2111610F9C83FAA7195DCB74826E8B9A3DFD34C487CBE42B4297A20` | YES |
| A7_test_document_intelligence_service.py | `2087F2748C32FDD7FB9F0D7A7BDBDBD073363F029DF7244ACD61943A539837BC` | YES |
| A8_test_passage_evidence_service.py | `7668F11B222B03D4E4F68970365604AB7D1A489D4E1B68CAD56D407FAA2E5C2B` | YES |
| A9_test_workflow_history_and_concurrency.py | `A5E02FE9DAF368424486319865BA6BB7948394FF1EE133E884E2C98F73921C89` | YES |
| A10_test_workflow_persistence.py | `F781B395C2DF41A0D9A99C578505392FE260A0199A3DE4E7130E779165487D43` | YES |
| A11_test_workflow_recovery_service.py | `A25CF11E151B107E5B94A13E4E834CED3E617BD574F0F09BB78B6E7FA8B81B83` | YES |
| A12_test_diagnostics_service.py | `E765E6073AAC6B0C55377AFAAA1773E307F7927F784806E68AFA3E6B421D5B53` | YES |
| A13_test_automation_service.py | `95DFBCD4ABA1474BAAF495D84D8D61701916155B0778A9027B57CF577F780F82` | YES |
| A14_test_iso_document_processing_workflow.py | `40FE956121C594895456183F3059232E35B10B7E489EB5854722DC0C906D53C0` | YES |
| A15_test_database_backup_service.py | `9A58B2CDF2E6C180A59EB9B31E4B2E4F0CC419F772F2B117E7AE2F011E777689` | YES |

Method: `Get-FileHash -Algorithm SHA256` on the repository file and on the
appendix; all fifteen pairs matched.

---

## 2. Uniqueness architecture

### 2.1 Does `create_all()` create the named unique constraint?

YES. `Base.metadata.create_all()` emits the table-level constraint and SQLite
materialises it as an automatic index:

```
-- SQLAlchemy inspector unique constraints (create_all only) --
  name='uq_projects_name_org' cols=['name', 'organization_name']
-- PRAGMA index_list(projects) (create_all only) --
  seq=0 name='sqlite_autoindex_projects_2' unique=1 origin=u partial=0
  seq=1 name='sqlite_autoindex_projects_1' unique=1 origin=pk partial=0
-- sqlite_master DDL (create_all only) --
CREATE TABLE projects (
	id VARCHAR(36) NOT NULL,
	name VARCHAR(128) NOT NULL,
	organization_name VARCHAR(128) NOT NULL,
	scope_description TEXT,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_projects_name_org UNIQUE (name, organization_name)
)
```

`origin=u` is the SQLite automatic index for the declared constraint. The
constraint name is preserved in the DDL but the physical index is
`sqlite_autoindex_projects_2`.

### 2.2 Does migration 14 create an additional redundant index?

YES, on a database that was created from current metadata. After
`create_all()` + `apply_migrations()`:

```
-- PRAGMA index_list(projects) (after migration 14) --
  seq=0 name='uq_projects_name_org' unique=1 origin=c partial=0
  seq=1 name='sqlite_autoindex_projects_2' unique=1 origin=u partial=0
  seq=2 name='sqlite_autoindex_projects_1' unique=1 origin=pk partial=0
```

Two distinct unique indexes on `(name, organization_name)` now exist:
the automatic constraint index (`origin=u`) and the explicit migration index
(`origin=c`).

### 2.3 Fresh database — actual indexes and constraints

| Object | Origin | Columns | Unique |
|--------|--------|---------|--------|
| `sqlite_autoindex_projects_1` | pk | `id` | yes |
| `sqlite_autoindex_projects_2` | u | `name, organization_name` | yes |
| `uq_projects_name_org` | c | `name, organization_name` | yes |

### 2.4 Legacy database upgrade — actual indexes and constraints

A legacy database (migrations 1–13 applied, `projects` recreated without the
constraint, no duplicates) upgrades cleanly:

```
applied -> from=13 to=14 last=(14,)
-- indexes (legacy clean upgraded) --
  'uq_projects_name_org' unique=1 cols=['name', 'organization_name']
  PRAGMA seq=0 name='uq_projects_name_org' unique=1 origin=c
  PRAGMA seq=1 name='sqlite_autoindex_projects_1' unique=1 origin=pk
```

Only the explicit index exists; there is no automatic constraint index because
the legacy table was declared without the constraint.

### 2.5 Are both `UniqueConstraint` and `CREATE UNIQUE INDEX` necessary?

They serve different populations:

- `UniqueConstraint` is required for fresh databases created by
  `create_all()` (and for schema/documentation correctness).
- `CREATE UNIQUE INDEX` is required for legacy databases whose `projects` table
  predates the constraint; `create_all()` never alters an existing table.

On a fresh database the migration index is redundant (duplicate physical index).
This is a deliberate, low-cost trade-off for legacy convergence, but it is a real
redundancy and is recorded as finding **F-AUD-2**.

### 2.6 Engine compatibility

The application supports **SQLite only**:

- `src/iso_assistant/db/connection.py:1` — "Database engine setup … for SQLite."
- `connection.py:35` — `create_engine(settings.database_url, …)` with
  `check_same_thread=False`.
- `connection.py:22` — `set_sqlite_pragma` enables `foreign_keys`, WAL and
  `busy_timeout`.

No PostgreSQL/MySQL dialect is configured or tested. Cross-engine behaviour is
**NOT VERIFIED** and is out of scope for this codebase.

---

## 3. IntegrityError handling

### 3.1 Code under review

`src/iso_assistant/services/project_service.py:89-120`:

```python
try:
    db.add(project)
    db.flush()

    db.add(ProjectMembership(...))
    AuditLogger.log_action(...)
    db.flush()
except IntegrityError as exc:
    # The database constraint is the final authority ...
    raise DomainValidationError(
        "A project with this name and organization already exists."
    ) from exc
```

The `except` clause is **type-based only**. It does not inspect
`exc.orig` / constraint name.

### 3.2 Observed behaviour

Exact output (`audit_appendices/D2_classification.txt`):

```
CASE 1: duplicate (name, organization)
DomainValidationError: A project with this name and organization already exists.
CASE 2: FOREIGN KEY violation during membership insert
DomainValidationError: A project with this name and organization already exists.
projects rows after rollback = 0
CASE 3: CHECK/NOT NULL violation during audit insert
DomainValidationError: A project with this name and organization already exists.
projects rows after rollback = 0
CASE 4: caller ownership - service must not commit/rollback
service called commit/rollback = []
```

### 3.3 Determination

| Case | Expected | Actual | Correct? |
|------|----------|--------|----------|
| Duplicate name/org | duplicate error | duplicate error | YES |
| FK violation (membership) | FK/integrity error | duplicate error | **NO** |
| Other integrity (audit) | audit/integrity error | duplicate error | **NO** |

The implementation does **not** distinguish these cases. Any `IntegrityError`
from any statement in the block is reported as a duplicate project. This is
finding **F-AUD-3** (misclassification; user-facing diagnosis is wrong, though
the transaction still fails safely).

### 3.4 Rollback and caller ownership

- The service never calls `commit()` or `rollback()` (Case 4: `[]`).
- After a caught `IntegrityError` the session is left in a failed state; the
  caller must roll back. Case 2/3 confirm `projects` rows = 0 after caller
  rollback.
- The caller-owned contract is therefore honoured; the defect is limited to error
  classification.

---

## 4. Concurrency verification

### 4.1 Complete test

`tests/integration/services/test_project_integrity.py:97-148`
(full file in `A4_test_project_integrity.py`):

```python
def test_concurrent_duplicate_creation_one_winner(tmp_path) -> None:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'concurrent.db'}",
        connect_args={"check_same_thread": False, "timeout": 10},
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    seed = SessionLocal()
    seed_project = Project(name="Seed", organization_name="SeedOrg")
    seed.add(seed_project)
    seed.commit()
    seed_project_id = seed_project.id
    seed.close()

    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def worker(user_id: str) -> None:
        db = SessionLocal()
        try:
            barrier.wait()
            admin = make_user_context(db, user_id, UserRole.ADMINISTRATOR, seed_project_id)
            ProjectService.create_project(
                db, admin, name="Race", organization_name="Org"
            )
            db.commit()
            outcome = "created"
        except DomainValidationError:
            db.rollback()
            outcome = "rejected"
        except Exception:  # pragma: no cover - defensive
            db.rollback()
            outcome = "error"
        finally:
            db.close()
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker, args=(uid,)) for uid in ("u1", "u2")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results) == ["created", "rejected"]
    with engine.connect() as conn:
        count = conn.execute(
            text("SELECT COUNT(*) FROM projects WHERE name='Race'")
        ).scalar()
    assert count == 1
```

### 4.2 Evidence mapping

| Requirement | Evidence |
|-------------|----------|
| Independent sessions | `SessionLocal()` per worker |
| Independent transactions | each worker `commit()`/`rollback()` |
| Barrier synchronisation | `threading.Barrier(2)` before context creation |
| Exactly one success | `sorted(results) == ["created", "rejected"]` |
| Exactly one uniqueness violation | the `"rejected"` outcome is `DomainValidationError` |
| Final DB state | `COUNT(*) WHERE name='Race' == 1` |
| Exception classification | only `DomainValidationError` is treated as expected; anything else → `"error"` and the assertion fails |

Observed: `30 passed, 2 skipped` for the targeted set including this test
(`C1_targeted_tests.txt`).

### 4.3 SQLite-specific limitations

- The test uses a file-backed SQLite database with `check_same_thread=False` and
  `timeout=10`; it relies on SQLite's `busy_timeout`/WAL behaviour.
- It does **not** prove behaviour under PostgreSQL/MySQL, nor under
  multi-process writers, nor under write-ahead-log checkpoint contention.
- The single-winner outcome is a property of the unique index plus
  `IntegrityError` translation; the test validates that property for SQLite only.
- Cross-database production concurrency safety is **NOT VERIFIED** and is not
  claimed.

---

## 5. Migration safety

Exact output (`audit_appendices/D1_inspection.txt`).

### 5.1 Duplicate detection and actionable message

```
MigrationError: Cannot add projects(name, organization_name) uniqueness:
1 duplicate group(s) exist: 'Dup'/'Org' (x2).
Resolve duplicates manually (merge or rename) and re-run the migration.
```

### 5.2 No automatic deletion or merging

After the failed upgrade:

```
applied versions = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]
row count preserved = 3
```

Rows are untouched; migration 14 is not recorded.

### 5.3 Idempotency

```
second apply -> from=14 to=14 applied=() pending=()
applied versions = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]
pending_migrations = []
```

`CREATE UNIQUE INDEX IF NOT EXISTS` plus the `schema_migrations` guard make the
step idempotent.

### 5.4 Fresh database

```
apply_migrations -> from=0 to=14 applied=(1, 2, ..., 14)
```

### 5.5 Legacy database upgrade

- With duplicates: fails loud, no partial change (§5.1–5.2).
- Without duplicates: `from=13 to=14 last=(14,)`, explicit index created (§2.4).

### 5.6 Downgrade behaviour

Downgrade is intentionally unsupported:

```
IncompatibleSchemaError: Database schema version 14 is newer than the supported
version 13. Downgrade is not supported; restore a matching Backup Set or upgrade
the application.
```

This is a design decision (`migrations.py:1643-1648`), not a defect.

### 5.7 Version tracking

`schema_migrations` records `(version, name, applied_at, checksum)`; migration 14
inserts one row inside the same transaction as the DDL. A failure rolls back both
the DDL and the bookkeeping row.

### 5.8 Missing `projects` table

```
applied_count=14 to_version=14
```

The `has_table` guard lets minimal databases converge without error.

### 5.9 Audit finding — existing legacy test passes for the wrong reason

`test_migration_rejects_legacy_duplicates` (A4, lines 60-86) builds its legacy
database by renaming `projects` to `projects_legacy`. SQLite rewrites foreign-key
references on rename, so the subsequent `apply_migrations()` fails at
**migration 8**, not migration 14:

```
MigrationError: Migration 8 (control_implementation) failed: OperationalError.
  caused by OperationalError: no such table: main.projects_legacy
applied versions = [1, 2, 3, 4, 5, 6, 7]
```

The test still passes (`pytest.raises(MigrationError)`), but it does not exercise
duplicate detection in migration 14. This is finding **F-AUD-1**. A clean
reconstruction (migrations 1–13, then recreate `projects` without the constraint)
does reach migration 14 and produces the correct actionable error (§5.1).

---

## 6. Test evidence

### 6.1 Exact commands and output

Targeted (`C1_targeted_tests.txt`):

```
python -m pytest tests/unit/services/test_project_service.py \
  tests/integration/services/test_project_integrity.py \
  tests/unit/test_migration_and_safety.py -q
30 passed, 2 skipped in 10.59s
```

Full (`C2_full_regression.txt`):

```
python -m pytest tests/unit tests/integration -q \
  --continue-on-collection-errors --tb=no
8 failed, 1943 passed, 21 skipped, 1 warning, 27 errors in 559.62s
```

Environment failures (`C3_env_failures.txt`):

```
python -m pytest tests/unit/runtime/test_default_analyzer.py \
  "tests/unit/test_config_safety.py::test_invalid_ollama_url_is_rejected_without_leaking_secret" \
  "tests/unit/test_diagnostics_service.py::test_ai_configuration_check_does_not_use_network" \
  -q --tb=line
8 failed in 1.99s
E   ModuleNotFoundError: No module named 'httpx'
```

Whitespace:

```
git diff --check
exit=0
```

### 6.2 Are the 8 failures / 27 errors independently established as pre-existing?

**NO — pre-existing status is UNVERIFIED.** No identical pre-change baseline was
executed on commit `6616788` (or its parent) during this audit, so the claim
"these failures existed before TASK 7.8.1" is not independently established.

What *is* independently established is the **cause**: all eight failures and all
ten unit collection errors raise `ModuleNotFoundError: No module named 'httpx'`
from `src/iso_assistant/llm/ollama_adapter.py:18` or
`src/iso_assistant/ai/ollama_provider.py:16`; the twenty-seven errors are
UI/browser collection errors requiring `streamlit`/`playwright`. These are
environment dependency gaps, not assertions about change attribution.

### 6.3 Taxonomy reconciliation

The Milestone 7.7.6 matrix records the status vocabulary as:

> VERIFIED / VERIFIED WITH LIMITATIONS / IMPLEMENTED — NOT FULLY VERIFIED /
> PARTIAL / BLOCKED BY ENVIRONMENT / NOT VERIFIED / NOT AVAILABLE / NOT APPLICABLE

Mapping for this audit:

| Claim | Class |
|-------|-------|
| Storage uniqueness enforced (fresh + legacy) | VERIFIED |
| Migration 14 additive/idempotent/fail-loud | VERIFIED |
| Service error translation (duplicate case) | VERIFIED |
| Service error classification (FK/audit cases) | NOT VERIFIED (defect F-AUD-3) |
| Concurrency single-winner (SQLite) | VERIFIED WITH LIMITATIONS (SQLite only) |
| Full regression clean w.r.t. change | VERIFIED WITH LIMITATIONS (no baseline) |
| Pre-existing status of 8F/27E | NOT VERIFIED (no baseline) |
| Lint (ruff) | BLOCKED BY ENVIRONMENT |
| UI AppTest / browser E2E | BLOCKED BY ENVIRONMENT |
| Cross-engine concurrency | NOT VERIFIED |

Observation: the matrix labels the scheme "seven-class" while enumerating eight
status tokens; the label/count mismatch is recorded as **F-AUD-7** (documentation
only).

---

## 7. Git preservation

| Item | Value |
|------|-------|
| Initial branch | `feature/document-ingestion` |
| Initial status lines | 230 |
| Final branch | `feature/document-ingestion` |
| Final status lines | 230 |
| HEAD before | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| HEAD after | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| `git diff --stat` | `40 files changed, 7324 insertions(+), 3803 deletions(-)` |
| Status breakdown | `??`=190, ` M`=31, ` D`=9 (total 230) |

Complete changed-file inventory: `audit_appendices/B1_git_status.txt`
(verbatim `git status --porcelain=v1`), diffstat in `B2_git_diffstat.txt`.

Confirmations:

- No existing user changes were overwritten: the audit only read files and added
  new files under `docs/reports/milestone_7_8/audit_appendices/` plus this
  document. `git status` line count is unchanged at 230 because the new
  appendices live inside the already-untracked `docs/` tree.
- No commit or push occurred: HEAD is identical before and after
  (`6616788…`), and `git status -sb` shows no upstream divergence.
- No `reset`, `clean`, `checkout` or `stash` was used.

---

## 8. Findings summary

| ID | Finding | Severity | Status |
|----|---------|----------|--------|
| F-AUD-1 | Existing legacy-duplicate test passes via migration 8 failure, not migration 14 | Medium | Open |
| F-AUD-2 | Redundant duplicate unique index on fresh databases | Low | Open (documented trade-off) |
| F-AUD-3 | All `IntegrityError`s misreported as duplicate-project | Medium | Open |
| F-AUD-4 | Pre-existing status of 8F/27E unverified (no baseline) | Low | Open (evidence limitation) |
| F-AUD-5 | Concurrency proof is SQLite-only | Low | Accepted limitation |
| F-AUD-6 | Downgrade unsupported | Info | By design |
| F-AUD-7 | "seven-class" label vs eight status tokens | Info | Documentation |

No finding blocks the audit. Implementation defects F-AUD-1 and F-AUD-3 require
separate authorization to fix.

---

## 9. Final status

**AUDIT READY WITH LIMITATIONS**

Limitations: no pre-change baseline (F-AUD-4); SQLite-only concurrency proof
(F-AUD-5); ruff/UI/browser gates blocked by environment; two open implementation
findings (F-AUD-1, F-AUD-3) reported but not remediated, as required.