"""Print the answer-eval summary table for a split: python benchmark/scripts/summarize_answers.py dev"""
import json
import sys
from pathlib import Path

import pandas as pd

split = sys.argv[1] if len(sys.argv) > 1 else "dev"
d = json.loads(Path(f"benchmark/results/answers_{split}.json").read_text())["arms"]
rows = {a: {"acc": v["accuracy"], "lo": v["ci95"][0], "hi": v["ci95"][1], "usd/q": v["cost_per_q_usd"],
            "p50_s": v["p50_s"], **v["by_task"]} for a, v in d.items()}
print(pd.DataFrame(rows).round(3).to_string())
r = pd.read_json(f"benchmark/results/answers_{split}_rows.jsonl", lines=True)
print(r.groupby("arm")[["answer_ok", "cite_ok", "leak", "false_abstain"]].mean().round(3).to_string())
