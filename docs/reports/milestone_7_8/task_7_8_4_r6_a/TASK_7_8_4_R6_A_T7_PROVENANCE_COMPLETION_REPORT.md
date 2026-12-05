# TASK 7.8.4-R6-A — T7 Provenance Completion Report

## Status

**VERIFIED WITH LIMITATIONS.** The current `T7_result.txt` matches its R6-A
manifest hash and size. The current sidecar correctly records the actual final
bundle hash and byte size. A T7 verification of the final assembled package
also returned success in the session execution history, but that final output
was not written to `T7_result.txt`. The result file's last-write time precedes
the final manifest, bundle, and sidecar writes. Therefore, `T7_result.txt` does
not prove that it is the result of the final package verification.

No original file was regenerated or modified for this provenance check. This
report is supplemental and intentionally is not added to the existing R6-A
manifest or bundle.

## Artifact reconciliation

| Original file | Relative path | Bytes | SHA-256 | Match with manifest? | Confirmed role |
|---|---|---:|---|---|---|
| `T7_result.txt` | `docs/reports/milestone_7_8/task_7_8_4_r6_a/T7_result.txt` | 260 | `75EF3F195BAB55AC9BC55BEBE74DDE73EB978F544EE4477061A44FDA6FB55EA1` | **YES** — manifest records this hash and `260` bytes | Previous successful normal R6-A verifier output; not the final post-assembly output. |
| `BUNDLE_SHA256.txt` | `docs/reports/milestone_7_8/task_7_8_4_r6_a/BUNDLE_SHA256.txt` | 127 | `7934563256BCCCEF92CFFCEC2D9B1904FA852893A78EEAAF5EB61612016A4140` | **NO** — manifest intentionally records `-  -  EXTERNAL` for this sidecar | Records the final bundle's digest and size; verified against the actual bundle. |

Sidecar comparison: bundle size is `729889` bytes and its actual SHA-256 is
`78952271584859B59313B0D5B7475178F0346C91CB62D41C7444632CDD31653B`. Both
values match the sidecar. The sidecar itself is not hash/size-listed in the
manifest because doing so would create a recursive dependency.

## T7 execution provenance

The original `T7_result.txt` contains:

```text
Command: python docs\reports\milestone_7_8\task_7_8_4_r6_a\T7_verify_package_r6_a.py docs\reports\milestone_7_8\task_7_8_4_r6_a --manifest TASK_7_8_4_R6_A_MANIFEST.txt --bundle TASK_7_8_4_R6_A_COMPLETE_BUNDLE.md
embedded=29 external=2 problems=0
exit=0
exit=0
```

The original `BUNDLE_SHA256.txt` contains:

```text
bundle=TASK_7_8_4_R6_A_COMPLETE_BUNDLE.md
sha256=78952271584859B59313B0D5B7475178F0346C91CB62D41C7444632CDD31653B
bytes=729889
```

Observed filesystem timestamps (UTC):

| File | Created | Last written |
|---|---|---|
| `T7_result.txt` | `2026-12-02T10:32:26.2089549Z` | `2026-12-02T10:48:03.2260057Z` |
| R6-A manifest | `2026-12-02T10:32:25.8858502Z` | `2026-12-02T10:48:03.2356683Z` |
| R6-A bundle | `2026-12-02T10:32:25.9842222Z` | `2026-12-02T10:48:03.3736223Z` |
| `BUNDLE_SHA256.txt` | `2026-12-02T10:32:26.0836203Z` | `2026-12-02T10:48:03.3756215Z` |

The recorded generation sequence was:

1. A bootstrap verification was run to create an initial prior result.
2. A normal verifier run returned `embedded=29 external=2 problems=0`; its
   stdout and exit status were written to `T7_result.txt`.
3. The manifest was then rewritten to hash that result, and the final bundle
   and sidecar were rewritten. The timestamps above corroborate that the
   recorded result was written before those final artifact writes.
4. The verifier was run again after those final writes. The session execution
   output was `embedded=29 external=2 problems=0`, `exit=0`. That output was
   not persisted in `T7_result.txt`.
5. A later read-only PowerShell verification invoked the final R6-A verifier
   with `--require-result`, checked the final manifest entries and sidecar
   against disk, and returned exit code `0`.

The final verifier executions are evidenced by the session's tool output, not
by the contents of `T7_result.txt`. The result file records no manifest or
bundle digest. The exact intermediate manifest and bundle digests used by the
stored result cannot be reconstructed from the preserved files and are
**NOT VERIFIED**.

## Commands and exit codes

| Command/check | Result |
|---|---|
| `Get-FileHash -LiteralPath $result.FullName -Algorithm SHA256` and size comparison against the manifest row | Exit `0`; hash and size match. |
| `Get-FileHash -LiteralPath $sidecar.FullName -Algorithm SHA256`; compare sidecar SHA-256/bytes fields with actual bundle | Exit `0`; both bundle fields match. |
| `python docs\reports\milestone_7_8\task_7_8_4_r6_a\T7_verify_package_r6_a.py docs\reports\milestone_7_8\task_7_8_4_r6_a --manifest TASK_7_8_4_R6_A_MANIFEST.txt --bundle TASK_7_8_4_R6_A_COMPLETE_BUNDLE.md --require-result` | Exit `0`; `embedded=29 external=2 problems=0`. This is a later verification, not the contents of the stored result. |

No pytest, Ruff, or other test suite was run for this supplemental task.

## Attached originals

The following links point to the original files that were inspected; their full
contents are included above. They were not copied over or reconstructed:

- [Original `T7_result.txt`](./T7_result.txt)
- [Original `BUNDLE_SHA256.txt`](./BUNDLE_SHA256.txt)

The report is a new supplemental artifact. Per instruction, the existing
source, tests, R5/R6/R6-A manifests, bundles, sidecars, and historical results
were not modified.
