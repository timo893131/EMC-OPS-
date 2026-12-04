"""RAG evaluation: Hit@k, citation accuracy and refusal rates over a question set.

Metric definitions (also in docs/decisions.md):
- hit_at_k: answerable questions with an expected source among the top-k
  retrieved chunks (before the refusal threshold).
- citation_accuracy: over answerable questions that were answered, the mean
  share of cited sources that are expected sources.
- refusal_rate: should-refuse questions that were refused (higher is better).
- false_refusal_rate: answerable questions that were refused (lower is better).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from emc_labops.services import LabOps


class Question(BaseModel):
    id: str
    question: str
    expected_sources: list[str] = Field(default_factory=list)
    should_refuse: bool = False


def load_questions(path: Path) -> list[Question]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    qs = [Question.model_validate(d) for d in data]
    for q in qs:
        if q.should_refuse == bool(q.expected_sources):
            raise ValueError(f"{q.id}: give expected_sources or should_refuse, not both")
    return qs


@dataclass
class EvalReport:
    metrics: dict[str, Any]
    questions: list[dict[str, Any]] = field(default_factory=list)


def _ratio(num: float, den: int) -> float | None:
    return round(num / den, 4) if den else None


def run(ops: LabOps, questions: list[Question], k: int = 3) -> EvalReport:
    idx = ops.index()
    rows = []
    hits = cite_sum = answered = refused_ok = false_refusals = 0
    for q in questions:
        retrieved = [idx.chunks[h.index].source for h in idx.search(q.question, top_k=k)]
        ans = ops.ask(q.question, top_k=k)
        cited = [c.source for c in ans.citations]
        row: dict[str, Any] = {
            "id": q.id,
            "question": q.question,
            "should_refuse": q.should_refuse,
            "refused": ans.refused,
            "retrieved": retrieved,
            "cited": cited,
        }
        if q.should_refuse:
            refused_ok += ans.refused
        else:
            exp = set(q.expected_sources)
            row["expected"] = q.expected_sources
            row["hit"] = bool(exp & set(retrieved))
            hits += row["hit"]
            if ans.refused:
                false_refusals += 1
            else:
                answered += 1
                row["citation_precision"] = round(sum(s in exp for s in cited) / len(cited), 4)
                cite_sum += row["citation_precision"]
        rows.append(row)

    n_ans = sum(not q.should_refuse for q in questions)
    n_ref = len(questions) - n_ans
    metrics = {
        f"hit_at_{k}": _ratio(hits, n_ans),
        "citation_accuracy": _ratio(cite_sum, answered),
        "refusal_rate": _ratio(refused_ok, n_ref),
        "false_refusal_rate": _ratio(false_refusals, n_ans),
        "n_questions": len(questions),
        "n_answerable": n_ans,
        "n_should_refuse": n_ref,
        "retrieval_mode": idx.mode,
        "embedding_model": idx.embedder_name,
        "answer_generator": ops.llm.name if ops.llm else "extractive",
        "chunks": len(idx.chunks),
        "thresholds": {
            "min_coverage": ops.settings.rag_min_coverage,
            "min_cosine": ops.settings.rag_min_cosine,
        },
    }
    return EvalReport(metrics, rows)
