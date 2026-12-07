"""Application service layer shared by the REST API, web pages, reports, CLI and MCP.

All business rules live in ``emc_labops.core``; this module only wires the
database, configuration and core together.
"""

from __future__ import annotations

import logging
import threading
from bisect import bisect_left
from collections import OrderedDict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import yaml

from emc_labops.config import Settings
from emc_labops.core.compare import Comparison, compare_runs
from emc_labops.core.harmonics import HarmonicCandidate, find_harmonic_sources
from emc_labops.core.limits import LimitTable, load_limit_dir
from emc_labops.core.margin import Evaluation, MarginEntry, evaluate
from emc_labops.core.meta import RunMeta, load_meta
from emc_labops.core.trend import TrendPoint, worst_margin_trend
from emc_labops.core.types import Detector, Point, TestType, Verdict
from emc_labops.db import repo
from emc_labops.db.models import Case, Run
from emc_labops.db.session import Database, upgrade
from emc_labops.importers import import_bytes
from emc_labops.rag import Answer, KnowledgeIndex, Thresholds, answer_question
from emc_labops.rag.index import Fusion, chunks_from_case, load_documents
from emc_labops.rag.llm import LLM, get_llm
from emc_labops.rag.retrieve import Embedder, load_embedder

log = logging.getLogger("emc_labops")


class NotFoundError(LookupError):
    pass


@dataclass(frozen=True)
class RunAnalysis:
    run: Run
    points: list[Point]
    table_key: str
    table: LimitTable
    evaluation: Evaluation


@dataclass(frozen=True)
class CompareResult:
    before: RunAnalysis
    after: RunAnalysis
    comparison: Comparison


@dataclass(frozen=True)
class HarmonicHint:
    frequency_hz: Decimal
    margin_db: Decimal | None
    candidates: list[HarmonicCandidate]


class LabOps:
    def __init__(self, settings: Settings, db: Database | None = None):
        self.settings = settings
        self.db = db or Database(settings.database_url)
        self.tables = load_limit_dir(settings.limits_dir)
        self._cache: OrderedDict[tuple[object, ...], RunAnalysis] = OrderedDict()
        self._index: KnowledgeIndex | None = None
        self._index_lock = threading.Lock()
        self._embedder: Embedder | None = None
        self._embedder_loaded = False
        self.llm: LLM | None = get_llm(settings.llm_enabled)

    # ---- lifecycle ---------------------------------------------------------------

    def init(self, demo_dir: Path | None = None) -> None:
        upgrade(self.db.engine)
        if self.settings.seed_demo:
            with self.db.session() as s:
                empty = repo.count_runs(s) == 0
            if empty:
                n = self.seed_demo(demo_dir or Path("data/demo"))
                log.info("seeded demo data", extra={"runs": n})

    def seed_demo(self, demo_dir: Path) -> int:
        """Generate (if needed) and import the synthetic demo data set."""
        runs_dir = demo_dir / "runs"
        if not runs_dir.exists():
            from emc_labops import demo

            demo.generate(demo_dir)
        n = 0
        metas = sorted(runs_dir.glob("*.yaml"), key=lambda p: (p.stem.endswith("-R1"), p.stem))
        for meta_path in metas:
            meta = load_meta(meta_path)
            with self.db.session() as s:
                if repo.get_run(s, meta.run_id):
                    continue
            csv = meta_path.with_suffix(".csv")
            self.import_run(meta, csv.name, csv.read_bytes())
            n += 1
        cases_file = demo_dir / "cases.yaml"
        if cases_file.exists():
            for c in yaml.safe_load(cases_file.read_text(encoding="utf-8")) or []:
                with self.db.session() as s:
                    if repo.get_case(s, str(c["case_id"])):
                        continue
                self.create_case(c)
        return n

    # ---- runs ----------------------------------------------------------------------

    def table_for(self, run: Run | RunMeta) -> tuple[str, LimitTable]:
        test_type = TestType(run.test_type)
        dist = run.distance_m
        norm = run.standard.replace(" ", "").lower()
        for key, t in self.tables.items():
            if t.standard.replace(" ", "").lower() != norm:
                continue
            if t.limit_class.lower() != run.limit_class.lower() or t.test_type != test_type:
                continue
            if test_type is TestType.RE and dist is not None and t.distance_m != dist:
                continue
            return key, t
        raise NotFoundError(
            f"no limit table for {run.standard} class {run.limit_class} {test_type}"
            + (f" {dist} m" if dist is not None and test_type is TestType.RE else "")
        )

    def import_run(self, meta: RunMeta, filename: str, data: bytes) -> Run:
        self.table_for(meta)  # fail early if no limit table applies
        imp = import_bytes(filename, data)
        with self.db.session() as s:
            run = repo.save_run(s, meta, imp)
        ev = self.analysis(meta.run_id).evaluation  # caches and stores the summary
        run.summary_verdict = ev.verdict.value
        run.summary_min_margin_db = ev.min_margin_db
        run.summary_guard_band_db = self.settings.guard_band_db
        log.info(
            "run imported",
            extra={"run_id": meta.run_id, "points": len(imp.points), "sha256": imp.sha256},
        )
        return run

    def list_runs(self, product: str | None = None, test_type: str | None = None) -> list[Run]:
        with self.db.session() as s:
            return list(repo.list_runs(s, product=product, test_type=test_type))

    def get_run(self, run_id: str) -> Run:
        with self.db.session() as s:
            run = repo.get_run(s, run_id)
        if run is None:
            raise NotFoundError(f"run {run_id!r} not found")
        return run

    def analysis(
        self, run_id: str, *, guard_band_db: Decimal | None = None, top_n: int | None = None
    ) -> RunAnalysis:
        gb = self.settings.guard_band_db if guard_band_db is None else guard_band_db
        n = top_n or self.settings.top_n
        with self.db.session() as s:
            run = repo.get_run(s, run_id)
            if run is None:
                raise NotFoundError(f"run {run_id!r} not found")
            key = (run_id, run.source_sha256, gb, n)
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
            points = repo.load_points(s, run)
        table_key, table = self.table_for(run)
        ev = evaluate(
            points,
            table,
            guard_band_db=gb,
            top_n=n,
            min_spacing_hz=self.settings.peak_min_spacing_hz,
            min_spacing_rel=self.settings.peak_min_spacing_rel,
        )
        if gb == self.settings.guard_band_db and (
            run.summary_verdict != ev.verdict.value or run.summary_guard_band_db != gb
        ):
            with self.db.session() as s:
                repo.set_summary(s, run_id, ev.verdict.value, ev.min_margin_db, gb)
        result = RunAnalysis(run, points, table_key, table, ev)
        self._cache[key] = result
        while len(self._cache) > 32:
            self._cache.popitem(last=False)
        return result

    def compare(self, before_id: str, after_id: str) -> CompareResult:
        b = self.analysis(before_id)
        a = self.analysis(after_id)
        if b.table_key != a.table_key:
            raise ValueError(
                f"runs use different limit tables ({b.table_key} vs {a.table_key}); "
                "compare runs of the same test type and standard"
            )
        cmp = compare_runs(b.points, a.points, a.table, guard_band_db=self.settings.guard_band_db)
        return CompareResult(b, a, cmp)

    def harmonics(self, run_id: str, freq_hz: Decimal | None = None) -> list[HarmonicHint]:
        """Candidates for an explicit frequency, or for each worst point of the run."""
        ra = self.analysis(run_id)
        pk = sorted(p.frequency_hz for p in ra.points if p.detector is Detector.PK)
        targets: list[tuple[Decimal, Decimal | None, Decimal | None]]
        if freq_hz is not None:
            near = _nearest(ra.points, freq_hz)
            targets = [(freq_hz, None, near.rbw_hz if near else None)]
        else:
            targets = [(e.frequency_hz, e.margin_db, e.point.rbw_hz) for e in ra.evaluation.worst]
        out = []
        for f, m, rbw in targets:
            cands = find_harmonic_sources(
                f,
                [c for c in self.settings.clocks if TestType(ra.run.test_type) in c.test_types],
                rbw_hz=rbw,
                resolution_hz=_resolution(pk, f),
                max_order=self.settings.harmonic_max_order,
            )
            out.append(HarmonicHint(f, m, cands))
        return out

    def summary(self, run: Run) -> tuple[Verdict, Decimal | None]:
        """Verdict and worst margin, from the stored summary when it is current."""
        if run.summary_verdict and run.summary_guard_band_db == self.settings.guard_band_db:
            return Verdict(run.summary_verdict), run.summary_min_margin_db
        ev = self.analysis(run.run_id).evaluation
        return ev.verdict, ev.min_margin_db

    def trend(self, product: str | None = None) -> dict[tuple[str, str], list[TrendPoint]]:
        pts = []
        for run in self.list_runs(product=product):
            if run.parent_run_id:  # rework runs are not separate builds
                continue
            verdict, mm = self.summary(run)
            pts.append(
                TrendPoint(run.product, run.build, run.test_type, run.run_id, run.date, mm, verdict)
            )
        return worst_margin_trend(pts)

    # ---- cases ---------------------------------------------------------------------

    def create_case(self, data: dict[str, object]) -> Case:
        with self.db.session() as s:
            case = repo.save_case(s, data)
        self._index = None  # rebuilt on next search with the new case
        return case

    def list_cases(self) -> list[Case]:
        with self.db.session() as s:
            return list(repo.list_cases(s))

    def search_cases(self, q: str, top_k: int = 5) -> list[tuple[Case, float]]:
        """Hybrid retrieval over cases; only hits above the grounding threshold."""
        idx = self.index()
        th = self.thresholds
        by_id = {c.case_id: c for c in self.list_cases()}
        out = []
        for h in idx.search(q, top_k=top_k, kinds=["case"]):
            case = by_id.get(idx.chunks[h.index].source)
            if case is not None and (
                h.coverage >= th.min_coverage
                or (h.cosine is not None and h.cosine >= th.min_cosine)
            ):
                out.append((case, round(h.score, 6)))
        return out

    # ---- RAG -----------------------------------------------------------------------

    @property
    def thresholds(self) -> Thresholds:
        st = self.settings
        return Thresholds(
            st.rag_min_coverage,
            st.rag_min_cosine,
            st.rag_max_cosine_gap,
            st.rag_min_secondary_coverage,
            st.rag_require_named_standards,
        )

    def embedder(self) -> Embedder | None:
        if not self._embedder_loaded:
            self._embedder = load_embedder(self.settings.embedding_model_dir)
            self._embedder_loaded = True
        return self._embedder

    def index(self) -> KnowledgeIndex:
        """The knowledge index, built on first use and after a case is added."""
        with self._index_lock:
            if self._index is None:
                chunks = load_documents(self.settings.knowledge_dir)
                chunks += [chunks_from_case(c) for c in self.list_cases()]
                st = self.settings
                fusion = Fusion(
                    st.rag_fusion, st.rag_rrf_k, st.rag_rrf_lexical_weight, st.rag_fusion_alpha
                )
                self._index = KnowledgeIndex(chunks, self.embedder(), fusion)
                log.info(
                    "knowledge index built",
                    extra={"chunks": len(chunks), "mode": self._index.mode},
                )
            return self._index

    def ask(self, question: str, top_k: int = 3) -> Answer:
        return answer_question(
            self.index(), question, top_k=top_k, thresholds=self.thresholds, llm=self.llm
        )

    def health(self) -> dict[str, object]:
        from emc_labops.db.session import db_ok

        ok = db_ok(self.db.engine)
        runs = None
        if ok:
            with self.db.session() as s:
                runs = repo.count_runs(s)
        return {
            "status": "ok" if ok else "degraded",
            "database": {"ok": ok, "dialect": self.db.engine.dialect.name, "runs": runs},
            "limit_tables": len(self.tables),
            "index": self._index_status(),
            "llm": self.llm.name if self.llm else "extractive",
        }

    def _index_status(self) -> dict[str, object]:
        idx = self._index
        if idx is None:
            model = self.settings.embedding_model_dir
            has_model = model is not None and (model / "model_optimized.onnx").exists()
            return {"status": "not_built", "mode": "hybrid" if has_model else "bm25"}
        return {
            "status": "ready",
            "mode": idx.mode,
            "chunks": len(idx.chunks),
            "embedding_model": idx.embedder_name,
        }


def _nearest(points: list[Point], f: Decimal) -> Point | None:
    return min(points, key=lambda p: abs(p.frequency_hz - f), default=None)


def _resolution(sorted_pk: list[Decimal], f: Decimal) -> Decimal | None:
    """Sweep step around ``f`` (spacing to the neighbouring PK points)."""
    if len(sorted_pk) < 2:
        return None
    i = min(max(bisect_left(sorted_pk, f), 1), len(sorted_pk) - 1)
    return sorted_pk[i] - sorted_pk[i - 1]


def worst_entry(ev: Evaluation) -> MarginEntry | None:
    return ev.worst[0] if ev.worst else None
