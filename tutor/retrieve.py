"""Top-k cosine retrieval, plus an optional BM25 hybrid.

Vectors are stored already normalized, so cosine similarity is a dot product.
The handout and the deck often contain the same slide text. Those copies would
otherwise take two of the five slots, so a later copy of a kept passage is dropped
and the list is filled from further down.
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from functools import lru_cache

import numpy as np

from tutor import config

_WS = re.compile(r"\s+")


class Index:
    def __init__(self, strategy: str) -> None:
        folder = config.index_dir(strategy)
        if not (folder / "embeddings.npy").exists():
            raise SystemExit(
                f"No {strategy} index at {folder}. Run `uv run tutor index --strategy {strategy}`."
            )
        self.strategy = strategy.upper()
        self.vectors = np.load(folder / "embeddings.npy")
        self.chunks = [
            json.loads(line)
            for line in (folder / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        self.model_name = meta["model"]
        if len(self.chunks) != len(self.vectors):
            raise SystemExit(f"Index {folder} is inconsistent. Rebuild it.")

    def search(self, query: str, k: int, hybrid: bool = False, dedup: bool = True) -> list[dict]:
        if hybrid:
            return self._hybrid(query, k, dedup=dedup)
        scores = self._dense_scores(query)
        return self._pack(scores, k, dedup=dedup)

    def _dense_scores(self, query: str) -> np.ndarray:
        prefix = config.BGE_QUERY_PREFIX if "bge" in self.model_name.lower() else ""
        vector = _encoder(self.model_name).encode(
            [prefix + query], normalize_embeddings=True
        )
        vector = np.asarray(vector[0], dtype=np.float32)
        return self.vectors @ vector

    def _bm25_scores(self, query: str) -> np.ndarray:
        from rank_bm25 import BM25Okapi

        tokenized = _bm25_corpus(self.strategy)
        scores = tokenized.get_scores(_tokens(query))
        return np.asarray(scores, dtype=np.float32)

    def _hybrid(self, query: str, k: int, dedup: bool = True) -> list[dict]:
        """Reciprocal rank fusion of the dense list and the BM25 list."""
        dense_order = np.argsort(-self._dense_scores(query))
        bm25_order = np.argsort(-self._bm25_scores(query))
        fused = np.zeros(len(self.chunks), dtype=np.float32)
        rrf_k = 60
        for rank, idx in enumerate(dense_order[: max(k * 5, 20)]):
            fused[idx] += 1.0 / (rrf_k + rank + 1)
        for rank, idx in enumerate(bm25_order[: max(k * 5, 20)]):
            fused[idx] += 1.0 / (rrf_k + rank + 1)
        return self._pack(fused, k, dedup=dedup)

    def _pack(self, scores: np.ndarray, k: int, dedup: bool = True) -> list[dict]:
        k = min(k, len(self.chunks))
        # Wider than k so a dropped duplicate can be replaced by the next passage.
        pool = min(len(self.chunks), max(k * 3, 15) if dedup else k)
        order = np.argsort(-scores)[:pool]
        hits = []
        for idx in order:
            chunk = dict(self.chunks[int(idx)])
            chunk["score"] = float(scores[int(idx)])
            if dedup and any(same_passage(chunk["text"], kept["text"]) for kept in hits):
                continue
            hits.append(chunk)
            if len(hits) >= k:
                break
        return hits


@lru_cache(maxsize=1)
def _encoder(model_name: str):
    import os

    from sentence_transformers import SentenceTransformer

    # Queries should use the model downloaded during indexing, not call the Hub.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    return SentenceTransformer(model_name)


def _tokens(text: str) -> list[str]:
    # Split "BM25:" and "TF-IDF" into bm25, tf, idf. A raw split keeps the colon.
    return re.findall(r"[a-z0-9]+", text.lower())


def _norm_passage(text: str) -> str:
    return _WS.sub(" ", text).strip().lower()


def same_passage(left: str, right: str) -> bool:
    """True when two chunks are the same slide, including a handout copy of a deck page.

    A short string contained in a long page is not enough. The shorter text has to
    be most of the longer one, or the two openings have to match closely. That is
    the same test the page collapser uses for animation builds.
    """
    a = _norm_passage(left)
    b = _norm_passage(right)
    if len(a) < 40 or len(b) < 40:
        return False
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if shorter in longer and len(shorter) >= 0.8 * len(longer):
        return True
    return SequenceMatcher(None, a[:1200], b[:1200]).ratio() >= 0.92


@lru_cache(maxsize=2)
def _bm25_corpus(strategy: str):
    from rank_bm25 import BM25Okapi

    index = load(strategy)
    tokenized = [_tokens(c["text"]) for c in index.chunks]
    return BM25Okapi(tokenized)


@lru_cache(maxsize=2)
def load(strategy: str) -> Index:
    return Index(strategy)
