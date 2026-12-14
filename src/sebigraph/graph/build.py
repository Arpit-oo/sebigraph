"""Build the SEBI circular graph in SelfGraph (HydraDB by default, Kuzu for local fallback).

Entities: Circular (one per corpus circular), Regulation (named SEBI Regulations).
Relations: SUPERSEDES, CITES (circular -> circular), UNDER_REGULATION (circular -> regulation),
REPLACED_BY (regulation -> regulation),
each with event_time = the citing circular's issue date, so `as_of` reads work.

Edge sources (one namespace each, same algorithm on top):
  rules      (namespace sebi_text)     SelfGraph turns each circular's text into facts: insert.text with our
                                    rule extractor (extractor.py); SelfGraph keeps each fact's source text
  selfgraph  (namespace sebi_sg)    SelfGraph LLM extraction (extract.py -> benchmark/selfgraph_edges.json)
  metadata   (namespace sebi_meta)  the dataset's curated superseded_by_id (an upper bound, not text)

Run: uv run python -m sebigraph.graph.build [--store kuzu|hydradb] [--edges rules|selfgraph|metadata]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time

from selfgraph import KuzuStore, SelfGraph

from .. import data
from ..config import BENCH, DATA, ROOT
from .edges import REGULATION, Edge, extract, regulation_name, regulation_replacements
from .extractor import SebiExtractor, circular_id, regulation_id

BATCH = 500  # HydraDB Bolt batches cap at 1,024 items


def _s(v) -> str:
    return v if isinstance(v, str) else ""


def hydradb_store():
    """Local HydraDB node (scripts/hydradb_up.sh): bolt on loopback, token from .hydradb/auth-token."""
    from selfgraph import HydraDBStore

    uri = os.environ.get("SELFGRAPH_URI", "bolt://127.0.0.1:7687")
    token = os.environ.get("SELFGRAPH_AUTH") or (ROOT / ".hydradb" / "auth-token").read_text().strip()
    return HydraDBStore(uri, auth=("neo4j", token))


NAMESPACES = {"rules": "sebi_text", "selfgraph": "sebi_sg", "metadata": "sebi_meta"}


def open_graph(store: str, namespace: str = "sebi_text", **kw) -> SelfGraph:
    backend = KuzuStore(str(DATA / "graph.kuzu")) if store == "kuzu" else hydradb_store()
    return SelfGraph(store=backend, namespace=namespace, **kw)


def selfgraph_edges() -> tuple[list[Edge], dict[str, list[str]], list[tuple[str, str, str]]]:
    """SelfGraph-extracted facts, with regulation names mapped to the corpus's canonical names."""
    raw = json.loads((BENCH / "selfgraph_edges.json").read_text(encoding="utf-8"))

    def reg(name: str) -> str | None:
        m = REGULATION.search(name)
        return regulation_name(m) if m else None

    sup = [Edge(e["source"], "SUPERSEDES", e["target"], e["event_time"]) for e in raw if e["type"] == "SUPERSEDES"]
    regs: dict[str, list[str]] = {}
    repl = set()
    for e in raw:
        if e["type"] == "ISSUED_UNDER" and (r := reg(e["target"])):
            regs.setdefault(e["source"], []).append(r)
        elif e["type"] == "REPLACES" and (new := reg(e["source"])) and (old := reg(e["target"])) and new != old:
            repl.add((old, new, new[-4:]))
    return sup, regs, sorted(repl)


def metadata_edges() -> list[Edge]:
    """SUPERSEDES from the dataset's curated superseded_by_id field (successor -> retired circular)."""
    corp = data.load("corpus")
    issued = dict(zip(corp["circular_number"], corp["issue_date"].fillna("").astype(str)))
    out = set()
    for old, succ in zip(corp["circular_number"], corp["superseded_by_id"]):
        for new in (list(succ) if succ is not None else []):
            if new in issued and new != old:
                out.add(Edge(new, "SUPERSEDES", old, issued[new]))
    return sorted(out, key=lambda e: (e.source, e.target))


def facts(source: str = "rules") -> tuple[list[dict], list[dict]]:
    corp = data.load("corpus")
    replacements = regulation_replacements()
    if source == "selfgraph":
        edges, sg_regs, replacements = selfgraph_edges()
        # ISSUED_UNDER endpoints are named by the LLM; keep the ones that map onto corpus circulars.
        known = set(corp["circular_number"])
        regs = {c: names for c, names in sg_regs.items() if c in known}
    else:
        edges, regs = extract()
        if source == "metadata":
            edges = metadata_edges() + [e for e in edges if e.type != "SUPERSEDES"]
    entities = [
        {
            "id": circular_id(r.circular_number),
            "type": "Circular",
            "name": r.circular_number,
            "properties": {
                "issue_date": _s(r.issue_date),
                "subject": _s(r.subject)[:300],
                "department": _s(r.issuing_department),
            },
        }
        for r in corp.itertuples()
    ]
    ids = [e["id"] for e in entities]
    assert len(ids) == len(set(ids)), "circular id collision"
    reg_names = sorted({n for names in regs.values() for n in names}
                       | {n for pair in replacements for n in pair[:2]})
    entities += [{"id": regulation_id(n), "type": "Regulation", "name": n} for n in reg_names]

    relations = [
        {"from_entity": circular_id(e.source), "type": e.type, "to_entity": circular_id(e.target),
         **({"event_time": e.event_time} if e.event_time else {})}
        for e in edges
    ]
    issued = dict(zip(corp["circular_number"], corp["issue_date"]))
    for c, names in regs.items():
        when = issued.get(c)
        for n in names:
            relations.append({"from_entity": circular_id(c), "type": "UNDER_REGULATION", "to_entity": regulation_id(n),
                              **({"event_time": when} if isinstance(when, str) else {})})
    for old, new, year in replacements:
        relations.append({"from_entity": regulation_id(old), "type": "REPLACED_BY", "to_entity": regulation_id(new),
                          "event_time": f"{year}-01-01"})
    return entities, relations


async def build(store: str, source: str, namespace: str | None = None) -> None:
    ns = namespace or NAMESPACES[source]
    entities, relations = facts(source)
    t0 = time.perf_counter()
    if source == "rules":
        await build_from_text(store, ns, entities)
    else:
        async with open_graph(store, ns) as graph:
            for i in range(0, len(entities), BATCH):
                await graph.insert.facts({"entities": entities[i : i + BATCH], "relations": []})
            for i in range(0, len(relations), BATCH):
                await graph.insert.facts({"entities": [], "relations": relations[i : i + BATCH]})
    counts: dict[str, int] = {}
    for r in relations:
        counts[r["type"]] = counts.get(r["type"], 0) + 1
    print(f"{ns}: {len(entities)} entities, {len(relations)} relations {counts} "
          f"in {time.perf_counter() - t0:.1f}s")


async def build_from_text(store: str, ns: str, entities: list[dict]) -> None:
    """Every circular's text goes through SelfGraph insert.text; the rule extractor returns its facts.
    (`relations` counted by build() are what the extractor yields; SelfGraph inserts them, not this code.)"""
    corp = data.load("corpus")
    async with open_graph(store, ns, extractor=SebiExtractor()) as graph:
        # Circular and regulation nodes first, with their properties (subject, date, department).
        for i in range(0, len(entities), BATCH):
            await graph.insert.facts({"entities": entities[i : i + BATCH], "relations": []})
        for r in corp.itertuples():
            await graph.insert.text(_s(r.text), source_id=r.circular_number, metadata={"circular": r.circular_number},
                                    **({"event_time": r.issue_date} if isinstance(r.issue_date, str) else {}))
        # Regulation -> regulation replacements come from the whole corpus, not one circular.
        rel = [{"from_entity": regulation_id(o), "type": "REPLACED_BY", "to_entity": regulation_id(n),
                "event_time": f"{y}-01-01"} for o, n, y in regulation_replacements()]
        await graph.insert.facts({"entities": [], "relations": rel})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default="hydradb", choices=["hydradb", "kuzu"])
    ap.add_argument("--edges", default="rules", choices=list(NAMESPACES))
    ap.add_argument("--namespace", help="override the edge source's namespace")
    args = ap.parse_args()
    asyncio.run(build(args.store, args.edges, args.namespace))


if __name__ == "__main__":
    main()
