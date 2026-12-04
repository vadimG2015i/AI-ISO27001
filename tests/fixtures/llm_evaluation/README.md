# LLM Evaluation Dataset

This directory contains synthetic ISO 27001-like documents with reference (golden)
findings for deterministic offline evaluation of the document analysis pipeline.

## Structure

Each `.json` file contains:

- `dataset_id` — unique identifier for the dataset entry
- `dataset_version` — semantic version of the dataset entry
- `filename` — source document filename
- `source_text` — full document text
- `expected_findings` — list of reference findings with document-level offsets

## Files

| File | Description | Findings |
|------|-------------|----------|
| `iso_policy_sample.json` | Information Security Policy | 4 |
| `iso_access_control_sample.json` | Access Control Policy | 6 |
| `iso_incident_management_sample.json` | Incident Management Procedure | 5 |

Total: 15 findings across all 7 `FindingType` values.

## Offset Convention

All `start_offset` and `end_offset` values are **document-level** character offsets
into `source_text`. The offset range is `[start_offset, end_offset)` and
`source_text[start_offset:end_offset]` must equal `source_quote`.

## Usage

These datasets are used by `tests/unit/llm/test_evaluation_dataset.py` and
`tests/integration/llm/test_llm_evaluation_regression.py` with `FakeLLMClient`
to run deterministic regression tests without any real OpenAI API calls.
