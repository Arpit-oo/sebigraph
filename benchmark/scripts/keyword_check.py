"""Secondary check: how much of the repealed_basis gain is the word "repealed"?

Every repealed_basis gold requires the string "repealed", and the graph's regulation line contains it. Re-score
that slice with "repealed" dropped from must_contain (everything else unchanged) and report each arm.
Also: which regulation replacements (REPLACED_BY) are confirmed by repeal wording in the corpus.
"""
import json
import re
from pathlib import Path

import pandas as pd

from sebigraph import data
from sebigraph.eval.answer_eval import norm
from sebigraph.graph.edges import regulation_replacements

g = data.golden().set_index("id")
rows = pd.read_json("benchmark/results/answers_test_rows.jsonl", lines=True)
rb = rows[rows.task_type == "repealed_basis"].copy()


def ok(r, drop: str | None) -> bool:
    q = g.loc[r.id]
    need = [m for m in q.must_contain if not (drop and norm(m) == norm(drop))]
    text = norm(r.answer)
    answer_ok = all(norm(m) in text for m in need) and not any(norm(m) in text for m in q.must_not_contain)
    gold, cited = set(q.relevant_circulars), set(r.cited)
    return bool(not r.abstain_pred and answer_ok and (not gold or gold & cited) and not set(q.must_not_cite) & cited)


rb["as_published"] = rb.apply(lambda r: ok(r, None), axis=1)
rb["without_repealed"] = rb.apply(lambda r: ok(r, "repealed"), axis=1)
slice_ = rb.groupby("arm")[["as_published", "without_repealed"]].sum().astype(int).to_dict("index")
n = int(rb.id.nunique())

texts = data.load("corpus")["text"].fillna("").tolist()
confirmed = {}
for old, new, _ in regulation_replacements():
    name, year = re.match(r"SEBI \((.+)\) Regulations, (\d{4})", old).groups()
    words = r"\s*".join(map(re.escape, name.split()))
    pat = re.compile(rf"{words}\)?\s*Regulations,?\s*{year}[^.]{{0,200}}?(repeal|rescind|supersession|replaced)"
                     rf"|(repeal|rescind|supersession)[^.]{{0,200}}?{words}\)?\s*Regulations,?\s*{year}", re.IGNORECASE)
    confirmed[f"{old} -> {new}"] = any(pat.search(t) for t in texts)

out = {"repealed_basis_n": n, "repealed_basis_correct": slice_, "replaced_by_confirmed_by_corpus_wording": confirmed}
Path("benchmark/results/keyword_check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps(out, indent=1))
