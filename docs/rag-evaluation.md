# RAG evaluation: how the retrieval was improved, and how it was measured

This note documents how the question-answering part of EMC LabOps was evaluated and
improved over five rounds. Every number here was produced by a command in this repository
on the synthetic demo data, and can be reproduced (see [Reproduce](#reproduce)).

## TL;DR

* **Five held-out question splits**, each committed to git **before** the change it
  measures. Every tunable parameter was chosen on the `dev` split only.
* **Main held-out `test` split, hybrid mode.** Hit@3 went from 0.86 to **1.00** and MRR
  from 0.79 to **0.93**; false refusals fell from 0.14 to **0.09**. Every off-topic
  question was still refused.
* **Biggest single gain: the fusion rule.** Replacing reciprocal rank fusion (RRF) with a
  convex combination of normalised scores fixed most ranking errors. RRF ignores score
  margins, so a slightly better cosine could outrank a much better keyword match.
* **Dense vectors help with grounding, not ranking.** On this corpus BM25 ranking alone
  is as good as the fused ranking. The vectors' value is a cosine threshold that lets a
  question in one language be answered from material written in the other.
* **Off-topic questions that name a standard.** A rule-based answerability check refuses
  a question about a specific standard (CISPR 16-1-1, IEC 61000-3-2, …) unless a cited
  chunk names that standard. On held-out `test5` the refusal rate went from 0.88 to
  **1.00**, with no new false refusals.

## System under test

```mermaid
flowchart LR
    Q["Question"] --> L["BM25<br/>CJK bigrams + latin words"]
    Q --> D["Dense<br/>multilingual MiniLM, Qdrant"]
    L --> F["Fusion<br/>convex α=0.6"]
    D --> F
    F --> G{"Grounded?<br/>coverage ≥ 0.5<br/>or cosine ≥ 0.55"}
    G -- no --> R["資料庫中找不到依據"]
    G -- yes --> C["Citation filter<br/>gap ≤ 0.10 cosine,<br/>secondary coverage ≥ 0.3"]
    C --> S{"Names a standard<br/>the chunks lack?"}
    S -- yes --> R
    S -- no --> A["Answer with [n] citations"]
```

* **Corpus.** 7 self-written Chinese debugging notes (27 sections) and 12 English debug
  cases, all synthetic.
* **Coverage.** The share of the question's IDF-weighted terms that occur in the chunk.
* **Answers.** Every evaluation uses extractive answers (quoted snippets), so runs are
  deterministic and need no API key.

## Method

| Split | Questions (answerable + refuse) | Committed | Purpose |
|---|---|---|---|
| `dev` | 22 (17 + 5) | while building | the only split used for tuning |
| `test` | 30 (22 + 8) | `6f1ed5c`, before first run | main held-out numbers |
| `test2` | 20 (16 + 4) | `3e60ee1`, before round 2 | Chinese questions about English cases |
| `test3` | 24 (20 + 4) | `e30e43a`, before round 3 | English questions about Chinese notes |
| `test4` | 24 (20 + 4) | `634a352`, before round 4 | Chinese note questions, exact part values |
| `test5` | 20 (12 + 8) | `36b3ccf`, before round 5 | off-topic questions that name standards |

The rules:

* A held-out split is run once before its change and once after.
* After that, it may be used for diagnosis, so the *next* round always gets a fresh split.
* Should-refuse questions are EMC-adjacent on purpose (ESD, surge, CISPR 25, MIL-STD-461,
  FCC Part 15, LISN calibration): they share vocabulary with the notes but are not
  answered by them.

Metrics, computed by `emc_labops/rag/evaluate.py`:

* **Hit@3**: an expected source is among the top 3 retrieved chunks.
* **MRR**: reciprocal rank of the first expected source within the top 3.
* **nDCG@3**: graded ranking quality over distinct sources. An expected source has gain
  2 and a *related* source has gain 1.
* **Citation accuracy**: the share of an answer's citations that are expected sources,
  averaged over answered questions. This is the strict, headline version.
* **Lenient citation accuracy**: the same, but citations of related sources also count.
* **Refusal rate**: should-refuse questions that were refused (higher is better).
* **False refusals**: answerable questions that were refused (lower is better).

**Graded relevance.** Related sources come from one rule table,
[`eval/related_sources.yaml`](../eval/related_sources.yaml): for each case, the notes that
explain its mechanism or its fix. The table is per case, not per question, so it cannot
be tuned to individual questions. It was written *after* the error analysis showed
related notes being cited, so the lenient numbers are always shown next to the strict
ones, never instead of them.

## Iteration log

| Round | Problem found | Change | Measured on (held out) | Before → after (hybrid) |
|---|---|---|---|---|
| 1 | Answers cited loosely related chunks | Secondary citations must be within 0.10 cosine of the best (`rag_max_cosine_gap`) | `test` | citation accuracy 0.71 → 0.77 |
| 2 | Chinese questions missed the English cases | Optional `summary_zh` field on cases, indexed with them | `test2` | Hit@3 0.94 → 1.00; citation accuracy 0.54 → 0.67; false refusals 0.19 → 0.13 |
| 3 | English questions missed the Chinese notes; extra note citations | `EN:` translation line per note section; secondary citations need ≥ 0.3 coverage | `test3` | citation accuracy 0.72 → 0.85; false refusals 0.25 → 0.20 |
| 4 | RRF let a dense match outrank a far better keyword match | Convex score fusion, α = 0.6 | `test4` | Hit@3 0.90 → 1.00; MRR 0.85 → 1.00; citation accuracy 0.84 → 0.93; false refusals 0.05 → 0.00 |
| 5 | Off-topic questions naming a standard were answered from notes that only share vocabulary | Answerability check: a named standard must appear in a cited chunk | `test5` | refusal rate 0.88 → 1.00; false refusals 0.00 → 0.00 |

In BM25-only mode (no embedding model):
* Round 2 took test2 Hit@3 from 0.75 to 1.00.
* Round 3 took test3 false refusals from 0.60 to 0.40.
* Round 4 does not change BM25-only mode.
* Round 5: test5 was already fully refused in this mode (1.00).

**Round 3's cost.** Two Chinese questions about Chinese material dropped out of the
hybrid top 3, so `test` Hit@3 fell from 0.91 to 0.86. Round 4 fixed both, which shows the
cause was the fusion rule, not the translations.

### Round 4 in detail: why RRF failed

The failing pattern (dev q15: 「散熱片接地之後 300-500 MHz 改善了多少 dB？」):

| Chunk | BM25 score (rank) | Dense rank | Coverage | Cosine | RRF |
|---|---|---|---|---|---|
| CASE-011 (the answer) | **25.8** (1) | 10 | 0.69 | 0.56 | out of the top 3 |
| CASE-002 | 7.0 (3) | 1 | 0.24 | 0.65 | 1st |

* **BM25 margin.** CASE-011 wins BM25 by a factor of 3.6.
* **RRF sees only ranks.** Being first by a wide margin counts the same as being first by
  a hair.
* **Dense ranks are close to noise.** Every EMC text embeds close to every other
  (cosines 0.55–0.65).

A convex combination keeps the margins:

    score = α · bm25 / max(bm25) + (1 − α) · (cos − min cos) / (max cos − min cos)

Swept on dev (17 answerable questions):

| Setting | Hit@3 | MRR | Citation accuracy |
|---|---|---|---|
| RRF k=60 (previous) | 0.94 | 0.88 | 0.91 |
| RRF k ∈ {10, 30, 60}, BM25 weight ∈ {1.5, 2, 3} | 1.00 | 0.90–0.97 | 0.94–0.97 |
| Convex α ∈ {0.4 … 0.8} | 1.00 | 0.97 | 0.97–1.00 |
| Convex α = 0.3 | 0.94 | 0.94 | 1.00 (one false refusal) |

* **Choosing α.** α = 0.6 is the middle of the flat region, not its best point, to avoid
  fitting 17 questions.
* **Regression test.** `tests/unit/test_rag.py::test_fusion_methods_rank_differently`
  reproduces the failure on four synthetic chunks.

### Round 5 in detail: an answerability check without an LLM

Two answered should-refuse questions shared their wording with a note but not its subject:
* d22: 「IEC 61000-3-2 諧波電流 Class A 的限值」 was answered from the DC-DC note about
  harmonics.
* f16, in the fresh `test5`: "CISPR 16-1-1 … QP detector" was answered from the
  spread-spectrum note about QP detectors.

A similarity threshold cannot separate these, because the overlap is real. The question,
though, names a document the knowledge base does not contain. The check:

* extracts standard designations from the question (IEC, CISPR, EN, ISO, ANSI, ETSI,
  SAE, FCC Part, MIL-STD; for example `IEC61000-3-2` becomes `IEC 61000-3-2`);
* keeps only citations whose chunk names every one of them;
* otherwise refuses.

It has no parameter to tune. It is deliberately narrow: it can only turn an answer into a
refusal, and only for questions that name a standard. None of the 107 answerable
questions name one, so it cannot cause a false refusal on this set. That was checked on
dev before running test5.

Effect, hybrid mode:
* test5 refusal rate went from 0.88 to 1.00.
* d22 is now refused. It was already known, so this is not counted as a held-out result.
* The one remaining over-answer is c17 (「天線因子要怎麼校正到量測值裡？」). It names no
  standard, and the measurement note does mention antenna factors (only to say that
  data is assumed to be corrected). It stays labelled should-refuse.

## Ablation

`make ablation` runs every split with each ranking rule. The grounding thresholds,
citation filters and answerability check stay the same, so only the ranking changes
([raw results](../eval/results/ablation-2026-12-07.json)).

**Hit@3**

| Ranking | dev | test | test2 | test3 | test4 | test5 | all |
|---|---|---|---|---|---|---|---|
| BM25 ranking only | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Dense ranking only | 0.88 | 0.73 | 0.88 | 0.70 | 0.80 | 0.83 | 0.79 |
| RRF k=60 (previous default) | 0.94 | 0.86 | 1.00 | 0.90 | 0.90 | 0.92 | 0.92 |
| RRF k=60, BM25 weight 2 | 1.00 | 0.91 | 1.00 | 0.90 | 0.95 | 1.00 | 0.95 |
| **Convex α=0.6 (default)** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |

**MRR**

| Ranking | dev | test | test2 | test3 | test4 | test5 | all |
|---|---|---|---|---|---|---|---|
| BM25 ranking only | 0.97 | 0.98 | 0.97 | 0.97 | 1.00 | 0.96 | 0.98 |
| Dense ranking only | 0.88 | 0.51 | 0.71 | 0.59 | 0.71 | 0.69 | 0.67 |
| RRF k=60 (previous default) | 0.88 | 0.79 | 0.83 | 0.85 | 0.85 | 0.88 | 0.84 |
| RRF k=60, BM25 weight 2 | 0.91 | 0.83 | 0.94 | 0.88 | 0.93 | 0.92 | 0.89 |
| **Convex α=0.6 (default)** | 0.97 | 0.93 | 0.97 | 0.95 | 1.00 | 1.00 | 0.97 |

**nDCG@3 (graded)**

| Ranking | dev | test | test2 | test3 | test4 | test5 | all |
|---|---|---|---|---|---|---|---|
| BM25 ranking only | 0.92 | 0.93 | 0.94 | 0.96 | 0.97 | 0.96 | 0.94 |
| Dense ranking only | 0.79 | 0.54 | 0.78 | 0.66 | 0.74 | 0.72 | 0.70 |
| RRF k=60 (previous default) | 0.83 | 0.80 | 0.91 | 0.89 | 0.88 | 0.89 | 0.86 |
| RRF k=60, BM25 weight 2 | 0.86 | 0.83 | 0.94 | 0.91 | 0.94 | 0.93 | 0.90 |
| **Convex α=0.6 (default)** | 0.92 | 0.92 | 0.95 | 0.97 | 0.97 | 0.96 | 0.95 |

**Citation accuracy (strict)**

| Ranking | dev | test | test2 | test3 | test4 | test5 | all |
|---|---|---|---|---|---|---|---|
| BM25 ranking only | 0.97 | 0.92 | 0.91 | 0.92 | 0.91 | 1.00 | 0.93 |
| Dense ranking only | 0.94 | 0.75 | 0.72 | 0.73 | 0.77 | 0.92 | 0.80 |
| RRF k=60 (previous default) | 0.91 | 0.84 | 0.81 | 0.85 | 0.84 | 1.00 | 0.87 |
| RRF k=60, BM25 weight 2 | 0.94 | 0.84 | 0.88 | 0.89 | 0.86 | 1.00 | 0.89 |
| **Convex α=0.6 (default)** | 0.97 | 0.85 | 0.91 | 0.92 | 0.93 | 1.00 | 0.92 |

**False refusals**

| Ranking | dev | test | test2 | test3 | test4 | test5 | all |
|---|---|---|---|---|---|---|---|
| BM25 ranking only | 0.00 | 0.14 | 0.00 | 0.15 | 0.00 | 0.00 | 0.06 |
| Dense ranking only | 0.06 | 0.27 | 0.00 | 0.30 | 0.10 | 0.17 | 0.16 |
| RRF k=60 (previous default) | 0.00 | 0.14 | 0.00 | 0.20 | 0.05 | 0.08 | 0.08 |
| RRF k=60, BM25 weight 2 | 0.00 | 0.14 | 0.00 | 0.20 | 0.00 | 0.00 | 0.07 |
| **Convex α=0.6 (default)** | 0.00 | 0.09 | 0.00 | 0.15 | 0.00 | 0.00 | 0.05 |

What the ablation says:

1. **Dense ranking alone is the weakest variant.** test MRR is 0.51. A small
   multilingual model does not separate EMC sub-topics well; most chunks score 0.5–0.7.
2. **Plain RRF is worse than BM25 ranking alone.** Fusing a strong and a weak ranker by
   ranks drags the strong one down.
3. **Convex fusion ≈ BM25 ranking.** It is slightly better on false refusals and slightly
   worse on test citations: within the noise of 20–30 questions. The default stays hybrid
   because it degrades gracefully if the notes are paraphrased more heavily than in this
   author-written set.
4. **The embedding model earns its place in grounding.** Same lexical ranking, with and
   without cosine-based grounding:

   | False refusals | BM25-only mode (no model) | BM25 ranking + cosine grounding |
   |---|---|---|
   | test | 0.18 | 0.14 |
   | test2 (zh → en cases) | 0.25 | 0.00 |
   | test3 (en → zh notes) | 0.40 | 0.15 |

## Results, final configuration

Extractive answers ([hybrid](../eval/results/2026-12-07.json),
[BM25-only](../eval/results/2026-12-07-bm25.json)):

| Hybrid | dev | **test** | test2 | test3 | test4 | test5 |
|---|---|---|---|---|---|---|
| Hit@3 | 1.00 | **1.00** | 1.00 | 1.00 | 1.00 | 1.00 |
| MRR | 0.97 | **0.93** | 0.97 | 0.95 | 1.00 | 1.00 |
| nDCG@3 (graded) | 0.92 | **0.92** | 0.95 | 0.97 | 0.97 | 0.96 |
| Citation accuracy (strict) | 0.97 | **0.85** | 0.91 | 0.92 | 0.93 | 1.00 |
| Citation accuracy (lenient) | 1.00 | **0.95** | 1.00 | 0.95 | 0.98 | 1.00 |
| Refusal rate | 1.00 | **1.00** | 0.75 | 1.00 | 1.00 | 1.00 |
| False refusals | 0.00 | **0.09** | 0.00 | 0.15 | 0.00 | 0.00 |

| BM25-only | dev | **test** | test2 | test3 | test4 | test5 |
|---|---|---|---|---|---|---|
| Hit@3 | 1.00 | **1.00** | 1.00 | 1.00 | 1.00 | 1.00 |
| MRR | 0.97 | **0.98** | 0.97 | 0.98 | 1.00 | 0.96 |
| nDCG@3 (graded) | 0.92 | **0.93** | 0.94 | 0.96 | 0.97 | 0.96 |
| Citation accuracy (strict) | 0.94 | **0.94** | 0.96 | 0.83 | 0.93 | 1.00 |
| Citation accuracy (lenient) | 0.97 | **0.96** | 1.00 | 0.88 | 0.96 | 1.00 |
| Refusal rate | 1.00 | **1.00** | 0.75 | 1.00 | 1.00 | 1.00 |
| False refusals | 0.00 | **0.18** | 0.25 | 0.40 | 0.05 | 0.00 |

## Error analysis (final configuration, hybrid, all splits)

19 of the 140 questions have an imperfect answer
([per-question results](../eval/results/2026-12-07.json)):

| Category | Count | Examples | Notes |
|---|---|---|---|
| A related note cited (lenient-correct) | 9 | t15, t17, c05: a LAN or cable case plus `common-mode-cable.md`; t21, e18 cite only the related note | Graded labels show these are mostly label strictness: lenient citation accuracy on `test` is 0.95 vs 0.85 strict. |
| An unrelated extra citation | 3 | d10 (slot question also cites CASE-012), d13 (CASE-010), e12 | Note questions have no related labels, so a case that illustrates the note counts as unrelated. |
| Single citation, wrong source | 1 | t03 | The right note is in the top 3 but is removed by the secondary-coverage filter. |
| False refusal | 5 | t14 ("chassis top cover" vs "top cover open"), d17 (「5 mH 換成 10 mH」) | Paraphrases and numbers: neither coverage nor cosine clears its threshold. |
| Should-refuse question answered | 1 | c17, antenna-factor calibration | Names no standard; the note mentions antenna factors. A semantic answerability check (an LLM judge or NLI model) would be the next step. |

## Threats to validity

* **Small and author-written.** 140 questions over 39 note sections and cases; one
  author wrote the corpus, the questions and the labels. A difference of one or two
  questions per split (0.05–0.09) is within noise.
* **Synthetic corpus.** Real lab notes are longer, messier and more repetitive, which
  usually helps dense retrieval and hurts BM25.
* **Splits get used up.** Each split was clean only for its first run after the change.
  After that it was looked at, so later numbers on it are optimistic. This is why each
  round got a new split.
* **Related labels written after the errors were seen.** The lenient metrics are a
  supplement; every decision used the strict ones.
* **Hit@3 is saturated.** It is 1.00 on every split in the final configuration, so it
  cannot rank variants any more; comparisons use MRR, nDCG@3, citation accuracy and
  false refusals. A harder question set would be needed to see top-3 misses again.
* **Retrieval only.** LLM answers (optional) are not scored; the evaluation measures what
  the extractive pipeline retrieves and cites.

## Next steps

1. A semantic answerability check (LLM judge or NLI) for questions like c17, run only
   when the LLM is enabled so offline mode stays deterministic.
2. Query-side normalisation of units and numbers ("5 mH", "10mH") for exact-value
   questions.
3. Related labels for note questions (e.g. the case that illustrates a note).
4. An evaluation of the LLM answer path (faithfulness to the cited excerpts).

## Reproduce

```bash
make model          # once: local embedding model (~230 MB)
make eval           # hybrid: eval/results/<date>.json
make eval-bm25      # BM25-only: eval/results/<date>-bm25.json
make ablation       # ranking variants: eval/results/ablation-<date>.json
python eval/run_eval.py --split dev --set rag_fusion=rrf   # any setting can be overridden
```
