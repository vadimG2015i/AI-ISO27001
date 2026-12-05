# TASK 7.8.1-R1-RECONCILIATION — Source Appendix

Complete source files are provided as byte-identical copies in
`reconciliation_appendices/`. No truncation or summary is used.

| Repository path | SHA-256 | Appendix copy | Match |
|-----------------|---------|---------------|-------|
| `src/iso_assistant/db/models.py` | `D949959F0ADB8846E96A5F8D5DF6ECE153D97106CF88CEF96EC6AE40BB1B6012` | `reconciliation_appendices/REC_A1_db_models.py` | YES |
| `src/iso_assistant/db/migrations.py` | `91409A991475C71D537D8030FB2EA81B60110BFE1FFC852A345B2DB75A2347DD` | `reconciliation_appendices/REC_A2_db_migrations.py` | YES |
| `src/iso_assistant/services/project_service.py` | `6D74E8B6387312E09CB62E05F44A0BA364E806813CBF136B6826D87D7A317BE0` | `reconciliation_appendices/REC_A3_project_service.py` | YES |

Verification method: `Get-FileHash -Algorithm SHA256` on the repository file and
the appendix copy; all pairs matched.

Key implementation anchors:

- `models.py:36-38` — `UniqueConstraint("name", "organization_name", name="uq_projects_name_org")`.
- `migrations.py:53` — `SCHEMA_VERSION = 15`.
- `migrations.py:1434` — `_project_uniqueness`.
- `migrations.py:1475` — `_remove_redundant_project_index`.
- `migrations.py:1561-1568` — migrations 14 and 15 registration.
- `project_service.py:33-52` — `_is_project_duplicate_integrity_error`.
- `project_service.py:141-152` — selective translation and re-raise.