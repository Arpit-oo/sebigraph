"""Check the web app retrieves the same evidence as the benchmark (needs the app on :8000).

For N dev questions, compare the evidence the site shows for each arm with the committed
retrieval cache that `make eval` replays. Usage: uv run python benchmark/scripts/web_parity.py [N]
"""
import hashlib
import json
import sys
from pathlib import Path

import httpx

from sebigraph import data, split
from sebigraph.answer import Evidence, budget

N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
CACHE = Path("benchmark/retrieval_cache")
g = data.golden().set_index("id")
ids = split.ids("dev")[:N]
bad = 0
for qid in ids:
    q = g.at[qid, "query"]
    site = httpx.post("http://127.0.0.1:8000/api/ask", json={"question": q, "compare": True}, timeout=300).json()
    for arm in site["arms"]:
        key = hashlib.sha256(f"{arm['arm']}\n{q}".encode()).hexdigest()
        p = CACHE / arm["arm"] / f"{key}.json"
        if not p.exists():
            print("no cache", arm["arm"], qid)
            continue
        ref = json.loads(p.read_text(encoding="utf-8"))["evidence"]
        ref = budget([Evidence(**e) for e in ref])
        want = [e.text[:700] for e in ref]
        got = list(arm["path"]) + [e["text"] for e in arm["evidence"]]
        ok = want == got
        bad += not ok
        print("OK " if ok else "DIFF", arm["arm"], qid)
sys.exit(1 if bad else 0)
