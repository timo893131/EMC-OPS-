"""Compare ranking/fusion variants on every split of the eval set.

Usage: python eval/ablation.py [--out eval/results]   (needs `make model`)

Builds one throw-away database and knowledge index (synthetic demo data), then
re-runs the evaluation with each fusion setting. Grounding thresholds stay as
configured, so only the ranking changes. Writes eval/results/ablation-<date>.json
and prints a Markdown table.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from emc_labops.config import load_settings  # noqa: E402
from emc_labops.rag.evaluate import load_questions, load_related, run  # noqa: E402
from emc_labops.rag.index import Fusion  # noqa: E402
from emc_labops.services import LabOps  # noqa: E402

VARIANTS: list[tuple[str, Fusion]] = [
    ("BM25 ranking only", Fusion("lexical")),
    ("Dense ranking only", Fusion("dense")),
    ("RRF k=60 (previous default)", Fusion("rrf", 60, 1.0)),
    ("RRF k=60, BM25 weight 2", Fusion("rrf", 60, 2.0)),
    ("Convex α=0.6 (default)", Fusion("convex", alpha=0.6)),
]
METRICS = ("hit_at_3", "mrr", "ndcg_at_3", "citation_accuracy", "false_refusal_rate")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "eval" / "results")
    ap.add_argument("--demo-dir", type=Path, default=ROOT / "data" / "demo")
    args = ap.parse_args(argv)

    base = load_settings(ROOT / "config.yaml")
    model_dir = base.embedding_model_dir
    if model_dir is not None and not model_dir.is_absolute():
        model_dir = ROOT / model_dir
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        settings = base.model_copy(
            update={
                "database_url": f"sqlite:///{Path(tmp) / 'ablation.db'}",
                "seed_demo": True,
                "llm_enabled": False,
                "limits_dir": ROOT / "limits",
                "knowledge_dir": ROOT / "knowledge",
                "embedding_model_dir": model_dir,
            }
        )
        ops = LabOps(settings)
        ops.init(args.demo_dir)
        idx = ops.index()
        if idx.mode != "hybrid":
            print("the ablation needs the embedding model: run `make model` first")
            return 1
        questions = load_questions(ROOT / "eval" / "questions.yaml")
        related = load_related(ROOT / "eval" / "related_sources.yaml")
        for name, fusion in VARIANTS:
            idx.fusion = fusion
            m = run(ops, questions, related=related).metrics
            results.append({"variant": name, "fusion": asdict(fusion), "metrics": m})
        ops.db.engine.dispose()

    today = dt.date.today().isoformat()
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"ablation-{today}.json"
    payload = {"date": today, "variants": results}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    splits = list(results[0]["metrics"]["by_split"])
    for metric in METRICS:
        print(f"\n{metric}\n")
        print("| Variant | " + " | ".join(splits) + " | all |")
        print("|---|" + "---|" * (len(splits) + 1))
        for r in results:
            m = r["metrics"]
            cells = [m["by_split"][s][metric] for s in splits] + [m[metric]]
            print(f"| {r['variant']} | " + " | ".join(f"{c:.2f}" for c in cells) + " |")
    print(f"\nwrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
