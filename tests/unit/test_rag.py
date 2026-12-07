from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from pathlib import Path

import pytest

from emc_labops.rag import REFUSAL, KnowledgeIndex, Thresholds, answer_question
from emc_labops.rag.index import Chunk, chunk_markdown, chunk_pdf, load_documents
from emc_labops.rag.llm import get_llm
from emc_labops.rag.retrieve import BM25, load_embedder, rrf, tokenize


class FakeEmbedder:
    """Deterministic hashed bag-of-tokens vectors: enough to exercise the vector path."""

    name = "fake"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * 64
            for tok in tokenize(t):
                v[int(hashlib.md5(tok.encode()).hexdigest(), 16) % 64] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out


class FakeLLM:
    name = "fake-llm"

    def __init__(self, reply: str | None):
        self.reply = reply
        self.prompts: list[str] = []

    def generate(self, system: str, prompt: str) -> str | None:
        self.prompts.append(prompt)
        return self.reply


CHUNKS = [
    Chunk("notes/clock.md", "note", "時脈諧波", "對策", "時脈源端加串聯阻尼電阻，減緩邊緣速率。"),
    Chunk("notes/ssc.md", "note", "展頻時脈", "原理", "展頻時脈把能量分散，QP 讀值比 PK 低。"),
    Chunk("CASE-001", "case", "48 MHz comb", "", "Ferrite bead at the USB2 PLL oscillator."),
    Chunk("CASE-002", "case", "PFC harmonics", "", "Conducted emission below 500 kHz from PFC."),
]


def test_tokenize_mixes_cjk_bigrams_and_latin_words() -> None:
    assert tokenize("The 2.4 GHz 時脈諧波") == ["2.4", "ghz", "時脈", "脈諧", "諧波"]
    assert tokenize("嗎") == ["嗎"]


def test_bm25_ranks_and_coverage() -> None:
    bm = BM25([c.text for c in CHUNKS])
    s = bm.scores("ferrite bead")
    assert max(range(len(s)), key=s.__getitem__) == 2
    assert bm.coverage("ferrite bead", 2) == pytest.approx(1.0)
    assert bm.coverage("chocolate cake", 2) == 0.0
    # unknown latin words dilute coverage, word-boundary CJK bigrams do not
    assert 0 < bm.coverage("ferrite cake", 2) < 1
    assert bm.coverage("要加串聯阻尼電阻嗎", 0) == pytest.approx(1.0)
    assert bm.coverage("阻尼電阻怎麼調", 0) < 1  # "調" occurs nowhere
    assert bm.coverage("", 0) == 0.0


def test_rrf() -> None:
    fused = rrf([[1, 2], [2, 3]], k=60)
    assert max(fused, key=fused.__getitem__) == 2
    assert fused[1] == pytest.approx(1 / 61)


def test_chunk_markdown_sections() -> None:
    chunks = chunk_markdown("n.md", "# Title\nintro\n## A\nalpha\n## B\n\n### C\ngamma")
    assert [(c.title, c.section, c.text) for c in chunks] == [
        ("Title", "", "intro"),
        ("Title", "A", "alpha"),
        ("Title", "C", "gamma"),
    ]
    long = chunk_markdown("l.md", "## S\n" + "\n\n".join(["x" * 500] * 4), max_chars=1200)
    assert len(long) == 2 and all(len(c.text) <= 1200 for c in long)
    assert chunks[1].label == "n.md § A" and Chunk("C-1", "case", "t", "", "x").label == "C-1"


def test_load_documents(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "README.md").write_text("# skip", encoding="utf-8")
    (tmp_path / "sub" / "a.md").write_text("# A\n## s\ntext", encoding="utf-8")
    (tmp_path / "b.txt").write_text("plain text", encoding="utf-8")
    (tmp_path / "c.bin").write_bytes(b"\0")
    (tmp_path / "bad.pdf").write_bytes(b"not a pdf")
    docs = load_documents(tmp_path)
    assert sorted({c.source for c in docs}) == ["b.txt", "sub/a.md"]
    assert load_documents(tmp_path / "missing") == []


def test_pdf_documents_are_indexed(tmp_path: Path) -> None:
    from weasyprint import HTML

    HTML(string="<title>Probe guide</title><p>near-field probe scan</p>").write_pdf(
        tmp_path / "guide.pdf"
    )
    [chunk] = chunk_pdf("guide.pdf", tmp_path / "guide.pdf")
    assert chunk.section == "p.1" and "near-field probe" in chunk.text
    assert chunk.title == "Probe guide"


def test_index_bm25_mode_and_kind_filter() -> None:
    idx = KnowledgeIndex(CHUNKS)
    assert idx.mode == "bm25" and idx.embedder_name is None
    hits = idx.search("ferrite bead USB2", top_k=2)
    assert idx.chunks[hits[0].index].source == "CASE-001" and hits[0].cosine is None
    assert all(idx.chunks[h.index].kind == "note" for h in idx.search("PFC 時脈", kinds=["note"]))
    assert idx.search("   ") == [] and KnowledgeIndex([]).search("x") == []


def test_index_hybrid_mode_uses_qdrant_vectors() -> None:
    idx = KnowledgeIndex(CHUNKS, FakeEmbedder())
    assert idx.mode == "hybrid" and idx.embedder_name == "fake"
    hits = idx.search("PFC conducted emission", top_k=3)
    assert idx.chunks[hits[0].index].source == "CASE-002"
    assert hits[0].cosine is not None and hits[0].cosine > 0.5
    # a high cosine alone can ground an answer the words do not cover
    th = Thresholds(min_coverage=1.1, min_cosine=0.5)
    a = answer_question(idx, "PFC conducted emission", thresholds=th)
    assert not a.refused and a.citations[0].source == "CASE-002" and a.mode == "hybrid"


def test_answer_cites_or_refuses() -> None:
    idx = KnowledgeIndex(CHUNKS)
    a = answer_question(idx, "展頻時脈的 QP 讀值為什麼比較低")
    assert not a.refused and a.generator == "extractive"
    assert a.citations[0].source == "notes/ssc.md" and "[1]" in a.answer
    assert "QP 讀值比 PK 低" in a.citations[0].snippet
    r = answer_question(idx, "今天午餐吃什麼")
    assert r.refused and r.answer == REFUSAL and r.citations == []


def test_llm_answer_must_cite() -> None:
    idx = KnowledgeIndex(CHUNKS)
    q = "Ferrite bead at the USB2 PLL"
    good = FakeLLM("在 PLL 振盪器輸出加 ferrite bead [1]。")
    a = answer_question(idx, q, llm=good)
    assert a.generator == "fake-llm" and a.answer.startswith("在 PLL") and a.citations
    assert "[1] (CASE-001)" in good.prompts[0]
    # no citation marker -> discarded, extractive answer instead
    a = answer_question(idx, q, llm=FakeLLM("Add a ferrite bead."))
    assert a.generator == "extractive" and a.citations
    a = answer_question(idx, q, llm=FakeLLM(None))
    assert a.generator == "extractive"
    a = answer_question(idx, q, llm=FakeLLM(REFUSAL))
    assert a.refused and a.citations == []


def test_llm_needs_flag_and_env_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert get_llm(True) is None
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    assert get_llm(False) is None


def test_load_embedder_absent(tmp_path: Path) -> None:
    assert load_embedder(None) is None
    assert load_embedder(tmp_path) is None


def test_service_ask_search_and_health(ops) -> None:  # type: ignore[no-untyped-def]
    a = ops.ask("展頻時脈對 PK、QP 偵測器的影響")
    assert not a.refused and a.citations[0].source == "notes/spread-spectrum.md"
    assert ops.ask("How do I bake a chocolate cake?").refused
    h = ops.health()
    assert h["index"]["status"] == "ready" and h["index"]["mode"] == "bm25"
    assert h["llm"] == "extractive"
    [(case, _)] = ops.search_cases("PFC switching harmonics", top_k=1)
    assert case.case_id == "CASE-006"
    assert ops.search_cases("chocolate cake") == []


class _Block:
    def __init__(self, type_: str, text: str = ""):
        self.type, self.text = type_, text


class _Msg:
    def __init__(self, stop_reason: str, blocks: list[_Block]):
        self.stop_reason, self.content = stop_reason, blocks


class _FakeMessages:
    def __init__(self, result: object):
        self.result = result
        self.kwargs: dict[str, object] = {}

    def create(self, **kwargs: object) -> object:
        self.kwargs = kwargs
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _claude(monkeypatch: pytest.MonkeyPatch, result: object):  # type: ignore[no-untyped-def]
    from types import SimpleNamespace

    from emc_labops.rag.llm import ClaudeLLM

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    llm = get_llm(True)
    assert isinstance(llm, ClaudeLLM) and llm.name == "claude-opus-5-5"
    fake = _FakeMessages(result)
    llm._client = SimpleNamespace(beta=SimpleNamespace(messages=fake))  # no network
    return llm, fake


def test_claude_llm_request_and_text(monkeypatch: pytest.MonkeyPatch) -> None:
    msg = _Msg("end_turn", [_Block("thinking"), _Block("text", "答案 [1]")])
    llm, fake = _claude(monkeypatch, msg)
    assert llm.generate("sys", "prompt") == "答案 [1]"
    assert fake.kwargs["model"] == "claude-opus-5-5" and fake.kwargs["system"] == "sys"
    assert fake.kwargs["fallbacks"] == "default"


def test_claude_llm_refusal_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    import anthropic

    try:
        import httpx2 as httpx
    except ImportError:  # anthropic < 1.0
        import httpx

    llm, _ = _claude(monkeypatch, _Msg("refusal", []))
    assert llm.generate("s", "p") is None
    llm, _ = _claude(monkeypatch, _Msg("end_turn", [_Block("text", "  ")]))
    assert llm.generate("s", "p") is None
    err = anthropic.APIConnectionError(request=httpx.Request("POST", "https://example.invalid"))
    llm, _ = _claude(monkeypatch, err)
    assert llm.generate("s", "p") is None


def test_relative_cosine_cutoff_drops_weak_secondary_citations() -> None:
    from emc_labops.rag.answer import citable
    from emc_labops.rag.retrieve import Hit

    hits = [Hit(0, 0.03, 0.9, 0.80), Hit(1, 0.02, 0.1, 0.72), Hit(2, 0.01, 0.1, 0.60)]
    th = Thresholds(min_coverage=0.5, min_cosine=0.55)
    assert [h.index for h in citable(hits, th)] == [0, 1, 2]  # no gap: all grounded
    gap = Thresholds(min_coverage=0.5, min_cosine=0.55, max_cosine_gap=0.1)
    assert [h.index for h in citable(hits, gap)] == [0, 1]
    # the top-ranked hit is always kept, even if a lower-ranked one has a higher cosine
    flipped = [Hit(0, 0.03, 0.9, 0.56), Hit(1, 0.02, 0.1, 0.80)]
    assert [h.index for h in citable(flipped, gap)] == [0, 1]
    # BM25-only hits (no cosine) are unaffected
    lex = [Hit(0, 0.03, 0.9, None), Hit(1, 0.02, 0.6, None)]
    assert citable(lex, gap) == lex
    assert citable([], gap) == []


def test_case_chinese_summary_is_indexed(ops) -> None:  # type: ignore[no-untyped-def]
    from emc_labops.db import repo
    from emc_labops.rag.index import chunks_from_case

    with ops.db.session() as s:
        case = repo.get_case(s, "CASE-011")
        assert case is not None and case.summary_zh
        assert "摘要：" in chunks_from_case(case).text
    # A Chinese question about an English-written case, BM25-only.
    [(hit, _)] = ops.search_cases("散熱片浮接沒接地造成輻射", top_k=1)
    assert hit.case_id == "CASE-011"


def test_secondary_citations_need_lexical_coverage() -> None:
    from emc_labops.rag.answer import citable
    from emc_labops.rag.retrieve import Hit

    th = Thresholds(min_coverage=0.5, min_cosine=0.55, min_secondary_coverage=0.3)
    # the second hit is grounded by cosine alone and shares few terms: dropped
    hits = [Hit(0, 0.03, 0.2, 0.70), Hit(1, 0.02, 0.1, 0.68), Hit(2, 0.01, 0.4, 0.66)]
    assert [h.index for h in citable(hits, th)] == [0, 2]  # top hit kept despite 0.2
    # BM25-only mode is unaffected
    lex = [Hit(0, 0.03, 0.9, None), Hit(1, 0.02, 0.6, None)]
    assert citable(lex, th) == lex


def test_notes_have_english_section_summaries() -> None:
    from emc_labops.rag.index import load_documents

    root = Path(__file__).resolve().parents[2] / "knowledge"
    chunks = load_documents(root)
    assert chunks and all("\nEN: " in f"\n{c.text}" for c in chunks), [
        c.label for c in chunks if "EN: " not in c.text
    ]


class TableEmbedder:
    """Fixed 2-D vectors per chunk title, so the dense ranking is set by the test."""

    name = "table"
    VECTORS = {"A": [0.9, 0.436], "B": [1.0, 0.0], "C": [0.95, 0.312], "D": [0.0, 1.0]}

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.VECTORS.get(t.split("\n", 1)[0], [1.0, 0.0]) for t in texts]


# A matches every query word but is only 3rd by cosine; B shares one word and is 1st.
FUSION_CHUNKS = [
    Chunk("A", "case", "A", "", "ferrite bead added at the oscillator output"),
    Chunk("B", "case", "B", "", "oscillator jitter budget"),
    Chunk("C", "case", "C", "", "shield can resonance"),
    Chunk("D", "case", "D", "", "gasket on the rear panel"),
]


def test_fusion_methods_rank_differently() -> None:
    from emc_labops.rag.index import Fusion

    q = "ferrite bead oscillator"

    def top(f: Fusion) -> str:
        idx = KnowledgeIndex(FUSION_CHUNKS, TableEmbedder(), f)
        return idx.chunks[idx.search(q, top_k=1)[0].index].source

    # plain RRF only sees ranks (A: 1st + 3rd, B: 2nd + 1st), so B wins
    assert top(Fusion("rrf")) == "B"
    # weighting the BM25 list, or using score margins, recovers A
    assert top(Fusion("rrf", lexical_weight=2.0)) == "A"
    assert top(Fusion("convex", alpha=0.6)) == "A"
    assert top(Fusion("lexical")) == "A"
    assert top(Fusion("dense")) == "B"
    # an all-dense convex mix is just the dense ranking
    assert top(Fusion("convex", alpha=0.0)) == "B"


def test_weighted_rrf() -> None:
    fused = rrf([[1, 2], [2, 1]], k=60, weights=[2.0, 1.0])
    assert fused[1] > fused[2]
    assert rrf([[1, 2], [2, 1]]) == rrf([[1, 2], [2, 1]], weights=[1.0, 1.0])


def test_service_uses_configured_fusion(ops) -> None:  # type: ignore[no-untyped-def]
    f = ops.index().fusion
    st = ops.settings
    assert (f.method, f.alpha, f.rrf_k) == (st.rag_fusion, st.rag_fusion_alpha, st.rag_rrf_k)
    assert st.rag_fusion == "convex"


def test_named_standards_are_extracted_and_normalised() -> None:
    from emc_labops.rag.answer import named_standards

    assert named_standards("IEC61000-4-2 與 IEC 61000-3-2") == {"IEC 61000-4-2", "IEC 61000-3-2"}
    assert named_standards("MIL-STD-461 CE102, CISPR 25, EN 55035") == {
        "MIL-STD 461",
        "CISPR 25",
        "EN 55035",
    }
    assert named_standards("FCC Part 15 Class B") == {"FCC PART 15"}
    # ordinary EMC text has no designations
    assert named_standards("USB3 2.4 GHz, 0.5% down-spread, open 2 MHz") == set()


def test_question_about_a_missing_standard_is_refused() -> None:
    chunks = [
        *CHUNKS,
        Chunk("notes/esd.md", "note", "ESD", "IEC 61000-4-2", "IEC 61000-4-2 接觸放電測試流程。"),
    ]
    idx = KnowledgeIndex(chunks)
    # the notes talk about 展頻 and QP, but never about CISPR 16-1-1
    q = "CISPR 16-1-1 的展頻時脈 QP 讀值規定是什麼？"
    # a low coverage bar isolates the standard check from the grounding check
    on = Thresholds(min_coverage=0.1)
    off = Thresholds(min_coverage=0.1, require_named_standards=False)
    assert answer_question(idx, q, thresholds=on).refused
    assert not answer_question(idx, q, thresholds=off).refused
    # a chunk that names the standard can still answer
    a = answer_question(idx, "IEC 61000-4-2 接觸放電測試流程")
    assert not a.refused and a.citations[0].source == "notes/esd.md"


def test_snippet_quotes_the_question_language() -> None:
    from emc_labops.rag.answer import snippet

    c = Chunk(
        "notes/ssc.md", "note", "展頻", "原理", "QP 讀值比 PK 低。\n\nEN: QP reads lower than PK."
    )
    assert "QP reads" not in snippet(c, "為什麼 QP 讀值比 PK 低？")
    en = snippet(c, "Why does QP read lower than PK?")
    assert "QP reads lower than PK" in en and "EN:" not in en
