#!/usr/bin/env bash
# Start HydraDB on loopback (usage reporting off), load the graph, serve the app on :7860.
set -euo pipefail
cd /app
/opt/venv/bin/python -c "import secrets;print(secrets.token_hex(24))" > /app/.hydradb/auth-token
CLOUD_PROVIDER=local LOCAL_PATH=/data GRAPH_NAMESPACE=default GRAPH_ID=default \
GRAPH_CELL_ID=cell-0 GRAPH_CELLS=cell-0 GRAPH_NODE_ID=node-0 \
GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
GRAPH_AUTH_TOKEN_FILE=/app/.hydradb/auth-token GRAPH_ALLOW_PLAINTEXT=true GRAPH_USAGE_REPORT_ENABLED=false \
  /usr/local/bin/graph-node &
GRAPH_PID=$!
trap 'kill "$GRAPH_PID" 2>/dev/null' EXIT
for _ in $(seq 120); do
  curl -fsS http://127.0.0.1:9090/readyz >/dev/null 2>&1 && break
  kill -0 "$GRAPH_PID" 2>/dev/null || { echo "graph-node exited during startup" >&2; exit 1; }
  sleep 1
done
curl -fsS http://127.0.0.1:9090/readyz >/dev/null || { echo "HydraDB not ready after 120 s" >&2; exit 1; }
echo "HydraDB ready"
/opt/venv/bin/python -m sebigraph.graph.build --store hydradb
# Pilot requests and the daily spend: on HF persistent storage only when /data is a real mount (the image itself
# creates /data for HydraDB, so -d is not enough). Without it both reset on restart: set SEBIGRAPH_CONTACT (a Space
# variable) so the pilot button becomes an email link instead.
if grep -qs ' /data ' /proc/mounts; then
  mkdir -p /data/sebigraph
  export SEBIGRAPH_PILOT_FILE="${SEBIGRAPH_PILOT_FILE:-/data/sebigraph/pilot_requests.jsonl}"
  export SEBIGRAPH_SPEND_FILE="${SEBIGRAPH_SPEND_FILE:-/data/sebigraph/spend.json}"
fi
# One proxy (HF Spaces) in front; fresh model replies go outside the committed benchmark cache.
export SEBIGRAPH_PROXY_HOPS="${SEBIGRAPH_PROXY_HOPS:-1}" SEBIGRAPH_CACHE_WRITE="${SEBIGRAPH_CACHE_WRITE:-/tmp/llm_cache}"
# uvicorn runs in the foreground (not exec) so the EXIT trap stops graph-node when the app stops.
/opt/venv/bin/uvicorn sebigraph.web.server:app --host 0.0.0.0 --port 7860
