# TASK 7.8.4-R7 — Initial Inspection

## Repository baseline

| Item | Initial value |
|---|---|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Staged changes | 0 |
| Modified tracked entries | 40, all present before R7 artifacts |
| Untracked entries | 1,481 before R7 artifacts |
| Porcelain entries | 1,521 |
| R7 package directory | Absent at task start |

The branch and HEAD were rechecked before editing and matched this baseline. After
creating the R7 directory and initial verifier copy, the worktree showed 40
modified tracked entries and 1,482 untracked entries. No pre-existing tracked
file was edited for R7.

## Required files and observed hashes

Sizes and SHA-256 values below are over the actual files on disk. R6-A hashes
also match the values recorded in its manifest or sidecar where applicable.

| Relative path | Bytes | SHA-256 |
|---|---:|---|
| `src/iso_assistant/verification/capabilities.py` | 19,475 | `0E640A3037A31DFC34F4DC359C10E4B968449E29982986238ED4E01275E4333C` |
| `tests/unit/verification/test_capabilities.py` | 36,733 | `7C15E05753EDC9C1E2B050A431574FE0BFDC79028B369B18A2160F477C1A8125` |
| `docs/reports/milestone_7_8/task_7_8_4_r6_a/T7_verify_package_r6_a.py` | 21,915 | `29AD0BC113231884940FA99F5B2E2861B4277A5B9DC20E38D0EF646807DD2984` |
| `tests/unit/verification/test_t7_verifier_r6.py` | 14,418 | `7071F486A0FA24B3E196BBBC1D7BECDC9AAFA6D5043E064256656E2E2F7F61B0` |
| `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_MANIFEST.txt` | 1,819 | `206FF06A1018EC713376A7A361443D893D40C6940062824CC0B7829A0D65A5FF` |
| `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_COMPLETE_BUNDLE.md` | 69,163 | `47E9054B1F6A32EAA3DE2B711CD90669DD98509AAFE816F4EE5B389C3948A6E1` |
| `docs/reports/milestone_7_8/task_7_8_4_r6/BUNDLE_SHA256.txt` | 124 | `8F4FF754617552F34ED54D95AE716FC7290085CDF1B4AFCDECF56E4A17409A8A` |
| `docs/reports/milestone_7_8/task_7_8_4_r6/T7_result.txt` | 41 | `E6FCF14914C28265E3F41F5043E17A93D166F144C0A5A1415B98D354485320D5` |
| `docs/reports/milestone_7_8/task_7_8_4_r6/TASK_7_8_4_R6_GIT_STATE.md` | 2,110 | `E355AF05FC945055119E1FEDCF919BA71EFEB3C0D92801248F809B9312562FA7` |
| `docs/reports/milestone_7_8/task_7_8_4_r6_a/TASK_7_8_4_R6_A_MANIFEST.txt` | 3,458 | `E741A91D5323C4C9035555AF353993092D37AC37265976C2836CEF9D17268E2E` |
| `docs/reports/milestone_7_8/task_7_8_4_r6_a/TASK_7_8_4_R6_A_COMPLETE_BUNDLE.md` | 729,889 | `78952271584859B59313B0D5B7475178F0346C91CB62D41C7444632CDD31653B` |
| `docs/reports/milestone_7_8/task_7_8_4_r6_a/BUNDLE_SHA256.txt` | 127 | `7934563256BCCCEF92CFFCEC2D9B1904FA852893A78EEAAF5EB61612016A4140` |
| `docs/reports/milestone_7_8/task_7_8_4_r6_a/T7_result.txt` | 260 | `75EF3F195BAB55AC9BC55BEBE74DDE73EB978F544EE4477061A44FDA6FB55EA1` |
| `docs/reports/milestone_7_8/task_7_8_4_r6_a/FINAL_GIT_STATE.md` | 92,818 | `24435CB669EAAE6781C2AAD6ABB577CC47017F5FFAB381D5A4C48664A93F56D6` |

## Inventory and provenance findings

- The R6 and R6-A manifest, bundle, sidecar, result, and Git-state files named
  above exist on disk; their sizes and hashes were measured rather than inferred
  from reports.
- R6-A contains the source/test evidence described by its inventory. The
  historical R5/R6 verifier counts are R5 `embedded=11 external=2` and R6
  `embedded=14 external=2`; these are distinct package inventories, not a
  discrepancy to normalize.
- The R6-A `T7_result.txt` matches its manifest hash/size, but its recorded
  write time precedes the final manifest, bundle, and sidecar writes. The
  historical provenance supplement therefore marks proof that it represents
  the final R6-A run `NOT VERIFIED`. No historical file was altered.
- No R7 package artifacts existed at task start. R7 evidence is created only
  under this directory.

## Static source review

- `_requirements_declares()` in `capabilities.py` carries constraint context
  through recursive `-r`/`-c` includes. Existing focused R6-A runtime evidence
  reports the nested constraint chain as not declaring a dependency; those
  historical snippets are not new R7 test results.
- The R6-A verifier rejects resolved path escapes, but its path-based reads
  leave a replacement race between containment resolution and `read_bytes()`.
  This confirmed issue is addressed in the separate R7 verifier copy; the
  historical R6-A verifier remains unchanged.
- R6-A verifier, tests, and source files were inspected. T1-T6 and symlink
  tests were not run for R7.
