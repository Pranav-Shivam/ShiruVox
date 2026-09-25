# RAG evaluation

Measures the quality of ShiruVox's retrieval-augmented answers with four RAGAS-style metrics,
compares retrieval configurations, and shows results in an in-app dashboard (`/eval`).

**Headline.** On this benchmark, no retrieval tuning improved answer quality. The one clear win is
speed: turning off HyDE (the LLM-generated hypothetical answer used to query the vector store) leaves
overall quality statistically indistinguishable from baseline and cuts mean latency from 12.7 s to 6.7 s. The keyword half of
"hybrid" search almost never matches natural-language questions, and the model rarely declines to
answer when the material doesn't contain the answer.

## What is measured

Pipeline under test: `RetrievalService.hybrid_search` (HyDE, then vector + keyword search, then
reciprocal-rank fusion) and the chat answer prompt. Scope: document chat, YouTube chat, and study
features (faithfulness and precision only). OCR, TTS and voice are out of scope.

| Metric | Question it answers | Range |
|---|---|---|
| Faithfulness | What fraction of the answer's claims are supported by the retrieved contexts? | 0-1 |
| Context precision | Are the relevant chunks ranked above the irrelevant ones? (rank-weighted) | 0-1 |
| Context recall | Do the retrieved chunks contain the information in the ground-truth answer? | 0-1 |
| Answer relevancy | How directly and completely does the answer address the question? | 0-1 |

Definitions and edge cases (abstentions, empty contexts) are in [`judge/rubric.md`](judge/rubric.md)
(rubric version `v1`). **Answer relevancy is an LLM-rated score, not the embedding-based RAGAS
variant.** For unanswerable questions, abstaining is the correct behaviour.

## How it was built

```
corpus (3 PDFs + 3 videos) -> ingest into isolated DB -> 156-question dataset
   -> run.py (retrieve + generate, one config) -> judge batches (Claude agents)
   -> score.py (validate + merge) -> results/<run>.json -> compare.py / dashboard
```

1. **Corpus and dataset.** Public-domain texts plus three YouTube videos (Whisper transcripts where
   captions were missing). LLM agents read the source and wrote 156 question/answer pairs, on purpose
   including unanswerable and multi-chunk questions. A schema test and a pinned sha256 keep the
   dataset fixed between runs.
2. **Tunable retrieval.** `hybrid_search` gained four knobs (`use_hyde`, `rrf_k`, `overfetch`,
   `mode`) with tests and unchanged defaults, so every experiment is a YAML config, not a code edit.
3. **Runner.** For each question: retrieve, build the chat prompt, generate, record contexts, answer
   and latency. Eval data lives in its own Postgres database and Chroma directory so it cannot be
   wiped by the backend test suite (which truncates the dev database).
4. **Judging with parallel Claude agents.** Each run is cut into batches of 10 samples; one agent per
   batch scores the four metrics against a versioned rubric (`judge/rubric.md`). `score.py` refuses to
   merge unless every sample has a score, so partial or malformed judging cannot reach the results.
5. **Statistics.** Runs are compared with a paired bootstrap 95% CI over per-sample differences, and a
   change is called an improvement only if the interval excludes zero.
6. **Serving.** The backend exposes the committed result files; the `/eval` dashboard renders them.
   Results follow a JSON schema (`results/run.schema.json`) shared by both sides.

### Decisions worth explaining

- **Claude agents as judge instead of an API-key judge.** No extra key or spend, parallel by
  design, and the rubric is auditable. Cost: a single-model judge, so it needs human validation.
- **Isolated eval storage.** Found the hard way: a test run truncated the ingested corpus.
- **Rank runs by paired CI, not by raw means.** Differences of 0.01 to 0.02 are noise on 156 items.
- **Abstention counts as correct on unanswerable questions**, which is what exposed that the app's
  prompt never tells the model to decline.

### Problems hit and fixed

| Problem | Fix |
|---|---|
| Dashboard rendered blank on the real backend: list endpoint returned a flat shape, frontend expected nested. Each side had only been tested against its own mock. | Aligned the contract, added the schema, re-verified in a browser against the real backend. |
| Keyword-only run aborted: an "empty retrieval means missing corpus" check fired on a legitimate result. | Skip that check in keyword mode. Also produced the finding that keyword search matched 24 of 156 queries. |
| Duplicate generation processes appended duplicate rows. | Deduplicated, restored dataset order, re-cut batches. |
| Judge agents hit the concurrency cap and a spend limit. | Launched in waves and re-ran only the failed batches. |
| First README draft overstated significance (CI was on the overall score only). | Reworded to claim only what the test supports. |

### What I would do next

Human-label 40 samples to measure judge agreement (tooling ready in `validation/`), review the
synthetic dataset, fix keyword matching for natural-language queries, add an abstention instruction
to the chat prompt, and run a small eval on every PR.

## Setup

| | |
|---|---|
| Corpus | 3 public-domain Gutenberg excerpts (Einstein *Relativity* Part I, Swift *A Modest Proposal*, Sun Tzu *Art of War* ch. 1-3) and 3 YouTube videos (transcribed with Whisper because captions were unavailable) |
| Dataset | 156 questions: 111 document chat, 36 YouTube chat, 9 study. Difficulty: 28 easy, 71 medium, 44 hard, 13 unanswerable. 16 document items and 19 video items need more than one chunk. |
| Dataset hash | `eval/datasets/eval_v1.sha256` (sha256 `eb3087c1...7d982`) |
| Generation model | `openai:gpt-5-mini`, embeddings `text-embedding-3-small` |
| Judge | `claude-sonnet-5` agents, batches of 10 items, rubric `v1`, no outside knowledge allowed |
| Baseline config | hybrid, HyDE on, RRF k=60, n_results=5, default overfetch |

## Results

Eight runs over the same 156 items. Deltas are versus `baseline`; the last column is the paired
bootstrap 95% confidence interval of the mean per-sample score difference (mean of the available
metrics per item). `*` marks intervals that exclude zero.

| Run | Faithfulness | Ctx precision | Ctx recall | Answer relevancy | Overall | Overall delta vs baseline (95% CI) | Mean latency (s) |
|---|---|---|---|---|---|---|---|
| baseline | 0.757 | 0.778 | 0.952 | 0.900 | 0.847 | - | 12.7 |
| n_results8 | 0.752 (-0.005) | 0.769 (-0.009) | 0.966 (+0.014) | 0.897 (-0.004) | 0.846 | -0.004 [-0.022, +0.013] | 13.3 |
| rrf_k20 | 0.746 (-0.011) | 0.785 (+0.006) | 0.948 (-0.004) | 0.899 (-0.001) | 0.844 | -0.006 [-0.021, +0.009] | 13.3 |
| no_hyde | 0.738 (-0.019) | 0.775 (-0.003) | 0.948 (-0.004) | 0.906 (+0.006) | 0.842 | -0.006 [-0.025, +0.012] | 6.7 |
| n_results3 | 0.741 (-0.016) | 0.766 (-0.012) | 0.915 (-0.037) | 0.887 (-0.014) | 0.827 | -0.021 [-0.041, -0.004] * | 13.1 |
| vector_only | 0.744 (-0.013) | 0.731 (-0.048) | 0.937 (-0.015) | 0.889 (-0.011) | 0.825 | -0.026 [-0.046, -0.007] * | 13.4 |
| rrf_k120 | 0.725 (-0.032) | 0.760 (-0.018) | 0.928 (-0.024) | 0.882 (-0.019) | 0.824 | -0.024 [-0.043, -0.005] * | 13.5 |
| keyword_only | 0.339 (-0.418) | 0.144 (-0.634) | 0.231 (-0.721) | 0.628 (-0.273) | 0.335 | -0.500 [-0.549, -0.449] * | 8.7 |

Regenerate this table with `python eval/compare.py`. "Overall" is an unweighted mean used only to
rank runs; it is not a RAGAS metric.

### Before / after

"Before" is the shipped configuration (`baseline`). "After" is `no_hyde`, the only change that
helps: the overall score is statistically indistinguishable from baseline (per-metric differences are
0.02 or less, and were not tested individually), and speed roughly doubles.

| | Faithfulness | Ctx precision | Ctx recall | Answer relevancy | Mean latency | p95 latency |
|---|---|---|---|---|---|---|
| Before (baseline) | 0.757 | 0.778 | 0.952 | 0.900 | 12.7 s | 23.9 s |
| After (no_hyde) | 0.738 | 0.775 | 0.948 | 0.906 | 6.7 s | 13.5 s |

### What the runs show

- **HyDE does not pay for itself here.** Removing it leaves the overall score within noise (CI includes
  zero) and halves latency. This corpus is short and well structured, so the result may not carry over to
  large or noisy collections.
- **Tuning RRF k or retrieving more chunks did nothing measurable.** Smaller `n_results` (3) hurts
  recall; `n_results` 8 raises recall by 0.014 but does not move the overall score.
- **The keyword leg is effectively broken for questions.** With keyword-only retrieval, 132 of 156
  queries retrieved nothing at all. Hybrid still beats vector-only on precision (0.778 vs 0.731),
  so the leg contributes when it matches, but fixing keyword matching for natural-language queries
  is likely the largest untapped retrieval gain.
- **The model does not abstain.** On the 13 unanswerable questions, baseline faithfulness is 0.40
  (0.79 on answerable ones): it answers from its own knowledge instead of saying the material
  doesn't cover it. The chat prompt has no instruction to decline.
- **YouTube faithfulness is low (0.52 vs 0.83 for documents).** Whisper transcripts are noisy, and
  answers drift from what the chunks literally say. This was not separated from model behaviour.
- **Study precision is low (0.32)** but rests on 9 items only.

## Judge validation

**Status: not yet run.** The scores above come from an LLM judge, so agreement with human judgement
has to be measured, and it has not been. A 40-item sheet with the judge's scores hidden is ready:

1. Open `eval/validation/label_sheet.csv` and fill the four `human_*` columns with `0`, `0.5` or `1`
   using the definitions in `judge/rubric.md` (leave a cell blank if it does not apply).
2. Run `python eval/validation/agreement.py`. It prints Pearson correlation, mean absolute
   difference and the share of labels the judge matches within 0.25, per metric, and writes
   `eval/validation/agreement.json`.
3. Paste the table here.

Until then, treat the absolute scores as indicative and the run-to-run comparisons (same judge,
same rubric, same items) as the more reliable signal.

## Dashboard

Login-protected page at `/eval` with four views: Overview (sortable runs table), Compare (baseline
vs a candidate with deltas), History (trend per metric) and Drill-down (lowest-scoring samples with
question, retrieved contexts, answer and ground truth). It reads the committed files in
`eval/results/` through `GET /api/v1/eval/runs` and `GET /api/v1/eval/runs/{run_id}`; no API key or
LLM is needed to view results.

![Overview](../docs/eval/screenshots/01-overview.png)
![Compare](../docs/eval/screenshots/02-compare.png)
![History](../docs/eval/screenshots/03-history.png)
![Drill-down](../docs/eval/screenshots/04-drilldown.png)

## Limitations

- **Synthetic, unreviewed dataset.** All 156 question/answer pairs were written by an LLM agent
  reading the source text, and have not been human-reviewed. Four items from the noisiest video
  transcript (`dp-06`, `dp-07`, `dp-10`, `dp-11`) have the least reliable ground truth. The set
  includes unanswerable and multi-chunk items on purpose, but synthetic questions tend to echo the
  source wording and may flatter lexical retrieval.
- **Single LLM judge, not validated yet** (see above). One model family, one rubric, no ensemble.
- **Answer relevancy is LLM-rated,** so it is not comparable to published embedding-based RAGAS numbers.
- **Small and narrow.** 156 items over 6 sources; the study surface has 9 items. Confidence
  intervals are computed over items, not over repeated runs, so generation and judge randomness are
  not captured.
- **Latency is noisy.** The seven tuning runs were generated with up to five running concurrently,
  and the baseline ran alone. The HyDE effect (about 2x) is far larger than that confound, but
  small latency differences between other runs mean nothing.
- **Prompt is mirrored, not shared.** The runner copies the chat prompt template
  (`backend/app/chat/service.py`) because the service is coupled to conversation storage. A later
  change to the app's prompt will not reach the eval automatically.
- **Token usage is not recorded** (the provider interface does not expose it), so results carry
  latency but not cost.
- **Video text.** Whisper output contains errors. Committed results keep only 200-character excerpts
  of video contexts; full transcripts are not committed and are re-fetched by `ingest.py`.
- **Licensing.** Public-domain status of the Gutenberg texts was checked for the US only (see
  `corpus/LICENSES.md`). The three videos are third-party uploads under the standard YouTube
  licence; only our own short questions and answers derived from them are committed.
- **Storage.** Evaluation data lives in its own Postgres database (`shiruvox_eval`) and Chroma
  directory because `backend/conftest.py` truncates the app tables of the dev database at the end
  of every test session.

## Reproduce

```bash
# once: create the eval database and apply migrations
DATABASE_URL=postgresql://.../shiruvox_eval python -m migrations.apply    # from backend/

# ingest the corpus (documents + videos) into the eval database
EVAL_USER_PASSWORD=... python eval/ingest.py

# generate answers for one config, then cut judge batches
python eval/run.py --config eval/configs/baseline.yaml --dataset eval/datasets/eval_v1.jsonl --run-id baseline
python eval/judge/make_batches.py --run-id baseline --size 10

# judge each eval/results/.work/<run_id>/batches/batch_NN.json against judge/rubric.md, writing
# scores/batch_NN.jsonl, then merge into eval/results/<run_id>.json
python eval/score.py --run-id baseline --judge-model claude-sonnet-5

python eval/compare.py            # table above
python -m pytest eval/tests -q    # dataset, scoring and validation tests
```

Generation calls the app's default LLM provider and embeddings, so it needs `OPENAI_API_KEY` in
`backend/.env`. Scoring needs no key: the judge step is done by agents reading the batch files.
Re-running produces new numbers within judge and generation noise.
