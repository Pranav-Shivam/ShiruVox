# Eval results contract

One JSON file per run: `eval/results/<run_id>.json`, validated by `run.schema.json` (schema_version 1).
This file is the contract between the runner (`eval/run.py`), the backend routes
(`backend/api/v1/eval/`) and the dashboard (`frontend/src/pages/Eval.tsx`).

Rules
- Scores are floats in [0, 1] or `null` (metric not applicable or not judged). `study` samples only
  carry faithfulness and context_precision; the other two are `null`. Aggregates ignore `null`.
- `judge.method` records how scores were produced (Claude agents scoring RAGAS-rubric batches).
- `answer_relevancy` is an LLM-rated question/answer match, not the embedding-based RAGAS variant.
- `config.overfetch` is `null` when the retrieval default (`max(n_results*4, 10)`) is used.
- `cost` has generation tokens and a count of judge calls; judge token usage is not observable.
- Files are append-only history: never edit a committed run, add a new `run_id`.
