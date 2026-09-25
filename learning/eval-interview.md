# Interview story: measuring RAG quality in ShiruVox

Talk track and prep notes for presenting the eval harness. Everything here is backed by the repo:
numbers come from `eval/results/*.json` (regenerate with `python eval/compare.py`), method details
are in [`eval/README.md`](../eval/README.md).

---

## 0. The 60-second version

> ShiruVox is a study app: you upload PDFs or YouTube links and chat with them. It had a RAG
> pipeline (HyDE, then vector plus keyword search, then reciprocal-rank fusion) but no way to say
> whether it was any good. I built an evaluation harness: a 156-question benchmark, four RAGAS-style
> metrics, eight configurations compared with confidence intervals, and a dashboard inside the app.
> The main result was that turning off HyDE halves latency (12.7 s to 6.7 s) with no measurable
> quality loss, and that no other tuning helped. It also surfaced two real product problems: the
> keyword search returns nothing for 132 of 156 natural-language questions, and the model doesn't
> abstain when the answer isn't in the material. I'm upfront that the judge is a single LLM and
> that I haven't finished validating it against human labels.

Three sentences to land if you have only ten seconds: **measured, not guessed; a real finding
(HyDE costs 2x latency for nothing); honest about limits.**

---

## 1. Before: where things stood

- ShiruVox merges several earlier projects into one app. Users upload PDFs or YouTube links, chat
  with them (single persona or dual-learner), take notes, get per-page explanations, search.
- Every text feature goes through one retrieval core, `RetrievalService.hybrid_search`:
  1. **HyDE**: an LLM writes a hypothetical answer and that text is embedded for the vector query.
  2. **Vector search** (Chroma) and **keyword search** (Postgres) run side by side, each over-fetching
     `n x 4` candidates.
  3. **Reciprocal-rank fusion** (`RRF_K = 60`) merges the two lists, top 5 go to the prompt.
- Chat builds a prompt from those chunks and streams an answer.
- **The gap:** no quality measurement. Every setting (HyDE on, k = 60, top 5, hybrid) was a default
  chosen by intuition. "How do you know it works?" had no answer beyond "it looks fine when I try it".

Why this matters: in an interview, "I built a RAG app" is common; "I measured it and here is what I
learned" is not.

---

## 2. What we researched

### 2.1 What is worth measuring
RAGAS-style metrics split RAG quality into retrieval and generation, so failures can be located:

| Metric | Question | Where a low score points |
|---|---|---|
| Context precision | Are relevant chunks ranked above irrelevant ones? | Retrieval ranking |
| Context recall | Do the retrieved chunks contain what's needed? | Retrieval coverage |
| Faithfulness | Are the answer's claims supported by the chunks? | Generation (hallucination) |
| Answer relevancy | Does the answer address the question? | Generation / prompt |

### 2.2 What the repo already offered
- No "MindMap" code exists (it is only a name in the README), so the scope became the **whole app**,
  not one module. This was your call and a good one: one shared retrieval core means evaluating it
  once covers chat, YouTube and study.
- The tuning knobs already existed conceptually (HyDE on/off, `RRF_K`, `n_results`, overfetch,
  vector vs keyword vs hybrid). That gave a natural before/after experiment for free.
- Scope honesty: RAGAS fits question-answering. OCR, TTS and voice audio are out of scope; study
  features get only the metrics that make sense.

### 2.3 Options weighed for each decision

| Decision | Options considered | Chosen | Why |
|---|---|---|---|
| Dashboard | Streamlit, static HTML, React page in the app | **React page in the app** | Reads as "eval is part of the product"; the frontend already has UI kit, theme, auth and a page pattern to copy. Cost: more work, plus a small read-only API. |
| Judge | Local small model (Ollama), OpenAI API, Claude API, embedding-only scoring | **Claude agents** (see 4.4) | Small local models are noisy on multi-step reasoning; agents needed no extra key or spend and run in parallel. |
| Dataset | Use my own documents, synthetic Q&A from public-domain material | **Synthetic from public domain** | Public repo, so nothing private or unlicensed can be in it. |
| Repo | Separate eval repo, same repo | **Same repo** | The harness imports the real pipeline; a separate repo would drift from it. |
| Extra idea: Laya | Use it as a judge, as a reranker, as a cheap proxy metric | **Dropped for v1** | See below. |

### 2.4 The Laya detour (good interview material)
You had used a fast open-source classifier on an earlier RFQ project (score 3,000 of 40,000
emails). I checked the model: from its site it is a small encoder classifier (ModernBERT, about
421M parameters, about 33 ms per query) that returns a choice or a score, not generated text. I only
read the site; I did not run it.

Conclusion: it **cannot replace the RAGAS judge**, because faithfulness needs a generative model to
break an answer into claims. It could be a **reranker or relevance filter** and a **cheap proxy
metric**. We dropped it for v1 to keep scope tight. The transferable lesson from the RFQ project is
still used: *sample instead of scoring everything, and validate the scorer against human labels*.

---

## 3. Why we reached this design (the reasoning chain)

1. **We need numbers that can be compared**, so the dataset must be frozen (sha256-pinned) and every
   run must record its config, judge model and rubric version.
2. **Tuning must not need code edits**, so the retrieval knobs became parameters with unchanged
   defaults and each experiment is a YAML file.
3. **The corpus must be legally publishable**, so public-domain texts plus videos where only our own
   short questions and answers are committed.
4. **A judge needs a rubric**, so the rules (including "abstaining on an unanswerable question is
   correct") are written down and versioned in `judge/rubric.md`.
5. **Small differences need statistics**, so runs are compared with a paired bootstrap confidence
   interval, and only an interval that excludes zero counts as a real change.
6. **The result must be reviewable**, so the app has a dashboard, and the API contract has a JSON
   schema.

---

## 4. The plan and how it works

```
corpus (3 PDFs + 3 videos) -> ingest into isolated DB -> 156-question dataset
   -> run.py (retrieve + generate, one config) -> judge batches (Claude agents)
   -> score.py (validate + merge) -> results/<run>.json -> compare.py / dashboard
```

### 4.1 Corpus and dataset
- Three Project Gutenberg excerpts (Einstein *Relativity* Part I, Swift *A Modest Proposal*, Sun Tzu
  *Art of War* ch. 1-3) and three YouTube videos. Captions were unavailable, so they were transcribed
  with the app's own Whisper fallback.
- 156 questions written by LLM agents reading the source: 111 document chat, 36 YouTube chat, 9
  study. Difficulty: 28 easy, 71 medium, 44 hard, **13 unanswerable** on purpose. Some need more than
  one chunk.
- Guarded by a schema test and a pinned hash.

### 4.2 Making the pipeline tunable
`hybrid_search` gained `use_hyde`, `rrf_k`, `overfetch` and `mode` (hybrid / vector / keyword). Tests
cover them and the defaults are unchanged, so production behaviour did not move.

### 4.3 The runner
`eval/run.py` takes a config and the dataset. For each question it retrieves, builds the same prompt
shape as chat, generates with `openai:gpt-5-mini` (embeddings `text-embedding-3-small`), and records
contexts, answer and latency. Eval data lives in its own Postgres database (`shiruvox_eval`) and
Chroma directory, because the backend test suite truncates the dev database (learned the hard way,
see section 6).

### 4.4 The judge: parallel Claude agents
- Each run is cut into batches of 10 samples. One `claude-sonnet-5` agent scores each batch against
  the rubric. Batches launch in parallel waves.
- `score.py` refuses to merge unless every sample is scored, so partial judging can't slip through.
- **Why not the OpenAI key for judging?** No extra spend, parallel by design, and the rubric is
  auditable. **Trade-off:** a single-model judge, and this is not the `ragas` library itself:
  answer relevancy is LLM-rated instead of embedding-based, so it is not comparable to published
  RAGAS numbers. The README says so.

### 4.5 Statistics
Paired bootstrap 95% CI over per-sample mean-score differences versus baseline. Paired because every
run answers the same 156 questions, which removes question difficulty as a noise source.

### 4.6 Runs
Baseline plus seven single-change variants:
`no_hyde`, `vector_only`, `keyword_only`, `rrf_k20`, `rrf_k120`, `n_results3`, `n_results8`.
We chose "lean" (7 runs) over a full sweep to keep judging cost and time bounded.

### 4.7 Serving and dashboard
Read-only, login-protected routes serve the committed result files. The `/eval` page has Overview,
Compare, History and Drill-down (lowest-scoring samples with question, contexts, answer, ground
truth). Committed results mean the dashboard works after cloning, with no API key.

---

## 5. Results and what they mean

| Run | Faith | Prec | Recall | Relev | Overall delta vs baseline (95% CI) | Latency |
|---|---|---|---|---|---|---|
| baseline | 0.757 | 0.778 | 0.952 | 0.900 | - | 12.7 s |
| n_results8 | 0.752 | 0.769 | 0.966 | 0.897 | -0.004 [-0.022, +0.013] | 13.3 |
| rrf_k20 | 0.746 | 0.785 | 0.948 | 0.899 | -0.006 [-0.021, +0.009] | 13.3 |
| **no_hyde** | 0.738 | 0.775 | 0.948 | 0.906 | -0.006 [-0.025, +0.012] | **6.7** |
| n_results3 | 0.741 | 0.766 | 0.915 | 0.887 | -0.021 [-0.041, -0.004] * | 13.1 |
| vector_only | 0.744 | 0.731 | 0.937 | 0.889 | -0.026 [-0.046, -0.007] * | 13.4 |
| rrf_k120 | 0.725 | 0.760 | 0.928 | 0.882 | -0.024 [-0.043, -0.005] * | 13.5 |
| keyword_only | 0.339 | 0.144 | 0.231 | 0.628 | -0.500 [-0.549, -0.449] * | 8.7 |

`*` = interval excludes zero (real change).

**Conclusion 1: no tuning improved quality.** The defaults were already on a plateau for this corpus.

**Conclusion 2: HyDE is not worth its cost here.** Quality is statistically indistinguishable from
baseline, mean latency drops 12.7 s to 6.7 s, p95 from 23.9 s to 13.5 s. That is the "after" config.
Caveat: the corpus is small and clean; on large noisy collections HyDE may earn its keep.

**Conclusion 3: hybrid still beats vector-only** on precision (0.778 vs 0.731) and overall, so the
keyword leg helps when it fires.

**Product findings the harness exposed (the most valuable part):**
- **Keyword search is nearly dead for questions.** With keyword-only, 132 of 156 queries retrieved
  nothing. Fixing keyword matching for natural-language queries is probably the largest untapped gain.
- **The model does not abstain.** On the 13 unanswerable questions, faithfulness is 0.40 (0.79 on
  answerable ones). The prompt never tells the model to decline.
- YouTube faithfulness is low (0.52 vs 0.83 for documents), likely noisy transcripts, not separated
  from model behaviour. Study precision is low (0.32) but rests on only 9 items.

---

## 6. Problems hit (tell these; they show engineering judgment)

| Problem | What it taught |
|---|---|
| Dashboard rendered blank against the real backend: list endpoint was flat, frontend expected nested. Each side was tested only against its own mock. | Test the contract end to end; a JSON schema shared by both sides. |
| Backend pytest truncated the ingested eval corpus (the conftest wipes `DATABASE_URL`'s tables). | Isolate eval storage from anything a test run can touch. |
| Keyword-only run aborted: an "empty retrieval means missing corpus" guard fired on a legitimate result. | Fail-fast checks must not encode assumptions that an experiment violates. |
| Duplicate generation processes appended duplicate rows. | Deduplicate, and never trust append-only files with concurrent writers. |
| Concurrency cap and a monthly spend limit interrupted judging. | Launch in waves; re-run only failed batches; `score.py` makes gaps loud. |
| First README draft overstated significance (CI was on the overall score only). | Claim only what the test supports. |

---

## 7. Limitations (say them before you are asked)

- **The judge is a single LLM and is not yet validated against humans.** The 40-item label sheet and
  the agreement script are built; the human labels are the missing step. Absolute scores are
  indicative; run-to-run comparisons (same judge, rubric and items) are the more reliable signal.
- **Synthetic, unreviewed dataset.** Written by an LLM; questions may echo source wording and flatter
  lexical retrieval. Four items from the noisiest transcript have the weakest ground truth.
- **Small and narrow:** 156 items, 6 sources, 9 study items. CIs are over items, not repeated runs,
  so generation and judge randomness are not captured.
- **Latency was measured with up to five runs at once**; the 2x HyDE gap is far larger than that
  confound, small differences between other runs mean nothing.
- **Prompt is mirrored, not shared** with the chat service, so a later prompt change won't reach the
  eval automatically. Token usage isn't recorded, so no cost figures.

---

## 8. Why this is a good option (the defense)

- **Measures the real code path**, not a toy: it calls `hybrid_search` directly.
- **Reproducible**: pinned dataset, config-per-run, rubric version, judge model recorded per run.
- **Statistically honest**: paired CI instead of eyeballing 0.01 differences.
- **Actionable**: it found a 2x latency win and two concrete product bugs.
- **Cheap**: judge cost was zero extra spend; generation was small (a few dollars class).
- **Reviewable**: dashboard plus committed results, no key needed to look.

---

## 9. Other options to explore

**Retrieval improvements (highest value first)**
1. Fix keyword search for natural-language queries (use Postgres full-text with `plainto_tsquery` or
   OR-semantics, BM25, or query-term extraction). Re-run and check the 132/156 empty rate.
2. Add an abstention instruction to the chat prompt and measure faithfulness on the 13 unanswerable
   items.
3. A cross-encoder reranker (or the Laya classifier as a relevance filter) after `hybrid_search`.
4. Chunking experiments: size, overlap, semantic chunking, adding page/timestamp metadata.
5. Query rewriting or multi-query instead of HyDE; HyDE only for short or vague queries.
6. Different embedding models; larger `n_results` with reranking.

**Evaluation improvements**
1. Finish judge validation: label 40 samples, report Pearson, mean abs. difference, within-0.25.
2. Human-review the synthetic dataset, or add questions from real user logs.
3. Second judge from a different model family, report agreement (reduces single-judge bias).
4. Repeat runs to measure generation and judge noise; report variance, not one sample.
5. Use the actual `ragas` library or embedding-based answer relevancy for comparability.
6. Record token usage and cost per run; add cost and latency to the trade-off table.
7. Larger and more varied corpus (noisy scans, long documents, multilingual).
8. Test generation-model choices (smaller, local Ollama) against the same benchmark.

**Engineering**
1. GitHub Action running a small eval subset on PRs, failing on CI-significant regressions.
2. Share the prompt template with `ChatService` so the eval can't drift.
3. "Run eval" button in the dashboard that triggers a run (skipped in v1 to keep it deterministic).
4. Cheap classifier proxy metric across all samples, cross-checked against the LLM judge (the RFQ
   pattern: sample with the strong judge, cover everything with the fast one, report agreement).

---

## 10. Likely interview questions, short answers

**How do you know your eval is trustworthy?**
Partly I don't yet, and I say so. Comparisons are same-judge, same-rubric, same-items, which cancels
much judge bias. Validation is prepared: 40 hidden-score samples to hand-label and an agreement
script. Until that's done I treat absolute scores as indicative.

**Why an LLM as judge?**
Faithfulness and recall need claim-level reasoning; string metrics can't do it. Cost of that choice
is judge bias, hence validation and a versioned rubric.

**Why not use the `ragas` package?**
I follow its metric definitions but use my own rubric and an agent judge with no extra API spend,
and LLM-rated relevancy. That means my numbers aren't comparable to published ones, and I say so.

**Is a difference of 0.01 meaningful?**
No. On 156 items it is inside the noise; that's why I use a paired bootstrap and only call a change
real when the interval excludes zero.

**Why remove HyDE, isn't it a best practice?**
It's a technique, not a rule. Here it adds an LLM call to every query and I couldn't measure a
benefit. On a larger noisy corpus it might. The point is the decision is now evidence-based.

**What was the hardest bug?**
The blank dashboard: two sides each tested against their own mock disagreed on the response shape.
The fix was a shared schema and testing against the real backend.

**What would you do next?**
Finish judge validation, fix keyword search, add an abstention instruction, add a PR eval action.

**Did you use AI to build it?**
Yes. Claude agents wrote the question set and act as the judge, and I directed the design, reviewed
the results and caught issues such as the overstated significance claim. I can explain every
component and its limits.
