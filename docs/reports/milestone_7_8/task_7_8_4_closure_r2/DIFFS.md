# Closure R2 Diffs

## Verification result

Before: `TestCounts` accepted booleans/floats and `GateResult` accepted contradictory VERIFIED counts.

After: `src/iso_assistant/verification/result.py:44` rejects non-integer/bool counts; `result.py:120` rejects failed, error, skipped, and deselected counts for VERIFIED; VERIFIED WITH LIMITATIONS rejects failed/errors; test gates require `TestCounts`; counts must match `RegressionSummary`.

## Regression deselected

Before: `expected_collected = passed + failed + in_test + setup`; `parse_summary_line` ignored `deselected`.

After: `src/iso_assistant/verification/regression.py:155` includes `counts.deselected`; `regression.py:251` recognizes `deselected`; `reconcile()` includes deselected in `accounted` and `expected_difference`.

## Capability declaration parser

Before: unknown declaration formats used substring fallback; broad `except Exception`.

After: `src/iso_assistant/verification/capabilities.py:175` catches `InvalidRequirement`; `capabilities.py:411` returns unverifiable for unsupported formats.

## Python 3.11

Before: PEP 695 generics in `provider_base.py`; Ruff target `py312`; two Ruff configs.

After: `src/iso_assistant/ai/provider_base.py:15` uses `Generic[T]`/`TypeVar`; `.ruff.toml` is canonical with `target-version = "py311"`, `line-length = 100`, and `F821` ignore; `pyproject.toml` has no second Ruff config.

## UI exception handling

Before: broad `except Exception` in asset inventory and control monitoring.

After: concrete asset/domain/SQLAlchemy exceptions; `UnauthorizedActionError` handled separately; rollback/close preserved; link-risk load failure now shows an error instead of an empty success.

## Concurrency test

Before: worker closure captured loop variables and caught broad `Exception`.

After: `tests/integration/services/test_project_integrity.py` binds loop values as worker defaults and catches `SQLAlchemyError`; barrier remains.

## Test exception assertions

Before: `pytest.raises(Exception)` in task registry, compliance evidence, and risk governance tests.

After: exact `PydanticValidationError`, `PassageEvidenceValidationError`, and `DomainValidationError`.

## Ruff mechanical fixes

`ruff check src tests ui isolation_test.py --fix` and `--unsafe-fixes` were applied for import ordering, unused imports/noqa, modern typing, `max()` over `sorted()[-1]`, parenthesized implicit concatenation, unused unpacked variables, `dict()` literals, `int(round(...))`, `subprocess.run(check=False)`, and related safe mechanical findings. No historical `docs/reports` file was edited.