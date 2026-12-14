#!/usr/bin/env bash
# The live (non-replay) checks behind `make eval-full`, logged to benchmark/logs/eval_full.log.
# Needs the dense index and HydraDB up (scripts/hydradb_up.sh). Takes ~20-30 min on a laptop CPU.
set -o pipefail
log=benchmark/logs/eval_full.log
mkdir -p benchmark/logs
{
  echo "# eval-full, started $(date -Iseconds), HEAD $(git rev-parse --short HEAD)"
  echo "## retrieval_eval --split test"; SEBIGRAPH_RETRIEVAL_CACHE=1 uv run python -m sebigraph.eval.retrieval_eval --split test; echo "exit=$?"
  echo "## current_law_check"; uv run python benchmark/scripts/current_law_check.py; echo "exit=$?"
  echo "## evidence_parity graph_supersession"; uv run python benchmark/scripts/evidence_parity.py graph_supersession | tee benchmark/results/evidence_parity.txt; echo "exit=$?"
  echo "## results drift vs committed (latency columns ignored: wall-clock varies run to run)"
  uv run python benchmark/scripts/drift_check.py; echo "exit=$?"
  echo "# finished $(date -Iseconds)"
} 2>&1 | grep -v "UserWarning\|FutureWarning\|warnings.warn\|^Fetching" > "$log"
