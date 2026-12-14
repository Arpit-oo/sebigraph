"""One evidence path for every arm, used by the benchmark, the CLI and the web app.

An arm name maps to the numbered evidence the model reads: up to TOP_CHUNKS chunks, and for
graph arms up to MAX_PROOF_LINES proof lines placed first. Retrieved evidence can be cached per
(arm, query) in benchmark/retrieval_cache, so `make eval` replays the exact prompts offline.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass

from .answer import Evidence
from .config import BENCH, write_atomic
from .retrieval.arms import build_arms, first_stage
from .retrieval.index import Hit, Index

TOP_CHUNKS = 12
MAX_PROOF_LINES = 8
# Evidence each arm retrieved per question, with its measured latency. Committed with
# benchmark/llm_cache so `make eval` replays the exact prompts (CPU float noise cannot change a
# cache key). Delete an arm's folder after changing that arm.
RETRIEVAL_CACHE = BENCH / "retrieval_cache"


@dataclass(frozen=True)
class GraphArmSpec:
    namespace: str = "sebi_text"  # HydraDB namespace the graph lives in
    mode: str = "interleave"  # successor chunks before ("interleave") or after the retired circular
    lines: bool = True  # proof lines in the evidence
    depth: int = 4  # supersession hops followed
    annotate: bool = False  # vector order unchanged; graph status written into each chunk header instead


GRAPH_ARMS = {
    "graph_supersession": GraphArmSpec(),
    "graph_supersession_after": GraphArmSpec(mode="after"),  # dev-only ablation
    "graph_supersession_nolines": GraphArmSpec(lines=False),  # ablation: re-ranking without the lines
    # Same algorithm over other edge sources (added after the v1 test run; see benchmark/README.md):
    "graph_metadata": GraphArmSpec(namespace="sebi_meta"),  # dataset's curated superseded_by_id (upper bound)
    # Registered after round-3 review, not yet run on test (docs/decisions.md):
    "graph_depth1": GraphArmSpec(depth=1),  # does multi-hop traversal add anything over direct edges?
    "hybrid_rerank_status": GraphArmSpec(annotate=True, depth=1, lines=False),  # status lookup, no graph retrieval
}
# Vector arms that read more chunks than TOP_CHUNKS (equal-evidence check against the graph's extra lines).
EXTRA_CHUNKS = {"hybrid_rerank_more": ("hybrid_rerank", 2)}


def evidence_from_hits(index: Index, hits: list[Hit], top: int = TOP_CHUNKS) -> list[Evidence]:
    ch = index.chunks
    return [
        Evidence(n=i + 1, circular=ch.at[h.chunk, "circular_number"], text=ch.at[h.chunk, "text"],
                 header=f"{ch.at[h.chunk, 'context_header']} | issued {ch.at[h.chunk, 'issue_date']}")
        for i, h in enumerate(hits[:top])
    ]


def evidence_from_lines(lines: list[str], start: int = 1) -> list[Evidence]:
    """Graph proof lines as citable evidence; the cited circular is the first one named."""
    return [Evidence(n=start + j, circular=line.split(" supersedes ")[0].split(" relies on ")[0], text=line,
                     header="GRAPH") for j, line in enumerate(lines)]


def cache_path(name: str, query: str):
    return RETRIEVAL_CACHE / name / f"{hashlib.sha256(f'{name}\n{query}'.encode()).hexdigest()}.json"


class Retriever:
    """Vector arms plus graph arms; each graph arm connects to HydraDB on first use."""

    def __init__(self, index: Index | None = None) -> None:
        self.index = index or Index()
        self.arms = build_arms(self.index)
        self._graphs: dict[str, object] = {}

    def graph(self, namespace: str = "sebi_text"):
        if namespace not in self._graphs:
            from .graph.arm import GraphArm, open_sync_graph

            self._graphs[namespace] = GraphArm(self.index, graph=open_sync_graph(namespace))
        return self._graphs[namespace]

    def evidence(self, name: str, query: str, base: list[Hit] | None = None) -> list[Evidence]:
        """`base` is an already-computed `first_stage(index, query)` to share between arms."""
        spec = GRAPH_ARMS.get(name)
        if spec is None:
            arm, extra = EXTRA_CHUNKS.get(name, (name, 0))
            hits = base if (base is not None and arm == "hybrid_rerank") else self.arms[arm](query)
            return evidence_from_hits(self.index, hits, TOP_CHUNKS + extra)
        if spec.annotate:
            return self._annotated(spec, query, base)
        res = self.graph(spec.namespace)(query, mode=spec.mode, base=base, depth=spec.depth)
        lines = evidence_from_lines(res.lines[:MAX_PROOF_LINES]) if spec.lines else []
        chunks = evidence_from_hits(self.index, res.hits)
        for e in chunks:
            e.n += len(lines)
        return lines + chunks

    def _annotated(self, spec: GraphArmSpec, query: str, base: list[Hit] | None) -> list[Evidence]:
        """The strongest vector arm's chunks in its own order, each header carrying the circular's status from the
        graph (direct successor, repealed regulation). Same status facts as the graph arm, no re-ranking, no
        successor chunks, no proof lines: the baseline a key-value status table would give."""
        hits = base if base is not None else self.arms["hybrid_rerank"](query)
        chunks = evidence_from_hits(self.index, hits)
        g = self.graph(spec.namespace)
        status: dict[str, str] = {}
        for c in dict.fromkeys(e.circular for e in chunks):
            succ, _ = g.current_successors(c, spec.depth)
            notes = [f"superseded by {', '.join(succ[:3])}"] if succ else []
            notes += [line.split(" relies on ", 1)[1] for line in g.regulation_lines(c)]
            status[c] = "; ".join(notes)
        for e in chunks:
            if status[e.circular]:
                e.header += f" | status: {status[e.circular]}"
        return chunks

    def retrieve(self, name: str, query: str) -> tuple[list[Evidence], float]:
        """Evidence plus the measured retrieval time (the original time when served from cache)."""
        use_cache = os.environ.get("SEBIGRAPH_RETRIEVAL_CACHE") == "1"
        path = cache_path(name, query)
        if use_cache and path.exists():
            d = json.loads(path.read_text(encoding="utf-8"))
            return [Evidence(**e) for e in d["evidence"]], d["retrieval_s"]
        t0 = time.perf_counter()
        ev = self.evidence(name, query)
        secs = time.perf_counter() - t0
        if use_cache:
            write_atomic(path, json.dumps({"evidence": [e.__dict__ for e in ev], "retrieval_s": secs}))
        return ev, secs


__all__ = ["GRAPH_ARMS", "MAX_PROOF_LINES", "TOP_CHUNKS", "Retriever", "cache_path", "evidence_from_hits",
           "evidence_from_lines", "first_stage"]
