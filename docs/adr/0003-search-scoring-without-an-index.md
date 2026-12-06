# ADR-0003: Search by scoring every item in memory (no search engine)

**Status:** accepted   **Date:** 2026-09-30

## Context
Queries are short and messy ("steve maddn wach", "where is my passport"). A household has tens to thousands of items.

## Options
| Option | Pros | Cons |
|---|---|---|
| **In-memory weighted field scoring with rapidfuzz** | Typo-tolerant, explainable (`matched` fields), no infrastructure, ~ms at household scale | Linear in items |
| SQLite FTS5 (bm25, trigram) | Indexed, standard | Weaker typo handling, less control over field weights and explanations |
| Embeddings (sentence-transformers) | Semantic ("shiny thing I wear") | Model download, less predictable ranking, needs an evaluation set |

## Decision
Match each query token once against the whole vocabulary (exact 1.0, stem 1.0, prefix 0.9, fuzzy ≥ 80 → 0.85 × ratio), then take each item's best weighted field per token. Coverage ≥ 50% and score ≥ 0.25. Ties go to more recently seen.

## Consequences
- Weights live in `search.py` `WEIGHTS`. Change them with a test that fixes the expected ranking.
- The SC-004-09 budget (2k items < 150 ms) guards performance.

## Revisit when
Items exceed ~10k, or semantic queries matter. Then add embeddings as a second ranker fused with Reciprocal Rank Fusion, and build an evaluation set first.
