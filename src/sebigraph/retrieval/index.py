"""Chunk-level retrieval shared by every arm: BM25, dense, RRF fusion, cross-encoder rerank.

Every arm sees the same chunks (the dataset's own section-aware chunks) and the same
models. Indexes are built once and cached under data/index/.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import cached_property

import bm25s
import numpy as np
import pandas as pd
import Stemmer

from .. import data
from ..config import EMBED_MODEL, INDEX, RERANK_MODEL

EMBED_BATCH = int(os.environ.get("SEBIGRAPH_EMBED_BATCH", "16"))


def chunk_text(row) -> str:
    """Text indexed for a chunk: its header (circular number | subject | section) plus body."""
    return f"{row.context_header}\n{row.text}"


@dataclass
class Hit:
    chunk: int  # row index into Index.chunks
    score: float


class Index:
    def __init__(self) -> None:
        self.chunks: pd.DataFrame = data.chunks()
        self.texts: list[str] = [chunk_text(r) for r in self.chunks.itertuples()]
        self.circular: np.ndarray = self.chunks["circular_number"].to_numpy()
        INDEX.mkdir(parents=True, exist_ok=True)

    # ---- BM25 -----------------------------------------------------------------------------
    @cached_property
    def _stemmer(self):
        return Stemmer.Stemmer("english")

    @cached_property
    def bm25(self) -> bm25s.BM25:
        path = INDEX / "bm25"
        if (path / "params.index.json").exists():
            return bm25s.BM25.load(str(path))
        tokens = bm25s.tokenize(self.texts, stopwords="en", stemmer=self._stemmer, show_progress=False)
        model = bm25s.BM25()
        model.index(tokens, show_progress=False)
        model.save(str(path))
        return model

    def search_bm25(self, query: str, k: int = 100) -> list[Hit]:
        q = bm25s.tokenize([query], stopwords="en", stemmer=self._stemmer, show_progress=False)
        ids, scores = self.bm25.retrieve(q, k=k, show_progress=False)
        return [Hit(int(i), float(s)) for i, s in zip(ids[0], scores[0]) if s > 0]

    # ---- Dense ----------------------------------------------------------------------------
    @cached_property
    def _embedder(self):
        from fastembed import TextEmbedding

        threads = int(os.environ.get("SEBIGRAPH_EMBED_THREADS", "0")) or None
        return TextEmbedding(EMBED_MODEL, threads=threads)

    @cached_property
    def vectors(self) -> np.ndarray:
        path = INDEX / f"dense-{EMBED_MODEL.replace('/', '__')}.npy"
        if path.exists():
            return np.load(path)
        # Small batches: attention memory grows with batch x seq_len^2 and OOMs at 128.
        # Each block is saved as it finishes, so an interrupted build resumes where it stopped.
        # Texts are embedded in length order so each batch pads to similar lengths (much faster).
        parts_dir = INDEX / "dense-parts-sorted"
        parts_dir.mkdir(exist_ok=True)
        order = np.argsort([len(t) for t in self.texts], kind="stable")
        parts = []
        for start in range(0, len(order), 4096):
            part = parts_dir / f"{start:06d}.npy"
            if not part.exists():
                block = [self.texts[i] for i in order[start : start + 4096]]
                subs = []
                for j in range(0, len(block), 512):  # sub-blocks: resume granularity for the long tail
                    sub = parts_dir / f"{start:06d}.{j:04d}.sub.npy"
                    if not sub.exists():
                        emb = self._embedder.passage_embed(block[j : j + 512], batch_size=EMBED_BATCH)
                        np.save(sub, np.asarray(list(emb), dtype=np.float32))
                        print(f"dense {start + j + len(block[j : j + 512])}/{len(self.texts)}", flush=True)
                    subs.append(sub)
                np.save(part, np.concatenate([np.load(x) for x in subs]))
                for x in subs:
                    x.unlink()
            parts.append(np.load(part))
        vecs = np.empty((len(order), parts[0].shape[1]), dtype=np.float32)
        vecs[order] = np.concatenate(parts)
        vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
        np.save(path, vecs)
        return vecs

    def embed_query(self, query: str) -> np.ndarray:
        v = np.asarray(next(iter(self._embedder.query_embed([query]))), dtype=np.float32)
        return v / np.linalg.norm(v)

    def search_dense(self, query: str, k: int = 100) -> list[Hit]:
        scores = self.vectors @ self.embed_query(query)
        top = np.argpartition(-scores, k)[:k]
        top = top[np.argsort(-scores[top])]
        return [Hit(int(i), float(scores[i])) for i in top]

    # ---- Fusion and rerank ----------------------------------------------------------------
    @staticmethod
    def rrf(*lists: list[Hit], k: int = 100, c: int = 60) -> list[Hit]:
        fused: dict[int, float] = {}
        for hits in lists:
            for rank, h in enumerate(hits):
                fused[h.chunk] = fused.get(h.chunk, 0.0) + 1.0 / (c + rank + 1)
        return [Hit(i, s) for i, s in sorted(fused.items(), key=lambda x: -x[1])[:k]]

    def search_hybrid(self, query: str, k: int = 100) -> list[Hit]:
        return self.rrf(self.search_bm25(query, k), self.search_dense(query, k), k=k)

    @cached_property
    def _reranker(self):
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        return TextCrossEncoder(RERANK_MODEL)

    def rerank(self, query: str, hits: list[Hit], top: int = 50) -> list[Hit]:
        cand = hits[:top]
        if not cand:
            return []
        scores = list(self._reranker.rerank(query, [self.texts[h.chunk] for h in cand], batch_size=32))
        reranked = sorted(zip(cand, scores), key=lambda x: -x[1])
        return [Hit(h.chunk, float(s)) for h, s in reranked] + hits[top:]

    # ---- Helpers --------------------------------------------------------------------------
    def circulars(self, hits: list[Hit]) -> list[str]:
        """Circular numbers in first-hit order (chunk ranking -> document ranking)."""
        seen: dict[str, None] = {}
        for h in hits:
            seen.setdefault(self.circular[h.chunk], None)
        return list(seen)
