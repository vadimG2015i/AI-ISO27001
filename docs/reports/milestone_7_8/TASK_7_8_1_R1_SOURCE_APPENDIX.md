# TASK 7.8.1-R1 — Source Appendix

All source/test/doc appendices are byte-identical copies of the final repository
files. Verified with `Get-FileHash -Algorithm SHA256`.

| Appendix | Repository file | SHA-256 | Match |
|----------|-----------------|---------|-------|
| R1_A1_project_service.py | `src/iso_assistant/services/project_service.py` | `6D74E8B6387312E09CB62E05F44A0BA364E806813CBF136B6826D87D7A317BE0` | YES |
| R1_A2_db_migrations.py | `src/iso_assistant/db/migrations.py` | `91409A991475C71D537D8030FB2EA81B60110BFE1FFC852A345B2DB75A2347DD` | YES |
| R1_A3_test_project_service.py | `tests/unit/services/test_project_service.py` | `9AB5CC2B273D5C466FA59E6D5FF198311A21617B9BE258A0D20AA76908A41338` | YES |
| R1_A4_test_project_integrity.py | `tests/integration/services/test_project_integrity.py` | `BEE41D8FE03FA1AE4251D17490286C6E45F0840F1BDF20FB2BAABFEB47B83F71` | YES |
| R1_A5_verification_strategy.md | `docs/reports/milestone_7_8/MILESTONE_7_8_VERIFICATION_STRATEGY.md` | `5255FEFD493ACC54238610C4EBC48984D3EAE4543A0FA55FAC591DF473ADF0FA` | YES |
| R1_A6_r1_architecture_decisions.md | `docs/reports/milestone_7_8/TASK_7_8_1_R1_ARCHITECTURE_DECISIONS.md` | `D6A395DCE2B50588071DD42CDF386A96560E29DB743E3E5E32FE485482463AD9` | YES |
| R1_A7_r1_completion_report.md | `docs/reports/milestone_7_8/TASK_7_8_1_R1_COMPLETION_REPORT.md` | `1EEB377F9AE0C5E51FCE387ABF66FB1C2A987F2F705C20092C81571A228B9E0B` | YES |

## Logical appendix mapping

| Logical name in completion report | File |
|-----------------------------------|------|
| R1_TEST_APPENDIX | `TASK_7_8_1_R1_TEST_APPENDIX.md` (+ `C1_targeted.txt`, `C2_full.txt`) |
| R1_MIGRATION_APPENDIX | `TASK_7_8_1_R1_MIGRATION_APPENDIX.md` (+ `D1_migration_index.txt`) |
| R1_VERIFICATION_APPENDIX | `TASK_7_8_1_R1_VERIFICATION_APPENDIX.md` (+ `D2_classification.txt`, `D3_baseline.txt`, `B1_git_status.txt`, `B2_git_diffstat.txt`) |

No source file was truncated or summarised in this appendix; the files above are
the complete contents.