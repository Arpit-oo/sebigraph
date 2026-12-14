"""Secondary, dev-contaminated view: the frozen configuration on all 260 golden_v7 questions (65 dev + 195 test).
Dev questions were used to choose the configuration, so this table is optimistic for the graph arm; the test
table is the result. Arms present on both splits only."""
import json

import pandas as pd

from sebigraph.eval.answer_eval import paired

R = "benchmark/results/"
dev = pd.read_json(R + "answers_dev_rows.jsonl", lines=True)
test = pd.read_json(R + "answers_test_rows.jsonl", lines=True)
arms = sorted(set(dev.arm) & set(test.arm))
both = pd.concat([dev[dev.arm.isin(arms)], test[test.arm.isin(arms)]])
p = both.pivot(index="id", columns="arm", values="correct")
out = {"_about": __doc__.strip().splitlines()[0], "n": len(p), "accuracy": p.mean().round(4).to_dict()}
out["paired_vs_graph_supersession"] = paired("graph_supersession", both)
with open(R + "answers_all260.json", "w", encoding="utf-8") as f:
    json.dump(out, f, indent=1)
print(json.dumps(out))
