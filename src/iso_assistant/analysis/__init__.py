"""Semantic analysis engine for ISO 27001 document content.

This package contains the ISO-specific semantic analysis layer. It is
independent of Streamlit/UI and of the generic Automation Core. It consumes
prepared document chunks, drives a provider-independent LLM client, and returns
strictly validated, source-traceable analysis results.

The package does not contain a second LLM provider registry, a second RBAC
system, or any ISO business logic inside the generic Automation Core.
"""

from __future__ import annotations

from iso_assistant.analysis.contracts import (
    AnalysisStatus,
    FindingCategory,
    SemanticAnalysisInput,
    SemanticAnalysisResult,
    SemanticFinding,
    SourceChunkReference,
)
from iso_assistant.analysis.engine import SemanticAnalysisEngine
from iso_assistant.analysis.errors import (
    SemanticAnalysisConfigurationError,
    SemanticAnalysisError,
    SemanticAnalysisProviderError,
    SemanticAnalysisResponseError,
)
from iso_assistant.analysis.profile import (
    DEFAULT_ISO27001_PROFILE,
    AnalysisProfile,
    load_iso27001_profile,
)

__all__ = [
    "DEFAULT_ISO27001_PROFILE",
    "AnalysisProfile",
    "AnalysisStatus",
    "FindingCategory",
    "SemanticAnalysisConfigurationError",
    "SemanticAnalysisEngine",
    "SemanticAnalysisError",
    "SemanticAnalysisInput",
    "SemanticAnalysisProviderError",
    "SemanticAnalysisResponseError",
    "SemanticAnalysisResult",
    "SemanticFinding",
    "SourceChunkReference",
    "load_iso27001_profile",
]