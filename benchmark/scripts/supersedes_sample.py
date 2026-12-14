"""Print 50 random SUPERSEDES edges with the source text around each citation, for the hand audit in
benchmark/results/supersedes_hand_audit.json (same seed, so the same 50 edges)."""
import random
import re

from sebigraph import data
from sebigraph.graph.edges import extract

edges, _ = extract()
sup = [e for e in edges if e.type == "SUPERSEDES"]
random.seed(20261214)
corp = data.load("corpus").set_index("circular_number")
for i, e in enumerate(random.sample(sup, 50)):
    flat = re.sub(r"\s+", " ", str(corp.at[e.source, "text"]))
    m = re.search(re.escape("/".join(e.target.split("/")[-2:])), flat)
    snip = flat[max(0, m.start() - 220) : m.end() + 120] if m else "(target number not verbatim: master-circular edition)"
    print(f"#{i} {e.source} [{str(corp.at[e.source, 'subject'])[:70]}] -> {e.target}\n   ...{snip}...")
