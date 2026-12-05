"""Lexical (BM25) and optional dense (embedding) retrieval, fused with RRF.

BM25 is implemented here so the core works offline with no model files.
Chinese text has no spaces, so CJK runs are indexed as character bigrams;
latin words and numbers are indexed as lower-case tokens.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

log = logging.getLogger("emc_labops")

_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?|[㐀-鿿豈-﫿]+")
_CJK = re.compile(r"[㐀-鿿豈-﫿]")
# English function words (a standard short list; domain words are kept)
_STOP = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "done",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "may",
        "me",
        "might",
        "my",
        "no",
        "not",
        "of",
        "on",
        "or",
        "our",
        "should",
        "so",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "to",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
    }
)

_STOP_CJK = frozenset(
    "的了嗎呢吧啊是在和與及或也都就要會能可請問我你他她它們這那個些什麼怎如何為甚哪有沒該應"
)


def tokenize(text: str) -> list[str]:
    out: list[str] = []
    for m in _TOKEN.finditer(text.lower()):
        tok = m.group()
        if _CJK.match(tok):
            if len(tok) == 1:
                out.append(tok)
            else:
                out.extend(tok[i : i + 2] for i in range(len(tok) - 1))
        elif tok not in _STOP:
            out.append(tok)
    return out


class BM25:
    def __init__(self, docs: Sequence[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tfs = [Counter(tokenize(d)) for d in docs]
        self.lens = [sum(tf.values()) for tf in self.tfs]
        self.avgdl = (sum(self.lens) / len(self.lens)) if self.lens else 0.0
        df: Counter[str] = Counter()
        for tf in self.tfs:
            df.update(tf.keys())
        n = len(self.tfs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        # idf of a term that occurs nowhere: the largest possible value
        self.max_idf = math.log(1 + (n + 0.5) / 0.5)

    def scores(self, query: str) -> list[float]:
        q = set(tokenize(query))
        out = []
        for tf, dl in zip(self.tfs, self.lens, strict=True):
            s = 0.0
            for t in q:
                f = tf.get(t)
                if f:
                    norm = self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1))
                    s += self.idf[t] * f * (self.k1 + 1) / (f + norm)
            out.append(s)
        return out

    def coverage(self, query: str, i: int) -> float:
        """Weighted share of the query that document ``i`` covers (0..1).

        Unlike a raw BM25 score this is comparable across queries, so it serves
        as the "is there any grounding at all" threshold. Units are latin words
        (weight idf; unknown words get the maximum idf) and CJK characters
        (covered if either bigram containing the character occurs in the
        document; weight = idf of its best known bigram). Counting characters
        rather than bigrams stops word-boundary bigrams such as "後如" from
        diluting coverage. Function characters (的, 嗎, 怎, 如何…) are ignored.
        """
        units = self._units(query)
        total = sum(w for w, _ in units)
        if total == 0:
            return 0.0
        tf = self.tfs[i]
        return sum(w for w, alts in units if any(a in tf for a in alts)) / total

    def _units(self, query: str) -> list[tuple[float, list[str]]]:
        out: list[tuple[float, list[str]]] = []
        for m in _TOKEN.finditer(query.lower()):
            tok = m.group()
            if not _CJK.match(tok):
                if tok not in _STOP:
                    out.append((self.idf.get(tok, self.max_idf), [tok]))
                continue
            if len(tok) == 1:
                grams = [[tok]]
            else:
                bi = [tok[k : k + 2] for k in range(len(tok) - 1)]
                grams = [bi[max(j - 1, 0) : j + 1] for j in range(len(tok))]
            for ch, alts in zip(tok, grams, strict=True):
                if ch in _STOP_CJK:
                    continue
                known = [self.idf[g] for g in alts if g in self.idf]
                out.append((max(known) if known else 0.5 * self.max_idf, alts))
        return out


class Embedder(Protocol):
    name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class FastEmbedEmbedder:
    """Local ONNX sentence embedder (fastembed); no network once the files exist."""

    MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    def __init__(self, model_dir: Path):
        from fastembed import TextEmbedding

        self.name = model_dir.name
        self._model = TextEmbedding(
            model_name=self.MODEL, specific_model_path=str(model_dir), lazy_load=False
        )

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.embed(list(texts))]


def load_embedder(model_dir: Path | None) -> Embedder | None:
    """The local embedder if its files are present, else ``None`` (BM25-only mode)."""
    if model_dir is None or not (model_dir / "model_optimized.onnx").exists():
        return None
    try:
        return FastEmbedEmbedder(model_dir)
    except Exception:  # pragma: no cover - broken model files / missing runtime
        log.exception("embedding model could not be loaded; using BM25 only")
        return None


class VectorStore:
    """Qdrant in local (embedded, in-memory) mode: no server process needed."""

    COLLECTION = "knowledge"

    def __init__(self, embedder: Embedder, docs: Sequence[str]):
        from qdrant_client import QdrantClient, models

        self.embedder = embedder
        self.client = QdrantClient(location=":memory:")
        vecs = embedder.embed(docs) if docs else []
        dim = len(vecs[0]) if vecs else 1
        self.client.create_collection(
            self.COLLECTION,
            vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE),
        )
        if vecs:
            self.client.upsert(
                self.COLLECTION,
                points=[models.PointStruct(id=i, vector=v) for i, v in enumerate(vecs)],
            )

    def search(self, query: str, limit: int) -> list[tuple[int, float]]:
        [qv] = self.embedder.embed([query])
        res = self.client.query_points(self.COLLECTION, query=qv, limit=limit)
        return [(int(p.id), float(p.score)) for p in res.points]


@dataclass(frozen=True)
class Hit:
    index: int  # position in the index's chunk list
    score: float  # fused RRF score (ranking only)
    coverage: float  # IDF-weighted query-term coverage, 0..1
    cosine: float | None  # dense similarity, None in BM25-only mode


def rrf(
    rankings: Sequence[Sequence[int]], k: int = 60, weights: Sequence[float] | None = None
) -> dict[int, float]:
    """Reciprocal rank fusion: sum of weight / (k + rank) over the ranked lists."""
    fused: dict[int, float] = {}
    for n, ranking in enumerate(rankings):
        w = 1.0 if weights is None else weights[n]
        for rank, i in enumerate(ranking, start=1):
            fused[i] = fused.get(i, 0.0) + w / (k + rank)
    return fused
