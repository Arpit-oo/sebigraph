"""Score the deterministic SUPERSEDES edges against the dataset's lineage table.

The lineage table is used here only, never to build the graph.
Run: uv run python -m sebigraph.eval.edge_eval
"""

from __future__ import annotations

import json

from .. import data
from ..config import REPORTS
from ..graph.edges import extract, normalize_circular


def main() -> None:
    corp = data.load("corpus")
    bynormalize_circular = {normalize_circular(c): c for c in corp["circular_number"]}
    edges, _ = extract()
    pred = {(e.source, e.target) for e in edges if e.type == "SUPERSEDES"}
    lin = data.load("lineage")
    lin = lin[lin["target_in_corpus"]]
    gold = {(bynormalize_circular.get(normalize_circular(s)), bynormalize_circular.get(normalize_circular(t))) for s, t in zip(lin["source_circular"], lin["target_circular"])}
    gold = {g for g in gold if None not in g}
    tp = len(pred & gold)
    out = {"predicted": len(pred), "gold": len(gold), "precision": tp / len(pred), "recall": tp / len(gold)}
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "edges.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
