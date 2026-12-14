"""LLM-free: given the strongest vector retrieval, which method names the circular in force?

For every test question whose gold lists circulars that must NOT be cited (the superseded ones), take the
circulars `hybrid_rerank` retrieved (committed retrieval cache, rank order) and let each method pick one:

  rag_top1      the top-ranked circular (what a vector index returns)
  newest_top10  the most recently issued circular among the top 10 (a date-sort heuristic)
  status_flag   the top-ranked circular the dataset's own metadata does not mark superseded
  graph         the top-ranked circular, replaced by its newest current successor from HydraDB
                (SelfGraph neighbors over SUPERSEDES), if it has one

A pick is right when it is a gold circular and not a must-not-cite circular. Needs HydraDB up.
"""
import json
from pathlib import Path

from selfgraph import SyncSelfGraph

from sebigraph import data, split
from sebigraph.evidence import cache_path
from sebigraph.graph.build import circular_id, hydradb_store

g = data.golden().set_index("id")
corp = data.load("corpus").set_index("circular_number")
issued = corp["issue_date"].fillna("").astype(str).to_dict()
flag = corp["supersession_status"].to_dict()
graph = SyncSelfGraph(store=hydradb_store(), namespace="sebi_text")
name_of = {circular_id(c): c for c in corp.index}


def current(c: str) -> str:
    res = graph.neighbors(circular_id(c), depth=4, direction="in", types=["SUPERSEDES"], limit=200)
    retired = {r.to_entity for r in res.relations}
    live = [name_of[n.entity.id] for n in res.neighbors if n.entity.id not in retired and n.entity.id in name_of]
    return max(live, key=lambda x: issued.get(x, "")) if live else c


qs = [q for q in split.ids("test") if len(g.at[q, "must_not_cite"]) and len(g.at[q, "relevant_circulars"])]
methods = {"rag_top1": 0, "newest_top10": 0, "status_flag": 0, "graph": 0}
rows = []
for q in qs:
    ev = json.loads(cache_path("hybrid_rerank", g.at[q, "query"]).read_text(encoding="utf-8"))["evidence"]
    ranked = list(dict.fromkeys(e["circular"] for e in ev if e["header"] != "GRAPH"))
    if not ranked:
        continue
    gold, bad = set(g.at[q, "relevant_circulars"]), set(g.at[q, "must_not_cite"])
    picks = {
        "rag_top1": ranked[0],
        "newest_top10": max(ranked[:10], key=lambda c: issued.get(c, "")),
        "status_flag": next((c for c in ranked if flag.get(c) != "superseded"), ranked[0]),
        "graph": current(ranked[0]),
    }
    for m, c in picks.items():
        methods[m] += int(c in gold and c not in bad)
    rows.append({"id": q, "task": g.at[q, "task_type"], **picks})
out = {"n": len(rows), "correct": methods, "accuracy": {m: round(v / len(rows), 3) for m, v in methods.items()}}
Path("benchmark/results/current_law_check.json").write_text(json.dumps({**out, "rows": rows}, indent=1),
                                                             encoding="utf-8")
print(json.dumps(out, indent=1))
