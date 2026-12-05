# D3-b — Residual Risk (Concurrent Duplicate Creation)

- **Finding ID:** D3-b
- **Severity:** MEDIUM
- **Affected area:** Project database integrity
- **Description:** Application-level duplicate validation is vulnerable to concurrent
  creation (TOCTOU) because no database unique constraint exists.
- **Current mitigation:** `ProjectService.create_project` checks for an existing
  `(name, organization_name)` with `.first()` and raises `DomainValidationError`.
- **Missing control:** a database unique index/constraint on `projects(name,
  organization_name)`. Verified absent in `db/models.py` and `db/migrations.py`.
- **Impact:** possible duplicate project identities under concurrent requests; the
  application check is best-effort, not a guarantee.
- **Recommended remediation (requires authorization; not performed):**
  1. Detect existing duplicates and define a conflict-resolution policy.
  2. Define name/organization normalization (case/whitespace) policy.
  3. Add a unique index via a new migration (database-specific strategy).
  4. Handle `IntegrityError` in `create_project` and map to `DomainValidationError`.
  5. Verify integrity + rollback with tests (concurrent creation).
- **Prerequisites:** duplicate detection, normalization policy, migration authorization.
- **Status:** ACCEPTED RESIDUAL RISK — DATABASE MIGRATION REQUIRED

The application-level check is **not** equivalent to database uniqueness.