# RAG evaluation: how the retrieval was improved, and how it was measured

This note documents how the question-answering part of EMC LabOps was evaluated and
improved over four rounds. Every number here was produced by a command in this repository
on the synthetic demo data, and can be reproduced (see [Reproduce](#reproduce)).

## TL;DR

* Four held-out question splits, each **committed to git before the change it measures**.
  Every tunable parameter was chosen on the `dev` split only.
* On the main held-out `test` split, hybrid retrieval went from Hit@3 0.86 / MRR 0.79 to
  **1.00 / 0.93**, and false refusals from 0.14 to **0.09**, while refusing every
  off-topic question.
* The biggest single gain came from replacing reciprocal rank fusion (RRF) with a convex
  combination of normalised scores. RRF discards score margins, so a slightly better
  cosine could outrank a much better keyword match.
* The ablation also shows where dense vectors help on this corpus. They contribute
  little to *ranking*: BM25 ranking alone is as good. Their value is in *grounding*: a
  cosine threshold lets a Chinese question be answered from an English case (and the
  reverse) when the words don't overlap.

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
    C --> A["Answer with [n] citations"]
```

* **Corpus.** 7 self-written Chinese debugging notes (27 sections) and 12 English debug
  cases, all synthetic.
* **Coverage.** The share of the question's IDF-weighted terms that occur in the chunk.
* **Answers.** Extractive (quoted snippets) in every evaluation, so runs are
  deterministic and need no API key.

## Method

| Split | Questions (answerable + refuse) | Committed | Purpose |
|---|---|---|---|
| `dev` | 22 (17 + 5) | while building | the only split used for tuning |
| `test` | 30 (22 + 8) | `6f1ed5c`, before first run | main held-out numbers |
| `test2` | 20 (16 + 4) | `3e60ee1`, before round 2 | Chinese questions about English cases |
| `test3` | 24 (20 + 4) | `e30e43a`, before round 3 | English questions about Chinese notes |
| `test4` | 24 (20 + 4) | `634a352`, before round 4 | Chinese note questions, exact part values |

The rules:

* A held-out split is run once before its change and once after.
* After that, it may be used for diagnosis, so the *next* round always gets a fresh split.
* Should-refuse questions are EMC-adjacent on purpose (ESD, surge, CISPR 25, MIL-STD-461,
  IEC 61000-4-6): they share vocabulary with the notes but are not answered by them.

Metrics, computed by `emc_labops/rag/evaluate.py`:

* **Hit@3**: an expected source is among the top 3 retrieved chunks.
* **MRR**: reciprocal rank of the first expected source within the top 3.
* **Citation accuracy**: the share of an answer's citations that are expected sources,
  averaged over answered questions.
* **Refusal rate**: should-refuse questions that were refused (higher is better).
* **False refusals**: answerable questions that were refused (lower is better).

## Iteration log

| Round | Problem found | Change | Measured on (held out) | Before → after (hybrid) |
|---|---|---|---|---|
| 1 | Answers cited loosely related chunks | Secondary citations must be within 0.10 cosine of the best (`rag_max_cosine_gap`) | `test` | citation accuracy 0.71 → 0.77 |
| 2 | Chinese questions missed the English cases | Optional `summary_zh` field on cases, indexed with them | `test2` | Hit@3 0.94 → 1.00; citation accuracy 0.54 → 0.67; false refusals 0.19 → 0.13 |
| 3 | English questions missed the Chinese notes; extra note citations | `EN:` translation line per note section; secondary citations need ≥ 0.3 coverage | `test3` | citation accuracy 0.72 → 0.85; false refusals 0.25 → 0.20 |
| 4 | RRF let a dense match outrank a far better keyword match | Convex score fusion, α = 0.6 | `test4` | Hit@3 0.90 → 1.00; MRR 0.85 → 1.00; citation accuracy 0.84 → 0.93; false refusals 0.05 → 0.00 |

In BM25-only mode (no embedding model), round 2 took test2 Hit@3 from 0.75 to 1.00, and
round 3 took test3 false refusals from 0.60 to 0.40. Round 4 does not change BM25-only
mode.

Round 3 had a cost: two Chinese questions about Chinese material dropped out of the
hybrid top 3, so `test` Hit@3 fell from 0.91 to 0.86. Round 4 fixed both. The cause was
the fusion rule, not the translations.

### Round 4 in detail

The failing pattern (dev q15: 「散熱片接地之後 300-500 MHz 改善了多少 dB？」):

| Chunk | BM25 score (rank) | Dense rank | Coverage | Cosine | RRF |
|---|---|---|---|---|---|
| CASE-011 (the answer) | **25.8** (1) | 10 | 0.69 | 0.56 | out of the top 3 |
| CASE-002 | 7.0 (3) | 1 | 0.24 | 0.65 | 1st |

CASE-011 wins BM25 by a factor of 3.6, but RRF only sees ranks: being first by a wide
margin counts the same as being first by a hair. Meanwhile every EMC text embeds close to
every other (cosines 0.55–0.65), so dense ranks are close to noise. A convex combination keeps the margins:

    score = α · bm25 / max(bm25) + (1 − α) · (cos − min cos) / (max cos − min cos)

Swept on dev (17 answerable questions):

| Setting | Hit@3 | MRR | Citation accuracy |
|---|---|---|---|
| RRF k=60 (previous) | 0.94 | 0.88 | 0.91 |
| RRF k ∈ {10, 30, 60}, BM25 weight ∈ {1.5, 2, 3} | 1.00 | 0.90–0.97 | 0.94–0.97 |
| Convex α ∈ {0.4 … 0.8} | 1.00 | 0.97 | 0.97–1.00 |
| Convex α = 0.3 | 0.94 | 0.94 | 1.00 (one false refusal) |

α = 0.6 was picked from the middle of the flat region rather than its best point, to
avoid fitting 17 questions. `tests/unit/test_rag.py::test_fusion_methods_rank_differently`
reproduces the failure on four synthetic chunks.

## Ablation

`make ablation` runs every split with each ranking rule. The grounding thresholds and
citation filters stay the same, so only the ranking changes
([raw results](../eval/results/ablation-2026-12-05.json)).

**Hit@3**

| Ranking | dev | test | test2 | test3 | test4 | all |
|---|---|---|---|---|---|---|
| BM25 ranking only | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Dense ranking only | 0.88 | 0.73 | 0.88 | 0.70 | 0.80 | 0.79 |
| RRF k=60 (previous default) | 0.94 | 0.86 | 1.00 | 0.90 | 0.90 | 0.92 |
| RRF k=60, BM25 weight 2 | 1.00 | 0.91 | 1.00 | 0.90 | 0.95 | 0.95 |
| **Convex α=0.6 (default)** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |

**MRR**

| Ranking | dev | test | test2 | test3 | test4 | all |
|---|---|---|---|---|---|---|
| BM25 ranking only | 0.97 | 0.98 | 0.97 | 0.97 | 1.00 | 0.98 |
| Dense ranking only | 0.88 | 0.51 | 0.71 | 0.59 | 0.71 | 0.67 |
| RRF k=60 (previous default) | 0.88 | 0.79 | 0.83 | 0.85 | 0.85 | 0.84 |
| RRF k=60, BM25 weight 2 | 0.91 | 0.83 | 0.94 | 0.88 | 0.93 | 0.89 |
| **Convex α=0.6 (default)** | 0.97 | 0.93 | 0.97 | 0.95 | 1.00 | 0.96 |

**Citation accuracy**

| Ranking | dev | test | test2 | test3 | test4 | all |
|---|---|---|---|---|---|---|
| BM25 ranking only | 0.97 | 0.92 | 0.91 | 0.92 | 0.91 | 0.93 |
| Dense ranking only | 0.94 | 0.75 | 0.72 | 0.73 | 0.77 | 0.78 |
| RRF k=60 (previous default) | 0.91 | 0.84 | 0.81 | 0.85 | 0.84 | 0.85 |
| RRF k=60, BM25 weight 2 | 0.94 | 0.84 | 0.88 | 0.89 | 0.86 | 0.88 |
| **Convex α=0.6 (default)** | 0.97 | 0.85 | 0.91 | 0.92 | 0.93 | 0.91 |

**False refusals**

| Ranking | dev | test | test2 | test3 | test4 | all |
|---|---|---|---|---|---|---|
| BM25 ranking only | 0.00 | 0.14 | 0.00 | 0.15 | 0.00 | 0.06 |
| Dense ranking only | 0.06 | 0.27 | 0.00 | 0.30 | 0.10 | 0.16 |
| RRF k=60 (previous default) | 0.00 | 0.14 | 0.00 | 0.20 | 0.05 | 0.08 |
| RRF k=60, BM25 weight 2 | 0.00 | 0.14 | 0.00 | 0.20 | 0.00 | 0.07 |
| **Convex α=0.6 (default)** | 0.00 | 0.09 | 0.00 | 0.15 | 0.00 | 0.05 |

What the ablation says:

1. **Dense ranking alone is the weakest variant.** test MRR is 0.51. A small
   multilingual model does not separate EMC sub-topics well; most chunks score 0.5–0.7.
2. **Plain RRF is worse than BM25 ranking alone.** Fusing a strong and a weak ranker by
   ranks drags the strong one down.
3. **Convex fusion ≈ BM25 ranking.** It is slightly better on test false refusals and
   test4 citations and slightly worse on test citations: within the noise of 20–30
   questions. The default stays hybrid because it degrades gracefully if the notes are
   paraphrased more heavily than in this author-written set.
4. **The embedding model earns its place in grounding.** Same lexical ranking, with and
   without cosine-based grounding:

   | False refusals | BM25-only mode (no model) | BM25 ranking + cosine grounding |
   |---|---|---|
   | test | 0.18 | 0.14 |
   | test2 (zh → en cases) | 0.25 | 0.00 |
   | test3 (en → zh notes) | 0.40 | 0.15 |

## Error analysis (final configuration, all splits)

The hybrid run has 20 imperfect answers out of 120 questions
([per-question results](../eval/results/2026-12-05.json)):

| Category | Count | Examples | Notes |
|---|---|---|---|
| A related note cited next to the right case | 10 | t15, t17, c05: a LAN or cable case plus `common-mode-cable.md` | Mostly a labelling question: the note *is* relevant, but the labels list only the case. A graded relevance label would score these as partly right. |
| Single citation, wrong source | 3 | t03, t21, e18 | The right chunk is in the top 3 (Hit@3 = 1) but is removed by the secondary-coverage filter. |
| False refusal | 5 | t14 ("chassis top cover" vs "top cover open"), d17 (「5 mH 換成 10 mH」) | Paraphrases and numbers: neither coverage nor cosine clears its threshold. |
| Should-refuse question answered | 2 | c17 antenna-factor calibration, d22 IEC 61000-3-2 limits | Strong overlap with a note that mentions correction factors or harmonics. A threshold cannot separate these; it needs an answerability check (e.g. an LLM judge or NLI). |

## Threats to validity

* **Small and author-written.** 120 questions over 39 note sections and cases; one author wrote
  the corpus, the questions and the labels. Differences of one or two questions per split
  (0.05–0.09) are within noise.
* **Synthetic corpus.** Real lab notes are longer, messier and more repetitive, which
  usually helps dense retrieval and hurts BM25.
* **Splits get used up.** Each split was clean only for its first after-run. After that it
  was looked at, so later numbers on it are optimistic. This is why each round got a
  new split.
* **Retrieval only.** LLM answers (optional) are not scored; the evaluation measures what
  the extractive pipeline retrieves and cites.

## Next steps

1. Graded relevance labels (primary / related) instead of a flat expected-source list.
2. An answerability check for the two over-answered off-topic questions.
3. Query-side normalisation of units and numbers ("5 mH", "10mH") for exact-value questions.
4. An evaluation of the LLM answer path (faithfulness to the cited excerpts).

## Reproduce

```bash
make model          # once: local embedding model (~230 MB)
make eval           # hybrid: eval/results/<date>.json
make eval-bm25      # BM25-only: eval/results/<date>-bm25.json
make ablation       # ranking variants: eval/results/ablation-<date>.json
python eval/run_eval.py --split dev --set rag_fusion=rrf   # any setting can be overridden
```
