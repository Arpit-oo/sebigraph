# Every reported number is rerun by these targets.
# Windows without make: run the same `uv run ...` lines directly (see docs/runbook.md).

PY = uv run python -m
ARMS = dense hybrid_rerank hybrid_rerank_inforce graph_supersession graph_supersession_nolines

.PHONY: setup data split hydradb graph extract edges retrieval eval eval-full eval-pending audit eval-retrieve eval-fresh dev test lint web space parity

setup:
	uv sync

data:
	$(PY) sebigraph.cli data

split:
	$(PY) sebigraph.cli split

# Local HydraDB node (Docker, loopback only, usage reporting off).
hydradb:
	bash scripts/hydradb_up.sh

# Supersession graphs into HydraDB, one namespace per edge source (~10 s each, no LLM):
# rules (circular text), selfgraph (committed SelfGraph extraction), metadata (dataset field, upper bound).
graph: hydradb
	$(PY) sebigraph.graph.build --edges rules
	$(PY) sebigraph.graph.build --edges selfgraph
	$(PY) sebigraph.graph.build --edges metadata

# Re-run SelfGraph LLM extraction (needs OPENAI_API_KEY; writes benchmark/selfgraph_edges.json).
extract:
	SEBIGRAPH_ALLOW_LLM=1 $(PY) sebigraph.graph.extract

# Our SUPERSEDES edges scored against the dataset's lineage table.
edges:
	$(PY) sebigraph.eval.edge_eval

# LLM-free: circular-level recall/MRR/leakage for every retrieval arm.
retrieval: graph
	$(PY) sebigraph.eval.retrieval_eval --split test

# Every number that needs no graph server, replayed offline from committed caches ($0, no key, no Docker):
# v1 headline, post-v1 checks, seed-1 replicate, label audit, keyword check, edge precision/recall and the
# test-freeze integrity check. Then the README results block is regenerated, and the target FAILS if any
# committed result file or README number changed.
eval:
	SEBIGRAPH_RETRIEVAL_CACHE=1 SEBIGRAPH_CACHE=only $(PY) sebigraph.eval.answer_eval --split test --arms $(ARMS)
	SEBIGRAPH_RETRIEVAL_CACHE=1 SEBIGRAPH_CACHE=only $(PY) sebigraph.eval.answer_eval --split test --tag _postv1 --arms hybrid_rerank_more graph_metadata hybrid_rerank graph_supersession
	SEBIGRAPH_SEED=1 SEBIGRAPH_RETRIEVAL_CACHE=1 SEBIGRAPH_CACHE=only $(PY) sebigraph.eval.answer_eval --split test --arms hybrid_rerank graph_supersession
	uv run python benchmark/scripts/label_audit.py
	uv run python benchmark/scripts/keyword_check.py
	uv run python benchmark/scripts/all260.py
	$(PY) sebigraph.eval.edge_eval
	uv run python benchmark/scripts/write_results.py
	git diff --exit-code --stat -- README.md benchmark/results

# The numbers that need the live graph (HydraDB up, `make graph` done): LLM-free retrieval metrics, the
# LLM-free current-law check, and evidence parity (live retrieval + graph == the evidence `make eval` replays).
eval-full: eval graph   # live retrieval + HydraDB; log in benchmark/logs/eval_full.log
	bash benchmark/scripts/eval_full.sh
	git diff --exit-code --stat -- benchmark/results

# Post-hoc secondary analyses only (also part of `make eval`).
audit:
	uv run python benchmark/scripts/label_audit.py
	uv run python benchmark/scripts/keyword_check.py
	uv run python benchmark/scripts/all260.py

# Re-runs retrieval (needs `make graph`), replays LLM replies from cache; fails on a prompt change.
eval-retrieve: graph
	SEBIGRAPH_CACHE=only $(PY) sebigraph.eval.answer_eval --split test --arms $(ARMS)

# Re-calls the LLM. Sends prompts to the provider; needs OPENAI_API_KEY.
eval-fresh: graph
	SEBIGRAPH_ALLOW_LLM=1 SEBIGRAPH_CACHE=refresh $(PY) sebigraph.eval.answer_eval --split test --arms $(ARMS)

# Round-3 pre-registered arms (docs/decisions.md). Sends prompts to the provider; needs a key and budget.
eval-pending: graph
	SEBIGRAPH_ALLOW_LLM=1 SEBIGRAPH_RETRIEVAL_CACHE=1 $(PY) sebigraph.eval.answer_eval --split test --tag _round3 \
	  --arms graph_depth1 hybrid_rerank_status hybrid_rerank graph_supersession

dev:
	SEBIGRAPH_RETRIEVAL_CACHE=1 SEBIGRAPH_CACHE=only $(PY) sebigraph.eval.answer_eval --split dev \
	  --arms hybrid_rerank hybrid_rerank_inforce graph_supersession graph_supersession_after

test:
	uv run pytest -q

lint:
	uv run ruff check .

# The product: web app on http://127.0.0.1:8000 (needs `make graph`; answers need SEBIGRAPH_ALLOW_LLM=1 + key).
web:
	SEBIGRAPH_CACHE_WRITE=data/web_llm_cache uv run uvicorn sebigraph.web.server:app --host 127.0.0.1 --port 8000

# Site evidence == benchmark evidence, on dev questions (needs `make web` running).
parity:
	uv run python benchmark/scripts/web_parity.py 10

# Hugging Face Space image: stage deploy/_space, build and run it locally on :7860.
space:
	uv run python deploy/stage.py
	docker build -t sebigraph-space deploy/_space
	docker run --rm -p 127.0.0.1:7860:7860 -e OPENAI_API_KEY sebigraph-space
