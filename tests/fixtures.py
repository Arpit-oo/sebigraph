"""Shared test graph: three circulars in a supersession chain, one under a since-replaced regulation."""

import numpy as np
import pandas as pd
from selfgraph import KuzuStore, SyncSelfGraph

from sebigraph.graph.build import circular_id, regulation_id


class _StubIndex:
    circular = np.array(["CIR/A/2024", "CIR/B/2020", "CIR/C/2015"])
    chunks = pd.DataFrame({"circular_number": list(circular),
                           "issue_date": ["2024-01-01", "2020-01-01", "2015-01-01"]})


def _graph() -> SyncSelfGraph:
    g = SyncSelfGraph(store=KuzuStore(":memory:"), namespace="t")
    ents = [{"id": circular_id(c), "type": "Circular", "name": c} for c in _StubIndex.circular]
    regs = ["SEBI (Mutual Funds) Regulations, 1996", "SEBI (Mutual Funds) Regulations, 2026"]
    ents += [{"id": regulation_id(r), "type": "Regulation", "name": r} for r in regs]
    rels = [
        {"from_entity": circular_id("CIR/A/2024"), "type": "SUPERSEDES", "to_entity": circular_id("CIR/B/2020"),
         "event_time": "2024-01-01"},
        {"from_entity": circular_id("CIR/B/2020"), "type": "SUPERSEDES", "to_entity": circular_id("CIR/C/2015"),
         "event_time": "2020-01-01"},
        {"from_entity": circular_id("CIR/C/2015"), "type": "UNDER_REGULATION", "to_entity": regulation_id(regs[0])},
        {"from_entity": regulation_id(regs[0]), "type": "REPLACED_BY", "to_entity": regulation_id(regs[1]),
         "event_time": "2026-01-01"},
    ]
    g.insert.facts({"entities": ents, "relations": rels})
    return g
