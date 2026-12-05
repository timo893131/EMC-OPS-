"""Chunking of knowledge documents and debug cases, and the hybrid search index."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from emc_labops.db.models import Case
from emc_labops.rag.retrieve import BM25, Embedder, Hit, VectorStore, rrf

log = logging.getLogger("emc_labops")

Kind = Literal["note", "case"]
FusionMethod = Literal["rrf", "convex", "lexical", "dense"]


@dataclass(frozen=True)
class Fusion:
    """How the BM25 and dense rankings are combined (hybrid mode only).

    * ``rrf``: weighted reciprocal rank fusion, ``lexical_weight / (k + rank_bm25) +
      1 / (k + rank_dense)``; only ranks count, not how far apart the scores are.
    * ``convex``: ``alpha * bm25 / max(bm25) + (1 - alpha) * min-max(cosine)``; uses the
      score margins, so a clearly better lexical match is not overruled by a slightly
      higher cosine.
    * ``lexical`` / ``dense``: one ranking only (ablations); cosines are still computed for
      the grounding check.
    """

    method: FusionMethod = "rrf"
    rrf_k: int = 60
    lexical_weight: float = 1.0
    alpha: float = 0.5


DOC_SUFFIXES = {".md", ".markdown", ".txt", ".pdf"}


@dataclass(frozen=True)
class Chunk:
    source: str  # citation key: path relative to the knowledge dir, or a case id
    kind: Kind
    title: str  # document title or case title
    section: str  # heading / page label ("" for a whole case)
    text: str

    @property
    def label(self) -> str:
        return f"{self.source} § {self.section}" if self.section else self.source


_HEADING = re.compile(r"^(#{1,3})\s+(.*)$")


def chunk_markdown(source: str, text: str, max_chars: int = 1200) -> list[Chunk]:
    """One chunk per ``##``/``###`` section; the ``#`` title is prefixed for context."""
    title = source
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in text.splitlines():
        m = _HEADING.match(line)
        if m and len(m.group(1)) == 1 and title == source:
            title = m.group(2).strip()
        elif m:
            sections.append((m.group(2).strip(), []))
        else:
            sections[-1][1].append(line)
    out = []
    for heading, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        for part in _split(body, max_chars):
            out.append(Chunk(source, "note", title, heading, part))
    return out


def _split(body: str, max_chars: int) -> list[str]:
    if len(body) <= max_chars:
        return [body]
    parts, cur = [], ""
    for para in body.split("\n\n"):
        if cur and len(cur) + len(para) > max_chars:
            parts.append(cur.strip())
            cur = ""
        cur += para + "\n\n"
    if cur.strip():
        parts.append(cur.strip())
    return parts


def chunk_pdf(source: str, path: Path) -> list[Chunk]:
    from pypdf import PdfReader

    reader = PdfReader(path)
    title = str((reader.metadata or {}).get("/Title") or path.stem)
    out = []
    for n, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            out.append(Chunk(source, "note", title, f"p.{n}", text))
    return out


def load_documents(knowledge_dir: Path) -> list[Chunk]:
    """Markdown / text / PDF files below ``knowledge_dir`` (README files are skipped)."""
    if not knowledge_dir.is_dir():
        return []
    out: list[Chunk] = []
    for path in sorted(knowledge_dir.rglob("*")):
        if path.suffix.lower() not in DOC_SUFFIXES or not path.is_file():
            continue
        if path.stem.lower() == "readme":
            continue
        source = path.relative_to(knowledge_dir).as_posix()
        try:
            if path.suffix.lower() == ".pdf":
                out.extend(chunk_pdf(source, path))
            else:
                out.extend(chunk_markdown(source, path.read_text(encoding="utf-8")))
        except Exception:
            log.exception("skipping unreadable knowledge file", extra={"path": source})
    return out


def chunks_from_case(c: Case) -> Chunk:
    freqs = ", ".join(f"{f / 1e6:g} MHz" for f in c.freq_hz_list)
    delta = "" if c.result_delta_db is None else f"Result: {float(c.result_delta_db):+.1f} dB"
    lines = [
        f"Symptom: {c.symptom}",
        f"Test type: {c.test_type}" + (f"; frequencies: {freqs}" if freqs else ""),
        f"Suspected source: {c.suspected_source}",
        f"Hypothesis: {c.hypothesis}",
        f"Actions: {c.actions}",
        delta,
        f"Tags: {', '.join(c.tags)}" if c.tags else "",
        f"摘要：{c.summary_zh}" if c.summary_zh else "",
    ]
    text = "\n".join(line for line in lines if line and not line.endswith(": "))
    return Chunk(c.case_id, "case", c.title, "", text)


class KnowledgeIndex:
    """BM25 over all chunks, plus a Qdrant vector index when an embedder is given."""

    def __init__(
        self,
        chunks: Sequence[Chunk],
        embedder: Embedder | None = None,
        fusion: Fusion | None = None,
    ):
        self.chunks = list(chunks)
        self.fusion = fusion or Fusion()
        texts = [f"{c.title}\n{c.section}\n{c.text}" for c in self.chunks]
        self.bm25 = BM25(texts)
        self.vectors = VectorStore(embedder, texts) if embedder is not None else None
        self.embedder_name = embedder.name if embedder is not None else None

    @property
    def mode(self) -> str:
        return "hybrid" if self.vectors is not None else "bm25"

    def search(self, query: str, top_k: int = 5, kinds: Iterable[Kind] | None = None) -> list[Hit]:
        if not self.chunks or not query.strip():
            return []
        allowed = set(kinds) if kinds is not None else None
        ok = [allowed is None or c.kind in allowed for c in self.chunks]
        depth = max(top_k * 4, 20)

        lex = self.bm25.scores(query)
        lex_rank = sorted((i for i, s in enumerate(lex) if s > 0 and ok[i]), key=lambda i: -lex[i])
        rankings = [lex_rank[:depth]]
        cos: dict[int, float] = {}
        if self.vectors is not None:
            dense = [(i, s) for i, s in self.vectors.search(query, len(self.chunks)) if ok[i]]
            cos = dict(dense)
            rankings.append([i for i, _ in dense[:depth]])

        fused = self._fuse(lex, cos, rankings) if self.vectors is not None else rrf(rankings)
        order = sorted(fused, key=lambda i: (-fused[i], i))[:top_k]
        return [
            Hit(i, fused[i], self.bm25.coverage(query, i), cos.get(i) if self.vectors else None)
            for i in order
        ]

    def _fuse(
        self, lex: list[float], cos: dict[int, float], rankings: list[list[int]]
    ) -> dict[int, float]:
        f = self.fusion
        if f.method == "rrf":
            return rrf(rankings, k=f.rrf_k, weights=[f.lexical_weight, 1.0])
        if f.method == "lexical":
            return {i: lex[i] for i in rankings[0]}
        if f.method == "dense":
            return {i: cos[i] for i in rankings[1]}
        # convex combination of normalised scores over the candidate pool
        pool = set(rankings[0]) | set(rankings[1])
        top_lex = max((lex[i] for i in pool), default=0.0) or 1.0
        lo, hi = min(cos[i] for i in pool), max(cos[i] for i in pool)
        span = (hi - lo) or 1.0
        return {i: f.alpha * lex[i] / top_lex + (1 - f.alpha) * (cos[i] - lo) / span for i in pool}
