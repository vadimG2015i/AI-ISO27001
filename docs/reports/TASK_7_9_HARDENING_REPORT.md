# TASK 7.9-HARDENING — Migration Compatibility, Idempotency & Encoding Cleanup

**Project:** AI-ISO27001
**Branch:** `feature/document-ingestion`
**HEAD:** `66c94f8d1721abc62bd17c7ed06cdea723ffe7ad` (unchanged)
**Date:** 2026-12-04
**Commit / push:** Not performed (prohibited)

---

## 1. Pre-check (before any change)

- `git status`: only pre-existing 7.9-integration changes (modified `constants.py`, `db/migrations.py`, `db/models.py`, `security/audit_logger.py`, `services/__init__.py`, `tests/unit/test_migrations.py`, `tests/unit/ui/test_navigation_targets.py`; untracked governance package, services, UI, tests, `*.pre_7_9_*.bak`). No user change overwritten.
- HEAD `66c94f8`; branch `feature/document-ingestion`.
- Migration tests use isolated in-memory SQLite (`create_engine("sqlite:///:memory:")`) — no file/production DB.
- Migration functions: 15 `_remove_redundant_project_index` (L1475, conditional `DROP INDEX IF EXISTS`), 16 `_isms_objectives_and_measurements` (L1510), 17 `_isms_governance_operations` (L1626). All 16/17 DDL uses `CREATE TABLE/INDEX IF NOT EXISTS`.

## 2. Migration compatibility 15 → 17 (isolated temp SQLite)

Fresh temp file DB under `%TEMP%\kilo` (never a project/user DB), then deleted:

| Step | Result |
|---|---|
| `apply_migrations(target=15)` | applied (1..15), schema=15 |
| `apply_migrations(target=17)` | applied (16,17), schema=17, integrity OK, 19 governance tables |

15 → 17 transition succeeds; existing schema preserved (16/17 are additive `IF NOT EXISTS`).

## 3. Idempotency / safe re-run

| Re-run | Result |
|---|---|
| `apply_migrations(target=17)` again | applied=(), skipped=17, to=17 (no error) |
| `apply_migrations()` (default target) | applied=(), to=17 (no error) |

Re-execution is a clean no-op; already-applied versions are skipped. No duplicate DDL, no destructive rebuild.

## 4. Unicode/UTF-8 corruption fix (3 files)

Confirmed corruption: triple/CP1252-mojibake of `—` (U+2014), `–` (U+2013), `·` (U+00B7) inherited from `MILESTONE_7_9_NEW_FILES.patch`. Fixed by line-level replacement using the authoritative correct lines from `MILESTONE_7_9_CODE_ONLY.patch` (match key = line with non-ASCII stripped). No logic changed.

| File | Lines fixed | SHA-256 (after) |
|---|---:|---|
| `src/iso_assistant/services/isms_governance_service.py` | 1 | `74290d45bcbcf782ec7aebf85dcdd65353d2511b30c1b786ac916cb90c93b8f5` |
| `ui/isms_governance.py` | 9 | `fc8e997e032464f076ab8291b756f64b5bcaa6223d493c132ae6d663f07db20a` |
| `ui/isms_governance_extended.py` | 15 | `6eaa062fdf3692cdd3d226c055b10a4c42c5668fdc50df0df7b7e27b5a5f775b` |

Post-fix verification:
- Content vs CODE_ONLY: **all 22 code files 100% FULLY_INTEGRATED** (0 partial/missing).
- Residual non-ASCII are now correct `–`, `—`, `·` (no mojibake).
- `py_compile` OK; UI imports OK (`render_isms_governance`, `render_governance_extension`).

## 5. Tests after fix

- Targeted suite (`tests/unit/governance tests/unit/test_migrations.py tests/unit/ui/test_navigation_targets.py tests/unit/test_security.py tests/unit/test_audit_logger_traceability.py`): **65 passed in 5.86s**, exit 0.
- No full re-run needed (encoding-only change; full suite previously 2520 passed / 23 skipped / 0 failed).

## 6. Non-modification confirmation

- Source logic, ORM models, migrations: **not changed** (only character encoding corrected in 3 untracked files).
- Databases: not touched (isolated in-memory / temp file DB, deleted).
- Git: no commit/push/reset/checkout/clean; HEAD unchanged; no new `.db`/`.sqlite` in `git status`.
- No patch files applied.

## 7. Residual notes

- `ruff` still reports 15 style findings (I001/F401/SIM117/BLE001/UP035/PYI041) in the 3 files — pre-existing lint debt, unrelated to encoding; not auto-refactored (out of scope, no logic change).

## 8. Conclusion

**PASS.** Migration 15→17 works on an isolated DB; re-running migrations is idempotent and safe; the confirmed Unicode corruption in the 3 files is fully corrected (100% match to CODE_ONLY, correct `—`/`–`/`·`), with targeted tests green and no source/logic/DB changes.

## 9. Artifact inventory

| Path | Bytes | SHA-256 |
|---|---:|---|
| `docs/reports/TASK_7_9_HARDENING_REPORT.md` | (this file) | see companion `.sha256` |
| `src/iso_assistant/services/isms_governance_service.py` | — | `74290d45bcbcf782ec7aebf85dcdd65353d2511b30c1b786ac916cb90c93b8f5` |
| `ui/isms_governance.py` | — | `fc8e997e032464f076ab8291b756f64b5bcaa6223d493c132ae6d663f07db20a` |
| `ui/isms_governance_extended.py` | — | `6eaa062fdf3692cdd3d226c055b10a4c42c5668fdc50df0df7b7e27b5a5f775b` |

Companion digest: `docs/reports/TASK_7_9_HARDENING_REPORT.sha256`.