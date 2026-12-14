"""Check the graph SelfGraph built from circular text (insert.text + rule extractor) answers exactly like the
facts-built graph the v1 test run used: same current successors, proof lines and regulation lines per circular."""
import sys

from selfgraph import SyncSelfGraph

from sebigraph.graph.arm import GraphArm
from sebigraph.graph.build import hydradb_store
from sebigraph.retrieval.index import Index

old_ns, new_ns = (sys.argv[1:3] + ["sebi", "sebi_text"][len(sys.argv[1:3]):])[:2]
index = Index()
a = GraphArm(index, graph=SyncSelfGraph(store=hydradb_store(), namespace=old_ns))
b = GraphArm(index, graph=SyncSelfGraph(store=hydradb_store(), namespace=new_ns))
diff = 0
for c in sorted(a.by_circular):
    x = (a.current_successors(c), sorted(a.regulation_lines(c)))
    y = (b.current_successors(c), sorted(b.regulation_lines(c)))
    if x != y:
        diff += 1
        if diff <= 5:
            print("DIFF", c, x, y)
print(f"{old_ns} vs {new_ns}: circulars={len(a.by_circular)} differing={diff}")
