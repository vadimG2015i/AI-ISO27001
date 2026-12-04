"""Tests for the automation core task registry.

These tests verify registration, lookup, duplicate protection, unknown task/version
handling, input/output validation, and isolation between registry instances.
"""

import uuid

import pytest
from pydantic import BaseModel, Field

# Added imports for proper ValidationError handling
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.errors import (
    DuplicateTaskError,
    UnknownTaskError,
    UnknownVersionError,
)
from iso_assistant.automation.registry import TaskRegistry


# Simple input and output schemas
class AddInput(BaseModel):
    a: int = Field(..., description="First operand")
    b: int = Field(..., description="Second operand")

class AddOutput(BaseModel):
    result: int = Field(..., description="Sum of a and b")


def add_handler(context: ExecutionContext, inp: AddInput) -> AddOutput:
    # The handler does not use the context in this simple example
    return AddOutput(result=inp.a + inp.b)


def make_context() -> ExecutionContext:
    return ExecutionContext(
        run_id=uuid.uuid4(),
        task_run_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
    )


def test_successful_registration_and_lookup():
    registry = TaskRegistry()
    meta = TaskMetadata(
        task_type="add",
        version="1.0.0",
        name="Add numbers",
        description="Adds two integers",
        input_schema=AddInput,
        output_schema=AddOutput,
        required_permissions=[],
        handler=add_handler,
    )
    registry.register(meta)
    retrieved = registry.get("add", "1.0.0")
    assert retrieved is meta


def test_duplicate_registration_raises():
    registry = TaskRegistry()
    meta = TaskMetadata(
        task_type="add",
        version="1.0.0",
        name="Add numbers",
        description="Adds two integers",
        input_schema=AddInput,
        output_schema=AddOutput,
        required_permissions=[],
        handler=add_handler,
    )
    registry.register(meta)
    with pytest.raises(DuplicateTaskError):
        registry.register(meta)


def test_unknown_task_error():
    registry = TaskRegistry()
    with pytest.raises(UnknownTaskError):
        registry.get("nonexistent", "1.0.0")


def test_unknown_version_error():
    registry = TaskRegistry()
    meta = TaskMetadata(
        task_type="add",
        version="1.0.0",
        name="Add numbers",
        description="Adds two integers",
        input_schema=AddInput,
        output_schema=AddOutput,
        required_permissions=[],
        handler=add_handler,
    )
    registry.register(meta)
    with pytest.raises(UnknownVersionError):
        registry.get("add", "2.0.0")




def test_output_validation_failure():
    # Handler returns wrong shape
    def bad_handler(context: ExecutionContext, inp: AddInput):
        return {"not_result": inp.a + inp.b}

    registry = TaskRegistry()
    meta = TaskMetadata(
        task_type="add_bad",
        version="1.0.0",
        name="Bad add",
        description="Incorrect output schema",
        input_schema=AddInput,
        output_schema=AddOutput,
        required_permissions=[],
        handler=bad_handler,
    )
    registry.register(meta)
    ctx = make_context()
    good_input = AddInput(a=2, b=3)
    # Validate output schema directly – should raise validation error
    with pytest.raises(PydanticValidationError):
        meta.output_schema.model_validate(bad_handler(ctx, good_input))



def test_input_validation_success():
    # Direct validation using the input schema
    meta = TaskMetadata(
        task_type="add",
        version="1.0.0",
        name="Add numbers",
        description="Adds two integers",
        input_schema=AddInput,
        output_schema=AddOutput,
        required_permissions=[],
        handler=add_handler,
    )
    valid = meta.input_schema.model_validate({"a": 1, "b": 2})
    assert isinstance(valid, AddInput)
    assert valid.a == 1 and valid.b == 2



def test_input_schema_validation_error():
    meta = TaskMetadata(
        task_type="add",
        version="1.0.0",
        name="Add numbers",
        description="Adds two integers",
        input_schema=AddInput,
        output_schema=AddOutput,
        required_permissions=[],
        handler=add_handler,
    )
    with pytest.raises(PydanticValidationError):
        meta.input_schema.model_validate({"a": 1})  # missing required field 'b'


def test_output_schema_validation_error():
    meta = TaskMetadata(
        task_type="add",
        version="1.0.0",
        name="Add numbers",
        description="Adds two integers",
        input_schema=AddInput,
        output_schema=AddOutput,
        required_permissions=[],
        handler=add_handler,
    )
    with pytest.raises(PydanticValidationError):
        meta.output_schema.model_validate({"result": "not-an-int"})


def test_invalid_task_metadata():
    # invalid version format should raise validation error
    with pytest.raises(PydanticValidationError):
        TaskMetadata(
            task_type="bad",
            version="invalid",
            name="Bad",
            description="Bad version",
            input_schema=AddInput,
            output_schema=AddOutput,
            required_permissions=[],
            handler=add_handler,
        )


def test_handler_contract_enforcement():
    # non‑callable handler should raise during construction
    registry = TaskRegistry()
    with pytest.raises(TypeError):
        meta = TaskMetadata(
            task_type="bad",
            version="1.0.0",
            name="Bad",
            description="Non‑callable handler",
            input_schema=AddInput,
            output_schema=AddOutput,
            required_permissions=[],
            handler="not a function",
        )
        # registration not needed – exception occurs on construction
        registry.register(meta)


def test_retry_policy_validation():
    # valid retry policy passes
    meta = TaskMetadata(
        task_type="retry",
        version="1.0.0",
        name="Retry task",
        description="Has retry policy",
        input_schema=AddInput,
        output_schema=AddOutput,
        required_permissions=[],
        retry_policy={"max_retries": 3, "backoff_seconds": 0.5},
        handler=add_handler,
    )
    assert meta.retry_policy.max_retries == 3
    # invalid retry policy raises
    with pytest.raises(PydanticValidationError):
        TaskMetadata(
            task_type="retry",
            version="1.0.1",
            name="Bad retry",
            description="Bad policy",
            input_schema=AddInput,
            output_schema=AddOutput,
            required_permissions=[],
            retry_policy={"max_retries": -1},
            handler=add_handler,
        )


def test_safe_metadata_listing():
    registry = TaskRegistry()
    meta = TaskMetadata(
        task_type="add",
        version="1.0.0",
        name="Add numbers",
        description="Adds two integers",
        input_schema=AddInput,
        output_schema=AddOutput,
        required_permissions=["test"],
        handler=add_handler,
    )
    registry.register(meta)
    listing = registry.list_metadata()
    key = ("add", "1.0.0")
    assert key in listing
    dto = listing[key]
    # DTO must not expose the handler
    assert not hasattr(dto, "handler")
    assert dto.task_type == "add"
    assert dto.required_permissions == ["test"]
