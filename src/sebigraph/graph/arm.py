"""Graph-augmented retrieval: same first stage as the strongest vector baseline, then the
graph resolves supersession.

For each retrieved circular, ask the graph (SelfGraph `neighbors`, incoming SUPERSEDES,
up to 4 hops) whether a newer circular retired it. If so, chunks of its current successors
go in right before it (it stays: history questions need it), and dated proof lines saying
which circular replaced which are returned for the answer prompt.
"""

from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import numpy as np
from selfgraph import KuzuStore, SyncSelfGraph

from ..config import DATA
from ..retrieval.arms import first_stage
from ..retrieval.index import Hit, Index
from .build import circular_id

MAX_SEEDS, CHUNKS_PER_SUCCESSOR = 10, 2
NEIGHBOR_LIMIT = 200


def open_sync_graph(namespace: str = "sebi_text") -> SyncSelfGraph:
    """HydraDB by default (the hackathon store); SEBIGRAPH_GRAPH_STORE=kuzu for the embedded fallback."""
    if os.environ.get("SEBIGRAPH_GRAPH_STORE", "hydradb") == "kuzu":
        return SyncSelfGraph(store=KuzuStore(str(DATA / "graph.kuzu")), namespace=namespace)
    from .build import hydradb_store

    return SyncSelfGraph(store=hydradb_store(), namespace=namespace)


@dataclass
class GraphResult:
    hits: list[Hit]
    lines: list[str] = field(default_factory=list)  # "A supersedes B (issued 2024-01-02)"


class GraphArm:
    def __init__(self, index: Index, graph: SyncSelfGraph | None = None) -> None:
        self.index = index
        self.graph = graph or open_sync_graph()
        self.by_circular: dict[str, np.ndarray] = {
            c: np.flatnonzero(index.circular == c) for c in np.unique(index.circular)
        }
        self.name_of: dict[str, str] = {circular_id(c): c for c in self.by_circular}
        ch = index.chunks
        self.issued: dict[str, str] = dict(zip(ch["circular_number"], ch["issue_date"].fillna("").astype(str)))

    def current_successors(self, circular: str, depth: int = 4) -> tuple[list[str], list[str]]:
        """Newest in-force circulars that (transitively, up to `depth` hops) supersede `circular`, plus proof lines."""
        res = self.graph.neighbors(circular_id(circular), depth=depth, direction="in", types=["SUPERSEDES"], limit=NEIGHBOR_LIMIT)
        if not res.neighbors:
            return [], []
        if len(res.relations) >= NEIGHBOR_LIMIT:  # a cut-off result could make a retired circular look current
            raise RuntimeError(f"supersession lookup for {circular} hit the {NEIGHBOR_LIMIT}-relation limit")
        reached = {n.entity.id for n in res.neighbors}
        retired = {r.to_entity for r in res.relations}
        current = sorted(reached - retired)  # sorted: same order in every process (set order varies with hashing)
        # Proof = the supersession path, newest first, so the answer can cite each hop.
        chain = sorted(res.relations, key=lambda r: r.event_time.timestamp() if r.event_time else 0.0, reverse=True)[:4]
        lines = [
            f"{self.name_of.get(r.from_entity, r.from_entity)} supersedes {self.name_of.get(r.to_entity, r.to_entity)}"
            + (f" (issued {r.event_time.date()})" if r.event_time else "")
            for r in chain
        ]
        names = [self.name_of[e] for e in current if e in self.name_of and self.name_of[e] != circular]
        return names, lines

    def direct_supersessors(self, circular: str) -> list[str]:
        """Circulars with a SUPERSEDES edge straight into `circular` (one hop)."""
        res = self.graph.neighbors(circular_id(circular), depth=1, direction="in", types=["SUPERSEDES"], limit=NEIGHBOR_LIMIT)
        return sorted(self.name_of.get(n.entity.id, n.entity.name) for n in res.neighbors)

    def regulation_lines(self, circular: str) -> list[str]:
        """Regulations the circular is issued under, and whether each was since replaced."""
        res = self.graph.neighbors(circular_id(circular), depth=2, direction="out",
                                   types=["UNDER_REGULATION", "REPLACED_BY"], limit=50)
        names = {n.entity.id: n.entity.name for n in res.neighbors}
        replaced = {r.from_entity: r.to_entity for r in res.relations if r.type == "REPLACED_BY"}
        lines = []
        for r in res.relations:
            if r.type != "UNDER_REGULATION":
                continue
            reg = names.get(r.to_entity, r.to_entity)
            if r.to_entity in replaced:
                # Only flag circulars issued before the replacement regulation; a 2024 circular that
                # mentions the 1993 regulations historically does not "rely on" them.
                new_year = re.search(r"(\d{4})\s*$", names.get(replaced[r.to_entity], ""))
                if new_year and self.issued.get(circular, "9999")[:4] >= new_year.group(1):
                    continue
                lines.append(f"{circular} relies on {reg}, which was repealed and replaced by "
                             f"{names.get(replaced[r.to_entity], replaced[r.to_entity])}")
        return lines

    def best_chunks(self, query_vec: np.ndarray, circular: str, n: int) -> list[Hit]:
        rows = self.by_circular.get(circular)
        if rows is None or not len(rows):
            return []
        scores = self.index.vectors[rows] @ query_vec
        top = rows[np.argsort(-scores)[:n]]
        return [Hit(int(i), float(self.index.vectors[i] @ query_vec)) for i in top]

    def _relevance(self, qv: np.ndarray, circular: str, first_hit: dict[str, list[Hit]]) -> tuple[int, float]:
        """(1, reranker score) if the first stage found it, else (0, best dense similarity).
        first_hit holds reranked hits only, so scores are compared only within one scale: the leading 0/1 keeps
        reranker logits and dense cosines apart."""
        if circular in first_hit:
            return 1, first_hit[circular][0].score
        best = self.best_chunks(qv, circular, 1)
        return 0, best[0].score if best else -1.0

    def __call__(self, query: str, mode: str = "interleave", base: list[Hit] | None = None, depth: int = 4) -> GraphResult:
        """mode "interleave": a retired circular's current successors go right before it, and it stays
        (history questions need it); "after": right after it. `base` is an already-computed
        `first_stage(index, query)`, so the web app can share it with the vector arm."""
        index = self.index
        if base is None:
            base = first_stage(index, query)
        ranked = index.circulars(base)
        qv = index.embed_query(query)
        first_hit: dict[str, list[Hit]] = {}  # circular -> its first-stage chunks, best first
        for h in base:
            first_hit.setdefault(index.circular[h.chunk], []).append(h)

        # Keep the first stage's chunk order (same as the strongest vector arm). At the first chunk of a
        # superseded seed circular, insert chunks of its current successors.
        lines: list[str] = []
        inserts: dict[str, list[Hit]] = {}
        seeds = ranked[:MAX_SEEDS]
        # Graph lookups are independent per seed: issue them concurrently, consume them in rank order.
        with ThreadPoolExecutor(max_workers=8) as pool:
            succ_f = [pool.submit(self.current_successors, c, depth) for c in seeds]
            reg_f = [pool.submit(self.regulation_lines, c) for c in seeds]
            looked_up = [(f.result(), g.result()) for f, g in zip(succ_f, reg_f, strict=True)]
        for c, ((successors, proof), regs) in zip(seeds, looked_up, strict=True):
            if successors:
                # A master circular can retire dozens; keep the successors closest to the question.
                successors.sort(key=lambda s: self._relevance(qv, s, first_hit), reverse=True)
                lines += proof
                inserts[c] = [h for s in successors[:2]
                              for h in (first_hit.get(s, [])[:CHUNKS_PER_SUCCESSOR]
                                        or self.best_chunks(qv, s, CHUNKS_PER_SUCCESSOR))]
            if len(lines) < 12:
                lines += regs

        out: list[Hit] = []
        seen: set[int] = set()

        def emit(hs: list[Hit]) -> None:
            for h in hs:
                if h.chunk not in seen:
                    seen.add(h.chunk)
                    out.append(h)

        for h in base:
            ins = inserts.pop(index.circular[h.chunk], [])
            emit([h, *ins] if mode == "after" else [*ins, h])
        return GraphResult(out, list(dict.fromkeys(lines)))
