from __future__ import annotations

import json
from pathlib import Path

import pytest

from emc_labops.rag.evaluate import load_questions, load_related, ndcg, run


def test_eval_metrics_on_repo_question_set(ops, root: Path) -> None:  # type: ignore[no-untyped-def]
    qs = load_questions(root / "eval" / "questions.yaml")
    assert len(qs) >= 20 and any(q.should_refuse for q in qs)
    related = load_related(root / "eval" / "related_sources.yaml")
    assert related["CASE-005"] == ["notes/common-mode-cable.md", "notes/clock-harmonics.md"]
    report = run(ops, qs, k=3, related=related)
    m = report.metrics
    keys = ("hit_at_3", "mrr", "ndcg_at_3", "citation_accuracy", "citation_accuracy_lenient")
    for key in (*keys, "refusal_rate", "false_refusal_rate"):
        assert 0.0 <= m[key] <= 1.0
    assert m["retrieval_mode"] == "bm25" and m["answer_generator"] == "extractive"
    assert m["fusion"] is None  # fusion only applies in hybrid mode
    # guard rails, not targets: the off-topic questions must be refused
    assert m["hit_at_3"] >= 0.8
    assert len(report.questions) == len(qs)
    by = m["by_split"]
    # test2 is reported as measured (it has a known borderline refusal case)
    assert by["dev"]["refusal_rate"] == 1.0 and by["test"]["refusal_rate"] == 1.0
    assert set(by) == {"dev", "test", "test2", "test3", "test4", "test5"}
    assert sum(v["n_questions"] for v in by.values()) == m["n_questions"]
    assert m["thresholds"]["max_cosine_gap"] == ops.settings.rag_max_cosine_gap
    assert m["thresholds"]["min_secondary_coverage"] == ops.settings.rag_min_secondary_coverage
    assert m["citation_accuracy_lenient"] >= m["citation_accuracy"]
    assert m["thresholds"]["require_named_standards"] is True
    json.dumps(report.questions, ensure_ascii=False)  # serialisable


def test_question_must_be_answerable_or_refusable(tmp_path: Path) -> None:
    p = tmp_path / "q.yaml"
    p.write_text("- {id: x, question: q}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not both"):
        load_questions(p)


def test_run_eval_script_writes_dated_result(root: Path, demo_dir: Path, tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("run_eval", root / "eval" / "run_eval.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--out", str(tmp_path), "--demo-dir", str(demo_dir)]) == 0
    assert (
        mod.main(
            [
                *("--out", str(tmp_path / "dev"), "--demo-dir", str(demo_dir), "--split", "dev"),
                *("--set", "rag_min_coverage=0.42"),
            ]
        )
        == 0
    )
    [dev] = (tmp_path / "dev").glob("*.json")
    dev_metrics = json.loads(dev.read_text(encoding="utf-8"))["metrics"]
    assert set(dev_metrics["by_split"]) == {"dev"}
    assert dev_metrics["thresholds"]["min_coverage"] == 0.42
    [out] = tmp_path.glob("*.json")
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["metrics"]["n_questions"] >= 20 and out.stem == data["date"]


def test_ablation_needs_the_embedding_model(
    root: Path, demo_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import importlib.util

    monkeypatch.setenv("EMC_LABOPS_EMBEDDING_MODEL_DIR", "none")
    spec = importlib.util.spec_from_file_location("ablation", root / "eval" / "ablation.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--out", str(tmp_path), "--demo-dir", str(demo_dir)]) == 1
    assert not list(tmp_path.glob("*.json"))


def test_graded_ndcg() -> None:
    assert ndcg(["A", "B", "C"], {"A"}, set(), 3) == 1.0
    assert ndcg(["B", "A"], {"A"}, set(), 3) == round(1 / 1.5849625007211562, 4)
    # a related source in 2nd place completes the ideal ranking
    assert ndcg(["A", "R"], {"A"}, {"R"}, 3) == 1.0
    # repeated chunks of one source count once
    assert ndcg(["A", "A", "R"], {"A"}, {"R"}, 3) == 1.0
    assert ndcg(["X"], {"A"}, set(), 3) == 0.0
    assert load_related(Path("does-not-exist.yaml")) == {}
