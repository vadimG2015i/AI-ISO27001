# TASK 7.8.4-R4 - Command Log

Working directory for all commands: `C:\projects\backup\1511\AI-ISO27001`.
PowerShell 5.1, Python 3.14.0, pytest 9.2.0.

| # | Command | Exit code | Log |
|---|---------|----------:|-----|
| F1 | `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | `F1_targeted.log` |
| F2a | `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | `F2_unit.log` |
| F2b | `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | `F2_integration.log` |
| F2c | `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | `F2_full.log` |
| F3a | `git diff --check` | 0 | `F3_diffcheck.log` |
| F3b | `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | `F3_ruff.log` |
| E2 | `python C:\Users\home\AppData\Local\Temp\kilo\r4_evaluate.py` | 0 | `E2_evaluator.json` |

## Notes on PowerShell behaviour

- `git diff --check` emits CRLF/LF conversion warnings on stderr. PowerShell renders these as `NativeCommandError`; the real process exit code is 0.
- `python -m ruff` exits 1 with `No module named ruff`; this is a genuine failure, not a PowerShell artefact.
- Logs written with `Tee-Object` are UTF-16LE; they were decoded accordingly when parsed.

## Exit-code semantics

- 0: command completed successfully.
- 1: command ran but reported failures (tests or missing module).
- 2: pytest collection interrupted before running tests.