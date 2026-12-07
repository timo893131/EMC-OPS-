"""Run the RAG evaluation and write eval/results/<date>.json.

Usage: python eval/run_eval.py [--questions eval/questions.yaml] [--out eval/results]

Uses a throw-away SQLite database seeded with the synthetic demo data, so the
numbers depend only on files in this repository (and on whether the local
embedding model is present: see `make model`). LLM answers are disabled so the
run is deterministic and needs no API key.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from emc_labops.config import load_settings  # noqa: E402
from emc_labops.rag.evaluate import SPLITS, load_questions, load_related, run  # noqa: E402
from emc_labops.services import LabOps  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--questions", type=Path, default=ROOT / "eval" / "questions.yaml")
    ap.add_argument("--out", type=Path, default=ROOT / "eval" / "results")
    ap.add_argument("--demo-dir", type=Path, default=ROOT / "data" / "demo")
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--related", type=Path, default=ROOT / "eval" / "related_sources.yaml")
    ap.add_argument("--suffix", default="", help="appended to the date in the file name")
    ap.add_argument(
        "--split",
        choices=SPLITS,
        help="evaluate one split only",
    )
    ap.add_argument(
        "--max-cosine-gap", type=float, help="override rag_max_cosine_gap (tuning on dev)"
    )
    ap.add_argument(
        "--min-secondary-coverage",
        type=float,
        help="override rag_min_secondary_coverage (tuning on dev); negative disables it",
    )
    ap.add_argument(
        "--set",
        dest="overrides",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="override a setting, e.g. --set rag_fusion=convex (repeatable)",
    )
    args = ap.parse_args(argv)
    overrides = {}
    for item in args.overrides:
        key, _, value = item.partition("=")
        overrides[key.strip()] = yaml.safe_load(value)

    with tempfile.TemporaryDirectory() as tmp:
        base = load_settings(ROOT / "config.yaml")
        model_dir = base.embedding_model_dir
        if model_dir is not None and not model_dir.is_absolute():
            model_dir = ROOT / model_dir
        settings = base.model_copy(
            update={
                "database_url": f"sqlite:///{Path(tmp) / 'eval.db'}",
                "seed_demo": True,
                "llm_enabled": False,
                "limits_dir": ROOT / "limits",
                "knowledge_dir": ROOT / "knowledge",
                "embedding_model_dir": model_dir,
                **overrides,
                **(
                    {"rag_max_cosine_gap": args.max_cosine_gap}
                    if args.max_cosine_gap is not None
                    else {}
                ),
                **(
                    {
                        "rag_min_secondary_coverage": (
                            None if args.min_secondary_coverage < 0 else args.min_secondary_coverage
                        )
                    }
                    if args.min_secondary_coverage is not None
                    else {}
                ),
            }
        )
        ops = LabOps(settings)
        ops.init(args.demo_dir)
        questions = load_questions(args.questions)
        if args.split:
            questions = [q for q in questions if q.split == args.split]
        report = run(ops, questions, k=args.k, related=load_related(args.related))
        ops.db.engine.dispose()

    today = dt.date.today().isoformat()
    out = {"date": today, "metrics": report.metrics, "questions": report.questions}
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{today}{args.suffix}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    m = report.metrics
    print(f"retrieval mode: {m['retrieval_mode']}  answers: {m['answer_generator']}")
    keys = (
        f"hit_at_{args.k}",
        "mrr",
        f"ndcg_at_{args.k}",
        "citation_accuracy",
        "citation_accuracy_lenient",
        "refusal_rate",
        "false_refusal_rate",
    )
    print(f"{'':>25}  {'all':>6}  " + "  ".join(f"{s:>6}" for s in m["by_split"]))
    for key in keys:
        cols = [m[key]] + [v[key] for v in m["by_split"].values()]
        print(f"{key:>25}: " + "  ".join(f"{'-' if c is None else c:>6}" for c in cols))
    print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
