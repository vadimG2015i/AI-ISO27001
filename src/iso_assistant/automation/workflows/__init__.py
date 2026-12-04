"""Real, user-facing ISO 27001 workflow definitions.

This package is the single source of truth for executable workflow definitions
that the application registers in its composition root. It contains no task
handler implementations and no business logic: it only declares DAGs over the
already-registered Automation Core tasks.
"""

from iso_assistant.automation.workflows.iso27001 import (
    ISO_DOCUMENT_PROCESSING_WORKFLOW,
    default_workflow_catalogue,
)

__all__ = ["ISO_DOCUMENT_PROCESSING_WORKFLOW", "default_workflow_catalogue"]