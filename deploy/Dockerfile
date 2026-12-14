# One container for the hosted demo (Hugging Face Spaces, Docker SDK, port 7860):
# HydraDB 0.5.0 (official image) + the SEBIGraph web app. The graph is rebuilt from the
# circular text into HydraDB at every start (~10 s); retrieval indexes are baked in.
FROM ghcr.io/hydra-db/hydradb:0.5.0

USER root
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11.4 /uv /usr/local/bin/uv

ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy \
    FASTEMBED_CACHE_PATH=/app/models HF_HUB_OFFLINE=0 \
    SEBIGRAPH_ALLOW_LLM=1 SEBIGRAPH_GRAPH_STORE=hydradb SELFGRAPH_URI=bolt://127.0.0.1:7687 \
    SEBIGRAPH_EMBED_THREADS=2 PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv python install 3.12 && uv sync --frozen --no-dev
# Download the two small ONNX models once, at build time.
RUN /opt/venv/bin/python -c "from fastembed import TextEmbedding; from fastembed.rerank.cross_encoder import TextCrossEncoder; \
TextEmbedding('BAAI/bge-small-en-v1.5'); TextCrossEncoder('Xenova/ms-marco-MiniLM-L-6-v2')"
ENV HF_HUB_OFFLINE=1

COPY data ./data
COPY benchmark ./benchmark
COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh && mkdir -p /data /app/.hydradb /var/cache/slatedb /tmp/graph && chown -R 1000:1000 /app /data /var/cache/slatedb /tmp/graph

USER 1000
EXPOSE 7860
ENTRYPOINT []
CMD ["/app/start.sh"]
