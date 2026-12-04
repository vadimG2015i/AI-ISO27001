"""Tests for the canonical gate catalog (TASK 7.8.4)."""

from __future__ import annotations

import dataclasses

import pytest

from iso_assistant.verification.catalog import (
    DEFAULT_CATALOG,
    CapabilityKind,
    CapabilityRequirement,
    GateCatalog,
    GateDefinition,
    build_default_catalog,
)
from iso_assistant.verification.commands import CommandSpec


def test_all_nine_gate_ids_present() -> None:
    assert DEFAULT_CATALOG.ids() == tuple(f"G{index}" for index in range(1, 10))


def test_ids_are_unique_and_deterministic() -> None:
    ids = DEFAULT_CATALOG.ids()
    assert len(ids) == len(set(ids))
    assert build_default_catalog().ids() == ids


def test_definitions_are_not_mutated_by_consumers() -> None:
    gate = DEFAULT_CATALOG.get("G1")
    with pytest.raises(dataclasses.FrozenInstanceError):
        gate.name = "changed"  # type: ignore[misc]


def test_get_unknown_gate_raises() -> None:
    with pytest.raises(KeyError):
        DEFAULT_CATALOG.get("G10")


def _definition(**overrides: object) -> GateDefinition:
    base = {
        "gate_id": "G1",
        "name": "Unit tests",
        "purpose": "Verify units",
        "procedure": "pytest tests/unit",
        "command": CommandSpec(("python", "-m", "pytest", "tests/unit")),
        "acceptance_criteria": ("All pass",),
    }
    base.update(overrides)
    return GateDefinition(**base)  # type: ignore[arg-type]


def test_invalid_gate_id_rejected() -> None:
    with pytest.raises(ValueError):
        _definition(gate_id="G0")


def test_empty_acceptance_criteria_rejected() -> None:
    with pytest.raises(ValueError):
        _definition(acceptance_criteria=())


def test_duplicate_capability_rejected() -> None:
    requirement = CapabilityRequirement(CapabilityKind.EXECUTABLE, "git")
    with pytest.raises(ValueError):
        _definition(required_capabilities=(requirement, requirement))


def test_catalog_rejects_duplicate_ids() -> None:
    gate = _definition()
    with pytest.raises(ValueError):
        GateCatalog(gates=(gate, gate))


def test_catalog_rejects_wrong_id_set() -> None:
    gates = tuple(_definition(gate_id=f"G{index}") for index in range(1, 9))
    with pytest.raises(ValueError):
        GateCatalog(gates=gates)


def test_catalog_rejects_out_of_order_ids() -> None:
    gates = tuple(_definition(gate_id=f"G{index}") for index in range(9, 0, -1))
    with pytest.raises(ValueError):
        GateCatalog(gates=gates)


def test_g8_playwright_is_required() -> None:
    g8 = DEFAULT_CATALOG.get("G8")
    playwright = [c for c in g8.required_capabilities if c.name == "playwright"]
    assert len(playwright) == 1
    assert playwright[0].required is True
    assert playwright[0].rationale


def test_pytest_is_declared_for_every_pytest_gate() -> None:
    for gate_id in ("G1", "G2", "G3", "G4", "G7", "G8", "G9"):
        gate = DEFAULT_CATALOG.get(gate_id)
        assert any(
            c.name == "pytest" and c.required for c in gate.required_capabilities
        ), gate_id


def test_every_required_capability_has_a_rationale() -> None:
    for gate in DEFAULT_CATALOG:
        for capability in gate.required_capabilities:
            if capability.required:
                assert capability.rationale, (gate.gate_id, capability.name)