"""LLM-free retrieval eval: circular-level recall, MRR and must-not-cite leakage.

Run: uv run python -m sebigraph.eval.retrieval_eval --split dev
"""

from __future__ import annotations

import argparse
import json
import time

import pandas as pd

from .. import data, split
from ..config import REPORTS, write_atomic
from ..evidence import GRAPH_ARMS, Retriever

KS = (1, 5, 10)


def score_query(ranked: list[str], gold: list[str], must_not: list[str]) -> dict:
    out: dict[str, float] = {}
    if gold:
        gold_set = set(gold)
        for k in KS:
            out[f"recall@{k}"] = len(gold_set & set(ranked[:k])) / len(gold_set)
        ranks = [i for i, c in enumerate(ranked) if c in gold_set]
        out["mrr"] = 1.0 / (ranks[0] + 1) if ranks else 0.0
    if must_not:
        out["leak@5"] = float(bool(set(must_not) & set(ranked[:5])))
    return out


def run(split_name: str, arms_filter: list[str] | None) -> pd.DataFrame:
    r = Retriever()
    index = r.index
    arms = {**r.arms, **{name: (lambda q, s=spec: r.graph(s.namespace)(q, mode=s.mode).hits)
                         for name, spec in GRAPH_ARMS.items()}}
    arms = {k: v for k, v in arms.items() if k in (arms_filter or ["bm25", "dense", "hybrid", "hybrid_rerank",
                                                                   "hybrid_rerank_inforce", "graph_supersession"])}
    g = data.golden().set_index("id").loc[split.ids(split_name)]
    rows = []
    for name, arm in arms.items():
        for qid, q in g.iterrows():
            t0 = time.perf_counter()
            hits = arm(q["query"])
            latency = time.perf_counter() - t0
            ranked = index.circulars(hits)
            rows.append(
                {
                    "arm": name,
                    "id": qid,
                    "task_type": q["task_type"],
                    "latency_s": latency,
                    **score_query(ranked, list(q["relevant_circulars"]), list(q["must_not_cite"])),
                }
            )
    return pd.DataFrame(rows)


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    metrics = [c for c in df.columns if c.startswith(("recall", "mrr", "leak"))]
    overall = df.groupby("arm")[metrics].mean()
    overall["p50_ms"] = df.groupby("arm")["latency_s"].median() * 1000
    overall["p95_ms"] = df.groupby("arm")["latency_s"].quantile(0.95) * 1000
    return overall.round(3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    ap.add_argument("--arms", nargs="*")
    args = ap.parse_args()
    df = run(args.split, args.arms)
    REPORTS.mkdir(exist_ok=True)
    df.to_csv(REPORTS / f"retrieval_{args.split}_rows.csv", index=False)
    overall = summarize(df)
    by_task = df.groupby(["task_type", "arm"])[["recall@5", "mrr"]].mean().round(3)
    print(overall.to_string())
    print()
    print(by_task.unstack("arm")["recall@5"].to_string())
    write_atomic(
        REPORTS / f"retrieval_{args.split}.json",
        json.dumps({"overall": overall.to_dict(orient="index"), "n": int(df["id"].nunique())}, indent=1, default=float),
    )


if __name__ == "__main__":
    main()
