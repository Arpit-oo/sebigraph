"""Post-hoc label audit (secondary analysis; the primary score is unchanged).

For test questions that ask about the *current* rules, check whether the gold circular is
itself marked superseded by the dataset's OWN metadata (corpus.supersession_status /
superseded_by_id; not our graph). Then rescore with one change: for those questions, citing a
circular that the dataset's metadata lists as (transitively) superseding the gold also counts
as citing gold. Everything else (must_contain, must_not_cite, abstain) is unchanged.
"""
import json
from pathlib import Path

import pandas as pd

from sebigraph import data, split

g = data.golden().set_index("id")
corp = data.load("corpus").set_index("circular_number")
sup_by = {c: list(v) if v is not None else [] for c, v in corp["superseded_by_id"].items()}


def successors(c: str) -> set[str]:
    out, todo = set(), [c]
    while todo:
        for s in sup_by.get(todo.pop(), []):
            if s not in out:
                out.add(s)
                todo.append(s)
    return out


test = g.loc[split.ids("test")]
stale = {}
for qid, q in test[test["query"].str.contains(r"\bcurrent", case=False)].iterrows():
    golds = [c for c in q.relevant_circulars if c in corp.index]
    if golds and all(corp.at[c, "supersession_status"] == "superseded" for c in golds):
        stale[qid] = set().union(*(successors(c) for c in golds))

rows = pd.read_json("benchmark/results/answers_test_rows.jsonl", lines=True)


def rescore(r):
    if r["id"] not in stale or r["correct"] == 1 or not r["answer_ok"] or r.get("leak", 0):
        return r["correct"]
    return float(bool(set(r["cited"]) & stale[r["id"]]))


rows["correct_audit"] = rows.apply(rescore, axis=1)
summary = rows.groupby("arm")[["correct", "correct_audit"]].mean().round(3)
out = {"stale_current_questions": len(stale), "ids": sorted(stale), "accuracy": summary.to_dict(orient="index")}
Path("benchmark/results/label_audit_test.json").write_text(json.dumps(out, indent=1))
print(f"{len(stale)} 'current' test questions whose gold the dataset itself marks superseded")
print(summary.to_string())
