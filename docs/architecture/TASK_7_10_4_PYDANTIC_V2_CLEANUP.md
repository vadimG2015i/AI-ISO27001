# TASK 7.10.4 — Pydantic v2 Cleanup

## Objective

Replace the identified deprecated Pydantic v2 `BaseModel.copy(update=...)` call in `tests/integration/automation/test_iso_workflow.py` with `model_copy(update=...)`.

## Scope control

Search for `.copy(update=...)`, distinguish Pydantic models from ordinary Python dictionaries/collections, and modify only the confirmed Pydantic model call. Do not mechanically replace unrelated `.copy()` operations.

## Required behavior

- The copied value remains a `WorkflowDefinition`.
- The updated field has the requested value.
- The original immutable definition remains unchanged.
- Existing workflow behavior and validation expectations remain intact.

No Pydantic upgrade, dependency change, model schema change or broad formatting is included.
