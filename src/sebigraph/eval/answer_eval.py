"""End-to-end QA eval with deterministic scoring against golden_v7.

A question is correct when:
  - gold abstain: the model abstains;
  - otherwise: it does not abstain, the answer holds every must_contain string and no
    must_not_contain string, it cites at least one gold circular (when gold lists any),
    and it cites no must_not_cite circular (a superseded or wrong one).

Run: uv run python -m sebigraph.eval.answer_eval --split dev --arms hybrid_rerank
LLM calls need SEBIGRAPH_ALLOW_LLM=1; otherwise only cached replies are used.
"""

from __future__ import annotations

import argparse
import json
import math
import re

import numpy as np
import pandas as pd

from .. import data, split
from ..answer import SYSTEM, Answer, answer, budget, render
from ..config import REPORTS, write_atomic
from ..evidence import Retriever
from ..llm import MODEL, SEED


def norm(s: str) -> str:
    s = s.lower().replace("per cent", "%").replace("percent", "%").replace(" %", "%")
    return re.sub(r"\s+", " ", s).strip()


def score(q, a: Answer) -> dict:
    gold = set(q["relevant_circulars"])
    cited = set(a.cited_circulars)
    if q["abstain"]:
        return {"correct": float(a.abstain), "abstain_ok": float(a.abstain)}
    text = norm(a.answer)
    answer_ok = all(norm(m) in text for m in q["must_contain"]) and not any(
        norm(m) in text for m in q["must_not_contain"]
    )
    cite_ok = bool(gold & cited) if gold else True
    leak = bool(set(q["must_not_cite"]) & cited)
    return {
        "correct": float(not a.abstain and answer_ok and cite_ok and not leak),
        "answer_ok": float(answer_ok and not a.abstain),
        "cite_ok": float(cite_ok),
        "leak": float(leak),
        "false_abstain": float(a.abstain),
    }


def paired(main: str, df: pd.DataFrame, n: int = 5000, seed: int = 0) -> dict:
    """Paired comparison of `main` against every other arm on the same questions:
    mean difference, 95% paired-bootstrap CI, wins/losses, exact McNemar (sign test) p-value."""
    if main not in set(df["arm"]):
        return {}
    p = df.pivot(index="id", columns="arm", values="correct")
    rng = np.random.default_rng(seed)
    out = {}
    for other in p.columns:
        if other == main:
            continue
        d = (p[main] - p[other]).to_numpy()
        boot = d[rng.integers(0, len(d), (n, len(d)))].mean(axis=1)
        win, loss = int((d > 0).sum()), int((d < 0).sum())
        k, m = min(win, loss), win + loss
        pval = min(1.0, 2 * sum(math.comb(m, i) for i in range(k + 1)) / 2**m) if m else 1.0
        out[other] = {"diff": float(d.mean()), "ci95": [float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975))],
                      "wins": win, "losses": loss, "mcnemar_p": pval}
    # Holm-Bonferroni across the comparisons made against `main`.
    running = 0.0
    for i, (other, v) in enumerate(sorted(out.items(), key=lambda kv: kv[1]["mcnemar_p"])):
        running = max(running, min(1.0, (len(out) - i) * v["mcnemar_p"]))
        v["holm_p"] = running
    return out


def bootstrap_ci(x: np.ndarray, n: int = 2000, seed: int = 0) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    means = rng.choice(x, (n, len(x))).mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def run(split_name: str, arm_names: list[str], dry_run: bool = False) -> pd.DataFrame:
    r = Retriever()  # graph arms connect to HydraDB only on a retrieval-cache miss
    g = data.golden().set_index("id").loc[split.ids(split_name)]
    rows = []
    for name in arm_names:
        for qid, q in g.iterrows():
            evidence, retrieval_s = r.retrieve(name, q["query"])
            if dry_run:
                kept = budget(evidence)
                rows.append({"arm": name, "id": qid, "task_type": q["task_type"], "retrieval_s": retrieval_s,
                             "evidence": len(kept), "prompt_chars": len(SYSTEM) + len(q["query"]) + len(render(kept))})
                continue
            a = answer(q["query"], evidence)
            rows.append({
                "arm": name, "id": qid, "task_type": q["task_type"],
                "latency_s": retrieval_s + a.reply.latency_s, "cost_usd": a.reply.cost_usd,
                "input_tokens": a.reply.input_tokens, "parse_error": a.parse_error,
                "answer": a.answer, "cited": a.cited_circulars, "abstain_pred": a.abstain,
                **score(q, a),
            })
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    ap.add_argument("--arms", nargs="+", default=["hybrid_rerank", "hybrid_rerank_inforce", "graph_supersession"])
    ap.add_argument("--tag", default="", help="suffix for the result files, e.g. _extra")
    ap.add_argument("--dry-run", action="store_true", help="build prompts only; no LLM call; print size and cost estimate")
    args = ap.parse_args()
    df = run(args.split, args.arms, args.dry_run)
    if args.dry_run:
        from ..llm import PRICE_IN, PRICE_OUT

        est = df.groupby("arm").agg(q=("id", "count"), evidence=("evidence", "mean"), prompt_chars=("prompt_chars", "mean"),
                                    retrieval_p50_s=("retrieval_s", "median"))
        est["est_usd_per_q"] = est["prompt_chars"] / 4 * PRICE_IN / 1e6 + 300 * PRICE_OUT / 1e6
        print(est.round(4).to_string())
        return
    REPORTS.mkdir(exist_ok=True)
    tag = f"{args.split}{'' if not SEED else f'_seed{SEED}'}{args.tag}"
    df.to_json(REPORTS / f"answers_{tag}_rows.jsonl", orient="records", lines=True)
    summary = {}
    for arm, d in df.groupby("arm"):
        lo, hi = bootstrap_ci(d["correct"].to_numpy())
        summary[arm] = {
            "accuracy": d["correct"].mean(), "ci95": [lo, hi],
            "cost_per_q_usd": d["cost_usd"].mean(),
            "p50_s": d["latency_s"].median(), "p95_s": d["latency_s"].quantile(0.95),
            "by_task": d.groupby("task_type")["correct"].mean().round(3).to_dict(),
        }
    out = {"model": MODEL, "seed": SEED, "split": args.split, "n": int(df["id"].nunique()), "arms": summary,
           "paired_vs_graph": paired("graph_supersession", df)}
    write_atomic(REPORTS / f"answers_{tag}.json", json.dumps(out, indent=1, default=float))
    print(json.dumps(out, indent=1, default=lambda v: round(float(v), 4)))


if __name__ == "__main__":
    main()
