# Runbook

Every `make` target is a single `uv run` line; on a machine without make, run the lines directly.

```bash
uv sync                                              # environment
uv run python -m sebigraph.cli data                  # download + verify the pinned dataset files
uv run python -m sebigraph.cli split                 # verify the dev/test split against data/split.json
scripts/hydradb_up.sh                                # HydraDB 0.5.0 in Docker, on loopback
uv run python -m sebigraph.graph.build               # circular text -> SelfGraph -> HydraDB
uv run python -m sebigraph.eval.edge_eval            # edge precision/recall against the lineage table
uv run python -m sebigraph.eval.retrieval_eval --split dev        # retrieval metrics, no LLM
uv run python -m sebigraph.eval.answer_eval --split dev --dry-run # prompt size and estimated cost
uv run pytest -q
```

Dense index (CPU, about an hour from scratch; resumable from `data/index/dense-parts-sorted`):

```bash
SEBIGRAPH_EMBED_BATCH=8 SEBIGRAPH_EMBED_THREADS=4 \
  uv run python -c "from sebigraph.retrieval.index import Index; Index().vectors"
```

Fresh model calls (`make eval` replays the committed replies and needs no key):

```bash
SEBIGRAPH_ALLOW_LLM=1 OPENAI_API_KEY=... uv run python -m sebigraph.eval.answer_eval --split dev
SEBIGRAPH_CACHE=only uv run python -m sebigraph.eval.answer_eval --split test   # replay only
```

Environment: `SEBIGRAPH_ALLOW_LLM`, `SEBIGRAPH_CACHE` (use|refresh|only), `SEBIGRAPH_GRAPH_STORE`
(hydradb|kuzu), `SELFGRAPH_URI`, `SELFGRAPH_AUTH`, `SEBIGRAPH_EMBED_BATCH`, `SEBIGRAPH_EMBED_THREADS`,
`SEBIGRAPH_EMBED_MODEL`, `SEBIGRAPH_RERANK_MODEL`.

Web app: `uv run uvicorn sebigraph.web.server:app` (full: HydraDB + index), or
`SEBIGRAPH_MODE=lite uv run uvicorn sebigraph.web.server:app` (graph snapshot only, as on Vercel).
Refresh the snapshot after a graph change: `uv run python -m sebigraph.web.snapshot` (then `--verify`).
