"""Re-run retrieval + graph for every question and compare with the committed retrieval cache.

Proves a code change (refactor, concurrency) leaves the evidence `make eval` replays unchanged, and times
the live graph arm. Needs HydraDB up. Usage: uv run python benchmark/scripts/evidence_parity.py [arm] [N]
"""
import json
import sys
import time

from sebigraph import data, split
from sebigraph.evidence import Retriever, cache_path

arm = sys.argv[1] if len(sys.argv) > 1 else "graph_supersession"
n = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
g = data.golden().set_index("id")
r = Retriever()
qs = [g.at[q, "query"] for q in (split.ids("dev") + split.ids("test"))][:n]
bad, secs = 0, []
for q in qs:
    t = time.perf_counter()
    ev = r.evidence(arm, q)
    secs.append(time.perf_counter() - t)
    ref = json.loads(cache_path(arm, q).read_text(encoding="utf-8"))["evidence"]
    if [e.__dict__ for e in ev] != ref:
        bad += 1
        print("DIFF", q[:80])
secs.sort()
print(f"{arm}: {len(qs) - bad}/{len(qs)} identical, p50 {secs[len(secs) // 2]:.2f}s p95 {secs[int(len(secs) * .95)]:.2f}s")
sys.exit(1 if bad else 0)
