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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from emc_labops.config import load_settings  # noqa: E402
from emc_labops.rag.evaluate import load_questions, run  # noqa: E402
from emc_labops.services import LabOps  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--questions", type=Path, default=ROOT / "eval" / "questions.yaml")
    ap.add_argument("--out", type=Path, default=ROOT / "eval" / "results")
    ap.add_argument("--demo-dir", type=Path, default=ROOT / "data" / "demo")
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--suffix", default="", help="appended to the date in the file name")
    args = ap.parse_args(argv)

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
            }
        )
        ops = LabOps(settings)
        ops.init(args.demo_dir)
        report = run(ops, load_questions(args.questions), k=args.k)
        ops.db.engine.dispose()

    today = dt.date.today().isoformat()
    out = {"date": today, "metrics": report.metrics, "questions": report.questions}
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{today}{args.suffix}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    m = report.metrics
    print(f"retrieval mode: {m['retrieval_mode']}  answers: {m['answer_generator']}")
    for key in (f"hit_at_{args.k}", "citation_accuracy", "refusal_rate", "false_refusal_rate"):
        print(f"{key:>20}: {m[key]}")
    print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
