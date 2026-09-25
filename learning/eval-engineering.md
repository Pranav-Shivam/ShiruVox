# Eval Engineering for RAG & Agent Systems

A working reference: enough to answer "how do you measure success?" in an interview with specifics, and enough to stand up a real RAGAS harness on MindMap this week.

The one-sentence frame to internalize: **an eval is a unit test for a probabilistic system.** You can't assert equality, so you assert on a *distribution of scores over a fixed dataset*, and you gate deploys on movement in that distribution.

---

## 1. Retrieval Metrics: Precision, Recall, MRR, NDCG

Retrieval is the half of RAG that is *not* probabilistic in the scary sense — it's classic IR, and you should measure it separately from generation. If retrieval recall is 0.4, no amount of prompt engineering saves you. **Always evaluate the retriever independently before touching the generator.**

### Setup

For each query *q* you need a set of **relevant document IDs** (the ground truth) and the **ranked list** your retriever returns. Let:
- `R` = set of relevant docs for q
- `Retrieved@k` = top-k docs returned
- `rel(i) ∈ {0,1}` = whether the doc at rank *i* is relevant

### Precision@k and Recall@k

```
Precision@k = |Retrieved@k ∩ R| / k
Recall@k    = |Retrieved@k ∩ R| / |R|
```

**Worked example.** Query has 4 relevant chunks. You retrieve k=5, of which ranks 1, 2, 5 are relevant.
- Precision@5 = 3/5 = 0.60
- Recall@5 = 3/4 = 0.75

Neither number cares about *order*. Rank 1,2,5 scores the same as 3,4,5. That's why you need rank-aware metrics too.

**The k trade-off.** Increasing k mechanically raises recall and lowers precision. In RAG, low precision isn't free — irrelevant chunks in context cause distraction and "lost in the middle" degradation, and burn tokens/latency. Practical approach: **tune for recall@k_retrieve high (say k=20), then use a reranker to cut to k_context=5 and optimize precision there.** That two-stage story is exactly what interviewers want to hear.

### MRR (Mean Reciprocal Rank)

```
MRR = (1/|Q|) · Σ_q  1 / rank_q(first relevant doc)
```

First relevant at rank 1 → 1.0; rank 2 → 0.5; rank 5 → 0.2; not found → 0.

Use MRR when there's essentially **one** right answer (a factoid lookup, "which SOP covers X"). It ignores everything after the first hit, so it's wrong for questions needing synthesis across several chunks.

### NDCG@k (Normalized Discounted Cumulative Gain)

The most complete retrieval metric: rank-aware *and* supports graded relevance (0/1/2/3, not just binary).

```
DCG@k  = Σ_{i=1..k}  rel(i) / log2(i + 1)
IDCG@k = DCG@k of the ideal ranking (all relevant docs sorted desc)
NDCG@k = DCG@k / IDCG@k        ∈ [0,1]
```

**Worked example.** k=3, graded relevance of returned docs = [1, 0, 3]. Ideal ordering = [3, 1, 0].

```
DCG  = 1/log2(2) + 0/log2(3) + 3/log2(4) = 1.000 + 0 + 1.500 = 2.500
IDCG = 3/log2(2) + 1/log2(3) + 0/log2(4) = 3.000 + 0.631 + 0 = 3.631
NDCG@3 = 2.500 / 3.631 = 0.688
```

### Pitfalls

- **Chunk-level vs document-level ground truth.** If you label at the document level but retrieve chunks, your recall is understated. Pick one granularity and label consistently (chunk IDs are the more honest unit for RAG).
- **Incomplete labels.** Most "unlabeled" chunks are unjudged, not irrelevant. Precision is systematically underestimated. Mitigate with pooling: label the union of top-k from every retriever variant you test.
- **Averaging over queries, not over hits.** Compute per-query, then macro-average, so one chatty query doesn't dominate.
- **Hit rate ≠ recall.** `Hit@k` (did *any* relevant doc appear?) is a weaker, friendlier metric. Report it, but don't let it stand in for recall.

---

## 2. LLM-as-Judge

Used when there is no reference answer, or the quality dimension is subjective (helpfulness, tone, completeness). A strong model scores an output against a rubric.

### Two modes

- **Pointwise / direct scoring** — one output, one score. Scales linearly, comparable across runs, but LLMs are badly calibrated on a 1–10 scale; scores cluster at 7–8.
- **Pairwise comparison** — A vs B, pick the better. Much more reliable signal, and the natural fit for "did my change help?" But it's O(n²) and gives you no absolute number to put on a dashboard.

**Practical rule: use pairwise for A/B decisions, use pointwise with a tight binary/ternary rubric for dashboards.** Binary rubrics ("is this answer grounded: yes/no") are far more stable than 1–10 scales.

### Judge prompt design

1. **Define the criterion precisely.** Not "is this good" but "does the answer state a dollar figure for the quoted line item, and does that figure appear in the context?"
2. **Use a small discrete scale.** Binary, or a 3-point rubric with explicit anchors for each level. Write out what a 1, 2, 3 *look like*.
3. **Force reasoning before the verdict.** Reason-then-score meaningfully beats score-then-justify (which is post-hoc rationalization).
4. **Structured output.** `{"reasoning": "...", "verdict": "PASS"}` — parseable, and the reasoning is your debugging trail.
5. **Few-shot with hard cases**, especially borderline ones from your own human-labeled set.
6. **Decompose.** One judge call per criterion beats one call scoring five things at once.

```
You are grading a RAG answer for GROUNDEDNESS.
CONTEXT: {context}
QUESTION: {question}
ANSWER: {answer}

A claim is GROUNDED only if it is directly stated or unambiguously
entailed by CONTEXT. Plausible-but-absent = NOT grounded.
General world knowledge not in CONTEXT = NOT grounded.

1. List each factual claim in ANSWER.
2. For each, mark SUPPORTED / UNSUPPORTED and quote the supporting span.
3. Output JSON: {"claims":[{"claim":..,"verdict":..,"span":..}],
                "score": <supported / total>}
```

### Known biases (name these in interviews)

| Bias | What happens | Mitigation |
|---|---|---|
| **Position bias** | In pairwise mode, judges favor whichever answer is first (or, for some models, last). Effects are large and model-dependent. | Run both orders, keep only consistent verdicts; count flips as ties. Report the consistency rate. |
| **Verbosity / length bias** | Longer answers score higher regardless of quality. | Control for length in the rubric ("do not reward length"); log length as a covariate and check the score-length correlation. |
| **Self-preference** | A model rates its own generations higher. | Don't use the same model family as generator and judge. If you must, calibrate against humans and report the gap. |
| **Sycophancy / authority bias** | Assertive, confident phrasing scores higher. | Rubrics that require citation of supporting spans. |
| **Score compression** | Everything lands on 7–8/10. | Binary or 3-point scales. |

### Calibration against human labels — the part that separates seniors from juniors

A judge is a *classifier*. You validate it like one.

1. Hand-label 100–200 examples yourself (or two labelers), stratified to include failures — a set that's 95% passes teaches the judge nothing.
2. Run the judge on the same set.
3. Compute agreement: **Cohen's κ** for binary/categorical, **Spearman ρ** for ordinal, plus a confusion matrix.
   ```
   κ = (p_o - p_e) / (1 - p_e)
   ```
   where `p_o` = observed agreement, `p_e` = chance agreement. κ > 0.6 is usable, > 0.8 is strong. Also get **human-vs-human** κ — that's your ceiling. If two humans agree at κ=0.7, a judge at 0.68 is doing fine and your *rubric* is the bottleneck, not the model.
4. Look at the confusion matrix direction. A judge that over-passes is dangerous; one that over-fails is merely annoying. Tune the rubric toward the safe error.
5. **Re-calibrate whenever you change the judge model or prompt.** Judge version is part of your eval config and goes in the results artifact. Changing judge models silently invalidates all historical numbers.

---

## 3. Groundedness / Faithfulness & Hallucination Detection

**Groundedness** asks a narrow question: is every claim in the answer supported by the retrieved context? Not "is it true" — that's factual correctness against the world. Grounded-but-wrong is possible (bad source doc); ungrounded-but-true is also possible (model recall). You want both measured, but groundedness is the one you control.

### The standard pipeline (claim decomposition + NLI)

1. **Decompose** the answer into atomic claims. "Einstein was born in Germany on 14 March 1879" → two claims.
2. **Verify** each claim against the context as an entailment problem: ENTAILED / CONTRADICTED / NOT_ENOUGH_INFO.
3. **Aggregate:** `groundedness = supported_claims / total_claims`.

Decomposition matters more than people expect. Scoring whole paragraphs hides one bad sentence among four good ones; atomic claims surface it.

### Cheaper detectors worth knowing

- **NLI cross-encoders** (DeBERTa-MNLI) — fast, cheap, no LLM call per claim. Good online filter.
- **Vectara HHEM-2.1-Open** — a small open T5-based hallucination classifier; RAGAS ships `FaithfulnessWithHHEM` for exactly this. Fast enough for production gating.
- **Citation coverage** — force the generator to cite chunk IDs, then verify each cited span actually supports the sentence. Gives you a free, non-LLM proxy metric and improves the product.
- **Self-consistency** — sample n=5 answers at T>0; disagreement across samples correlates with hallucination. Expensive, but a good offline red flag.
- **Token-level uncertainty** — low mean logprob on entity tokens is a weak but nearly free signal.

### Pitfalls

- **Abstentions.** "I don't know" is trivially faithful and scores 1.0. Always pair faithfulness with answer relevancy / coverage or you'll optimize into a system that refuses everything.
- **Aggregation math.** If a claim decomposes into 12 pieces and one is wrong, 11/12 = 0.92 looks fine. Also track the **fraction of answers with ≥1 unsupported claim** — the binary version is what users feel.
- **Context ≠ truth.** Groundedness inherits your corpus's errors.

---

## 4. RAGAS Metrics — Exact Definitions

RAGAS's data model: a `SingleTurnSample` with `user_input`, `retrieved_contexts` (list of strings), `response`, and optionally `reference` (golden answer) and `reference_contexts`. Bundle them into an `EvaluationDataset` and call `evaluate()`.

The four core RAG metrics split cleanly: **two grade the retriever** (context precision, context recall), **two grade the generator** (faithfulness, response relevancy). That framing is the whole diagnostic value — it tells you which half to fix.

### Faithfulness

> How factually consistent the `response` is with `retrieved_contexts`.

```
Faithfulness = (# claims in response supported by retrieved_contexts)
               / (total # claims in response)
```

Computed by an LLM in two passes: decompose the response into statements, then judge each as inferable from context. Needs no `reference`, so it works on production traffic. `FaithfulnessWithHHEM` swaps the second pass for Vectara's HHEM-2.1-Open classifier — much cheaper, viable online.

*Example:* Context says Einstein was born 14 March 1879 in Germany. Response: "Einstein was born in Germany on 20 March 1879." Two claims, one supported → **0.5**.

### Context Precision

> Does the retriever rank relevant chunks above irrelevant ones?

It's mean average precision over the retrieved list:

```
ContextPrecision@K = Σ_{k=1..K} (Precision@k · v_k) / (total relevant items in top K)

Precision@k = TP@k / (TP@k + FP@k)
v_k ∈ {0,1} = relevance of the chunk at rank k
```

Note this is **rank-aware** — unlike plain precision@k, relevant chunks near the top score higher.

Variants:
- `LLMContextPrecisionWithReference` — LLM judges each chunk's relevance against the `reference` answer.
- `LLMContextPrecisionWithoutReference` — judges chunks against the generated `response`. **Use this one online**, no golden answer needed.
- `NonLLMContextPrecisionWithReference` — string similarity (e.g. Levenshtein) against `reference_contexts`. Cheap and deterministic.
- `IDBasedContextPrecision` — retrieved IDs ∩ reference IDs / retrieved IDs. Fastest; use when chunks have stable IDs.

*Worked example:* K=3, relevance = [1, 0, 1], 2 relevant total.
P@1 = 1/1 = 1.0; P@3 = 2/3 = 0.667. Score = (1.0·1 + 0 + 0.667·1) / 2 = **0.833**.

### Context Recall

> Did retrieval get everything needed to answer?

```
LLMContextRecall = (# claims in reference supported by retrieved_contexts)
                   / (total # claims in reference)
```

Decompose the **golden answer** into claims, then check each against retrieved context. This is the metric that requires ground truth — it's the main reason you need a golden dataset, and it's **offline-only**.

Variants: `NonLLMContextRecall` (string similarity against `reference_contexts`), `IDBasedContextRecall` (reference IDs found in retrieved IDs / total reference IDs).

Context recall is usually the metric that's quietly terrible and explains everything else. Fix it first.

### Response Relevancy (formerly Answer Relevancy)

> Does the response actually address the question — without being incomplete or padded with irrelevance?

```
1. LLM generates N artificial questions (default N=3) from the response.
2. Embed user_input and each generated question.
3. ResponseRelevancy = (1/N) Σ cosine_similarity(gen_q_i, user_input)
```

Premise: if the answer truly addresses the question, you should be able to reconstruct the question from the answer. Noncommittal answers ("I don't know") are detected and penalized. **This does not measure factuality** — a confidently wrong, on-topic answer scores high. That's by design; pair it with faithfulness.

### Others worth knowing

- **Noise Sensitivity** — fraction of claims that are wrong *because* of irrelevant retrieved chunks. Directly measures distraction; great for justifying a reranker.
- **Factual Correctness** — claim-level precision/recall/F1 of `response` vs `reference` (world truth, not context).
- **Aspect Critic / Rubrics-based scoring** — your own binary or rubric judge, wired into the same harness. Use this for domain rules ("did it state the quote validity period?").
- **Context Entities Recall**, **Semantic Similarity**, plus agent metrics (Tool Call Accuracy, Agent Goal Accuracy, Topic Adherence).

### RAGAS gotchas

- Every LLM metric is a judge — it inherits every bias in §2 and **needs calibration against your own human labels.** Say this in interviews; it's the mark of someone who's actually run it.
- Cost/latency: faithfulness on a long answer can be 10+ LLM calls. Set `RunConfig(max_workers=...)` and cache.
- Set `temperature=0` on the evaluator LLM; still expect ±0.02–0.05 run-to-run noise. Don't chase small deltas — run 3 seeds and compare means, or use paired per-sample deltas.
- `NaN` scores usually mean parse failures or empty claim lists. Count them; don't silently `dropna()`.
- Pin the RAGAS version and the judge model in the results file. Both change metric values.

---

## 5. Offline vs Online Eval

### Offline

Fixed golden dataset, run in CI, full ground truth available. Answers "did this change make things better?" Deterministic-ish, cheap to iterate, gates merges. Limitation: your test set is a guess about real traffic and goes stale.

### Online

Production traffic, no ground truth. You get **reference-free metrics only**: faithfulness, response relevancy, context precision-without-reference, plus product signals — thumbs up/down, copy rate, escalation-to-human rate, retry rate, latency, cost/query, and the crucial `%` of queries where retrieval returned nothing above threshold.

Run reference-free judges on a **sample** (1–5% of traffic, or 100% of low-confidence traffic) to control cost. Alert on distribution shift, not on individual scores.

### The deployment ladder

1. **Offline eval / CI gate** — golden set must not regress beyond threshold. Blocks the merge.
2. **Shadow evaluation** — new pipeline runs on real production queries in parallel with the old one, serves nothing. Compare retrieval overlap, faithfulness, latency on identical inputs. Catches distribution mismatch between your golden set and reality, at zero user risk. Cheap, underused, and a great thing to describe in an interview.
3. **Canary** — route 1–5% of live traffic to the new version, gated on guardrail metrics (error rate, p95 latency, thumbs-down rate, faithfulness on sampled traffic). Auto-rollback on threshold breach. Ramp 5 → 25 → 50 → 100.
4. **A/B test** — for changes where the metric is a business outcome, not a quality score. Needs enough traffic for power; state your MDE up front.
5. **Continuous monitoring** — dashboards + alerts, and mine failures back into the golden set.

**The loop that matters:** production failures → triaged → added to golden set → regression suite grows → that class of bug can't come back. Say it exactly like that.

---

## 6. Regression Suites & Golden Datasets

### Building one

**Sources, in order of value:**
1. **Real production queries** — sample stratified by query type, not uniformly. Uniform sampling gives you 200 versions of the same easy question.
2. **Known failures** — every bug you ever fixed becomes a permanent test case. This is the highest-ROI category.
3. **SME-authored hard cases** — questions your domain experts know are tricky.
4. **Synthetic generation** — RAGAS has a `TestsetGenerator` that walks your corpus and produces question/reference/reference_context triples across query types (single-hop, multi-hop, abstract/reasoning). Great for **bootstrapping when you have zero traffic**, which is likely MindMap's situation. Non-negotiable: **a human reviews every synthetic item before it enters the golden set.** Unreviewed synthetic data means you're evaluating against an LLM's hallucinations.

**Each record needs:** `id`, `question`, `reference` answer, `reference_context_ids`, `category` (tag: lookup / multi-hop / numeric / out-of-scope / ambiguous), `difficulty`, `source` (prod/synthetic/SME), `date_added`.

### Sizing

- **50–100** — smoke test. Enough to catch catastrophic breakage in CI in under 5 minutes. Run on every PR.
- **200–500** — the practical sweet spot for a single team's RAG system. Run nightly and pre-release.
- **1000+** — needed only when you're slicing by many categories and want per-slice significance.

Stratify deliberately: ~20% should be **negative cases** — questions the system *should* refuse, out-of-scope questions, questions where the corpus genuinely lacks the answer. Without these you can't detect over-answering, which is the failure mode that actually loses customer trust.

Rough sensitivity intuition: with n=200, a ~3-point move in a mean score is around the noise floor. Don't declare victory on a 1-point delta.

### Maintenance

- **Version it in git** as JSONL, alongside code. Golden data is code.
- **Freeze a held-out slice** (~20%) you never look at while iterating. Prompts overfit to eval sets the same way models overfit to train sets — this is the single most common way teams fool themselves.
- **Quarterly review** for staleness: corpus changed, answers now outdated, questions no longer representative.
- **Track dataset drift** — if your golden set's category mix diverges from production's, your CI gate is measuring the wrong thing. Compare distributions monthly.
- **Never edit a golden answer to make a test pass.** If the reference is genuinely wrong, fix it in a separate, reviewed commit with a note.

### Gating in CI

Two thresholds per metric, and per-sample checks:
- **Absolute floor** — e.g. faithfulness mean ≥ 0.85. Hard fail.
- **Relative regression** — e.g. no metric drops > 3 points vs the main branch baseline. Fail.
- **Per-sample regression list** — samples that went PASS → FAIL. Post these as a PR comment; the aggregate mean hides them and they're what a reviewer actually needs to see.

Store every run as an artifact: metric means, per-sample scores, git SHA, RAGAS version, judge model, prompt hashes, retriever config. Without the config, historical comparisons are meaningless.

---

## Where This Lands in Your Work

- **You already do eval — you just haven't named it.** On the RFQ platform at 100K+ requests, anything you did to decide a prompt/retriever change was safe *is* eval. Reframe it: "we had a labeled set of N RFQs with known correct extractions; field-level accuracy was our offline gate; we tracked human-override rate in production as the online signal." Override/correction rate is a beautiful online metric — it's a real human label arriving for free.
- **Extraction accuracy on an RFQ is per-field precision/recall.** If you extract line items, quantities, deadlines, specs, you can express that as per-field precision and recall plus a strict "all fields correct" exact-match rate. That's a concrete, quantitative answer to "how do you measure success" and it's not hypothetical for you.
- **At 100K+ requests you have the thing most candidates lack: a production feedback loop.** Talk about how failures got triaged into fixes, and be explicit that the missing piece was formalizing them into a permanent regression suite — naming the gap honestly reads as senior, not weak.
- **You know the cost/latency side.** Eval isn't only quality; it's quality-per-dollar-per-second. "We gated on faithfulness ≥ X *and* p95 latency ≤ Y *and* cost/request ≤ Z" is a more credible sentence than any single metric.
- **The interview one-liner to have ready:** "Split retrieval from generation. Context recall tells me if the right chunk was even there; context precision tells me if it ranked; faithfulness tells me if the model used it; response relevancy tells me if it answered the question. Each failure mode maps to a different fix, and I gate deploys on a versioned golden set plus reference-free metrics on sampled production traffic."

---

## Building the MindMap Eval Harness This Week

Target: a repo you can point at in interviews, with a README showing a metric table and a before/after from one real retrieval change.

**Stack:** `ragas`, `datasets`, `pandas`, your existing LLM/embedding clients, `pytest` for the CI gate, and **Streamlit** for the dashboard (fastest path; don't build a web app).

### Step 1 — Freeze an eval interface (30 min)
Write one function: `answer(question) -> {"response": str, "retrieved_contexts": [str], "context_ids": [str], "latency_ms": int}`. Everything downstream depends only on this. Log `context_ids` — it unlocks the cheap non-LLM ID-based metrics.

### Step 2 — Build the golden set (half a day, the real work)
Target **100 questions** for v1. Use RAGAS `TestsetGenerator` over your MindMap corpus to draft ~150 across single-hop / multi-hop / abstract, then **hand-review down to 100 keepers**. Add 20 negatives (out-of-scope, unanswerable). Store as `data/golden_v1.jsonl` with `id, question, reference, reference_context_ids, category, source, date_added`. Commit it.

### Step 3 — Wire up the runner (1–2 hrs)
`evals/run_eval.py`: load golden set → call `answer()` for each → build `EvaluationDataset` of `SingleTurnSample` → `evaluate()` with `[LLMContextRecall(), LLMContextPrecisionWithReference(), Faithfulness(), ResponseRelevancy(), NoiseSensitivity()]`. Wrap your judge in `LangchainLLMWrapper`, temperature 0. Dump per-sample scores to `results/<timestamp>_<git-sha>.jsonl` plus a `config.json` recording judge model, RAGAS version, retriever settings (k, chunk size, overlap, reranker on/off).

### Step 4 — Get a baseline and read it diagnostically (1 hr)
Run it. Then look at the *pattern*, not the average:
- Low context recall → chunking/embedding/k problem. Fix here first, nothing else matters.
- Good recall, low context precision → need a reranker or lower k.
- Good context, low faithfulness → generator prompt problem.
- Good faithfulness, low response relevancy → answering a different question, or over-hedging.

### Step 5 — Run one real tuning experiment and record before/after (2–3 hrs)
Pick **one** lever and hold everything else fixed. Highest-expected-value options: (a) chunk size 512 → 256 with 50-token overlap, (b) add a cross-encoder reranker (`bge-reranker-base`) over k=20 → top 5, (c) hybrid BM25 + dense retrieval. Run the harness before and after. Save both result files. **This before/after table is the single most valuable artifact in the whole project** — it's the evidence that you can measure, diagnose, and improve.

### Step 6 — Add human calibration (1–2 hrs)
Hand-label 30–50 samples for groundedness (binary). Compare to RAGAS faithfulness thresholded at 0.8. Report Cohen's κ in the README. Almost nobody does this, and it's the detail that signals you understand judges are classifiers, not oracles.

### Step 7 — Dashboard + CI gate (2–3 hrs)
`dashboard/app.py` in Streamlit: load all `results/*.jsonl`, show (1) metric means over time by git SHA, (2) a per-category breakdown table, (3) a sortable worst-samples view showing question / retrieved chunks / response / per-metric scores — the debugging view is the part you'll actually use. Then `evals/test_regression.py`: a pytest that fails if any metric drops >3 points vs the committed baseline, plus a printed list of PASS→FAIL samples. Wire into GitHub Actions on PR.

### Step 8 — README (1 hr, do not skip)
This is what a hiring manager reads. Include: the metric table with definitions in one line each; the baseline numbers; the **before/after retrieval tuning table**; the judge-vs-human κ; a screenshot of the dashboard; and a short "what I'd do next" (expand to 300 questions, add shadow eval, sample production traffic with reference-free metrics).

### Repo layout

```
mindmap-eval/
├── README.md                  # metric table + before/after + κ + screenshot
├── data/golden_v1.jsonl
├── evals/
│   ├── interface.py           # answer(question) -> dict
│   ├── run_eval.py            # RAGAS runner
│   ├── metrics.py             # metric config + custom AspectCritic
│   └── test_regression.py     # pytest CI gate
├── results/
│   ├── baseline_<sha>.jsonl
│   ├── reranker_<sha>.jsonl
│   └── config_<sha>.json
├── dashboard/app.py           # Streamlit
└── .github/workflows/eval.yml
```

### README table shape to aim for

| Metric | Baseline (k=5, 512-chunk) | + Reranker (k=20→5) | Δ |
|---|---|---|---|
| Context Recall | 0.61 | 0.78 | +0.17 |
| Context Precision | 0.54 | 0.81 | +0.27 |
| Faithfulness | 0.79 | 0.88 | +0.09 |
| Response Relevancy | 0.83 | 0.86 | +0.03 |
| Noise Sensitivity ↓ | 0.22 | 0.11 | −0.11 |
| p95 latency (ms) | 840 | 1180 | +340 |

Include the latency row. Showing you tracked the cost of the win is the difference between a demo and engineering.

**Time budget:** roughly 2 focused days. Steps 1–5 alone (baseline + one before/after) already give you a complete interview story; 6–8 make it a portfolio piece.

---

### Sources

- [RAGAS documentation](https://docs.ragas.io/) — metric definitions and formulas (faithfulness, context precision, context recall, response relevancy, noise sensitivity)
- [Judging the Judges: A Systematic Study of Position Bias in LLM-as-a-Judge (ACL)](https://aclanthology.org/2025.ijcnlp-long.18/)
- [Justice or Prejudice? Quantifying Biases in LLM-as-a-Judge](https://llm-judge-bias.github.io/)
- [Reliability without Validity: Large-Scale Evaluation of LLM-as-a-Judge Models](https://arxiv.org/html/2606.19544v1)
- [A survey on LLM-as-a-judge (ScienceDirect)](https://www.sciencedirect.com/science/article/pii/S2666675825004564)
