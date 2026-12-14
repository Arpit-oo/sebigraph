"""Graph snapshot for the hosted (serverless) checker.

The checker asks the graph three things about a circular: its current successors (with the dated
supersession path), the circulars that supersede it directly, and the regulations it rests on. This
module asks HydraDB those three questions for every circular in the corpus and writes the answers,
with the circular metadata and the saved answers to the example questions, to one JSON file.
`SnapshotLookup` then answers the same three calls from that file, so the hosted site runs the exact
checker code (web/server.py) without a graph server, a search index or a model key.

    uv run python -m sebigraph.web.snapshot          # needs HydraDB up (scripts/hydradb_up.sh)
    uv run python -m sebigraph.web.snapshot --verify  # re-ask HydraDB and compare every entry

The live app (Docker) still queries HydraDB on every request; the snapshot is only for hosts that
cannot run it.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

SNAPSHOT = Path(__file__).parent / "snapshot.json.gz"


class SnapshotLookup:
    """Same three methods as graph.arm.GraphArm, answered from the exported file."""

    def __init__(self, graph: dict[str, dict]) -> None:
        self.graph = graph

    def current_successors(self, circular: str, depth: int = 4) -> tuple[list[str], list[str]]:
        if depth != 4:
            raise ValueError("the snapshot holds 4-hop answers only")
        e = self.graph.get(circular, {})
        return list(e.get("successors", [])), list(e.get("path", []))

    def direct_supersessors(self, circular: str) -> list[str]:
        return list(self.graph.get(circular, {}).get("direct", []))

    def regulation_lines(self, circular: str) -> list[str]:
        return list(self.graph.get(circular, {}).get("regulations", []))


def load(path: Path = SNAPSHOT) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def _ask_graph(arm, circular: str) -> dict:
    succ, path = arm.current_successors(circular)
    return {"successors": succ, "path": path, "direct": arm.direct_supersessors(circular),
            "regulations": arm.regulation_lines(circular)}


def export(path: Path = SNAPSHOT) -> dict:
    import os

    os.environ.pop("SEBIGRAPH_ALLOW_LLM", None)  # example answers come from the saved replies only

    from . import server

    server.S.load()  # full app: HydraDB graph, retrieval index, metadata
    arm, meta = server.S.graph_arm, server.S.meta
    graph = {c: _ask_graph(arm, c) for c in sorted(meta)}
    answers = {}
    for q in server.EXAMPLES:
        ev = server.retrieve_both(q, True)
        arms = [server.run_arm(n, q, *ev[n]) for n in ev]
        if any("unavailable" in a for a in arms):
            raise SystemExit(f"no saved answer for example: {q[:60]}")
        answers[q] = {"question": q, "arms": arms}
    snap = {
        "_about": "Graph answers exported from HydraDB for every corpus circular; see sebigraph/web/snapshot.py",
        "exported": datetime.now(UTC).isoformat(timespec="seconds"),
        "store": os.environ.get("SEBIGRAPH_GRAPH_STORE", "hydradb"),
        "revision": server.DATASET_REVISION,
        "cutoff": server.S.cutoff,
        "meta": meta,
        "graph": graph,
        "answers": answers,
    }
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(snap, f, sort_keys=True, separators=(",", ":"))
    return snap


def verify(path: Path = SNAPSHOT) -> int:
    """Re-ask the live graph for every circular; print and count entries that differ from the file."""
    from ..evidence import Retriever

    snap = load(path)
    arm = Retriever().graph()
    bad = [c for c in snap["graph"] if _ask_graph(arm, c) != snap["graph"][c]]
    for c in bad[:20]:
        print("DIFF", c)
    print(f"{len(snap['graph']) - len(bad)}/{len(snap['graph'])} circulars identical to the live graph")
    return 1 if bad else 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    if a.verify:
        sys.exit(verify())
    s = export()
    print(f"wrote {SNAPSHOT} ({SNAPSHOT.stat().st_size / 1e3:.0f} kB): {len(s['graph'])} circulars, "
          f"{sum(bool(v['successors']) for v in s['graph'].values())} with successors, {len(s['answers'])} saved answers")
