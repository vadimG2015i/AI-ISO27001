# TASK 7.8.2-R1 — Git Preservation

## Before

| Item | Value |
|------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| `git status --short` lines | 229 |
| Tracked modified | 31 |
| Untracked files | 1200 |
| Diffstat | 40 files, +7333/−3803 |

Artifacts: `baseline_git_status_short.txt`, `baseline_git_diffstat.txt`,
`baseline_git_name_status.txt`, `baseline_untracked.txt`.

## After

| Item | Value |
|------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| `git status --short` lines | 229 |
| Tracked modified | 31 |
| Untracked files | 1206 |
| Diffstat | 40 files, +7314/−3812 |

Artifacts: `final_git_status_short.txt`, `final_git_diffstat.txt`,
`final_git_name_status.txt`, `final_untracked.txt`.

## Per-file R1 delta

| File | In baseline | Changed in R1 | Other sections touched |
|------|-------------|---------------|------------------------|
| `ui/context.py` | yes (untracked) | yes | no |
| `ui/navigation.py` | yes (untracked) | yes | no |
| `ui/auth.py` | yes (untracked, 7.8.2) | yes | no |
| `tests/unit/ui/test_context.py` | yes | yes | no |
| `tests/unit/ui/test_navigation_targets.py` | yes | yes | no |
| `tests/unit/ui/test_runtime.py` | yes | yes | no |

The +6 untracked files are the R1 evidence artifacts. No tracked file outside the
table was modified by R1.

## Preservation statement

`GIT PRESERVATION: UNVERIFIED — baseline evidence insufficient`

Pre-R1 provenance cannot be proven: there is no pre-change commit and the 7.8.x
files are untracked. The R1 delta itself is isolated to the six files above and
is fully documented. No commit, push, branch switch, reset, clean, checkout or
stash was performed.