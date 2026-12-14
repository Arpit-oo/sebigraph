"""Paths and pinned inputs. Every number in benchmark/results/ is derived from these."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
INDEX = DATA / "index"
BENCH = ROOT / "benchmark"  # harness: caches, results, scripts
CACHE = BENCH / "llm_cache"  # committed so `make eval` replays without a key
REPORTS = BENCH / "results"

# Hugging Face dataset, pinned to an exact commit so the corpus and gold never drift.
HF_DATASET = "opnsrcntrbtrian/sebi-circulars"
HF_REVISION = "421b59bf7460c548983f33df5e42ceefebb023df"
HF_FILES = {
    "corpus": "corpus/corpus.parquet",
    "chunks": "chunks/chunks.parquet",
    "lineage": "lineage/lineage.parquet",
    "golden": "golden_v7/golden_v7.parquet",
    "citations": "citation-normalization/citation-normalization.parquet",
}

# Same retrieval models for every arm.
EMBED_MODEL = os.environ.get("SEBIGRAPH_EMBED_MODEL", "BAAI/bge-small-en-v1.5")
RERANK_MODEL = os.environ.get("SEBIGRAPH_RERANK_MODEL", "Xenova/ms-marco-MiniLM-L-6-v2")

SPLIT_SEED = 20261213
DEV_FRACTION = 0.25


def write_atomic(path: Path, text: str) -> None:
    """Write via a temp file and rename, so readers (and resumed runs) never see half a file."""
    import threading

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
