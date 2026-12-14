# Benchmark harness

This folder reruns every number in the top-level README. The code it runs is the same package
the web app uses (`src/sebigraph/`). What lives here is the evidence and the results.

## What is measured

- **Corpus:** SEBI circulars, [opnsrcntrbtrian/sebi-circulars](https://huggingface.co/datasets/opnsrcntrbtrian/sebi-circulars)
  (CC BY 4.0). It has 728 circulars and 78,585 chunks, pinned to revision `421b59bf`. Every file's SHA-256 is in
  `data/raw/MANIFEST.json`.
- **Questions:** `golden_v7`, the dataset's published gold set: 260 questions, each with its gold circulars,
  required strings, must-not-cite circulars and abstention labels.
- **Split:** `data/split.json` holds 65 dev and 195 test questions. It is stratified by task type with seed
  20261213 and stores the gold file's hash. It was written before any tuning, and `make split` fails if it
  would change.
- **Systems:** every system gets the same chunks, models, prompt and evidence budget (12 chunks / 3,000
  tokens):
  - `dense`
  - `hybrid_rerank`, the strongest vector setup
  - `hybrid_rerank_inforce`, which uses the dataset's own superseded flag
  - `graph_supersession`, which is ours
  - `graph_supersession_nolines`, an ablation without the path lines
- **Scoring:** deterministic, with no LLM judge (`src/sebigraph/eval/answer_eval.py`). An answer is
  correct only if all of these hold:
  - it abstains exactly when it should;
  - it contains the required strings;
  - it cites a gold circular;
  - it cites no must-not-cite circular.

  Each score comes with a 95% bootstrap CI. Each pair of systems is compared with a paired bootstrap and
  an exact McNemar test.
- **Cost and latency:** cost is provider token usage × list price ($0.40 / $1.60 per M tokens for
  `gpt-4.1-mini-2025-04-14`). Latency is retrieval plus model time, measured for each question.

## Protocol (anti-overtuning)

1. All design choices were made on the 65 dev questions only. These were the arm variants, the ordering
   mode, the evidence budget and the prompt.
2. The configuration (retrieval, graph, prompt, evidence budget) was then fixed and the test split was
   run once.
3. Nothing was changed after the test run to move a test number. Later commits are structural only:
   folder moves, the web app, and sharing the first stage between arms. After each one, `make eval`
   reproduces the same test numbers byte for byte (`results/answers_test.json`).
4. The label audit (`scripts/label_audit.py`) is a secondary, post-hoc analysis and is reported as such.

## Rerun

```bash
uv sync && make data split   # pinned files + split check
make eval                    # offline replay: no key, no Docker, no network, $0
make eval-retrieve           # recompute retrieval against HydraDB, replay model replies (fails on any prompt change)
make eval-fresh              # call the model again (needs OPENAI_API_KEY)
make edges audit             # edge precision/recall vs lineage table; label audit
```

## Contents

| Path | What |
|---|---|
| `retrieval_cache/<arm>/` | Evidence each system retrieved for each question, with its measured retrieval time |
| `llm_cache/` | Every model reply, keyed by a hash of the request, with token usage |
| `results/answers_test.json` | Headline table: accuracy, CI, cost, latency, results by task, paired tests |
| `results/answers_test_rows.jsonl` | One row per (question, system): answer, citations, each scoring check |
| `results/retrieval_test.json` | LLM-free retrieval metrics (recall@k, MRR, superseded leakage) |
| `results/edges.json` | Graph edges vs the dataset's lineage table (used only for scoring) |
| `results/label_audit_test.json` | Post-hoc label audit |
| `results/answers_dev*.json*` | Dev-split runs used for tuning |
| `scripts/` | Summaries, README table writer, label audit, store parity, web parity |
