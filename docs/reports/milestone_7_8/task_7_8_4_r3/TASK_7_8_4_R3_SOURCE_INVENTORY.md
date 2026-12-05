# TASK 7.8.4-R3 - Source Inventory

Line counts are computed from the final file bytes.

| # | Repository-relative path | Status | Lines | Bytes | SHA-256 | Purpose |
|---|--------------------------|--------|------:|------:|---------|---------|
| 1 | `src/iso_assistant/verification/regression.py` | unchanged | 299 | 10308 | `B6BFF3C1A06DF62B8FA3BD11A96F4E69D36F11FF9A33F5E7E50A29022DF8264E` | R1/R2 regression contract |
| 2 | `src/iso_assistant/verification/capabilities.py` | modified | 423 | 14280 | `FA5B3EB62EEBD12D9E04991FA68A4883287337BA156523B342204D266555B16F` | R3-01 declaration isolation, R3-02 TOML validation |
| 3 | `src/iso_assistant/verification/commands.py` | unchanged | 61 | 2250 | `0D208515A701FA03386BAEED9F40BA7EBDBC9BF33A9A40C3FC2519DEAD053149` | R2 workdir redaction |
| 4 | `src/iso_assistant/verification/result.py` | modified | 181 | 7356 | `998FE8205565819AC87B9F8DA6EED6A8DDE249CB39747803CE58F1442C1BA7D0` | R3-03 capability name redaction |
| 5 | `src/iso_assistant/verification/evaluator.py` | unchanged | 170 | 7299 | `E103E1A9F863DEEF06ADC3CBD271D7C31178925B80C56D48519AB573EED4D281` | R2 missing optional policy |
| 6 | `src/iso_assistant/verification/__init__.py` | unchanged | 89 | 2499 | `0D03EF2E25F85EC2AC33B45C1F71888BFDE0F27D20651750B34819B39DE91800` | R2 export |
| 7 | `tests/unit/verification/test_regression.py` | unchanged | 386 | 14732 | `8B088F4440D4B0A3983EAFA76B056582B674E1E8146688FA186C170DA3694213` | R1/R2 regression tests |
| 8 | `tests/unit/verification/test_capabilities.py` | modified | 377 | 14428 | `4542465C5E2F982775CBF75C4D280967D9C969A2CD4972CB4E405DE2A0C86064` | R3-01/R3-02 tests |
| 9 | `tests/unit/verification/test_result.py` | modified | 330 | 11705 | `CABC6A7D954E5EF595F75AB22577891D53622C8A2E5DD50C42EBE08C507FC5BD` | R3-03 tests |
| 10 | `tests/unit/verification/test_evaluator.py` | unchanged | 260 | 9108 | `EBC0B95C50C850B55FFCC67766B25D6D5DF4F47E61C179B523A2C93B63244520` | R2 evaluator tests |
| 11 | `tests/unit/verification/test_catalog.py` | unchanged | 108 | 3267 | `B14FBE60CB484F8997CFE680A392299CC257E04B078A9436837FF06296182FE4` | catalog tests |
| 12 | `tests/unit/verification/test_classifier.py` | unchanged | 95 | 3175 | `DAEFA700047FE9187DEA0FBCC6F7A04EFB46D71305734B42A1089A9B7D491248` | classifier tests |

## R3-04 reconciliation

R2 collection report line counts (293, 322, 66, 179, 166) are not reproducible.
Actual values for the same files are 299, 423, 61, 181, 170 (capabilities.py and
result.py changed in R3). R2 sizes and SHA-256 values for unchanged files match.
