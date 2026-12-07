"""RAG evaluation: Hit@k, citation accuracy and refusal rates over a question set.

Metric definitions (also in docs/decisions.md):
- hit_at_k: answerable questions with an expected source among the top-k
  retrieved chunks (before the refusal threshold).
- mrr: mean reciprocal rank of the first expected source in the top k (0 if absent).
- ndcg_at_k: graded nDCG over the distinct sources in the top k, gain 2 for an
  expected source and 1 for a related one (eval/related_sources.yaml).
- citation_accuracy_lenient: like citation_accuracy, but related sources also count.
- citation_accuracy: over answerable questions that were answered, the mean
  share of cited sources that are expected sources.
- refusal_rate: should-refuse questions that were refused (higher is better).
- false_refusal_rate: answerable questions that were refused (lower is better).

Questions carry a split: ``dev`` (seen while building; thresholds may be tuned on
it) and the held-out ``test``, ``test2``, ``test3`` and ``test4`` splits, each
committed before the change it was written to measure. Metrics are given overall
and per split.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal, get_args

import yaml
from pydantic import BaseModel, Field

from emc_labops.services import LabOps

Split = Literal["dev", "test", "test2", "test3", "test4", "test5"]
SPLITS: tuple[str, ...] = get_args(Split)


class Question(BaseModel):
    id: str
    question: str
    expected_sources: list[str] = Field(default_factory=list)
    should_refuse: bool = False
    split: Split = "dev"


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


def _metrics(rows: list[dict[str, Any]], k: int) -> dict[str, Any]:
    ans = [r for r in rows if not r["should_refuse"]]
    ref = [r for r in rows if r["should_refuse"]]
    answered = [r for r in ans if not r["refused"]]
    return {
        f"hit_at_{k}": _ratio(sum(r["hit"] for r in ans), len(ans)),
        "mrr": _ratio(sum(r["reciprocal_rank"] for r in ans), len(ans)),
        f"ndcg_at_{k}": _ratio(sum(r["ndcg"] for r in ans), len(ans)),
        "citation_accuracy": _ratio(sum(r["citation_precision"] for r in answered), len(answered)),
        "citation_accuracy_lenient": _ratio(
            sum(r["citation_precision_lenient"] for r in answered), len(answered)
        ),
        "refusal_rate": _ratio(sum(r["refused"] for r in ref), len(ref)),
        "false_refusal_rate": _ratio(len(ans) - len(answered), len(ans)),
        "n_questions": len(rows),
        "n_answerable": len(ans),
        "n_should_refuse": len(ref),
    }


def load_related(path: Path) -> dict[str, list[str]]:
    """Case id -> related knowledge sources (graded relevance, see the file header)."""
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {str(k): [str(s) for s in v] for k, v in data.items()}


def ndcg(retrieved: list[str], expected: set[str], related: set[str], k: int) -> float:
    """Graded nDCG@k over distinct sources: gain 2 for expected, 1 for related."""
    seen: list[str] = []
    for s in retrieved:
        if s not in seen:
            seen.append(s)
    gains = [2 if s in expected else 1 if s in related else 0 for s in seen[:k]]
    ideal = sorted([2] * len(expected) + [1] * len(related), reverse=True)[:k]
    dcg = sum(g / math.log2(n + 2) for n, g in enumerate(gains))
    idcg = sum(g / math.log2(n + 2) for n, g in enumerate(ideal))
    return round(dcg / idcg, 4) if idcg else 0.0


def run(
    ops: LabOps,
    questions: list[Question],
    k: int = 3,
    related: dict[str, list[str]] | None = None,
) -> EvalReport:
    idx = ops.index()
    related = related or {}
    rows = []
    for q in questions:
        retrieved = [idx.chunks[h.index].source for h in idx.search(q.question, top_k=k)]
        ans = ops.ask(q.question, top_k=k)
        cited = [c.source for c in ans.citations]
        row: dict[str, Any] = {
            "id": q.id,
            "split": q.split,
            "question": q.question,
            "should_refuse": q.should_refuse,
            "refused": ans.refused,
            "retrieved": retrieved,
            "cited": cited,
        }
        if not q.should_refuse:
            exp = set(q.expected_sources)
            rel = {r for s in q.expected_sources for r in related.get(s, [])} - exp
            row["expected"] = q.expected_sources
            row["related"] = sorted(rel)
            row["ndcg"] = ndcg(retrieved, exp, rel, k)
            row["hit"] = bool(exp & set(retrieved))
            row["reciprocal_rank"] = next(
                (round(1 / n, 4) for n, s in enumerate(retrieved, start=1) if s in exp), 0.0
            )
            if not ans.refused:
                row["citation_precision"] = round(sum(s in exp for s in cited) / len(cited), 4)
                row["citation_precision_lenient"] = round(
                    sum(s in exp or s in rel for s in cited) / len(cited), 4
                )
        rows.append(row)

    th = ops.thresholds
    metrics = {
        **_metrics(rows, k),
        "by_split": {
            split: _metrics([r for r in rows if r["split"] == split], k)
            for split in SPLITS
            if any(r["split"] == split for r in rows)
        },
        "retrieval_mode": idx.mode,
        "fusion": asdict(idx.fusion) if idx.mode == "hybrid" else None,
        "embedding_model": idx.embedder_name,
        "answer_generator": ops.llm.name if ops.llm else "extractive",
        "chunks": len(idx.chunks),
        "thresholds": {
            "min_coverage": th.min_coverage,
            "min_cosine": th.min_cosine,
            "max_cosine_gap": th.max_cosine_gap,
            "min_secondary_coverage": th.min_secondary_coverage,
            "require_named_standards": th.require_named_standards,
        },
    }
    return EvalReport(metrics, rows)
