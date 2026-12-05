# TASK 7.8.4 Git State Reconciliation

Audit date: 2026-12-04  
Repository: `C:\projects\backup\0312\AI-ISO27001`  
Branch: `feature/document-ingestion`  
HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`

## Conclusion

The reported `1,658` to `1,662` difference is a **net increase of four untracked files**, not merely a difference between the two file-counting commands. The four identified files are UUID-named PDF exports created during the two full pytest executions in the previous acceptance audit. Their timestamps, names, configured output directory, and the integration test's two PDF export calls support this attribution.

The initial acceptance audit did not preserve a complete individual-path listing of all 1,658 untracked files. Consequently, the four-file net change can be accounted for, but additions and removals that might have offset one another cannot be ruled out by a complete start-to-end path comparison.

The audit also ran a browser integration test that rewrites existing screenshots and `streamlit_debug.log`. These pre-existing files were modified during the audit. This is a material exception to the requirement not to overwrite existing user files. They have not been restored or removed; their pre-audit contents and hashes were not captured.

## Repository state

| Snapshot | Tracked status entries | Untracked representation | Notes |
|---|---:|---:|---|
| `GIT_STATE_BEFORE.txt` (2026-12-03 14:50) | 40 | 1,597 explicit file paths | Pre-R2 state; not the final-acceptance starting snapshot |
| `GIT_STATUS_SHORT.txt` (2026-12-03 17:23) | 42 | 191 short-status entries: 153 individual files and 38 collapsed directories | R2-era snapshot; directory contents are not individually captured |
| R2 `GIT_STATE.md` | 42 | 1,631 files reported | Summary count in the closure evidence |
| Final-acceptance start | 42 | 1,658 files | Count came from `git ls-files --others --exclude-standard`; the initial `git status --short` output itself used collapsed directories |
| Reconciliation, before this report | 42 | 1,662 files | `git ls-files --others --exclude-standard` and `git status --short --untracked-files=all` agree |
| Reconciliation, after this report | 42 | 1,663 files | Includes this requested report |

At reconciliation time, default `git status --short` produced 237 lines (42 tracked-status entries and 195 untracked entries, with directories collapsed). `git status --short --untracked-files=all` produced 1,704 lines before this report (42 tracked and 1,662 untracked files). Thus a raw short-status line count is not comparable to the individual-file count from `git ls-files`.

The four direct paths outside the directory coverage represented by `GIT_STATUS_SHORT.txt` were already present in the final-acceptance starting status:

- `TASK_7_8_4_CLOSURE_R2_REMEDIATION_PACKAGE.zip`
- `TASK_7_8_4_R2_GATE_RESULT_FIX.patch`
- `TASK_7_8_4_R2_GATE_RESULT_FIX_PACKAGE.zip`
- `src.zip`

## Path-by-path comparison

### Pre-R2 `GIT_STATE_BEFORE.txt` to current state

The snapshot contains 40 tracked-status paths and 1,597 explicit untracked paths. Comparison with the current pre-report state found:

- Existing tracked paths with changed status: **0**
- Tracked paths added to the changed set: **2**
- Tracked paths missing from the current changed set: **0**
- Untracked paths added: **65**
- Untracked paths missing: **0**

The two added tracked-status paths are `.ruff.toml` and `src/iso_assistant/ai/provider_base.py`; all 40 paths already present in the snapshot retain the same status.

The 65 untracked additions relative to this earlier, pre-R2 snapshot are listed below. They include R2 deliverables and files that predate the final-acceptance audit; this list must not be interpreted as 65 files created by the audit.

```text
TASK_7_8_4_CLOSURE_R2_ACCEPTANCE_PACKAGE.zip
TASK_7_8_4_CLOSURE_R2_REMEDIATION_PACKAGE.zip
TASK_7_8_4_R2_GATE_RESULT_FIX.patch
TASK_7_8_4_R2_GATE_RESULT_FIX_PACKAGE.zip
data/exports/091443cc-5c70-411e-b4bc-5c10954cd6c0.pdf
data/exports/0bef2e99-305b-4bb7-8b5a-885266c33e40.pdf
data/exports/0cbb8868-d467-4d0a-a2bf-b3db0a63f5d0.pdf
data/exports/38525860-9a91-4da2-9e55-7e07df1cc7ca.pdf
data/exports/4f42a82f-ff3c-402f-a220-1465f5204b32.pdf
data/exports/57be55c3-0cdd-4921-a5d7-afed27310706.pdf
data/exports/67e893d1-93ec-4c1a-8992-5ae18f996fc7.pdf
data/exports/7d61617f-ead7-456c-91bf-6716eb647e6a.pdf
data/exports/7e30e129-11dd-432f-8280-6989c2ba2d30.pdf
data/exports/8b75a8f1-6f3a-41da-aff7-8093e674d814.pdf
data/exports/92be3967-b345-4b59-a968-1c49192a812a.pdf
data/exports/a4aa69d6-4af1-4d24-8263-dcc3197c2712.pdf
data/exports/a619b643-381f-4390-bb72-5a02b6072482.pdf
data/exports/ac382630-bc9a-4370-847e-d145ccdcdbe0.pdf
data/exports/b0b90c3f-261c-4d4d-b407-32a0a58f35df.pdf
data/exports/ba5a1cd3-8388-4051-9782-838997db698e.pdf
data/exports/c555f7f8-7e1b-4c28-8702-62ebd907c3c9.pdf
data/exports/c829c905-8eea-4d64-b202-b3a3d82b4586.pdf
data/exports/d0c99bfc-a366-40bc-a270-9a87d67838f5.pdf
data/exports/d9a92414-08d9-4bd3-be13-ceccce364f60.pdf
data/exports/ddd0049b-ef0e-41df-b951-782f3b76a972.pdf
data/exports/e8516b0f-162e-41fc-852b-e8ce48952444.pdf
data/exports/e9834a26-46e6-4ec0-b33d-26446fea3129.pdf
data/exports/ea88f4f6-fefa-4283-b916-d974016b562f.pdf
data/exports/f3294c8d-a435-4b7a-b2ba-02567fe2df3e.pdf
data/exports/f5c803ee-d88a-44ad-8236-0f4c1b41de4d.pdf
data/exports/f770673e-351e-4f5e-9804-3d49d37bf0d7.pdf
data/exports/f9e043f4-9cab-4983-b268-d74e552ace14.pdf
data/exports/fedd2f67-c9a2-4606-9801-1ec941da4436.pdf
data/exports/ffbac9a8-df71-4333-88ab-9c5809619c1e.pdf
docs/reports/milestone_7_8/task_7_8_4_closure_r2/ARTIFACT_MANIFEST.sha256
docs/reports/milestone_7_8/task_7_8_4_closure_r2/ARTIFACT_MANIFEST_FINAL.sha256
docs/reports/milestone_7_8/task_7_8_4_closure_r2/DIFFS.md
docs/reports/milestone_7_8/task_7_8_4_closure_r2/FULL_REGRESSION.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G1_unit.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G2_integration.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G3_migration.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G4_integrity.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G5_diff_check.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G6_DIAGNOSTICS_REGISTER.md
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G6_HISTORICAL_EXCLUSIONS.json
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G6_RUFF_AFTER.json
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G6_RUFF_AFTER.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G6_RUFF_AFTER_PRE_EXCLUSION.json
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G6_RUFF_BEFORE.json
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G6_RUFF_SETTINGS.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G6_SCOPE_CLARIFICATION.md
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G6_ruff.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G7_ui.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G8_browser.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/G9_http.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/GATES_G1_G9.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/GIT_DIFF_BEFORE.txt
docs/reports/milestone_7_8/task_7_8_4_closure_r2/GIT_STATE.md
docs/reports/milestone_7_8/task_7_8_4_closure_r2/GIT_STATE_BEFORE.txt
docs/reports/milestone_7_8/task_7_8_4_closure_r2/GIT_STATUS_SHORT.txt
docs/reports/milestone_7_8/task_7_8_4_closure_r2/INTEGRITY_RECONCILIATION.md
docs/reports/milestone_7_8/task_7_8_4_closure_r2/PYTHON311_PARSE.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/TARGETED_TESTS.log
docs/reports/milestone_7_8/task_7_8_4_closure_r2/TASK_7_8_4_CLOSURE_R2_REPORT.md
docs/reports/milestone_7_8/task_7_8_4_closure_r2/TASK_7_8_4_MANIFEST_FINALIZATION_REPORT.md
src.zip
```

### R2 `GIT_STATUS_SHORT.txt` to current state

The R2 status file has 153 individual untracked file entries and 38 collapsed directory entries. All 153 explicit files are still present. Expanding the 38 directory entries against the current filesystem represents 1,658 current untracked files; four additional root-level files listed above are outside that snapshot coverage. No explicit file from the snapshot is missing.

Because those directories were collapsed, their historical child-file names were not recorded. The current directory expansion cannot prove which individual children existed at the snapshot time. This is why the R2 short-status snapshot cannot support a complete historical child-by-child comparison on its own.

## Files created or modified during the acceptance audit

### New PDF exports

Four UUID-named PDFs were created in `data/exports` during the two full regression runs. The application defaults exports to this directory; `tests/integration/services/test_document_workspace_service.py` calls PDF export twice without redirecting that setting. The paired creation times align with the two audit test executions. This is the identified `+4` untracked-file delta.

| Relative path | Type | Bytes | Created / modified | SHA-256 | Likely origin |
|---|---|---:|---|---|---|
| `data/exports/f770673e-351e-4f5e-9804-3d49d37bf0d7.pdf` | PDF | 83,680 | 2026-12-04 09:58:22 | `770D07D9D801CEEDF518E5060BE0E463A8510EFE791480EACD6A3DA8043D2624` | pytest report export |
| `data/exports/f3294c8d-a435-4b7a-b2ba-02567fe2df3e.pdf` | PDF | 83,608 | 2026-12-04 09:58:24 | `09A5AAA3D97ACB7059B1D7CEBC4FC53DA8FD5961E403B85A04DC8692D0ED32C3` | pytest report export |
| `data/exports/ac382630-bc9a-4370-847e-d145ccdcdbe0.pdf` | PDF | 83,677 | 2026-12-04 10:15:03 | `C8FE00D5F319162B3B9DE9C412065F7A70EB2A603C1209C78D3F67F4EDFA41FC` | pytest report export |
| `data/exports/d9a92414-08d9-4bd3-be13-ceccce364f60.pdf` | PDF | 83,615 | 2026-12-04 10:15:06 | `7E717A5BE01AA769AC04621580A12AFA38244B7F2440713C88DDC92B19EB09F8` | pytest report export |

### Pre-existing browser evidence modified by pytest

`tests/integration/browser/test_task_6_3_5_browser_journeys.py` writes `docs/reports/task_6_3_5/streamlit_debug.log` with mode `"w"` and writes screenshots under `docs/reports/task_6_3_5/screenshots`. The full `tests/integration` command ran this test. The files below have creation timestamps of 2026-12-03 17:28:43 and modification timestamps during the audit on 2026-12-04. This code-path evidence plus the timestamps indicates they were likely overwritten by the audit's browser test; concurrent activity cannot be excluded. These are existing files, not new untracked paths. Their pre-audit hashes were not recorded, so the exact content delta is unknown.

| Relative path | Type | Bytes | Created | Last modified | Current SHA-256 |
|---|---|---:|---|---|---|
| `docs/reports/task_6_3_5/screenshots/01_dashboard.png` | PNG | 42,353 | 2026-12-03 17:28:43 | 2026-12-04 10:12:19 | `D6DB7517359D6DAE92BDD404840977C09720A09640BEEE9E09ACDA93A2D08EB8` |
| `docs/reports/task_6_3_5/screenshots/02_evidence_upload.png` | PNG | 105,957 | 2026-12-03 17:28:43 | 2026-12-04 10:12:23 | `AB8338F205B1D10398DF7E7F422BAE2E8CD6183B7195FF23B2F8911E99B6052D` |
| `docs/reports/task_6_3_5/screenshots/03_workflow_success.png` | PNG | 131,252 | 2026-12-03 17:28:43 | 2026-12-04 10:12:26 | `D44A0D0A5D95634FC9BD83B1EB562ECB5E33CD2F5CDD7B2134BFB56278C06182` |
| `docs/reports/task_6_3_5/screenshots/04_run_detail.png` | PNG | 134,455 | 2026-12-03 17:28:43 | 2026-12-04 10:12:26 | `3F69BC687C67860A54C58CF6231A7D3B5649E8C93BD15AF846720766C83B80D2` |
| `docs/reports/task_6_3_5/screenshots/05_finding_review.png` | PNG | 92,291 | 2026-12-03 17:28:43 | 2026-12-04 10:12:29 | `5ABC27FCD23D0529F02CCB9DCD4654A0352FD20D7093B88B29E55ED32E1A596B` |
| `docs/reports/task_6_3_5/screenshots/06_report_detail.png` | PNG | 118,073 | 2026-12-03 17:28:43 | 2026-12-04 10:12:34 | `34E634007E4F4A1DD3E77F5B3C21E33061CC993382F4FCC8B1EA302CB20CEC04` |
| `docs/reports/task_6_3_5/screenshots/07_report_exports.png` | PNG | 163,251 | 2026-12-03 17:28:43 | 2026-12-04 10:12:40 | `588AC8DC94837E6A38524503D195C6BCA58F0237426510ED523FD3E7666E8F4E` |
| `docs/reports/task_6_3_5/screenshots/08_risk_created.png` | PNG | 108,489 | 2026-12-03 17:28:43 | 2026-12-04 10:12:43 | `0AA0B04B12F2A019EDC63EB218645B4C6330905E63C8910124DC92DE1EC1FEF8` |
| `docs/reports/task_6_3_5/screenshots/09_risk_accepted.png` | PNG | 82,569 | 2026-12-03 17:28:43 | 2026-12-04 10:12:48 | `10D7CC1DFC1AD754372CBCA2F40142DF52A28BEA9AACCC1230322BA134E14C96` |
| `docs/reports/task_6_3_5/screenshots/10_invalid_login.png` | PNG | 32,892 | 2026-12-03 17:28:43 | 2026-12-04 10:14:08 | `0A428D8E48D1C84C2EDBF9982BDB530D596E2C2EB676DEE005169E9E5D8F451D` |
| `docs/reports/task_6_3_5/screenshots/11_auditor_no_upload.png` | PNG | 79,513 | 2026-12-03 17:28:43 | 2026-12-04 10:14:25 | `407605B78E6593FB0DCCC2896A1DEB469109B65853D42397CFCACFA2E5B8159A` |
| `docs/reports/task_6_3_5/screenshots/12_auditor_risk_denied.png` | PNG | 85,469 | 2026-12-03 17:28:43 | 2026-12-04 10:14:29 | `3A6952D3A20569139A309A912948DBD64561532C14DEAF4806689A9AD4184273` |
| `docs/reports/task_6_3_5/screenshots/13_invalid_workflow_input.png` | PNG | 116,670 | 2026-12-03 17:28:43 | 2026-12-04 10:14:48 | `F65A73F457E5A0E83205A6673442D7B11452F59295F35EE63284B2D33EFA245F` |
| `docs/reports/task_6_3_5/screenshots/20_persisted_document_selected.png` | PNG | 109,732 | 2026-12-03 17:28:43 | 2026-12-04 10:13:03 | `FB9A396D65A37D750BF3A6F626809DA09EF3DC2F23ECA8DD7412A90FE9111333` |
| `docs/reports/task_6_3_5/screenshots/21_persisted_document_success.png` | PNG | 121,481 | 2026-12-03 17:28:43 | 2026-12-04 10:13:04 | `9E7A0EEC1DFEB3B0FA84D20AE7EE2E925931A2445B838A59AE9B9BD563341D31` |
| `docs/reports/task_6_3_5/screenshots/22_persisted_document_run_detail.png` | PNG | 121,420 | 2026-12-03 17:28:43 | 2026-12-04 10:13:04 | `F17EE0F05E80592A75701C05C74470F8B622902EA9D05B44FB7931AB404921D7` |
| `docs/reports/task_6_3_5/screenshots/23_persisted_document_finding.png` | PNG | 117,689 | 2026-12-03 17:28:43 | 2026-12-04 10:13:07 | `275460C8F98D3840C4E7DDC1C665539DFCC1665B7F207B9942FE213EEA35E0B3` |
| `docs/reports/task_6_3_5/screenshots/24_persisted_document_report.png` | PNG | 118,236 | 2026-12-03 17:28:43 | 2026-12-04 10:13:12 | `D92E4FB5AFC436A94B4AB68F1772AB2AC3359BC1979D63536FEC701F24F7B6C7` |
| `docs/reports/task_6_3_5/screenshots/30_document_workspace.png` | PNG | 106,216 | 2026-12-03 17:28:43 | 2026-12-04 10:13:38 | `C15B43EDB96DD6BD96D3C400E614E7B5BEE726E3D1086D3A9D713C8E0E0E7E6E` |
| `docs/reports/task_6_3_5/screenshots/31_workspace_to_finding.png` | PNG | 92,107 | 2026-12-03 17:28:43 | 2026-12-04 10:13:40 | `28520F499E107AEC18CA268C68D5539D52E0774B228AE337F7E25A7942820B96` |
| `docs/reports/task_6_3_5/screenshots/32_workspace_to_report.png` | PNG | 93,118 | 2026-12-03 17:28:43 | 2026-12-04 10:13:42 | `AEE34258492F8C263DC83EE1317DE0E4C76D8450F3C5B3C914A0387F44C76B21` |
| `docs/reports/task_6_3_5/screenshots/33_workspace_to_run.png` | PNG | 129,136 | 2026-12-03 17:28:43 | 2026-12-04 10:13:43 | `DB40FF54FB4784823A96BAF96ABA60147BF1E419902038BEE6E64D2C83A440DB` |
| `docs/reports/task_6_3_5/screenshots/40_read_only_workspace.png` | PNG | 98,540 | 2026-12-03 17:28:43 | 2026-12-04 10:14:00 | `516563CC0B6D3E6D8166801E1E7D09C4835306998C58AB9AE5DD110D143460B5` |
| `docs/reports/task_6_3_5/streamlit_debug.log` | LOG | 4,533 | 2026-12-03 17:28:43 | 2026-12-04 10:14:48 | `35D32512D6C9A0A2BC508E2EA7E27AF260F414F4E18484763416CD5A734CEC0A` |

The preceding audit also created a temporary pytest base at `C:\Users\home\AppData\Local\Temp\task784_acceptance_da10b208f8054b488802b6f625a48aac` and removed it before this reconciliation began. Its contents were not inventoried before removal; individual sizes and hashes are unavailable. No files in that temporary path remain.

## Tracked, staged, and source/test verification

- Branch is still `feature/document-ingestion`.
- HEAD is still `6616788c5d4cd59bc9c989ad10a8fcd5c7157354`.
- Staged paths: **0**.
- Tracked status paths: **42**, unchanged between the R2 status snapshot and this reconciliation.
- No `.py` file under `src`, `tests`, or `ui` had a last-write timestamp during the acceptance audit window. The tracked source/test status also remained unchanged.
- No files were deleted, moved, or renamed during this reconciliation. No previous evidence or user changes were restored or removed.
- Existing browser evidence was modified by the prior audit's pytest execution, as itemized above. This cannot be represented as “no existing user files modified.”

## Final status and unresolved provenance

The four-file count increase is consistent with the four pytest-created PDF exports listed above. The default `git status --short` count is additionally lower because it collapses untracked directories; the start and end values of 1,658 and 1,662, however, were individual-file counts, so directory collapsing alone does not explain their difference.

The exact initial per-file untracked list for the final-acceptance audit was not saved. Although the four PDF files account for the net increase and no missing explicit paths were found in the available snapshots, offsetting concurrent additions/removals cannot be excluded. The 23 screenshots and debug log are strongly attributable to the browser test based on its exact output paths and write operations, but concurrent execution cannot be ruled out. The pre-audit contents of those files and of the removed pytest temp directory are unavailable.

This report is the only file created by this reconciliation task. Its final size and SHA-256 are supplied in the delivery response because a file cannot embed its own final digest without changing that digest.
