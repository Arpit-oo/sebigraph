#!/usr/bin/env bash
# Local HydraDB node for sebigraph. Loopback only, usage reporting OFF (nothing leaves the machine).
set -e
cd "$(dirname "$0")/.."
mkdir -p .hydradb/store
[ -f .hydradb/auth-token ] || python -c "import secrets;print(secrets.token_hex(24))" > .hydradb/auth-token
docker rm -f hydradb >/dev/null 2>&1 || true
MSYS_NO_PATHCONV=1 docker run -d --name hydradb \
  -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
  -v "$(pwd -W 2>/dev/null || pwd)/.hydradb/store:/data" \
  -v "$(pwd -W 2>/dev/null || pwd)/.hydradb/auth-token:/run/secrets/auth-token:ro" \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data \
  -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 \
  -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
  -e GRAPH_USAGE_REPORT_ENABLED=false \
  "${HYDRADB_IMAGE:-ghcr.io/hydra-db/hydradb:0.5.0}" >/dev/null
until curl -fsS http://127.0.0.1:9090/readyz >/dev/null 2>&1; do sleep 2; done
echo "HydraDB ready on bolt://127.0.0.1:7687"
