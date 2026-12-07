"""Grounded answers: every answer carries citations, or it is a refusal."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from emc_labops.rag.index import Chunk, KnowledgeIndex
from emc_labops.rag.llm import LLM
from emc_labops.rag.retrieve import Hit, tokenize

REFUSAL = "資料庫中找不到依據"

SYSTEM_PROMPT = (
    "You answer EMC debugging questions for a test lab using ONLY the numbered excerpts "
    "provided. Answer in Traditional Chinese (keep technical terms in English where usual). "
    "Cite every claim with the excerpt number in square brackets, e.g. [1]. If the excerpts "
    f"do not contain the answer, reply exactly: {REFUSAL}"
)


@dataclass(frozen=True)
class Citation:
    n: int
    source: str
    kind: str
    title: str
    section: str
    snippet: str
    coverage: float
    cosine: float | None


@dataclass(frozen=True)
class Answer:
    question: str
    answer: str
    refused: bool
    citations: list[Citation] = field(default_factory=list)
    mode: str = "bm25"
    generator: str = "extractive"


@dataclass(frozen=True)
class Thresholds:
    min_coverage: float = 0.5
    min_cosine: float = 0.55
    # Secondary citations must be within this cosine of the best grounded hit
    # (hybrid mode only; None disables the relative cutoff).
    max_cosine_gap: float | None = None
    # Secondary citations must also share this much vocabulary with the question
    # (hybrid only): dense similarity alone is high between any two EMC texts.
    min_secondary_coverage: float | None = None
    # A question that names a standard (IEC 61000-4-2, CISPR 25, ...) is only answered
    # from chunks that name the same standard.
    require_named_standards: bool = True


# Standard designations: a body followed by its number, as written in the standards.
_STANDARD = re.compile(
    r"\b(?:(?:IEC|CISPR|EN|ISO|ANSI|ETSI|SAE)\s?-?\s?\d+(?:[-.]\d+)*"
    r"|FCC\s+[Pp]art\s+\d+|MIL-STD-\d+[A-Z]?)"
)


def named_standards(text: str) -> set[str]:
    """Standard designations in ``text``, normalised (``IEC 61000-4-2``, ``FCC PART 15``)."""
    out = set()
    for m in _STANDARD.finditer(text):
        body = re.match(r"[A-Za-z]+(?:-STD)?", m.group(0))
        assert body is not None
        rest = m.group(0)[body.end() :].lstrip(" -")
        out.add(f"{body.group(0).upper()} {rest.upper()}".strip())
    return out


def citable(hits: list[Hit], th: Thresholds) -> list[Hit]:
    """Grounded hits, minus secondary ones that are weak next to the best (hybrid mode)."""
    out = [h for h in hits if grounded(h, th)]
    if not out or all(h.cosine is None for h in out):
        return out
    if th.max_cosine_gap is not None:
        floor = max(h.cosine for h in out if h.cosine is not None) - th.max_cosine_gap
        out = [h for i, h in enumerate(out) if i == 0 or h.cosine is None or h.cosine >= floor]
    if th.min_secondary_coverage is not None:
        out = [h for i, h in enumerate(out) if i == 0 or h.coverage >= th.min_secondary_coverage]
    return out


def _chunk_text(c: Chunk) -> str:
    return f"{c.title}\n{c.section}\n{c.text}"


def grounded(hit: Hit, th: Thresholds) -> bool:
    if hit.coverage >= th.min_coverage:
        return True
    return hit.cosine is not None and hit.cosine >= th.min_cosine


_CJK = re.compile(r"[\u4e00-\u9fff]")
_SENT = re.compile(r"(?<=[。！？；])\s*|(?<=[.!?;])\s+|\n+")


def snippet(chunk: Chunk, question: str, max_chars: int = 220) -> str:
    """The sentences of ``chunk`` that share the most terms with the question."""
    q = set(tokenize(question))
    text = chunk.text
    if _CJK.search(question):
        # a Chinese question quotes the Chinese text, not its English translation line
        text = "\n".join(line for line in text.splitlines() if not line.startswith("EN: "))
    else:
        text = text.replace("\nEN: ", "\n")
    sents = [s.strip(" -\t") for s in _SENT.split(text) if s and s.strip(" -\t")]
    if not sents:
        return ""
    ranked = sorted(range(len(sents)), key=lambda i: (-len(q & set(tokenize(sents[i]))), i))
    picked: list[int] = []
    size = 0
    for i in ranked:
        if picked and size + len(sents[i]) > max_chars:
            break
        picked.append(i)
        size += len(sents[i])
    text = " ".join(sents[i] for i in sorted(picked))
    return text if len(text) <= max_chars else text[: max_chars - 1] + "…"


def answer_question(
    index: KnowledgeIndex,
    question: str,
    *,
    top_k: int = 3,
    thresholds: Thresholds | None = None,
    llm: LLM | None = None,
) -> Answer:
    th = thresholds or Thresholds()
    hits = citable(index.search(question, top_k=top_k), th)
    wanted = named_standards(question) if th.require_named_standards else set()
    if wanted:
        # answerability: notes that never mention the standard cannot answer for it
        hits = [h for h in hits if wanted <= named_standards(_chunk_text(index.chunks[h.index]))]
    if not hits:
        return Answer(question, REFUSAL, True, [], index.mode)

    cites = []
    for n, h in enumerate(hits, start=1):
        c = index.chunks[h.index]
        cites.append(
            Citation(
                n, c.source, c.kind, c.title, c.section, snippet(c, question), h.coverage, h.cosine
            )
        )

    if llm is not None:
        context = "\n\n".join(
            f"[{c.n}] ({c.source}{' § ' + c.section if c.section else ''}) {c.title}\n"
            f"{index.chunks[h.index].text}"
            for c, h in zip(cites, hits, strict=True)
        )
        text = llm.generate(SYSTEM_PROMPT, f"Excerpts:\n{context}\n\nQuestion: {question}")
        if text and text.strip() == REFUSAL:
            return Answer(question, REFUSAL, True, [], index.mode, llm.name)
        # Enforce "always cite": an answer without a valid [n] marker is discarded.
        if text and any(f"[{c.n}]" in text for c in cites):
            return Answer(question, text, False, cites, index.mode, llm.name)

    lines = ["以下為資料庫中最相關的片段（擷取式回答，未經 LLM 改寫）："]
    lines += [f"[{c.n}] {c.title}：{c.snippet}" for c in cites]
    return Answer(question, "\n".join(lines), False, cites, index.mode, "extractive")
