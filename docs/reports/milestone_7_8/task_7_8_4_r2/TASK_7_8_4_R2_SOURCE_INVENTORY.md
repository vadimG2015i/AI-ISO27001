# TASK 7.8.4-R2 - Source Inventory

| ID | Repository-relative path | Status | Bytes | SHA-256 | Purpose |
|----|--------------------------|--------|------:|---------|---------|
| S1 | `src/iso_assistant/verification/regression.py` | modified | 10308 | `B6BFF3C1A06DF62B8FA3BD11A96F4E69D36F11FF9A33F5E7E50A29022DF8264E` | ErrorCategory normalization, category-count invariant, uncategorized errors |
| S2 | `src/iso_assistant/verification/commands.py` | modified | 2250 | `0D208515A701FA03386BAEED9F40BA7EBDBC9BF33A9A40C3FC2519DEAD053149` | Redact workdir in addition to argv; contains covers both fields |
| S3 | `src/iso_assistant/verification/capabilities.py` | modified | 12376 | `3852B32570452D1FD30C3E58C3452D29523FFC5986F432528145103C8AD42B76` | Declaration state model, TOML/requirements parsing, path containment, stat inspection |
| S4 | `src/iso_assistant/verification/evaluator.py` | modified | 7299 | `E103E1A9F863DEEF06ADC3CBD271D7C31178925B80C56D48519AB573EED4D281` | missing_optional, optional status policy, defensive invariants |
| S5 | `src/iso_assistant/verification/__init__.py` | modified | 2499 | `0D03EF2E25F85EC2AC33B45C1F71888BFDE0F27D20651750B34819B39DE91800` | Export normalize_error_category |
| T1 | `tests/unit/verification/test_regression.py` | modified | 14732 | `8B088F4440D4B0A3983EAFA76B056582B674E1E8146688FA186C170DA3694213` | Normalization, duplicate and invalid-category tests |
| T2 | `tests/unit/verification/test_result.py` | modified | 8076 | `AF8A6031E30EB8B361C8510D77EECF31B1472EF542886DACF7DAF555C628F29E` | Whole-payload and workdir redaction tests |
| T3 | `tests/unit/verification/test_capabilities.py` | modified | 8610 | `3CB08F789B3BFD207B119A5FC4005B1011758A9F819DED801EE793BFE87D2D2C` | Declaration states, path containment, symlink and access-error tests |
| T4 | `tests/unit/verification/test_evaluator.py` | modified | 9108 | `EBC0B95C50C850B55FFCC67766B25D6D5DF4F47E61C179B523A2C93B63244520` | Optional status matrix, missing optional, negative input, deterministic order |

All source and test files are untracked in Git (the verification package was created in TASK 7.8.4 and never committed).
