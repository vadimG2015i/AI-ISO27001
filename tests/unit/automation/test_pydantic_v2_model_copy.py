from __future__ import annotations

from iso_assistant.automation.workflow.models import WorkflowDefinition


def test_workflow_definition_model_copy_preserves_type_and_original():
    original = WorkflowDefinition(
        workflow_id="copy-contract",
        name="Original workflow",
        version="1.0.0",
        description="Original description",
    )

    updated = original.model_copy(update={"description": "Updated description"})

    assert isinstance(updated, WorkflowDefinition)
    assert updated.description == "Updated description"
    assert original.description == "Original description"
    assert updated.nodes == original.nodes
