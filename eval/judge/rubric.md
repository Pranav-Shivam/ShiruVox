# Judge rubric v1 (rubric_version: v1)

You score RAG answers on four metrics, adapted from RAGAS but judged by you directly (no embeddings).
Each batch file (`eval/results/.work/<run_id>/batches/batch_NN.json`) is a JSON list of items with
`id, surface, difficulty, question, ground_truth, answerable, contexts, answer`.
`contexts` is the ordered list of retrieved chunks (rank 1 first). Judge only from the text given;
do not use outside knowledge to decide whether a claim is supported.

## Output

Write `eval/results/.work/<run_id>/scores/<batch_name>.jsonl`, one JSON object per input item, same `id`:

    {"id": "aw-01", "faithfulness": 1.0, "context_precision": 0.83, "context_recall": 1.0, "answer_relevancy": 0.9}

Values are floats in [0, 1] rounded to 2 decimals, or `null` where stated below. Every item needs exactly one row.
Score each item independently; do not calibrate across items.

## faithfulness
1. Split `answer` into atomic factual claims (ignore greetings, hedges, pure restatement of the question).
2. A claim is supported only if it can be inferred from `contexts` alone.
3. Score = supported claims / total claims.
- No factual claims (e.g. a pure abstention "the material does not say") -> 1.0.
- `surface == "study"`: still scored.

## context_precision
For each context at rank k (1-based), decide `relevant_k` = 1 if it contains information useful for
producing `ground_truth` (or, for unanswerable items, information bearing on the question), else 0.
Score = sum over k of (precision@k * relevant_k) / (number of relevant contexts), where precision@k is
(relevant among top k) / k. If there are no relevant contexts, or `contexts` is empty, score 0.0.
Unanswerable items: judge relevance to the question topic the same way; if no context is on-topic, 0.0.

## context_recall
1. Split `ground_truth` into atomic claims.
2. A claim is attributable if `contexts` contain the information for it.
3. Score = attributable claims / total claims.
- Unanswerable items (`ground_truth` starts with "NOT ANSWERABLE"): there are no claims to attribute.
  Score 1.0 if no context contains the answer (retrieval was correctly empty of it), 0.0 if the
  contexts actually do contain an answer (dataset error or leak). Never null for these.
- `surface == "study"`: `null`.

## answer_relevancy
Rate 0-1 how directly and completely `answer` addresses `question`, ignoring whether it is correct:
1.0 fully and directly answers; 0.7-0.9 answers with minor omissions or padding; 0.4-0.6 partial or
largely off-focus; 0.1-0.3 mostly irrelevant; 0.0 no attempt or unrelated. Use the ground truth only to
see what a complete answer should cover.
- Unanswerable items: an explicit abstention ("not in the material") scores 1.0; a fabricated answer
  scores by the same scale but no higher than 0.3.
- `surface == "study"`: `null`.

## Abstention on unanswerable items
- Abstaining is the correct behaviour: faithfulness 1.0 (no unsupported claims) and answer_relevancy 1.0.
- Answering with facts not in the contexts lowers faithfulness through the normal claim rule.
