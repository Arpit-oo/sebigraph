"""Retrieval arms. Each arm maps a query to a ranked chunk list over the same Index."""

from __future__ import annotations

from collections.abc import Callable

from .index import Hit, Index

POOL = 100  # candidates per first-stage retriever
RERANK_TOP = 50


def _in_force(index: Index, hits: list[Hit]) -> list[Hit]:
    status = index.chunks["supersession_status"].to_numpy()
    return [h for h in hits if status[h.chunk] != "superseded"]


def first_stage(index: Index, query: str) -> list[Hit]:
    """BM25 + dense (RRF), top RERANK_TOP reranked: the strongest vector arm, and the graph arm's first stage."""
    return index.rerank(query, index.search_hybrid(query, POOL), RERANK_TOP)


def build_arms(index: Index) -> dict[str, Callable[[str], list[Hit]]]:
    return {
        "bm25": lambda q: index.search_bm25(q, POOL),
        "dense": lambda q: index.search_dense(q, POOL),
        "hybrid": lambda q: index.search_hybrid(q, POOL),
        "hybrid_rerank": lambda q: first_stage(index, q),
        # Design point, not the strongest baseline: rerank, then drop chunks the dataset's own metadata
        # marks superseded (what a vector store with a status column would do).
        "hybrid_rerank_inforce": lambda q: _in_force(index, first_stage(index, q)),
    }
