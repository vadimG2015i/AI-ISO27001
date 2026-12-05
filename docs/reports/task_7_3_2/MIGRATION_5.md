# Task 7.3.2 Migration 5

Version: 5  
Name: `assessment_preliminary_status`

Purpose: persist the pre-approval status on assessment snapshots.

Behavior:

- Inspect `PRAGMA table_info(assessment_snapshots)`.
- Add `preliminary_status VARCHAR(32)` only when absent.
- Existing rows remain valid; readers fall back to `status`.
- Fresh databases already receive the column from the version 4 table definition.

`SCHEMA_VERSION` is updated to 5 and the migration is registered in `MIGRATIONS`.