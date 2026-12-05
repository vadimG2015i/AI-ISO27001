# Passage Retrieval

**Project:** AI-ISO27001
**Milestone:** 7.1
**Task:** 7.1.2
**Status:** Implemented
**Date:** 2026-11-28

## 1. Scope

Passage retrieval returns traceable excerpts from stored documents. It is
lexical, deterministic, and explainable. It does not claim semantic similarity
and does not depend on a vector database or a successful LLM call.

## 2. Pipeline

```
Document.raw_text
  → detect_sections()        (headings, offsets)
  → segment_passages()       (paragraph-aware, overlapping)
  → DocumentPassage rows     (text, offsets, content_hash, section_key)
  → retrieve()               (RBAC + project filter + lexical scoring)
```

Passages store absolute character offsets into `raw_text`. `content_hash` binds
each passage to its exact text. `section_key` links a passage to its detected
section.

## 3. Segmentation

* Paragraphs are split on blank lines.
* Adjacent paragraphs are buffered to a target of 1000 characters.
* Oversized paragraphs are split at sentence/line boundaries, with a 100-character
  overlap and a 2000-character maximum.
* Page numbers are never invented; they remain `NULL` unless supplied by the
  extractor.

## 4. Retrieval

`DocumentIntelligenceService.retrieve()`:

1. Requires `VIEW_PROJECT` and project membership.
2. Optionally filters by `document_id`, `section_key`, and taxonomy `category`.
3. Tokenizes the query into lowercase alphanumeric terms.
4. Scores passages by term frequency, with a small term-length weight.
5. Adds a title-match bonus when a query term appears in the section title.
6. Sorts by descending score, then passage order.
7. Returns `RetrievedPassage` with document id, passage id, section id, excerpt,
   score, offsets, page number, document category, and matched-term explanation.

An empty or non-matching query returns an empty list. Retrieval never raises
because the LLM is unavailable.

## 5. Security

Retrieval is project-scoped at the repository query and re-checked through
`require_trusted_context()` and `require_project_access()`. A caller cannot
retrieve passages from a project they are not a member of, even if they know a
document id.

## 6. Limits

* Lexical only; no embeddings, no semantic ranking.
* No cross-document synthesis; each result is a single passage.
* No automatic evidence creation; retrieval is a read operation.
* Page-level citation is unavailable until extraction persists page metadata.

## 7. Extension path

A future semantic layer can add an embedding index without changing the
traceability model: passages already have stable keys, offsets, and content
hashes. Any semantic result must still resolve to a stored passage and retain
its source reference.