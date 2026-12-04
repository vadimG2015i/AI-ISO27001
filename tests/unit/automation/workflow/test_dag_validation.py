"""DAG validation and deterministic topological ordering tests."""

import pytest
from pydantic import BaseModel, Field
from pydantic import ValidationError as PydanticValidationError

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.automation.errors import AutomationError
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import (
    IncompatibleWorkflowSchemaError,
    InvalidInputMappingError,
    LiteralInput,
    UnknownTaskTypeError,
    UnknownTaskVersionError,
    UnknownWorkflowNodeError,
    WorkflowCompiler,
    WorkflowCycleError,
    WorkflowDefinition,
    WorkflowEdge,
    WorkflowError,
    WorkflowNode,
    WorkflowValidator,
)
from iso_assistant.automation.workflow.models import (
    ExternalInputDeclaration,
    ExternalInputField,
    ExternalInputReference,
)


class ExtractInput(BaseModel):
    document_id: str = Field(...)


class ExtractOutput(BaseModel):
    document_id: str = Field(...)
    text: str = Field(...)


class AnalyzeInput(BaseModel):
    document_id: str = Field(...)
    text: str = Field(...)


class AnalyzeOutput(BaseModel):
    findings: list[str] = Field(...)
    risk_score: int = Field(...)


class ReportInput(BaseModel):
    findings: list[str] = Field(...)


class ReportOutput(BaseModel):
    report_id: str = Field(...)


class LogInput(BaseModel):
    message: str = Field(...)


class LogOutput(BaseModel):
    ok: bool = Field(...)


def _extract_handler(context: ExecutionContext, inp: ExtractInput) -> ExtractOutput:
    return ExtractOutput(document_id=inp.document_id, text="text")


def _analyze_handler(context: ExecutionContext, inp: AnalyzeInput) -> AnalyzeOutput:
    return AnalyzeOutput(findings=[], risk_score=0)


def _report_handler(context: ExecutionContext, inp: ReportInput) -> ReportOutput:
    return ReportOutput(report_id="r")


def _log_handler(context: ExecutionContext, inp: LogInput) -> LogOutput:
    return LogOutput(ok=True)


def _make_registry() -> TaskRegistry:
    registry = TaskRegistry()
    tasks = [
        ("extract", "1.0.0", ExtractInput, ExtractOutput, _extract_handler),
        ("analyze", "1.0.0", AnalyzeInput, AnalyzeOutput, _analyze_handler),
        ("report", "1.0.0", ReportInput, ReportOutput, _report_handler),
        ("log", "1.0.0", LogInput, LogOutput, _log_handler),
    ]
    for task_type, version, inp, out, handler in tasks:
        meta = TaskMetadata(
            task_type=task_type,
            version=version,
            name=task_type,
            description=f"{task_type} {version}",
            input_schema=inp,
            output_schema=out,
            required_permissions=[],
            handler=handler,
        )
        registry.register(meta)
    return registry


def _extract(node_id: str = "extract") -> WorkflowNode:
    return WorkflowNode(
        node_id=node_id,
        task_type="extract",
        task_version="1.0.0",
        input_mapping={"document_id": LiteralInput(value="doc")},
    )


def _analyze(node_id: str = "analyze") -> WorkflowNode:
    return WorkflowNode(
        node_id=node_id,
        task_type="analyze",
        task_version="1.0.0",
        input_mapping={
            "document_id": LiteralInput(value="doc"),
            "text": LiteralInput(value="text"),
        },
    )


def _report(node_id: str = "report") -> WorkflowNode:
    return WorkflowNode(
        node_id=node_id,
        task_type="report",
        task_version="1.0.0",
        input_mapping={"findings": LiteralInput(value=[])},
    )


def _log(node_id: str = "log") -> WorkflowNode:
    return WorkflowNode(
        node_id=node_id,
        task_type="log",
        task_version="1.0.0",
        input_mapping={"message": LiteralInput(value="msg")},
    )


def _edge(source: str, target: str) -> WorkflowEdge:
    return WorkflowEdge(source_node_id=source, target_node_id=target)


def test_valid_task_type_and_version_lookup():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract()],
        edges=[],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("extract",)


def test_unknown_task_type_rejected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[WorkflowNode(node_id="n", task_type="nope", task_version="1.0.0")],
        edges=[],
    )
    with pytest.raises(UnknownTaskTypeError):
        validator.validate(wf)


def test_unknown_task_version_rejected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[WorkflowNode(node_id="n", task_type="extract", task_version="9.9.9")],
        edges=[],
    )
    with pytest.raises(UnknownTaskVersionError):
        validator.validate(wf)


def test_errors_share_workflow_error_base():
    assert issubclass(UnknownTaskTypeError, WorkflowError)
    assert issubclass(WorkflowCycleError, WorkflowError)
    assert issubclass(WorkflowError, AutomationError)


def test_valid_dependency_edge():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("a"), _analyze("b")],
        edges=[_edge("a", "b")],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("a", "b")


def test_missing_source_node_rejected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_analyze("b")],
        edges=[_edge("missing", "b")],
    )
    with pytest.raises(UnknownWorkflowNodeError):
        validator.validate(wf)


def test_missing_target_node_rejected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("a")],
        edges=[_edge("a", "missing")],
    )
    with pytest.raises(UnknownWorkflowNodeError):
        validator.validate(wf)


def test_simple_linear_workflow():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("extract"), _analyze("analyze"), _report("report")],
        edges=[_edge("extract", "analyze"), _edge("analyze", "report")],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("extract", "analyze", "report")


def test_branching_workflow():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("extract"), _analyze("analyze"), _log("log")],
        edges=[_edge("extract", "analyze"), _edge("extract", "log")],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("extract", "analyze", "log")


def test_independent_nodes_lexicographic_order():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_log("zebra"), _log("alpha"), _log("mongo")],
        edges=[],
    )
    result = validator.validate(wf)
    assert result.execution_order == ("alpha", "mongo", "zebra")


def test_cycle_detected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("a"), _analyze("b")],
        edges=[_edge("a", "b"), _edge("b", "a")],
    )
    with pytest.raises(WorkflowCycleError):
        validator.validate(wf)


def test_longer_cycle_detected():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("a"), _analyze("b"), _report("c")],
        edges=[_edge("a", "b"), _edge("b", "c"), _edge("c", "a")],
    )
    with pytest.raises(WorkflowCycleError):
        validator.validate(wf)


def test_self_edge_rejected_by_validator():
    # Self-edge is rejected at WorkflowEdge / WorkflowDefinition construction.
    with pytest.raises(PydanticValidationError):
        WorkflowDefinition(
            workflow_id="wf",
            name="Workflow",
            version="1.0.0",
            description="d",
            nodes=[_extract("a")],
            edges=[_edge("a", "a")],
        )


def test_duplicate_node_ids_rejected():
    # Duplicate node IDs are rejected at WorkflowDefinition construction.
    with pytest.raises(PydanticValidationError):
        WorkflowDefinition(
            workflow_id="wf",
            name="Workflow",
            version="1.0.0",
            description="d",
            nodes=[
                WorkflowNode(node_id="a", task_type="extract", task_version="1.0.0"),
                WorkflowNode(node_id="a", task_type="analyze", task_version="1.0.0"),
            ],
            edges=[],
        )


def test_duplicate_edges_rejected():
    edge = WorkflowEdge(source_node_id="a", target_node_id="b")
    # Duplicate edges are rejected at WorkflowDefinition construction.
    with pytest.raises(PydanticValidationError):
        WorkflowDefinition(
            workflow_id="wf",
            name="Workflow",
            version="1.0.0",
            description="d",
            nodes=[_extract("a"), _analyze("b")],
            edges=[edge, edge],
        )


def test_empty_graph_is_valid():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[],
        edges=[],
    )
    result = validator.validate(wf)
    assert result.execution_order == ()


def test_deterministic_topological_ordering_regardless_of_input_order():
    registry = _make_registry()
    validator = WorkflowValidator(registry)
    wf_a = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_report("report"), _extract("extract"), _analyze("analyze")],
        edges=[_edge("analyze", "report"), _edge("extract", "analyze")],
    )
    wf_b = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[_extract("extract"), _analyze("analyze"), _report("report")],
        edges=[_edge("extract", "analyze"), _edge("analyze", "report")],
    )
    order_a = validator.validate(wf_a).execution_order
    order_b = validator.validate(wf_b).execution_order
    assert order_a == order_b == ("extract", "analyze", "report")


# --- External input reference validation ---

class DocumentMetadataInput(BaseModel):
    filename: str = Field(...)


class DocumentMetadataOutput(BaseModel):
    filename: str
    content_length: int


class ChunkInput(BaseModel):
    filename: str = Field(...)


def _document_metadata_handler(
    context: ExecutionContext, inp: DocumentMetadataInput
) -> DocumentMetadataOutput:
    return DocumentMetadataOutput(
        filename=inp.filename, content_length=len(inp.filename)
    )


def _chunk_handler(context: ExecutionContext, inp: ChunkInput) -> ChunkInput:
    return inp


def _make_ext_registry() -> TaskRegistry:
    registry = TaskRegistry()
    registry.register(
        TaskMetadata(
            task_type="extract_meta",
            version="1.0.0",
            name="extract_meta",
            description="Extract metadata",
            input_schema=DocumentMetadataInput,
            output_schema=DocumentMetadataOutput,
            required_permissions=[],
            handler=_document_metadata_handler,
        )
    )
    registry.register(
        TaskMetadata(
            task_type="chunk",
            version="1.0.0",
            name="chunk",
            description="Chunk",
            input_schema=ChunkInput,
            output_schema=ChunkInput,
            required_permissions=[],
            handler=_chunk_handler,
        )
    )
    return registry


def _external_inputs_declaration() -> ExternalInputDeclaration:
    return ExternalInputDeclaration(
        fields=(
            ExternalInputField(name="document_metadata", field_type=DocumentMetadataInput),
        )
    )


def test_external_input_reference_valid_with_declaration():
    registry = _make_ext_registry()
    validator = WorkflowValidator(registry)
    decl = _external_inputs_declaration()
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="chunk",
                task_type="chunk",
                task_version="1.0.0",
                input_mapping={
                    "filename": ExternalInputReference(
                        input_key="document_metadata", input_field="filename"
                    )
                },
            )
        ],
        edges=[],
        external_inputs=decl,
    )
    result = validator.validate(wf)
    assert result.execution_order == ("chunk",)


def test_external_input_reference_without_declaration_rejected():
    registry = _make_ext_registry()
    validator = WorkflowValidator(registry)
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="chunk",
                task_type="chunk",
                task_version="1.0.0",
                input_mapping={
                    "filename": ExternalInputReference(
                        input_key="document_metadata", input_field="filename"
                    )
                },
            )
        ],
        edges=[],
    )
    with pytest.raises(InvalidInputMappingError) as exc:
        validator.validate(wf)
    assert "external_inputs declaration" in str(exc)


def test_external_input_reference_unknown_key_rejected():
    registry = _make_ext_registry()
    validator = WorkflowValidator(registry)
    decl = ExternalInputDeclaration(fields=())
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="chunk",
                task_type="chunk",
                task_version="1.0.0",
                input_mapping={
                    "filename": ExternalInputReference(
                        input_key="unknown_key", input_field="filename"
                    )
                },
            )
        ],
        edges=[],
        external_inputs=decl,
    )
    with pytest.raises(InvalidInputMappingError) as exc:
        validator.validate(wf)
    assert "unknown external input key" in str(exc)


def test_external_input_reference_type_mismatch_rejected():
    registry = _make_ext_registry()
    validator = WorkflowValidator(registry)
    decl = ExternalInputDeclaration(
        fields=(
            ExternalInputField(name="document_metadata", field_type=int),
        )
    )
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="chunk",
                task_type="chunk",
                task_version="1.0.0",
                input_mapping={
                    "filename": ExternalInputReference(
                        input_key="document_metadata", input_field="filename"
                    )
                },
            )
        ],
        edges=[],
        external_inputs=decl,
    )
    with pytest.raises(IncompatibleWorkflowSchemaError):
        validator.validate(wf)


def test_workflow_with_external_inputs_compiles():
    registry = _make_ext_registry()
    compiler = WorkflowCompiler(registry)
    decl = _external_inputs_declaration()
    wf = WorkflowDefinition(
        workflow_id="wf",
        name="Workflow",
        version="1.0.0",
        description="d",
        nodes=[
            WorkflowNode(
                node_id="chunk",
                task_type="chunk",
                task_version="1.0.0",
                input_mapping={
                    "filename": ExternalInputReference(
                        input_key="document_metadata", input_field="filename"
                    )
                },
            )
        ],
        edges=[],
        external_inputs=decl,
    )
    plan = compiler.compile(wf)
    assert plan.external_inputs is not None
    assert plan.external_inputs.fields[0].name == "document_metadata"
    assert isinstance(
        plan.nodes[0].input_mapping["filename"], ExternalInputReference
    )
    assert plan.nodes[0].input_mapping["filename"].input_key == "document_metadata"
