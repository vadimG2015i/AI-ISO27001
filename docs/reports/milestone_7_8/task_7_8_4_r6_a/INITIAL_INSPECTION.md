# TASK 7.8.4-R6-A — Initial Repository and Artifact Inspection

## Repository state at S1

- Branch: `feature/document-ingestion`
- HEAD: `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` (expected)
- Staged: 0; modified tracked: 40; untracked: 1,447; status entries with
  `--untracked-files=all`: 1,487.
- The worktree was already dirty. No branch or HEAD change was found.

## Requested R6 paths

| Path | Present | Inspection finding |
|---|---:|---|
| `src/iso_assistant/verification/capabilities.py` | Yes | Exists in the worktree; not present in the R6 manifest or bundle. |
| `tests/unit/verification/test_capabilities.py` | Yes | Exists in the worktree; not present in the R6 manifest or bundle. |
| `docs/reports/milestone_7_8/task_7_8_4_r6/T7_verify_package_r6.py` | Yes | 7,245 bytes; SHA-256 `47560869AE5AE88B1967B53B8B13F73CF3BD63055463CE7028CA3834D7D429A9`. |
| `tests/unit/verification/test_t7_verifier_r6.py` | Yes | 14,418 bytes; SHA-256 `7071F486A0FA24B3E196BBBC1D7BECDC9AAFA6D5043E064256656E2E2F7F61B0`; not listed in the R6 manifest. |
| R6 manifest | Yes | 1,819 bytes; SHA-256 `206FF06A1018EC713376A7A361443D893D40C6940062824CC0B7829A0D65A5FF`. |
| R6 complete bundle | Yes | 69,163 bytes; SHA-256 `47E9054B1F6A32EAA3DE2B711CD90669DD98509AAFE816F4EE5B389C3948A6E1`. |
| R6 `BUNDLE_SHA256.txt` | Yes | 124 bytes; SHA-256 `8F4FF754617552F34ED54D95AE716FC7290085CDF1B4AFCDECF56E4A17409A8A`; its declared bundle digest and size match the actual bundle. |
| R6 `T7_result.txt` | Yes | 41 bytes; SHA-256 `E6FCF14914C28265E3F41F5043E17A93D166F144C0A5A1415B98D354485320D5`; records `embedded=14 external=2 problems=0`, `exit=0`. |
| R6 Git state report | Yes | `TASK_7_8_4_R6_GIT_STATE.md`, 2,110 bytes; SHA-256 `E355AF05FC945055119E1FEDCF919BA71EFEB3C0D92801248F809B9312562FA7`. |

The two capability files and the R6 verifier regression test exist outside the
old R6 audit package; their absence from that package is an inventory/evidence
gap, not evidence that the files are missing from the repository. The R6
manifest contains 14 embedded entries plus the sidecar and previous-result
external entries. The embedded names and per-file hashes/sizes are recorded in
the original R6 manifest.

## R5/R6 package count reconciliation

- R5 manifest: 11 embedded, 2 external. Bundle: 74,684 bytes,
  SHA-256 `E9BED4F5A5CA97DE18B338D4F70B49A459746E666AB9FFF27BCF3FB052F7346C`.
- R6 manifest: 14 embedded, 2 external. Bundle: 69,163 bytes,
  SHA-256 `47E9054B1F6A32EAA3DE2B711CD90669DD98509AAFE816F4EE5B389C3948A6E1`.
- The 11/2 and 14/2 outputs match their respective manifests; the counts must
  not be normalized to each other. R6 has three additional embedded audit
  records, including the R5 recheck, negative-check record, and R6 Ruff record;
  its other gate logs and verifier are R6-specific revisions. Both packages
  declare the sidecar and prior result external.
- The old R6 manifest does not declare a hash/size for its external
  `T7_result.txt`. The R6-A verifier validates the old package result content
  and independently validates all manifest-embedded entries and bundle bytes.

## Initial issues and evidence gaps

1. The R6 audit bundle did not include the capability source, its tests, or
   `test_t7_verifier_r6.py` as manifest entries, preventing a full independent
   source/test review from that bundle alone.
2. The old verifier used substring presence to claim embedded-artifact
   completeness and did not enforce a fixed required inventory by default.
   The R6-A verifier instead parses bounded sections and checks exact decoded
   bytes, inventory, sizes, hashes, prior-result status, and sidecar values.
3. R6's `T7_result.txt` agrees with its manifest count. The independent R6-A
   verifier also reports R5's manifest-consistent `11/2` and R6's `14/2`.
4. The earlier S3 snapshot preceded final package assembly. The updated S3
   evidence in `FINAL_GIT_STATE.md` was regenerated after all R6-A artifact
   paths existed.

The source/test hash entries in the final R6-A manifest attest the complete
post-remediation copies. A separate pre-edit checksum for the two untracked
capability files was not retained; no pre-edit checksum is inferred here.

R6-A additionally carries byte-for-byte copies of the original R5/R6 manifests,
complete bundles, sidecars, and T7 results. These copies are embedded and
independently hashed by the R6-A manifest; the original R5/R6 directories were
left unchanged.
