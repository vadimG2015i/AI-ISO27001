"""Task registry implementation.

Provides an in‑memory registry for :class:`~iso_assistant.automation.contracts.TaskMetadata`.
"""

from __future__ import annotations

from ..contracts import TaskMetadata
from ..errors import DuplicateTaskError, UnknownTaskError, UnknownVersionError


class TaskRegistry:
    """In‑memory registry of task metadata.

    Instances are independent – each maintains its own private dictionary.
    """

    def __init__(self) -> None:
        # key: (task_type, version)
        self._registry: dict[tuple[str, str], TaskMetadata] = {}

    # ---------------------------------------------------------------------
    # Registration
    # ---------------------------------------------------------------------
    def register(self, meta: TaskMetadata) -> None:
        """Register a new task.

        Raises ``DuplicateTaskError`` if a task with the same ``task_type`` and
        ``version`` is already present.
        """
        key = (meta.task_type, meta.version)
        if key in self._registry:
            raise DuplicateTaskError(
                f"Task '{meta.task_type}' version '{meta.version}' is already registered."
            )
        # Validation performed by TaskMetadata validators.
        self._registry[key] = meta

    # ---------------------------------------------------------------------
    # Lookup
    # ---------------------------------------------------------------------
    def get(self, task_type: str, version: str) -> TaskMetadata:
        """Retrieve metadata for a given ``task_type`` and ``version``.

        Raises ``UnknownTaskError`` if the type is missing, ``UnknownVersionError``
        if the type exists but the version does not.
        """
        versions = [v for (t, v) in self._registry if t == task_type]
        if not versions:
            raise UnknownTaskError(f"Task type '{task_type}' is not registered.")
        if version not in versions:
            raise UnknownVersionError(
                f"Version '{version}' for task type '{task_type}' is not registered."
            )
        return self._registry[(task_type, version)]

    def unregister(self, task_type: str) -> None:
        """Remove all metadata entries for the given task_type.

        Raises:
            UnknownTaskError: if the task_type is not present in the registry.
        """
        # Find keys to remove.
        keys_to_remove = [k for k in self._registry if k[0] == task_type]
        if not keys_to_remove:
            raise UnknownTaskError(f"Task type '{task_type}' is not registered.")
        for k in keys_to_remove:
            del self._registry[k]

    def list_tasks(self) -> dict[tuple[str, str], TaskMetadataDTO]:
        """Return a shallow copy of the registry mapping.

        The public view must not expose the handler callable, therefore we
        return a dictionary of :class:`TaskMetadataDTO` objects – the same safe
        representation used by :meth:`list_metadata`.
        """
        # Re‑use the safe DTO conversion logic to avoid duplicating code.
        from ..contracts import TaskMetadataDTO
        result: dict[tuple[str, str], TaskMetadataDTO] = {}
        for key, meta in self._registry.items():
            result[key] = TaskMetadataDTO(
                task_type=meta.task_type,
                version=meta.version,
                name=meta.name,
                description=meta.description,
                required_permissions=meta.required_permissions,
                retry_policy=meta.retry_policy,
            )
        return result

    def list_metadata(self) -> dict[tuple[str, str], TaskMetadataDTO]:
        """Return a safe, handler‑free view of the registry.

        Each entry is a :class:`TaskMetadataDTO` which contains only serialisable
        descriptive fields.
        """
        from ..contracts import TaskMetadataDTO

        result: dict[tuple[str, str], TaskMetadataDTO] = {}
        for key, meta in self._registry.items():
            result[key] = TaskMetadataDTO(
                task_type=meta.task_type,
                version=meta.version,
                name=meta.name,
                description=meta.description,
                required_permissions=meta.required_permissions,
                retry_policy=meta.retry_policy,
            )
        return result
