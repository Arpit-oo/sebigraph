"""Ask one question and see the path: `python -m sebigraph.ask "question" [--arm NAME]`.

Prints the graph proof lines (which circular replaced which, and why it is current), the
numbered evidence the model would read, and, only if SEBIGRAPH_ALLOW_LLM=1, the cited answer.
"""

from __future__ import annotations

import argparse
import os

from .answer import answer, budget
from .evidence import Retriever


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--arm", default="graph_supersession")
    args = ap.parse_args()

    evidence = budget(Retriever().evidence(args.arm, args.question))

    graph = [e for e in evidence if e.header == "GRAPH"]
    if graph:
        print("PATH (from the supersession graph)")
        for e in graph:
            print(f"  [{e.n}] {e.text}")
        print()
    print("EVIDENCE")
    for e in evidence:
        if e.header != "GRAPH":
            print(f"  [{e.n}] {e.circular} | {e.header}\n      {e.text[:220].replace(chr(10), ' ')}")
    if os.environ.get("SEBIGRAPH_ALLOW_LLM") != "1":
        print("\n(answer skipped: LLM calls are disabled; set SEBIGRAPH_ALLOW_LLM=1)")
        return
    a = answer(args.question, evidence)
    print("\nANSWER" + (" (abstained)" if a.abstain else ""))
    print(" ", a.answer)
    print("  sources:", ", ".join(a.cited_circulars) or "none")
    print(f"  {a.reply.latency_s:.2f}s  ${a.reply.cost_usd:.5f}")


if __name__ == "__main__":
    main()
