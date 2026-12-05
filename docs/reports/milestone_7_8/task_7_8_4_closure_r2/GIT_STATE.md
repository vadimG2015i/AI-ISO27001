# Git State R2

- Branch: `feature/document-ingestion`
- HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`
- Staged: `0`
- Modified tracked: `42`
- Untracked: `1631`
- `git diff --check` exit: `0`

## Diff stat

```
.env.example                                       |   74 +-
 .ruff.toml                                         |   98 +
 README.md                                          |   78 +-
 docs/AI_PIPELINE.md                                |  402 ----
 docs/ARCHITECTURE.md                               |  192 --
 docs/AUTOMATION_ENGINE_SPECIFICATION.md            | 1055 ---------
 docs/DATABASE.md                                   |  267 ---
 docs/PHASE1_SPECIFICATION.md                       |  392 ----
 docs/PHASE2_SPECIFICATION.md                       |  378 ----
 docs/PHASE3_SPECIFICATION.md                       |  332 ---
 docs/SECURITY.md                                   |  126 --
 docs/TESTING.md                                    |  192 --
 pyproject.toml                                     |    9 +-
 src/iso_assistant/ai/provider_base.py              |   10 +-
 src/iso_assistant/cli.py                           |  334 ++-
 src/iso_assistant/config.py                        |  238 +-
 src/iso_assistant/constants.py                     |  177 +-
 src/iso_assistant/db/__init__.py                   |   10 +
 src/iso_assistant/db/connection.py                 |  119 +-
 src/iso_assistant/db/models.py                     | 2352 ++++++++++++++++++--
 src/iso_assistant/db/repository.py                 |  322 +++
 src/iso_assistant/domain_config.py                 |   91 +-
 src/iso_assistant/extractors/base.py               |   26 +
 src/iso_assistant/extractors/docx_extractor.py     |   69 +-
 src/iso_assistant/extractors/pdf_extractor.py      |   38 +-
 src/iso_assistant/extractors/xlsx_extractor.py     |   73 +-
 src/iso_assistant/security/authentication.py       |   28 +-
 src/iso_assistant/services/__init__.py             |   80 +-
 src/iso_assistant/services/document_service.py     |   42 +
 src/iso_assistant/services/gap_analysis.py         |  113 +-
 src/iso_assistant/soa/models.py                    |   18 +-
 src/iso_assistant/soa/service.py                   | 1008 ++++++++-
 src/iso_assistant/utils/logger.py                  |  176 +-
 tests/conftest.py                                  |  141 +-
 tests/unit/test_document_pipeline.py               |  439 +++-
 tests/unit/test_migration_and_safety.py            |   65 +-
 tests/unit/test_risk_service.py                    | 1013 ++++++++-
 tests/unit/test_security.py                        |    7 +-
 ui/app.py                                          |   13 +-
 ui/auth.py                                         |  320 ++-
 ui/evidence.py                                     |  146 +-
 ...\360\237\223\213_Statement_of_Applicability.py" |  176 +-
 42 files changed, 7419 insertions(+), 3820 deletions(-)
```
