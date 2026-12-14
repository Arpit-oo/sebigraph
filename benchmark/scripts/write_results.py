"""Fill the README results block from benchmark/results/answers_test.json (run after make eval)."""
import json
import re
from pathlib import Path

d = json.loads(Path("benchmark/results/answers_test.json").read_text())
arms = d["arms"]
order = ["graph_supersession", "graph_supersession_nolines", "hybrid_rerank", "hybrid_rerank_inforce", "dense"]
order = [a for a in order if a in arms]
lines = [
    (f"Test split, {d['n']} questions, `{d['model']}`, single run on the frozen config "
     "(`benchmark/results/answers_test.json`)."),
    "",
    "| Arm | Accuracy | 95% CI | $/question | p50 latency | p95 latency |",
    "|---|---|---|---|---|---|",
]
best = max(arms[a]["accuracy"] for a in order)
for a in order:
    v = arms[a]
    acc = f"**{v['accuracy']:.3f}**" if v["accuracy"] == best else f"{v['accuracy']:.3f}"
    lines.append(f"| `{a}` | {acc} | {v['ci95'][0]:.3f}-{v['ci95'][1]:.3f} | "
                 f"${v['cost_per_q_usd']:.4f} | {v['p50_s']:.1f} s | {v['p95_s']:.1f} s |")
tasks = sorted({t for a in order for t in arms[a]["by_task"]})
lines += ["", "Accuracy by task type:", "", "| Task | " + " | ".join(f"`{a}`" for a in order) + " |",
          "|---|" + "---|" * len(order)]
for t in tasks:
    lines.append(f"| {t} | " + " | ".join(f"{arms[a]['by_task'].get(t, float('nan')):.2f}" for a in order) + " |")
pv = d.get("paired_vs_graph", {})
if pv:
    lines += ["", f"`graph_supersession` vs each arm on the same {d['n']} questions (paired bootstrap, exact McNemar):", "",
              "| vs | Difference | 95% CI | Graph wins / losses | p |", "|---|---|---|---|---|"]
    for a in [x for x in order if x in pv]:
        v = pv[a]
        lines.append(f"| `{a}` | {v['diff']:+.3f} | {v['ci95'][0]:+.3f} to {v['ci95'][1]:+.3f} | "
                     f"{v['wins']} / {v['losses']} | {v['mcnemar_p']:.3g} |")
import pandas as pd

rows = pd.read_json("benchmark/results/answers_test_rows.jsonl", lines=True)
sens = rows[rows.task_type.isin(["lineage_supersession", "repealed_basis"])]
acc = sens.groupby("arm")["correct"].mean()
lines += ["", f"Supersession-sensitive slice (lineage_supersession + repealed_basis, n={sens.id.nunique()}): "
          + ", ".join(f"`{a}` {acc[a]:.2f}" for a in order if a in acc) + "."]
block = "\n".join(lines)
p = Path("README.md")
s = p.read_text(encoding="utf-8")
s = re.sub(r"<!-- RESULTS:START -->.*<!-- RESULTS:END -->",
           f"<!-- RESULTS:START -->\n{block}\n<!-- RESULTS:END -->", s, flags=re.DOTALL)
p.write_text(s, encoding="utf-8")
print(block)
